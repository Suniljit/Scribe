from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
import soundfile as sf

from app import audio_files, library, storage, transcription, voice_memory
from app.models import (
    RecordingMeta,
    RecordingStatus,
    TranscriptionStatus,
    TranscriptJob,
)

NOW = datetime(2026, 8, 30, tzinfo=UTC)


@pytest.fixture(autouse=True)
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "RECORDINGS_DIR", tmp_path)
    monkeypatch.setattr(transcription, "TRANSCRIPTS_DIR", tmp_path)
    monkeypatch.setattr(library, "DATA_DIR", tmp_path)
    monkeypatch.setattr(voice_memory, "VOICES_PATH", tmp_path / "voices.json")
    monkeypatch.setattr(transcription, "_jobs", {})
    return tmp_path


def _noise() -> np.ndarray:
    return np.random.default_rng(0).integers(-32768, 32767, 16000, dtype=np.int16)


def _recording(data, recording_id="abc", age_days=10, transcribed=True):
    paths = {}
    for field, track in zip(
        ("audio_path", "mic_audio_path", "speaker_audio_path"),
        ("", ".mic", ".speaker"),
        strict=True,
    ):
        path = data / f"{recording_id}{track}.wav"
        sf.write(path, _noise(), 16000, subtype="PCM_16")
        paths[field] = str(path)
    meta = RecordingMeta(
        id=recording_id,
        name="Meeting",
        created_at=(NOW - timedelta(days=age_days)).isoformat(),
        status=RecordingStatus.STOPPED,
        **paths,  # ty: ignore[invalid-argument-type]
    )
    storage.save_meta(meta)
    if transcribed:
        (data / f"{recording_id}.json").write_text(
            f'{{"recording_id": "{recording_id}", "segments": []}}'
        )
    return meta


def _audio_names(data):
    return sorted(p.name for p in data.iterdir() if ".wav" in p.name or ".flac" in p.name)


def test_wav_recordings_become_flac_with_the_same_samples(data):
    _recording(data)

    audio_files.compress_saved()

    assert _audio_names(data) == ["abc.flac", "abc.mic.flac", "abc.speaker.flac"]
    meta = storage.load_meta("abc")
    assert meta is not None and meta.audio_path == str(data / "abc.flac")
    assert meta.mic_audio_path == str(data / "abc.mic.flac")
    samples, _ = sf.read(data / "abc.flac", dtype="int16")
    assert np.array_equal(samples, _noise())


def test_conversion_cut_off_before_removing_the_wav_is_finished(data):
    meta = _recording(data)
    sf.write(data / "abc.flac", _noise(), 16000, subtype="PCM_16")
    storage.save_meta(meta.model_copy(update={"audio_path": str(data / "abc.flac")}))

    audio_files.compress_saved()

    assert "abc.wav" not in _audio_names(data)


def test_audio_being_transcribed_is_not_converted_or_deleted(data):
    _recording(data)
    transcription._set_job(
        TranscriptJob(recording_id="abc", status=TranscriptionStatus.RUNNING)
    )

    audio_files.compress_saved()
    with pytest.raises(audio_files.AudioInUse):
        audio_files.delete_audio("abc")

    assert _audio_names(data) == ["abc.mic.wav", "abc.speaker.wav", "abc.wav"]


def test_deleting_audio_keeps_the_rest_of_the_meeting(data):
    _recording(data)
    storage.save_note("abc", "my note")
    (data / "abc.mic.tmp.wav").write_bytes(b"left over")

    meta = audio_files.delete_audio("abc")

    assert meta is not None and meta.audio_deleted_at
    assert (meta.audio_path, meta.mic_audio_path, meta.speaker_audio_path) == (
        None,
        None,
        None,
    )
    assert _audio_names(data) == []
    assert storage.load_note("abc") == "my note"
    assert transcription.get_result("abc") is not None


def test_audio_is_kept_until_the_user_chooses_an_age(data):
    _recording(data, age_days=1000)

    assert audio_files.delete_expired(NOW) == []
    library.update_preferences({audio_files.RETENTION_PREFERENCE: 0})
    assert audio_files.delete_expired(NOW) == []


def test_only_old_transcribed_recordings_expire(data):
    library.update_preferences({audio_files.RETENTION_PREFERENCE: 7})
    _recording(data, "old", age_days=8)
    _recording(data, "new", age_days=6)
    _recording(data, "untranscribed", age_days=30, transcribed=False)
    _recording(data, "failed", age_days=30)
    transcription._set_job(
        TranscriptJob(recording_id="failed", status=TranscriptionStatus.FAILED)
    )

    assert audio_files.delete_expired(NOW) == ["old"]
    assert not (data / "old.wav").exists()
    assert (data / "untranscribed.wav").exists()


def test_renaming_a_speaker_without_audio_keeps_their_voice(data):
    meta = _recording(data)
    storage.save_meta(meta.model_copy(update={"audio_path": None}))
    voice_memory._replace(
        lambda s: False,
        voice_memory._Sample(
            name="Ana", recording_id="abc", heard_at="x", model="m", vector=[1.0]
        ),
    )

    voice_memory.rename("abc", "Ana", "Anna")
    voice_memory.wait()

    assert [s.name for s in voice_memory._load().samples] == ["Anna"]
