import zipfile
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_summaries import ID, URL, summarize
from test_summaries import prompts as prompts  # noqa: PLC0414

from app import (
    backup,
    data_format,
    library,
    storage,
    summarization,
    todos,
    transcription,
    trim,
    voice_memory,
)
from app.models import (
    RecordingMeta,
    RecordingStatus,
    TranscriptionStatus,
    TranscriptJob,
    TranscriptResult,
    TranscriptSegment,
)
from app.routers import recordings, summaries

RATE = 16000
BASE = f"/api/recordings/{ID}"
LINES = [
    (1, 4, "Private chat before."),
    (10, 14, "Let's start."),
    (20, 24, "We ship on Friday."),
    (30, 34, "Private chat after."),
]


@pytest.fixture
def client(prompts, tmp_path, monkeypatch):
    monkeypatch.setattr(trim, "delete_from_backups", data_format.delete_from_backups)
    monkeypatch.setattr(data_format, "DATA_DIR", tmp_path)
    monkeypatch.setattr(voice_memory, "VOICES_PATH", tmp_path / "voices.json")
    app = FastAPI()
    app.include_router(summaries.router)
    app.include_router(recordings.router)
    return TestClient(app)


def use_for_backups(tmp_path, monkeypatch) -> None:
    """Points backups at the folders this test's meeting is in."""
    for module, name, path in (
        (backup, "DATA_DIR", tmp_path),
        (backup, "RECORDINGS_DIR", tmp_path),
        (backup, "TRANSCRIPTS_DIR", transcription.TRANSCRIPTS_DIR),
        (backup, "SUMMARIES_DIR", summarization.SUMMARIES_DIR),
        (backup, "TODOS_DIR", todos.TODOS_DIR),
        (library, "DATA_DIR", tmp_path),
    ):
        monkeypatch.setattr(module, name, path)
    monkeypatch.setattr(backup, "downloads_dir", lambda: tmp_path / "Downloads")


def seconds_of_audio(path) -> np.ndarray:
    """One value for each second, which tells the seconds apart."""
    audio, rate = sf.read(str(path), dtype="int16")
    return audio[::rate]


def make_meeting(tmp_path, lines=LINES, **meta) -> None:
    audio = np.repeat(np.arange(40, dtype=np.int16), RATE)
    paths = {}
    for field, name in (
        ("audio_path", f"{ID}.flac"),
        ("mic_audio_path", f"{ID}.mic.flac"),
        ("speaker_audio_path", f"{ID}.speaker.flac"),
    ):
        sf.write(str(tmp_path / name), audio, RATE, subtype="PCM_16")
        paths[field] = str(tmp_path / name)
    saved = RecordingMeta(
        id=ID,
        name="Planning",
        named_by="user",
        created_at="2026-12-01T10:00:00+00:00",
        status=RecordingStatus.STOPPED,
        duration_seconds=40,
        marks=[2.0, 22.0, 33.0],
    )
    storage.save_meta(saved.model_copy(update={**paths, **meta}))
    transcription.replace_result(
        TranscriptResult(
            recording_id=ID,
            segments=[
                TranscriptSegment(start=a, end=b, speaker="Speaker 1", text=text)
                for a, b, text in lines
            ],
        )
    )


def cut(client, first=1, last=2):
    body = {"first_line": first, "last_line": last}
    plan = client.post(f"{BASE}/trim/plan", json=body)
    assert plan.status_code == 200, plan.text
    return client.post(f"{BASE}/trim", json={**body, "version": plan.json()["version"]})


def texts() -> list[str]:
    result = transcription.get_result(ID)
    assert result is not None
    return [s.text for s in result.segments]


def test_cut_audio_and_transcript_are_gone(client, tmp_path):
    make_meeting(tmp_path)

    response = cut(client)

    assert response.status_code == 200
    assert texts() == ["Let's start.", "We ship on Friday."]
    result = transcription.get_result(ID)
    assert result is not None
    assert result.segments[0].start == pytest.approx(0.2)
    assert result.segments[1].start == pytest.approx(10.2)
    for suffix in ("flac", "mic.flac", "speaker.flac"):
        heard = seconds_of_audio(tmp_path / f"{ID}.{suffix}")
        # Kept from 9.8 to 24.2 seconds.
        assert (heard[0], heard[-1]) == (9, 23)
    meta = response.json()
    assert meta["duration_seconds"] == pytest.approx(14.4)
    assert meta["marks"] == [pytest.approx(12.2)]
    assert meta["trimmed_at"]
    assert not list(tmp_path.glob("*trim*"))


def test_what_was_made_from_the_whole_meeting_is_deleted(client, tmp_path):
    make_meeting(tmp_path, named_by="summary")
    summarize(client)
    storage.save_note(ID, "My own note")
    backup = tmp_path / "backups" / "old" / "transcripts" / f"{ID}.json"
    backup.parent.mkdir(parents=True)
    backup.write_text("Private chat before.")

    assert cut(client).status_code == 200

    assert client.get(URL).status_code == 404
    assert not list((tmp_path / "todos_dir").glob("*.json"))
    assert not backup.exists()
    assert storage.load_note(ID) == "My own note"
    meta = storage.load_meta(ID)
    assert meta is not None and meta.named_by == "default"
    assert meta.name.startswith("Recording ")


def test_only_one_end_can_be_cut(client, tmp_path):
    make_meeting(tmp_path)

    assert cut(client, first=0, last=2).status_code == 200

    assert texts()[0] == "Private chat before."
    assert seconds_of_audio(tmp_path / f"{ID}.flac")[0] == 0


def test_talk_over_the_first_kept_line_is_cut_too(client, tmp_path):
    make_meeting(tmp_path, [(5, 12, "Private."), (10, 20, "Let's start.")])

    assert cut(client, first=1, last=1).status_code == 200

    assert seconds_of_audio(tmp_path / f"{ID}.flac")[0] == 12


def test_clock_drift_widens_the_cut(client, tmp_path):
    make_meeting(tmp_path, drift_offsets=[(0.0, -1.0), (20.0, 1.0)])

    body = {"first_line": 1, "last_line": 2}
    plan = client.post(f"{BASE}/trim/plan", json=body).json()

    assert (plan["start"], plan["end"]) == (pytest.approx(10.8), pytest.approx(23.2))
    assert plan["removed_lines"] == [0, 3]


def test_a_meeting_without_audio_has_its_transcript_cut(client, tmp_path):
    make_meeting(tmp_path, audio_path=None, mic_audio_path=None, speaker_audio_path=None)

    assert cut(client).status_code == 200
    assert texts() == ["Let's start.", "We ship on Friday."]


def test_nothing_is_cut_when_the_lines_keep_everything(client, tmp_path):
    make_meeting(tmp_path)

    body = {"first_line": 0, "last_line": 3}
    assert client.post(f"{BASE}/trim/plan", json=body).status_code == 409


def test_a_changed_transcript_is_not_cut(client, tmp_path):
    make_meeting(tmp_path)
    body = {"first_line": 1, "last_line": 2, "version": "old"}

    assert client.post(f"{BASE}/trim", json=body).status_code == 409
    assert len(texts()) == 4


def test_not_while_being_transcribed(client, tmp_path, monkeypatch):
    make_meeting(tmp_path)
    job = TranscriptJob(recording_id=ID, status=TranscriptionStatus.RUNNING)
    monkeypatch.setitem(transcription._jobs, ID, job)

    body = {"first_line": 1, "last_line": 2}
    assert client.post(f"{BASE}/trim/plan", json=body).status_code == 409


def test_voiceprints_from_the_whole_meeting_go(client, tmp_path, monkeypatch):
    make_meeting(tmp_path)
    voice_memory._replace(
        lambda _: False,
        voice_memory._Sample(
            name="Priya", recording_id=ID, heard_at="", model="m", vector=[1.0]
        ),
    )
    relearned = []
    monkeypatch.setattr(voice_memory, "_learn", lambda *a: relearned.append(a))

    cut(client)
    voice_memory.wait()

    assert voice_memory._load().samples == []
    assert relearned == [(ID, "Priya")]


def test_a_cut_stopped_halfway_is_finished_at_launch(client, tmp_path, monkeypatch):
    make_meeting(tmp_path)
    summarize(client)

    def crash(_):
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(trim, "delete_todos", crash)
        with pytest.raises(KeyboardInterrupt):
            trim.trim(ID, 1, 2, trim.plan(ID, 1, 2).version)

    trim.finish_interrupted()

    assert texts() == ["Let's start.", "We ship on Friday."]
    assert client.get(URL).status_code == 404
    meta = storage.load_meta(ID)
    assert meta is not None and meta.duration_seconds == pytest.approx(14.4)
    assert not list(tmp_path.glob("*trim*"))


def test_a_cut_that_fails_early_changes_nothing(client, tmp_path, monkeypatch):
    make_meeting(tmp_path)
    before = (tmp_path / f"{ID}.flac").read_bytes()
    version = trim.plan(ID, 1, 2).version

    def full(*_):
        raise OSError("disk full")

    monkeypatch.setattr(storage, "replace_text", full)
    with pytest.raises(OSError):
        trim.trim(ID, 1, 2, version)

    assert (tmp_path / f"{ID}.flac").read_bytes() == before
    assert not list(tmp_path.glob("*.tmp"))


def test_not_again_until_an_unfinished_cut_is_done(client, tmp_path):
    make_meeting(tmp_path)
    (tmp_path / f"{ID}.trim.json").write_text("{}")

    body = {"first_line": 1, "last_line": 2}
    assert client.post(f"{BASE}/trim/plan", json=body).status_code == 409


def test_a_backup_made_after_a_cut_has_nothing_that_was_removed(
    client, tmp_path, monkeypatch
):
    use_for_backups(tmp_path, monkeypatch)
    make_meeting(tmp_path)
    summarize(client)
    assert cut(client).status_code == 200

    path = backup.back_up(include_audio=True, include_voices=True).path

    with zipfile.ZipFile(path) as archive:
        assert not any("trim" in name for name in archive.namelist())
        for name in archive.namelist():
            assert b"Private chat" not in archive.read(name), name
        for suffix in ("flac", "mic.flac", "speaker.flac"):
            heard = seconds_of_audio(
                archive.extract(f"recordings/{ID}.{suffix}", tmp_path / "out")
            )
            assert (heard[0], heard[-1]) == (9, 23)


def test_an_unfinished_cut_is_left_out_of_a_backup(client, tmp_path, monkeypatch):
    use_for_backups(tmp_path, monkeypatch)
    make_meeting(tmp_path)
    (tmp_path / f"{ID}.trim.json").write_text("{}")

    result = backup.back_up(include_audio=True, include_voices=False)

    assert (result.meetings, result.left_out) == (0, 1)


def test_an_older_backup_brings_nothing_cut_back(client, tmp_path, monkeypatch):
    use_for_backups(tmp_path, monkeypatch)
    # Restored earlier without its audio, which an older backup still has.
    make_meeting(tmp_path)
    voice = voice_memory._Sample(
        name="Sam", recording_id=ID, heard_at="", model="m", vector=[1.0]
    )
    voice_memory._replace(lambda _: False, voice)
    old = Path(backup.back_up(include_audio=True, include_voices=True).path)
    old = old.rename(tmp_path / "old.zip")
    storage.update_meta(
        ID,
        audio_path=None,
        mic_audio_path=None,
        speaker_audio_path=None,
        audio_left_out=True,
        audio_deleted_at="2026-12-31T00:00:00+00:00",
    )
    monkeypatch.setattr(voice_memory, "_learn", lambda *_: None)
    assert cut(client).status_code == 200
    # As if the cut meeting itself had come without its audio.
    storage.update_meta(ID, audio_left_out=True)

    result = backup.restore(old)

    assert (result.already_here, result.audio_added) == (1, 0)
    assert texts() == ["Let's start.", "We ship on Friday."]
    assert voice_memory._load().samples == []
    meta = storage.load_meta(ID)
    assert meta is not None and meta.audio_path is None
