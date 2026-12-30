"""Transcribes a recording while it is still being captured (ADR 0010)."""

import logging
import queue
import threading
from collections.abc import Callable, Iterator

import numpy as np

from app.config import SAMPLE_RATE
from app.models import LiveTranscript, TranscriptSegment
from app.voices import Embed, Voice, VoiceTracker, cut_speech

_log = logging.getLogger(__name__)

_PAUSE = "pause"

_FRAME_SECONDS = 0.05
# Quieter than this (about -60 dBFS) is never speech.
_SILENCE_RMS = 0.001
# A frame also counts as a pause if it's this much quieter than the clip's
# loudest frame, so steady room noise doesn't hide the gaps between sentences.
_PAUSE_RATIO = 0.1
_PAUSE_FRAMES = round(0.6 / _FRAME_SECONDS)
# Short clips give the model too little context; long ones delay the text.
_MIN_FRAMES = round(3 / _FRAME_SECONDS)
# Parakeet often drops capitals and punctuation from clips under about 8 s that
# start mid-speech, as the clip after a forced cut does.
_MIN_FRAMES_MID_SPEECH = round(8 / _FRAME_SECONDS)
_MAX_FRAMES = round(15 / _FRAME_SECONDS)
# Without a pause by _MAX_FRAMES, cut at the quietest frame in this last stretch.
_CUT_SEARCH_FRAMES = round(5 / _FRAME_SECONDS)
# Silence kept ahead of speech, so a soft first syllable isn't clipped.
_LEAD_IN_FRAMES = round(0.3 / _FRAME_SECONDS)


class TrackSplitter:
    """Cuts one track's incoming audio into clips at pauses in speech, and
    drops the silence between them. Clips are (start in seconds, samples)."""

    def __init__(self, rate: int):
        self.rate = rate
        self._frame_len = round(rate * _FRAME_SECONDS)
        self._partial = np.empty(0, dtype=np.float32)
        self._frames: list[np.ndarray] = []
        self._levels: list[float] = []
        self._start_frame = 0
        self._min_frames = _MIN_FRAMES

    def push(self, samples: np.ndarray) -> Iterator[tuple[float, np.ndarray]]:
        audio = np.concatenate([self._partial, samples])
        whole = len(audio) - len(audio) % self._frame_len
        self._partial = audio[whole:]
        for frame in audio[:whole].reshape(-1, self._frame_len):
            self._frames.append(frame)
            self._levels.append(float(np.sqrt(np.mean(frame**2))))
            cut = self._cut_point()
            if cut is not None:
                yield self._take(cut)

    def pause(self) -> Iterator[tuple[float, np.ndarray]]:
        """Ends the clip in progress, so its text doesn't wait for the pause to end."""
        if self._levels and max(self._levels) > _SILENCE_RMS:
            self._min_frames = _MIN_FRAMES
            yield self._take(len(self._frames))

    def flush(self) -> Iterator[tuple[float, np.ndarray]]:
        if len(self._partial):
            self._frames.append(self._partial)
            self._levels.append(float(np.sqrt(np.mean(self._partial**2))))
            self._partial = np.empty(0, dtype=np.float32)
        if self._levels and max(self._levels) > _SILENCE_RMS:
            yield self._take(len(self._frames))

    def _cut_point(self) -> int | None:
        count = len(self._levels)
        peak = max(self._levels)
        if peak <= _SILENCE_RMS:
            if count > _LEAD_IN_FRAMES:
                self._drop(count - _LEAD_IN_FRAMES)
                self._min_frames = _MIN_FRAMES
            return None
        if count < self._min_frames:
            return None
        if max(self._levels[-_PAUSE_FRAMES:]) <= max(_SILENCE_RMS, _PAUSE_RATIO * peak):
            self._min_frames = _MIN_FRAMES
            return count
        if count >= _MAX_FRAMES:
            self._min_frames = _MIN_FRAMES_MID_SPEECH
            tail = self._levels[-_CUT_SEARCH_FRAMES:]
            return count - len(tail) + int(np.argmin(tail)) + 1
        return None

    def _take(self, count: int) -> tuple[float, np.ndarray]:
        clip = (
            self._start_frame * self._frame_len / self.rate,
            np.concatenate(self._frames[:count]),
        )
        self._drop(count)
        return clip

    def _drop(self, count: int) -> None:
        del self._frames[:count]
        del self._levels[:count]
        self._start_frame += count


class LiveTranscriber:
    """Transcribes both tracks of one recording on a background thread.

    Audio waits in a queue, so a slow model delays the text but never the
    recording. Any failure stops live transcription for good; the caller then
    transcribes the finished recording instead of keeping one with gaps.
    Speaker labels are extra: if they fail, the text carries on without them.
    """

    def __init__(
        self,
        transcribe: Callable[[np.ndarray], list[dict]],
        load_model: Callable[[], None],
        load_embedder: Callable[[], Embed],
    ):
        self._transcribe = transcribe
        self._load_model = load_model
        self._load_embedder = load_embedder
        self._embed: Embed | None = None
        # Shared by both tracks: a call played out loud reaches the mic too, and
        # should not turn each remote person into two speakers.
        self._voices = VoiceTracker()
        # A string is the `_PAUSE` marker.
        self._queue: queue.Queue[tuple[str, np.ndarray, int] | str | None] = (
            queue.Queue()
        )
        self._segments: dict[str, list[tuple[TranscriptSegment, Voice | None]]] = {
            "mic": [],
            "speaker": [],
        }
        self._splitters: dict[str, TrackSplitter] = {}
        self._ready = False
        self.error: str | None = None
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def feed(self, track: str, samples: np.ndarray, rate: int) -> None:
        """Called from the capture path, so it only copies and queues."""
        if self.error is not None:
            return
        mono = samples.mean(axis=1) if samples.ndim > 1 else samples.copy()
        self._queue.put((track, mono, rate))

    def pause(self) -> None:
        if self.error is None:
            self._queue.put(_PAUSE)

    def finish(self) -> dict[str, list[TranscriptSegment]]:
        """Transcribe whatever is still queued, then return each track's
        segments, timed from the start of that track."""
        self._queue.put(None)
        self._thread.join()
        return {track: self.segments(track) for track in self._segments}

    def segments(self, track: str) -> list[TranscriptSegment]:
        return [
            seg.model_copy(update={"speaker": voice.label if voice else None})
            for seg, voice in list(self._segments[track])
        ]

    def rename_speaker(self, old_label: str, new_name: str) -> bool:
        return self._voices.rename(old_label, new_name)

    @property
    def speaker_names(self) -> set[str]:
        """The names the user gave speakers during the recording."""
        return self._voices.names

    def snapshot(self, segments: list[TranscriptSegment]) -> LiveTranscript:
        if self.error is not None:
            status = "failed"
        else:
            status = "listening" if self._ready else "loading"
        return LiveTranscript(
            status=status,
            error=self.error,
            labels_speakers=self._embed is not None,
            segments=segments,
        )

    def _run(self) -> None:
        try:
            self._load_model()
            self._start_labelling()
            self._ready = True
            while (item := self._queue.get()) is not None:
                if isinstance(item, str):
                    for track, splitter in self._splitters.items():
                        for start, clip in splitter.pause():
                            self._add_clip(track, start, clip, splitter.rate)
                    continue
                track, samples, rate = item
                if track not in self._splitters:
                    self._splitters[track] = TrackSplitter(rate)
                for start, clip in self._splitters[track].push(samples):
                    self._add_clip(track, start, clip, rate)
            for track, splitter in self._splitters.items():
                for start, clip in splitter.flush():
                    self._add_clip(track, start, clip, splitter.rate)
        except Exception as exc:  # noqa: BLE001
            self.error = str(exc) or type(exc).__name__
            self._queue = queue.Queue()  # free the audio nobody will read

    def _start_labelling(self) -> None:
        try:
            self._embed = self._load_embedder()
        except Exception:  # noqa: BLE001
            _log.exception("Live speaker labels are off for this recording")

    def _find_voice(self, audio: np.ndarray, start: float, end: float) -> Voice | None:
        if self._embed is None:
            return None
        try:
            embedding = self._embed(cut_speech(audio, start, end))
            return self._voices.assign(embedding, end - start)
        except Exception:  # noqa: BLE001
            _log.exception("Live speaker labels stopped")
            self._embed = None
            return None

    def _add_clip(self, track: str, start: float, clip: np.ndarray, rate: int) -> None:
        # Imported here because recorder.py feeds this class.
        from app.recorder import _resample_to

        audio = _resample_to(clip, rate, SAMPLE_RATE)
        # Models can choke on a fraction of a second, which the last clip may be.
        if len(audio) < SAMPLE_RATE:
            audio = np.pad(audio, (0, SAMPLE_RATE - len(audio)))
        clip_end = start + len(clip) / rate
        for seg in self._transcribe(audio):
            text = seg["text"].strip()
            if text:
                segment = TranscriptSegment(
                    start=min(start + seg["start"], clip_end),
                    end=min(start + seg["end"], clip_end),
                    text=text,
                    avg_logprob=seg.get("avg_logprob"),
                )
                voice = self._find_voice(audio, seg["start"], seg["end"])
                self._segments[track].append((segment, voice))
