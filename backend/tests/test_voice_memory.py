import numpy as np
import pytest
import soundfile as sf

from app import storage, transcription, voice_memory
from app.config import SAMPLE_RATE
from app.models import (
    LineEditRequest,
    RecordingMeta,
    RecordingStatus,
    TranscriptResult,
    TranscriptSegment,
)
from app.routers.transcripts import edit_transcript_line

# Each pretend voice is a constant level, which the pretend model turns into a
# voiceprint of its own.
ANA, BEN, CAT = 0.1, 0.2, 0.3


def _embed(audio: np.ndarray) -> np.ndarray:
    return np.eye(3)[round(float(audio.mean()) * 10) - 1]


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "RECORDINGS_DIR", tmp_path)
    monkeypatch.setattr(transcription, "TRANSCRIPTS_DIR", tmp_path)
    monkeypatch.setattr(voice_memory, "VOICES_PATH", tmp_path / "voices.json")
    monkeypatch.setattr(voice_memory, "_embed", _embed)
    voice_memory._prints.clear()
    yield tmp_path
    voice_memory.wait()


def _meeting(tmp_path, recording_id: str, *turns: tuple[str, float, float]) -> None:
    """A meeting of (speaker label, voice, seconds) turns."""
    audio, segments, start = [], [], 0.0
    for label, voice, seconds in turns:
        audio.append(np.full(round(seconds * SAMPLE_RATE), voice, dtype=np.float32))
        segments.append(
            TranscriptSegment(start=start, end=start + seconds, speaker=label, text="x")
        )
        start += seconds
    path = tmp_path / f"{recording_id}.wav"
    sf.write(str(path), np.concatenate(audio), SAMPLE_RATE, subtype="FLOAT")
    storage.save_meta(
        RecordingMeta(
            id=recording_id,
            name=recording_id,
            created_at="2026-12-30T10:00:00+00:00",
            status=RecordingStatus.STOPPED,
            audio_path=str(path),
        )
    )
    result = TranscriptResult(recording_id=recording_id, segments=segments)
    transcription._transcript_path(recording_id).write_text(result.model_dump_json())


def _name(recording_id: str, old: str, new: str) -> None:
    transcription.rename_speaker(recording_id, old, new)
    voice_memory.rename(recording_id, old, new)
    voice_memory.wait()


def _names() -> list[tuple[str, int]]:
    return [(voice.name, voice.meetings) for voice in voice_memory.saved_voices()]


def test_a_named_voice_is_suggested_in_a_later_meeting(data_dir):
    _meeting(data_dir, "one", ("Speaker 1", ANA, 8), ("Speaker 2", BEN, 8))
    _name("one", "Speaker 1", "Ana")
    _meeting(data_dir, "two", ("Speaker 1", CAT, 8), ("Speaker 2", ANA, 8))

    assert voice_memory.suggest("two") == {"Speaker 2": "Ana"}


def test_a_name_already_in_the_meeting_is_not_suggested_again(data_dir):
    _meeting(data_dir, "one", ("Speaker 1", ANA, 8))
    _name("one", "Speaker 1", "Ana")
    _meeting(data_dir, "two", ("ana", ANA, 8), ("Speaker 2", ANA, 8))

    assert voice_memory.suggest("two") == {}


def test_too_little_speech_is_neither_kept_nor_matched(data_dir):
    _meeting(data_dir, "one", ("Speaker 1", ANA, 3), ("Speaker 2", BEN, 8))
    _name("one", "Speaker 1", "Ana")
    _name("one", "Speaker 2", "Ben")
    _meeting(data_dir, "two", ("Speaker 1", BEN, 3))

    assert _names() == [("Ben", 1)]
    assert voice_memory.suggest("two") == {}


def test_correcting_a_name_moves_the_voice(data_dir):
    _meeting(data_dir, "one", ("Speaker 1", ANA, 8))
    _name("one", "Speaker 1", "Ben")
    _name("one", "Ben", "Ana")

    assert _names() == [("Ana", 1)]


def test_each_meeting_adds_to_the_same_person(data_dir):
    for recording_id, spelling in (("one", "ana"), ("two", "Ana")):
        _meeting(data_dir, recording_id, ("Speaker 1", ANA, 8))
        _name(recording_id, "Speaker 1", spelling)

    assert _names() == [("Ana", 2)]


def test_refresh_follows_lines_that_moved(data_dir):
    _meeting(data_dir, "one", ("Speaker 1", ANA, 8))
    _name("one", "Speaker 1", "Ana")
    transcription.rename_speaker("one", "Ana", "Ben")

    voice_memory.refresh("one")
    voice_memory.wait()

    assert _names() == []


def test_a_forgotten_voice_is_not_suggested(data_dir):
    _meeting(data_dir, "one", ("Speaker 1", ANA, 8))
    _name("one", "Speaker 1", "Ana")
    _meeting(data_dir, "two", ("Speaker 1", ANA, 8))

    voice_memory.forget("ANA")

    assert _names() == []
    assert voice_memory.suggest("two") == {}
    # The transcript keeps the name.
    result = transcription.get_result("one")
    assert result is not None
    assert result.segments[0].speaker == "Ana"


def test_an_unreadable_file_is_not_overwritten(data_dir):
    voice_memory.VOICES_PATH.write_text("damaged")
    _meeting(data_dir, "one", ("Speaker 1", ANA, 8))
    _name("one", "Speaker 1", "Ana")

    assert voice_memory.VOICES_PATH.read_text() == "damaged"
    assert voice_memory.saved_voices() == []


def test_moving_a_line_to_a_new_name_learns_that_voice(data_dir):
    _meeting(data_dir, "one", ("Speaker 1", ANA, 8), ("Speaker 1", BEN, 8))
    _name("one", "Speaker 1", "Ana")
    result = transcription.get_result("one")
    assert result is not None

    edit_transcript_line(
        "one", 1, LineEditRequest(expected=result.segments[1], speaker="Ben")
    )
    voice_memory.wait()
    _meeting(data_dir, "two", ("Speaker 1", BEN, 8), ("Speaker 2", ANA, 8))

    assert voice_memory.suggest("two") == {"Speaker 1": "Ben", "Speaker 2": "Ana"}
