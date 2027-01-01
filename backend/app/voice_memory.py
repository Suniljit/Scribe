"""Remembers the voices of speakers the user has named, to suggest the same names
in later meetings (ADR 0017). Voiceprints are only ever stored on this computer."""

import logging
import re
import threading
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from pydantic import BaseModel

from app import storage, transcription, voices
from app.audio import load_audio
from app.config import DATA_DIR, SAMPLE_RATE
from app.models import SavedVoice, TranscriptSegment

_log = logging.getLogger(__name__)

VOICES_PATH = DATA_DIR / "voices.json"

# Cosine similarity from which a name is suggested. On AMI meetings (ADR 0017)
# this suggested no stranger's name with 30 seconds or more of their speech.
_SUGGEST_SIMILARITY = 0.55
# A voiceprint from less speech than this is too unreliable to keep or compare.
_MIN_SPEECH_SECONDS = 5.0
# More speech than this barely changes a voiceprint.
_MAX_SPEECH_SECONDS = 60.0
_MIN_LINE_SECONDS = 1.0
_MAX_LINE_SECONDS = 15.0

# Labels Scribe gave, as opposed to names the user typed.
_NUMBERED = re.compile(r"Speaker \d+")


class _Sample(BaseModel):
    """One person's voice as heard in one meeting."""

    name: str
    recording_id: str
    heard_at: str
    model: str
    vector: list[float]


class _Store(BaseModel):
    samples: list[_Sample] = []


# Voiceprints are made and saved on one thread, so that changes happen in the
# order the user made them.
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="voices")
_lock = threading.Lock()
_embed: voices.Embed | None = None
# Voiceprints of unnamed speakers, so reopening a meeting doesn't redo them.
_prints: dict[tuple[str, tuple[tuple[float, float], ...]], np.ndarray] = {}
_PRINTS_KEPT = 200


def is_name(label: str | None) -> bool:
    return bool(label) and not _NUMBERED.fullmatch(label)


def rename(recording_id: str, old_label: str, new_name: str) -> None:
    """Call after a speaker is renamed in a finished transcript. Learning the
    voice takes a few seconds, so it happens in the background."""
    _executor.submit(_logged, _rename, recording_id, old_label, new_name)


def remember(recording_id: str, names: Iterable[str]) -> None:
    """Learns the voices behind names typed while the meeting was recorded."""
    for name in names:
        _executor.submit(_logged, _learn, recording_id, name)


def refresh(recording_id: str) -> None:
    """Call after lines move between speakers, to redo the voiceprints this
    meeting contributed."""
    _executor.submit(_logged, _refresh, recording_id)


def relearn(recording_id: str) -> None:
    """Call after part of a meeting is cut. Its voiceprints could hold speech
    that was cut, so they go at once and are then remade from what is left."""
    names = _executor.submit(_drop_meeting, recording_id).result()
    remember(recording_id, names)


def wait() -> None:
    """Returns once everything asked for so far is saved."""
    _executor.submit(lambda: None).result()


def suggest(recording_id: str) -> dict[str, str]:
    """Saved names for the speakers who only have a number, by that number's label."""
    return _executor.submit(_suggest, recording_id).result()


def saved_voices() -> list[SavedVoice]:
    people: dict[str, list[_Sample]] = {}
    for sample in _load().samples:
        people.setdefault(sample.name.casefold(), []).append(sample)
    return sorted(
        (
            SavedVoice(
                name=samples[-1].name,
                meetings=len(samples),
                last_heard_at=max(s.heard_at for s in samples),
            )
            for samples in people.values()
        ),
        key=lambda voice: voice.name.casefold(),
    )


def forget(name: str) -> None:
    """Deletes a person's voiceprints. Transcripts keep their name."""
    # On the same thread, so that learning still under way can't bring it back.
    _executor.submit(_replace, lambda s: s.name.casefold() == name.casefold()).result()


def add_saved(path: Path, skip: set[str]) -> None:
    """Adds voiceprints from a backup, keeping what was learned here. None are
    taken for the meetings in `skip`."""
    other = storage.read_model(path, _Store)
    if other is not None:
        # On the same thread as every other change.
        samples = [s for s in other.samples if s.recording_id not in skip]
        _executor.submit(_add, samples).result()


def _add(samples: list[_Sample]) -> None:
    for sample in samples:
        matches = _from_meeting(sample.recording_id, sample.name)
        if not any(matches(known) for known in _load().samples):
            _replace(lambda _: False, sample)


def _logged(task, *args) -> None:
    try:
        task(*args)
    except Exception:  # noqa: BLE001
        _log.exception("Couldn't update the saved voices")


def _load() -> _Store:
    with _lock:
        if not VOICES_PATH.exists():
            return _Store()
        # Unreadable counts as empty here. Saving over it is refused below.
        return storage.read_model(VOICES_PATH, _Store) or _Store()


def _replace(drop, add: _Sample | None = None) -> None:
    with _lock:
        store = _Store()
        if VOICES_PATH.exists():
            store = _Store.model_validate_json(VOICES_PATH.read_bytes())
        kept = [s for s in store.samples if not drop(s)]
        if add is not None:
            kept.append(add)
        if kept != store.samples:
            storage.write_private(VOICES_PATH, _Store(samples=kept).model_dump_json())


def _from_meeting(recording_id: str, name: str):
    return lambda s: (
        s.recording_id == recording_id and s.name.casefold() == name.casefold()
    )


def _rename(recording_id: str, old_label: str, new_name: str) -> None:
    if is_name(old_label):
        meta = storage.load_meta(recording_id)
        if meta is not None and meta.audio_path is None and is_name(new_name):
            # With the audio deleted, the voice can't be learned again.
            _relabel(recording_id, old_label, new_name)
            return
        _replace(_from_meeting(recording_id, old_label))
    _learn(recording_id, new_name)


def _relabel(recording_id: str, old_name: str, new_name: str) -> None:
    matches = _from_meeting(recording_id, old_name)
    for sample in _load().samples:
        if matches(sample):
            _replace(matches, sample.model_copy(update={"name": new_name}))


def _refresh(recording_id: str) -> None:
    for sample in _load().samples:
        if sample.recording_id == recording_id:
            _learn(recording_id, sample.name)


def _drop_meeting(recording_id: str) -> list[str]:
    """Deletes the voiceprints from a meeting, and returns whose they were."""
    for key in [key for key in _prints if key[0] == recording_id]:
        del _prints[key]
    names = [s.name for s in _load().samples if s.recording_id == recording_id]
    if names:
        _replace(lambda s: s.recording_id == recording_id)
    return names


def _learn(recording_id: str, name: str) -> None:
    if not is_name(name):
        return
    meta = storage.load_meta(recording_id)
    result = transcription.get_result(recording_id)
    if meta is None or meta.audio_path is None or result is None:
        return
    spans = _spans(result.segments, name)
    vector = _voiceprint(meta.audio_path, spans)
    drop = _from_meeting(recording_id, name)
    if vector is None:
        _replace(drop)
        return
    sample = _Sample(
        name=name,
        recording_id=recording_id,
        heard_at=meta.created_at,
        model=voices.EMBEDDING_MODEL,
        vector=vector.tolist(),
    )
    _replace(drop, sample)


def _suggest(recording_id: str) -> dict[str, str]:
    known = _known_voices()
    meta = storage.load_meta(recording_id)
    result = transcription.get_result(recording_id)
    if not known or meta is None or meta.audio_path is None or result is None:
        return {}

    labels = {seg.speaker for seg in result.segments if seg.speaker}
    taken = {label.casefold() for label in labels}
    matches: list[tuple[float, str, str]] = []
    for label in labels:
        if is_name(label):
            continue
        spans = _spans(result.segments, label)
        key = (recording_id, tuple(spans))
        vector = _prints.get(key)
        if vector is None:
            vector = _voiceprint(meta.audio_path, spans)
            if vector is None:
                continue
            if len(_prints) >= _PRINTS_KEPT:
                _prints.clear()
            _prints[key] = vector
        for person, (name, known_vector) in known.items():
            score = float(vector @ known_vector)
            if person not in taken and score >= _SUGGEST_SIMILARITY:
                matches.append((score, label, name))

    suggestions: dict[str, str] = {}
    for _, label, name in sorted(matches, reverse=True):
        # One person is only one of the speakers.
        if label not in suggestions and name not in suggestions.values():
            suggestions[label] = name
    return suggestions


def _known_voices() -> dict[str, tuple[str, np.ndarray]]:
    """Each person's spelling and average voiceprint, by casefolded name."""
    people: dict[str, list[_Sample]] = {}
    for sample in _load().samples:
        # Voiceprints from another model can't be compared.
        if sample.model == voices.EMBEDDING_MODEL:
            people.setdefault(sample.name.casefold(), []).append(sample)
    return {
        person: (samples[-1].name, _unit(np.sum([s.vector for s in samples], axis=0)))
        for person, samples in people.items()
    }


def _spans(segments: list[TranscriptSegment], label: str) -> list[tuple[float, float]]:
    """The times to take a speaker's voiceprint from: their longest lines, leaving
    out any that someone else talks over, if enough remain without those."""
    others = [seg for seg in segments if seg.speaker != label]
    lines = sorted(
        (
            seg
            for seg in segments
            if seg.speaker == label and seg.end - seg.start >= _MIN_LINE_SECONDS
        ),
        key=lambda seg: seg.start - seg.end,
    )
    alone = [
        seg
        for seg in lines
        if not any(o.start < seg.end and seg.start < o.end for o in others)
    ]
    if sum(seg.end - seg.start for seg in alone) >= _MIN_SPEECH_SECONDS:
        lines = alone

    spans: list[tuple[float, float]] = []
    total = 0.0
    for seg in lines:
        seconds = min(seg.end - seg.start, _MAX_LINE_SECONDS)
        spans.append((seg.start, seg.start + seconds))
        total += seconds
        if total >= _MAX_SPEECH_SECONDS:
            break
    return spans


def _voiceprint(audio_path: str, spans: list[tuple[float, float]]) -> np.ndarray | None:
    global _embed
    if sum(end - start for start, end in spans) < _MIN_SPEECH_SECONDS:
        return None
    audio = load_audio(audio_path)
    if _embed is None:
        _embed = voices.load_embedder()
    total: np.ndarray | None = None
    heard = 0.0
    for start, end in spans:
        clip = audio[round(start * SAMPLE_RATE) : round(end * SAMPLE_RATE)]
        # A transcript can run slightly past the end of its audio.
        if len(clip) < _MIN_LINE_SECONDS * SAMPLE_RATE / 2:
            continue
        embedding = _embed(clip)
        if not np.isfinite(embedding).all() or not embedding.any():
            continue
        seconds = len(clip) / SAMPLE_RATE
        weighted = _unit(embedding) * seconds
        total = weighted if total is None else total + weighted
        heard += seconds
    if total is None or heard < _MIN_SPEECH_SECONDS:
        return None
    return _unit(total)


def _unit(vector: np.ndarray) -> np.ndarray:
    return vector / np.linalg.norm(vector)
