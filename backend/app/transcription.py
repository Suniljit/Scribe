import bisect
import gc
import logging
import math
import re
import tempfile
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import soundfile as sf

from app import library, storage, vocabulary
from app.audio import load_audio
from app.config import (
    AUX_DEVICE,
    NEMOTRON,
    NEMOTRON_MAX_SPEAKERS,
    PARAKEET,
    PARAKEET_REPO,
    SAMPLE_RATE,
    SPEAKER_MODEL,
    SPEAKER_MODEL_DIR,
    TRANSCRIPTION_MODEL,
    TRANSCRIPTS_DIR,
    WHISPER_COMPUTE_TYPE,
    WHISPER_DEVICE,
)
from app.live import LiveTranscriber
from app.models import (
    RecordingMeta,
    TranscriptionStatus,
    TranscriptJob,
    TranscriptResult,
    TranscriptSegment,
)
from app.voices import keep_live_labels, load_embedder

_log = logging.getLogger(__name__)

_jobs: dict[str, TranscriptJob] = {}
_jobs_lock = threading.Lock()
# Held while a saved transcript is read, changed and saved, so two changes made
# at the same time can't overwrite each other.
_transcript_lock = threading.Lock()
_whisper_model = None
_whisper_model_name: str | None = None
_model_lock = threading.Lock()
_parakeet_model = None
# MLX ties arrays to the thread that created them, and every job runs on its
# own thread, so all work with MLX models (loading included) stays on this one.
_mlx_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mlx")


def _transcript_path(recording_id: str):
    return TRANSCRIPTS_DIR / f"{recording_id}.json"


def get_job(recording_id: str) -> TranscriptJob:
    with _jobs_lock:
        job = _jobs.get(recording_id)
    if job is not None:
        return job
    if _transcript_path(recording_id).exists():
        return TranscriptJob(recording_id=recording_id, status=TranscriptionStatus.DONE)
    return TranscriptJob(
        recording_id=recording_id, status=TranscriptionStatus.NOT_STARTED
    )


def get_result(recording_id: str) -> TranscriptResult | None:
    path = _transcript_path(recording_id)
    if not path.exists():
        return None
    result = storage.read_model(path, TranscriptResult)
    if result is None:
        return None
    # Transcripts saved before speakers were numbered still hold raw labels.
    result.segments = _number_speakers(result.segments)
    return result


def rename_speaker(
    recording_id: str, old_label: str, new_name: str
) -> TranscriptResult | None:
    with _transcript_lock:
        result = get_result(recording_id)
        if result is None:
            return None
        for segment in result.segments:
            if segment.speaker == old_label:
                segment.speaker = new_name
        _write_transcript(result)
        return result


class LineChanged(Exception):
    """The line to correct is no longer what the user saw."""


def edit_line(
    recording_id: str,
    index: int,
    expected: TranscriptSegment,
    text: str | None = None,
    speaker: str | None = None,
) -> TranscriptResult | None:
    """Corrects the words of one line, or who said them."""
    with _transcript_lock:
        result = get_result(recording_id)
        if result is None:
            return None
        if not 0 <= index < len(result.segments):
            raise LineChanged
        line = result.segments[index]
        if (line.start, line.text, line.speaker) != (
            expected.start,
            expected.text,
            expected.speaker,
        ):
            raise LineChanged
        changes = {"text": text, "speaker": speaker}
        changed = line.model_copy(
            update={k: v for k, v in changes.items() if v is not None}
        )
        if changed != line:
            result.segments[index] = changed
            result.edited = True
            _write_transcript(result)
        return result


def _write_transcript(result: TranscriptResult) -> None:
    storage.replace_text(
        _transcript_path(result.recording_id), result.model_dump_json(indent=2)
    )


def _set_job(job: TranscriptJob) -> None:
    with _jobs_lock:
        _jobs[job.recording_id] = job


def delete_job(recording_id: str) -> None:
    _transcript_path(recording_id).unlink(missing_ok=True)
    with _jobs_lock:
        _jobs.pop(recording_id, None)


def _get_whisper_model(name: str):
    global _whisper_model, _whisper_model_name
    with _model_lock:
        if _whisper_model is None or _whisper_model_name != name:
            import whisperx

            _whisper_model = whisperx.load_model(
                name, WHISPER_DEVICE, compute_type=WHISPER_COMPUTE_TYPE
            )
            _whisper_model_name = name
        return _whisper_model


def _transcribe_parakeet(audio_path: str) -> list[dict]:
    return _mlx_executor.submit(_run_parakeet, audio_path).result()


def _transcribe_whisper(model_name: str, audio: np.ndarray) -> dict:
    model = _get_whisper_model(model_name)
    terms = library.load_vocabulary()
    model.options = replace(model.options, hotwords=", ".join(terms) or None)
    result = model.transcribe(audio, batch_size=8, language="en")
    return _respell(result, terms)


def _respell(result: dict, terms: list[str]) -> dict:
    for seg in result["segments"]:
        seg["text"] = vocabulary.respell(seg["text"], terms)
    return result


def release_models() -> None:
    """Frees the transcription models' memory for a local summary. They load
    again the next time they're needed."""
    global _whisper_model, _whisper_model_name
    with _model_lock:
        _whisper_model = _whisper_model_name = None
    if _parakeet_model is not None:
        _mlx_executor.submit(_release_parakeet).result()
    gc.collect()


def _release_parakeet() -> None:
    global _parakeet_model
    import mlx.core as mx

    _parakeet_model = None
    gc.collect()
    # MLX keeps freed memory for itself otherwise.
    mx.clear_cache()


def _remember_voices(recording_id: str, names: set[str]) -> None:
    # Imported here because voice_memory imports this module.
    from app import voice_memory

    voice_memory.remember(recording_id, names)


def _summarize(recording_id: str) -> None:
    # Imported here because summarization imports this module.
    from app.summarization import summarize_automatically

    summarize_automatically(recording_id)


def _get_parakeet_model():
    global _parakeet_model
    # Only installed on Apple Silicon (see pyproject.toml).
    from parakeet_mlx import from_pretrained

    if _parakeet_model is None:
        _parakeet_model = from_pretrained(PARAKEET_REPO)
    return _parakeet_model


def _run_parakeet(audio_path: str) -> list[dict]:
    import mlx.core as mx
    from parakeet_mlx import (
        Beam,
        DecodingConfig,
        SentenceConfig,
    )
    from parakeet_mlx.audio import get_logmel

    model = _get_parakeet_model()
    # Segments normally end at punctuation; these also split at pauses, so
    # speech without punctuation doesn't become one long segment.
    config = DecodingConfig(sentence=SentenceConfig(silence_gap=0.8, max_duration=30.0))
    terms = library.load_vocabulary()
    if terms:
        # Only beam search can favour words, and it's slower than the default.
        config.decoding = Beam(
            beam_size=vocabulary.BEAM_SIZE,
            patience=vocabulary.PATIENCE,
            booster=vocabulary.booster(tuple(terms), tuple(model.vocabulary))
        )

    def decode(chunk: np.ndarray) -> list[dict]:
        mel = get_logmel(mx.array(chunk), model.preprocessor_config)  # float32 only
        result = model.generate(mel, decoding_config=config)[0]
        return _parakeet_segments(result.sentences)

    segments = _decode_in_chunks(load_audio(audio_path), decode)
    return _respell({"segments": segments}, terms)["segments"]


# Chunked so memory stays flat on long meetings: 300 s chunks peak at 6.7 GB,
# 120 s chunks at 3.2 GB.
PARAKEET_CHUNK_SECONDS = 120
# How far back from a chunk's limit to look for a quiet place to end it.
PARAKEET_CUT_SEARCH_SECONDS = 30
PARAKEET_MIN_SPLIT_SECONDS = 20
# Text this long with no sentence end at all, or this many words between two
# sentence ends, means punctuation was lost.
PARAKEET_MIN_PUNCTUATED_WORDS = 20
PARAKEET_MAX_SENTENCE_WORDS = 60


def _decode_in_chunks(
    audio: np.ndarray, decode: Callable[[np.ndarray], list[dict]]
) -> list[dict]:
    """Decode `audio` in chunks that are cut where it is quietest.

    Parakeet sometimes drops punctuation and capitals for a chunk, mostly when
    it starts during speech (ADR 0009). Chunks don't overlap, since a cut in a
    pause doesn't split a word.
    """
    limit = PARAKEET_CHUNK_SECONDS * SAMPLE_RATE
    search = PARAKEET_CUT_SEARCH_SECONDS * SAMPLE_RATE
    segments: list[dict] = []
    start = 0
    while start < len(audio):
        end = start + limit
        if end < len(audio):
            end = _quietest_point(audio, end - search, end)
        segments += _decode_chunk(audio, start, min(end, len(audio)), decode)
        start = end
    return segments


def _decode_chunk(
    audio: np.ndarray,
    start: int,
    end: int,
    decode: Callable[[np.ndarray], list[dict]],
) -> list[dict]:
    if end - start < SAMPLE_RATE // 10:  # too short to hold speech
        return []
    segments = decode(audio[start:end])

    quarter = (end - start) // 4
    if _lacks_punctuation(segments) and quarter * 4 >= (
        PARAKEET_MIN_SPLIT_SECONDS * SAMPLE_RATE
    ):
        # Whether punctuation is lost depends on the exact cut, so try again
        # with two smaller chunks.
        middle = _quietest_point(audio, start + quarter, end - quarter)
        return _decode_chunk(audio, start, middle, decode) + _decode_chunk(
            audio, middle, end, decode
        )

    offset = start / SAMPLE_RATE
    for seg in segments:
        seg["start"] += offset
        seg["end"] += offset
    return segments


def _lacks_punctuation(segments: list[dict]) -> bool:
    text = " ".join(seg["text"] for seg in segments)
    sentences = re.split(r"[.?!]", text)
    limit = (
        PARAKEET_MIN_PUNCTUATED_WORDS
        if len(sentences) == 1
        else PARAKEET_MAX_SENTENCE_WORDS
    )
    return max(len(sentence.split()) for sentence in sentences) >= limit


def _quietest_point(audio: np.ndarray, start: int, end: int) -> int:
    """Middle of the quietest 0.4 s between two sample positions."""
    step = SAMPLE_RATE // 20
    window = 8
    frames = (end - start) // step
    energy = np.square(audio[start : start + frames * step], dtype=np.float64)
    per_frame = energy.reshape(frames, step).sum(axis=1)
    per_window = np.convolve(per_frame, np.ones(window), mode="valid")
    return start + (int(per_window.argmin()) + window // 2) * step


_TITLES = {"Mr.", "Mrs.", "Ms.", "Dr.", "Prof.", "St."}


def _parakeet_segments(sentences) -> list[dict]:
    """Convert Parakeet sentences to whisperx's segment shape. `confidence` is
    a geometric mean over tokens, so its log plays the role of Whisper's
    `avg_logprob` when bleed dedup compares the two tracks."""
    segments: list[dict] = []
    for s in sentences:
        if not re.search(r"\w", s.text):
            # A full stop placed after a pause ends up on its own.
            if segments:
                segments[-1]["text"] += s.text.strip()
            continue
        logprob = math.log(max(s.confidence, 1e-10))
        if segments and segments[-1]["text"].split()[-1] in _TITLES:
            # Parakeet ends a sentence at any period, including "Mr."
            prev = segments[-1]
            prev["end"] = s.end
            prev["text"] += s.text
            prev["avg_logprob"] = logprob
        else:
            segments.append(
                {
                    "start": s.start,
                    "end": s.end,
                    "text": s.text,
                    "avg_logprob": logprob,
                }
            )
    return segments


def _load_live_model() -> None:
    if TRANSCRIPTION_MODEL == PARAKEET:
        _mlx_executor.submit(_get_parakeet_model).result()
    else:
        _get_whisper_model(TRANSCRIPTION_MODEL)


def _transcribe_clip(audio: np.ndarray) -> list[dict]:
    if TRANSCRIPTION_MODEL != PARAKEET:
        return _transcribe_whisper(TRANSCRIPTION_MODEL, audio)["segments"]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "clip.wav"
        sf.write(str(path), audio, SAMPLE_RATE, subtype="PCM_16")
        return _transcribe_parakeet(str(path))


def create_live_transcriber() -> LiveTranscriber:
    """Live transcription always uses the default model: a slower one picked in
    Settings may not keep up with speech."""
    return LiveTranscriber(_transcribe_clip, _load_live_model, load_embedder)


def start_transcription(
    recording_id: str,
    audio_path: str,
    mic_audio_path: str | None = None,
    speaker_audio_path: str | None = None,
    drift_offsets: list[tuple[float, float]] | None = None,
    model: str | None = None,
) -> TranscriptJob:
    existing = get_job(recording_id)
    if existing.status in (TranscriptionStatus.QUEUED, TranscriptionStatus.RUNNING):
        return existing

    job = TranscriptJob(
        recording_id=recording_id, status=TranscriptionStatus.QUEUED, progress="queued"
    )
    _set_job(job)

    thread = threading.Thread(
        target=_run_pipeline,
        args=(
            recording_id,
            audio_path,
            mic_audio_path,
            speaker_audio_path,
            drift_offsets,
            model or TRANSCRIPTION_MODEL,
        ),
        daemon=True,
    )
    thread.start()
    return job


def finish_live_transcription(
    meta: RecordingMeta, live: LiveTranscriber, speaker_start_offset_ms: float
) -> None:
    """Turn a stopped recording's live segments into its saved transcript, in
    the background, as a normal transcription job."""
    _set_job(
        TranscriptJob(
            recording_id=meta.id,
            status=TranscriptionStatus.QUEUED,
            progress="finishing transcript",
        )
    )
    threading.Thread(
        target=_finish_live, args=(meta, live, speaker_start_offset_ms), daemon=True
    ).start()


def _finish_live(
    meta: RecordingMeta, live: LiveTranscriber, speaker_start_offset_ms: float
) -> None:
    segments = live.finish()

    def keep_labels(final: list[TranscriptSegment]) -> list[TranscriptSegment]:
        heard_live = merge_live_segments(
            segments["mic"], segments["speaker"], speaker_start_offset_ms
        )
        return keep_live_labels(final, heard_live, live.speaker_names)

    if live.error is not None:
        _log.warning("Live transcription failed, starting over: %s", live.error)
        assert meta.audio_path is not None
        _run_pipeline(
            meta.id,
            meta.audio_path,
            meta.mic_audio_path,
            meta.speaker_audio_path,
            meta.drift_offsets,
            TRANSCRIPTION_MODEL,
            keep_labels,
        )
        _remember_voices(meta.id, live.speaker_names)
        return

    if not any(segments.values()):
        _set_job(
            TranscriptJob(recording_id=meta.id, status=TranscriptionStatus.NOT_STARTED)
        )
        return

    try:
        mic, speaker = _align_live_tracks(
            segments["mic"], segments["speaker"], speaker_start_offset_ms
        )

        def save() -> None:
            corrected = _apply_drift_correction(speaker, meta.drift_offsets or [])
            merged = _merge_tracks(mic, corrected)
            _save_transcript(meta.id, "en", keep_labels(merged))

        # Saved before the slow, fallible speaker stage so the text is safe, with
        # the labels made during the recording.
        save()
        speaker_error = None
        try:
            mic = _identify_live_speakers(meta.id, meta.mic_audio_path, mic, "mic")
            speaker = _identify_live_speakers(
                meta.id, meta.speaker_audio_path, speaker, "speaker"
            )
            save()
        except Exception as exc:  # noqa: BLE001
            _log.exception("Could not identify speakers in a live transcript")
            if any(seg.speaker for seg in mic + speaker):
                speaker_error = f"Speaker labels may be less accurate: {exc}"
            else:
                speaker_error = f"Couldn't identify speakers: {exc}"
        _set_job(
            TranscriptJob(
                recording_id=meta.id,
                status=TranscriptionStatus.DONE,
                progress="done",
                error=speaker_error,
            )
        )
        _remember_voices(meta.id, live.speaker_names)
        _summarize(meta.id)
    except Exception as exc:  # noqa: BLE001
        _set_job(
            TranscriptJob(
                recording_id=meta.id, status=TranscriptionStatus.FAILED, error=str(exc)
            )
        )


def _identify_live_speakers(
    recording_id: str,
    audio_path: str | None,
    segments: list[TranscriptSegment],
    track: str,
) -> list[TranscriptSegment]:
    if not segments or audio_path is None:
        return segments

    _set_job(
        TranscriptJob(
            recording_id=recording_id,
            status=TranscriptionStatus.RUNNING,
            progress="identifying speakers",
        )
    )
    result = _assign_speakers(
        load_audio(audio_path),
        {"segments": [seg.model_dump(exclude={"speaker"}) for seg in segments]},
    )
    return _to_segments(result, track)


def _align_live_tracks(
    mic: list[TranscriptSegment],
    speaker: list[TranscriptSegment],
    speaker_start_offset_ms: float,
) -> tuple[list[TranscriptSegment], list[TranscriptSegment]]:
    """Live segments are timed from the start of their own track. Shift them as
    `recorder._pad_track_start_offset` shifts the saved tracks."""

    def shift(segments: list[TranscriptSegment], seconds: float):
        return [
            seg.model_copy(
                update={"start": seg.start + seconds, "end": seg.end + seconds}
            )
            for seg in segments
        ]

    offset = speaker_start_offset_ms / 1000
    return shift(mic, max(0.0, -offset)), shift(speaker, max(0.0, offset))


def merge_live_segments(
    mic: list[TranscriptSegment],
    speaker: list[TranscriptSegment],
    speaker_start_offset_ms: float,
) -> list[TranscriptSegment]:
    return _merge_tracks(*_align_live_tracks(mic, speaker, speaker_start_offset_ms))


def _merge_tracks(
    mic: list[TranscriptSegment], speaker: list[TranscriptSegment]
) -> list[TranscriptSegment]:
    mic, speaker = _dedup_bleed_segments(mic, speaker)
    return sorted(mic + speaker, key=lambda seg: seg.start)


def _save_transcript(
    recording_id: str, language: str | None, segments: list[TranscriptSegment]
) -> None:
    transcript = TranscriptResult(
        recording_id=recording_id,
        language=language,
        segments=_number_speakers(segments),
    )
    _transcript_path(recording_id).write_text(transcript.model_dump_json(indent=2))


def _run_pipeline(
    recording_id: str,
    audio_path: str,
    mic_audio_path: str | None,
    speaker_audio_path: str | None,
    drift_offsets: list[tuple[float, float]] | None,
    model_name: str,
    relabel: Callable[[list[TranscriptSegment]], list[TranscriptSegment]] | None = None,
) -> None:
    try:
        if mic_audio_path and speaker_audio_path:
            segments, language = _run_dual_track_pipeline(
                recording_id,
                mic_audio_path,
                speaker_audio_path,
                drift_offsets or [],
                model_name,
            )
        else:
            segments, language = _run_single_track_pipeline(
                recording_id, audio_path, track=None, model_name=model_name
            )

        if relabel is not None:
            segments = relabel(segments)
        _save_transcript(recording_id, language, segments)

        _set_job(
            TranscriptJob(
                recording_id=recording_id,
                status=TranscriptionStatus.DONE,
                progress="done",
            )
        )
        _summarize(recording_id)
    except Exception as exc:  # noqa: BLE001
        _set_job(
            TranscriptJob(
                recording_id=recording_id,
                status=TranscriptionStatus.FAILED,
                error=str(exc),
            )
        )


def _run_dual_track_pipeline(
    recording_id: str,
    mic_audio_path: str,
    speaker_audio_path: str,
    drift_offsets: list[tuple[float, float]],
    model_name: str,
) -> tuple[list[TranscriptSegment], str | None]:
    mic_segments, language = _run_single_track_pipeline(
        recording_id, mic_audio_path, track="mic", model_name=model_name
    )
    speaker_segments, _ = _run_single_track_pipeline(
        recording_id, speaker_audio_path, track="speaker", model_name=model_name
    )
    speaker_segments = _apply_drift_correction(speaker_segments, drift_offsets)
    return _merge_tracks(mic_segments, speaker_segments), language


def _run_single_track_pipeline(
    recording_id: str, audio_path: str, track: str | None, model_name: str
) -> tuple[list[TranscriptSegment], str | None]:
    import whisperx

    progress_prefix = f"{track} track: " if track else ""

    _set_job(
        TranscriptJob(
            recording_id=recording_id,
            status=TranscriptionStatus.RUNNING,
            progress=f"{progress_prefix}loading audio",
        )
    )
    audio = load_audio(audio_path)

    _set_job(
        TranscriptJob(
            recording_id=recording_id,
            status=TranscriptionStatus.RUNNING,
            progress=f"{progress_prefix}transcribing",
        )
    )
    if model_name == PARAKEET:
        # Parakeet's own timestamps are used as is, so there's no align stage.
        language = "en"
        result = {"segments": _transcribe_parakeet(audio_path)}
    else:
        result = _transcribe_whisper(model_name, audio)
        language = result.get("language")

        _set_job(
            TranscriptJob(
                recording_id=recording_id,
                status=TranscriptionStatus.RUNNING,
                progress=f"{progress_prefix}aligning",
            )
        )
        align_model, align_metadata = whisperx.load_align_model(
            language_code=language, device=AUX_DEVICE
        )
        result = whisperx.align(
            result["segments"],
            align_model,
            align_metadata,
            audio,
            AUX_DEVICE,
            return_char_alignments=False,
        )
        del align_model
        gc.collect()

    _set_job(
        TranscriptJob(
            recording_id=recording_id,
            status=TranscriptionStatus.RUNNING,
            progress=f"{progress_prefix}identifying speakers",
        )
    )
    return _to_segments(_assign_speakers(audio, result), track), language


def _assign_speakers(audio: np.ndarray, result: dict) -> dict:
    import whisperx

    turns = _find_speakers_nemotron(audio) if SPEAKER_MODEL == NEMOTRON else None
    if turns is None:
        turns = _find_speakers_community(audio)
    return whisperx.assign_word_speakers(turns, result)


def _find_speakers_nemotron(audio: np.ndarray):
    """Who spoke when, or None if another model has to work it out."""
    import pandas as pd

    try:
        turns = _mlx_executor.submit(_run_nemotron, audio).result()
    except Exception:  # noqa: BLE001
        # For example, no internet connection the first time, when it downloads.
        _log.exception("Nemotron failed, so community-1 will identify the speakers")
        return None
    if len({speaker for _, _, speaker in turns}) >= NEMOTRON_MAX_SPEAKERS:
        _log.info("Nemotron may have run out of speakers, so community-1 takes over")
        return None
    return pd.DataFrame(
        [(start, end, f"SPEAKER_{speaker:02d}") for start, end, speaker in turns],
        columns=["start", "end", "speaker"],
    )


def _run_nemotron(audio: np.ndarray) -> list[tuple[float, float, int]]:
    import mlx.core as mx

    from app.nemotron import load

    try:
        return load()(audio)
    finally:
        gc.collect()
        mx.clear_cache()


def _find_speakers_community(audio: np.ndarray):
    import whisperx.diarize

    model = whisperx.diarize.DiarizationPipeline(
        model_name=str(SPEAKER_MODEL_DIR), device=AUX_DEVICE
    )
    turns = model(audio)
    del model
    gc.collect()
    return turns


def _to_segments(result: dict, track: str | None) -> list[TranscriptSegment]:
    return [
        TranscriptSegment(
            start=seg["start"],
            end=seg["end"],
            speaker=_namespace_speaker(seg.get("speaker"), track),
            text=seg["text"].strip(),
            avg_logprob=seg.get("avg_logprob"),
        )
        for seg in result["segments"]
    ]


def _namespace_speaker(speaker: str | None, track: str | None) -> str | None:
    if speaker is None or track is None:
        return speaker
    return f"{track}:{speaker}"


_RAW_SPEAKER_LABEL = re.compile(r"(?:(?:mic|speaker):)?SPEAKER_\d+")


def _number_speakers(segments: list[TranscriptSegment]) -> list[TranscriptSegment]:
    """Replace raw diarization labels (`mic:SPEAKER_00`) with "Speaker 1",
    "Speaker 2", ... in order of first appearance, so labels don't reveal which
    track a voice came from. Names the user has already set are kept, and their
    numbers are never reused for someone else.
    """
    taken = {seg.speaker for seg in segments}
    names: dict[str, str] = {}
    numbered = []
    next_number = 1
    for seg in segments:
        label = seg.speaker
        if label is not None and _RAW_SPEAKER_LABEL.fullmatch(label):
            if label not in names:
                while f"Speaker {next_number}" in taken:
                    next_number += 1
                names[label] = f"Speaker {next_number}"
                next_number += 1
            seg = seg.model_copy(update={"speaker": names[label]})
        numbered.append(seg)
    return numbered


def _apply_drift_correction(
    segments: list[TranscriptSegment], drift_offsets: list[tuple[float, float]]
) -> list[TranscriptSegment]:
    """Shift speaker-track segment timestamps onto the mic track's timeline
    using the piecewise lag table `Recorder._estimate_drift` produced at
    recording time (ADR 0005). Segments before the first known offset, or in
    gaps where no confident lag was measured, use the nearest known offset.

    `_estimate_drift` defines `lag` via `correlate(mic_window, speaker_window)`,
    which satisfies `mic[n] == speaker[n - lag]` at the correlation peak — i.e.
    content at speaker-track index `m` matches mic-track index `m + lag`. So a
    speaker-track timestamp's mic-equivalent time is `speaker_time + lag`.
    """
    if not drift_offsets:
        return segments

    window_starts = [offset[0] for offset in drift_offsets]

    def lag_at(t: float) -> float:
        i = bisect.bisect_right(window_starts, t) - 1
        i = max(0, min(i, len(drift_offsets) - 1))
        return drift_offsets[i][1]

    corrected = []
    for seg in segments:
        lag = lag_at(seg.start)
        corrected.append(
            TranscriptSegment(
                start=max(0.0, seg.start + lag),
                end=max(0.0, seg.end + lag),
                speaker=seg.speaker,
                text=seg.text,
                avg_logprob=seg.avg_logprob,
            )
        )
    return corrected


BLEED_DEDUP_TIME_TOLERANCE_SECONDS = 0.5
BLEED_DEDUP_SIMILARITY_THRESHOLD = 0.6


def _dedup_bleed_segments(
    mic_segments: list[TranscriptSegment],
    speaker_segments: list[TranscriptSegment],
) -> tuple[list[TranscriptSegment], list[TranscriptSegment]]:
    """Drop the weaker copy of a segment transcribed on both tracks because
    speaker audio acoustically leaked into the mic (ADR 0005). Always runs
    on dual-track recordings - not gated on `Recorder`'s acoustic
    `_detect_bleed` signal, which in practice under-detects real bleed (see
    ADR 0005's "always match on text, don't gate on acoustic detection"
    note) - and relies entirely on the text-similarity threshold below to
    avoid suppressing genuine same-text same-time utterances on clean
    dual-track recordings.

    Matching is many-to-one aware: whisper can segment the same stretch of
    speech very differently per track (e.g. one track's VAD merges several
    sentences - and speaker turns - into a single run-on segment, while the
    other splits them normally). Comparing a short segment's whole-string
    similarity against a much longer one would score low purely from length
    mismatch even when the short text is fully contained in the long one, so
    `_contains_ratio` scores containment instead. Matched segments are
    grouped (via union-find on the mic/speaker overlap graph) and the
    coarser side of each group - the one with fewer segments - is dropped,
    since collapsing multiple segments into one loses information (like
    per-speaker turn boundaries) a 1:1 avg_logprob tie-break can't recover.
    A genuine 1:1 match still falls back to that avg_logprob comparison.
    """

    def overlaps(a: TranscriptSegment, b: TranscriptSegment) -> bool:
        tol = BLEED_DEDUP_TIME_TOLERANCE_SECONDS
        return not (a.end + tol < b.start or b.end + tol < a.start)

    def contains_ratio(short: str, long: str) -> float:
        if not short:
            return 0.0
        matcher = SequenceMatcher(None, short, long)
        matched_chars = sum(block.size for block in matcher.get_matching_blocks())
        return matched_chars / len(short)

    def similarity(a: TranscriptSegment, b: TranscriptSegment) -> float:
        a_text, b_text = a.text.lower(), b.text.lower()
        if len(a_text) <= len(b_text):
            return contains_ratio(a_text, b_text)
        return contains_ratio(b_text, a_text)

    n = len(mic_segments)
    parent = list(range(n + len(speaker_segments)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x: int, y: int) -> None:
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[rx] = ry

    edges: list[tuple[int, int]] = []
    for i, mic_seg in enumerate(mic_segments):
        for j, speaker_seg in enumerate(speaker_segments):
            if not overlaps(mic_seg, speaker_seg):
                continue
            if similarity(mic_seg, speaker_seg) > BLEED_DEDUP_SIMILARITY_THRESHOLD:
                edges.append((i, j))
                union(i, n + j)

    if not edges:
        return mic_segments, speaker_segments

    groups: dict[int, tuple[set[int], set[int]]] = {}
    for i, j in edges:
        mic_idxs, speaker_idxs = groups.setdefault(find(i), (set(), set()))
        mic_idxs.add(i)
        speaker_idxs.add(j)

    drop_mic: set[int] = set()
    drop_speaker: set[int] = set()

    for mic_idxs, speaker_idxs in groups.values():
        if len(mic_idxs) > len(speaker_idxs):
            drop_speaker |= speaker_idxs
        elif len(speaker_idxs) > len(mic_idxs):
            drop_mic |= mic_idxs
        else:
            for i, j in edges:
                if i not in mic_idxs or j not in speaker_idxs:
                    continue
                mic_seg, speaker_seg = mic_segments[i], speaker_segments[j]
                if (
                    mic_seg.avg_logprob is not None
                    and speaker_seg.avg_logprob is not None
                ):
                    if mic_seg.avg_logprob >= speaker_seg.avg_logprob:
                        drop_speaker.add(j)
                    else:
                        drop_mic.add(i)
                else:
                    drop_mic.add(i)

    filtered_mic = [seg for i, seg in enumerate(mic_segments) if i not in drop_mic]
    filtered_speaker = [
        seg for j, seg in enumerate(speaker_segments) if j not in drop_speaker
    ]
    return filtered_mic, filtered_speaker
