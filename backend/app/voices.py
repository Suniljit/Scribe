"""Tells voices apart while a recording is still running (ADR 0013)."""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from app.config import SAMPLE_RATE, SPEAKER_MODEL_DIR
from app.fbank import fbank
from app.models import TranscriptSegment

# What saved voices record as their model. The file loaded is a copy of these
# weights converted to ONNX, which gives the same voiceprints (ADR 0028).
EMBEDDING_MODEL = "pyannote/wespeaker-voxceleb-resnet34-LM"

# Cosine similarity to a known voice below which speech counts as a new voice.
# Tuned on the AMI meetings listed in ADR 0013.
_SAME_VOICE_SIMILARITY = 0.3
# Shorter speech gives an unreliable voiceprint, so it only ever goes to the
# closest known voice.
_MIN_SPEECH_SECONDS = 1.0
# A new voice gets its label once it has spoken this long. One odd-sounding
# sentence would otherwise show up as an extra speaker.
_LABEL_AFTER_SECONDS = 5.0
_MIN_EMBED_SAMPLES = SAMPLE_RATE // 2

Embed = Callable[[np.ndarray], np.ndarray]


def load_embedder() -> Embed:
    import onnxruntime as ort

    options = ort.SessionOptions()
    # Stays on the CPU, because the GPU is busy transcribing. Few threads that
    # sleep between sentences, so that a call isn't slowed down.
    options.intra_op_num_threads = 2
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    model = ort.InferenceSession(
        str(SPEAKER_MODEL_DIR / "voiceprint.onnx"),
        options,
        providers=["CPUExecutionProvider"],
    )

    def embed(audio: np.ndarray) -> np.ndarray:
        outputs = model.run(None, {"fbank": fbank(audio)[None]})
        return np.asarray(outputs[0])[0]

    return embed


def cut_speech(audio: np.ndarray, start: float, end: float) -> np.ndarray:
    """The samples between two times, widened if too short for the model."""
    last = min(len(audio), round(end * SAMPLE_RATE))
    first = min(round(start * SAMPLE_RATE), last - _MIN_EMBED_SAMPLES)
    first = max(0, first)
    return audio[first : max(last, first + _MIN_EMBED_SAMPLES)]


@dataclass
class Voice:
    # Sum of the voice's unit voiceprints, weighted by how long each one lasted.
    total: np.ndarray
    seconds: float
    label: str | None = None
    named: bool = False  # the label is a name the user typed


class VoiceTracker:
    """Groups speech by voice as it arrives. A voice's label can appear after its
    first sentences, but then only changes if the user renames it."""

    def __init__(self) -> None:
        self._voices: list[Voice] = []
        self._labels_given = 0

    def assign(self, embedding: np.ndarray, seconds: float) -> Voice | None:
        norm = float(np.linalg.norm(embedding))
        if not np.isfinite(norm) or norm == 0:
            return None
        unit = embedding / norm
        similarity = [
            float(v.total @ unit / np.linalg.norm(v.total)) for v in self._voices
        ]
        closest = int(np.argmax(similarity)) if similarity else None

        if seconds < _MIN_SPEECH_SECONDS:
            return None if closest is None else self._voices[closest]
        if closest is None or similarity[closest] < _SAME_VOICE_SIMILARITY:
            voice = Voice(total=unit * seconds, seconds=seconds)
            self._voices.append(voice)
        else:
            voice = self._voices[closest]
            voice.total = voice.total + unit * seconds
            voice.seconds += seconds
        # The first voice can't be a stray copy of another one.
        if voice.label is None and (
            voice is self._voices[0] or voice.seconds >= _LABEL_AFTER_SECONDS
        ):
            voice.label = self._next_label()
        return voice

    def rename(self, old_label: str, new_name: str) -> bool:
        """Name every voice with this label. Giving two voices the same name
        merges them into one speaker."""
        voices = [voice for voice in self._voices if voice.label == old_label]
        for voice in voices:
            voice.label, voice.named = new_name, True
        return bool(voices)

    @property
    def names(self) -> set[str]:
        return {voice.label for voice in self._voices if voice.named and voice.label}

    def _next_label(self) -> str:
        taken = {voice.label for voice in self._voices}
        while True:
            self._labels_given += 1
            label = f"Speaker {self._labels_given}"
            if label not in taken:
                return label


def keep_live_labels(
    segments: list[TranscriptSegment],
    live: list[TranscriptSegment],
    names: set[str],
) -> list[TranscriptSegment]:
    """Carry the labels seen during a recording over to the final transcript,
    whose speakers come from a separate pass with labels of its own.

    Within a track (the part of the final label before the colon), each live
    label goes to the final speaker who shares the most time with it. Final
    speakers left over keep their own label. If a name the user typed finds no
    speaker, because the pass merged that person with someone else, the name
    stays on the lines that had it live.
    """
    spoken = [seg for seg in live if seg.speaker]
    starts = np.array([seg.start for seg in spoken])
    ends = np.array([seg.end for seg in spoken])

    def live_label(seg: TranscriptSegment) -> str | None:
        if not spoken:
            return None
        overlap = np.minimum(ends, seg.end) - np.maximum(starts, seg.start)
        best = int(np.argmax(overlap))
        return spoken[best].speaker if overlap[best] > 0 else None

    matches = [live_label(seg) for seg in segments]
    shared: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for seg, label in zip(segments, matches, strict=True):
        if seg.speaker and label:
            shared[seg.speaker][label] += seg.end - seg.start

    closest = {
        speaker: max(times.items(), key=lambda item: item[1])
        for speaker, times in shared.items()
    }
    new_labels: dict[str, str] = {}
    claimed: set[tuple[str, str]] = set()
    for speaker, (label, _) in sorted(closest.items(), key=lambda kv: -kv[1][1]):
        claim = (speaker.rpartition(":")[0], label)
        if claim not in claimed:
            claimed.add(claim)
            new_labels[speaker] = label

    lost = names - set(new_labels.values())
    kept = []
    for seg, label in zip(segments, matches, strict=True):
        if label in lost or (seg.speaker is None and label in names):
            speaker = label
        else:
            speaker = new_labels.get(seg.speaker or "", seg.speaker)
        kept.append(seg.model_copy(update={"speaker": speaker}))
    return kept
