import time

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from app import recorder as recorder_module
from app import recovery, storage, transcription
from app.main import app
from app.models import RecordingMeta, RecordingStatus
from app.recorder import BROWSER_PUSH_SAMPLE_RATE, Recorder
from app.routers import recordings


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(recorder_module, "RECORDINGS_DIR", tmp_path)
    monkeypatch.setattr(storage, "RECORDINGS_DIR", tmp_path)
    monkeypatch.setattr(transcription, "TRANSCRIPTS_DIR", tmp_path)
    monkeypatch.setattr(recovery, "_LOCK_PATH", tmp_path / ".lock")
    yield tmp_path
    if recovery._lock_file is not None:
        recovery._lock_file.close()


def _audio(seconds: float) -> np.ndarray:
    return np.full(round(seconds * BROWSER_PUSH_SAMPLE_RATE), 0.1, dtype=np.float32)


def _cut_off(rec_id: str, mic: float = 2, speaker: float = 0, **meta) -> Recorder:
    """A recording whose process died: the temp files were never closed."""
    recorder = Recorder(rec_id, None, capture_source="browser-push")
    recorder.start()
    recorder.write_chunk("mic", _audio(mic))
    if speaker:
        recorder.write_chunk("speaker", _audio(speaker))
    storage.save_meta(
        RecordingMeta(
            id=rec_id,
            name="Standup",
            created_at="2026-12-30T00:00:00+00:00",
            status=RecordingStatus.RECORDING,
            capture_source="browser-push",
            **meta,
        )
    )
    return recorder  # Kept by the caller, or its files would be closed.


def _recover() -> None:
    recovery.recover_in_background().join(10)


def _load(rec_id: str) -> RecordingMeta:
    meta = storage.load_meta(rec_id)
    assert meta is not None
    return meta


def test_restores_audio_with_the_tracks_aligned(data_dir):
    crashed = _cut_off("a", mic=2, speaker=3, speaker_start_offset_ms=1500)
    _recover()
    meta = _load("a")
    assert meta.status == RecordingStatus.STOPPED
    assert meta.interrupted
    assert meta.duration_seconds == pytest.approx(4.5, abs=0.01)
    assert meta.audio_path and sf.info(meta.audio_path).duration == pytest.approx(4.5)
    assert meta.mic_audio_path and meta.speaker_audio_path
    assert not list(data_dir.glob("*.tmp*"))
    del crashed


def test_finished_recordings_are_left_alone():
    crashed = _cut_off("a")
    _recover()
    before = _load("a")
    _recover()
    assert _load("a") == before
    del crashed


def test_recording_without_audio_can_be_deleted(data_dir):
    crashed = _cut_off("a")
    crashed.delete_temp_files()
    _recover()
    assert _load("a").status == RecordingStatus.STOPPED
    assert _load("a").audio_path is None
    assert TestClient(app).delete("/api/recordings/a").status_code == 200
    assert storage.list_meta() == []


def test_failed_recovery_is_tried_again(monkeypatch):
    crashed = _cut_off("a")

    def disk_full(self):
        raise OSError("No space left on device")

    with monkeypatch.context() as patch:
        patch.setattr(Recorder, "stop", disk_full)
        _recover()
    assert _load("a").audio_path is None
    _recover()
    assert _load("a").audio_path is not None
    del crashed


def test_waits_for_a_backend_that_is_still_recording():
    crashed = _cut_off("a")
    recovery._wait_for_other_backend()
    other = recovery._lock_file
    assert other is not None
    thread = recovery.recover_in_background()
    thread.join(0.3)
    assert _load("a").status == RecordingStatus.RECORDING
    other.close()
    thread.join(10)
    assert _load("a").status == RecordingStatus.STOPPED
    del crashed


@pytest.mark.parametrize("live", [True, False])
def test_transcribes_only_with_real_time_transcription_on(monkeypatch, live):
    started = []
    monkeypatch.setattr(
        recovery, "start_transcription", lambda rec_id, *a, **k: started.append(rec_id)
    )
    crashed = _cut_off("a", live_transcription=live)
    _recover()
    assert started == (["a"] if live else [])
    del crashed


def _start(client: TestClient) -> str:
    body = {"capture_source": "browser-push"}
    rec_id = client.post("/api/recordings/start", json=body).json()["id"]
    url = f"/api/recordings/{rec_id}/stream?track=mic"
    with client.websocket_connect(url) as ws:
        ws.send_bytes(_audio(1).tobytes())
    return rec_id


def test_recording_is_finished_when_its_page_goes_away(monkeypatch):
    monkeypatch.setattr(recordings, "_ABANDONED_SECONDS", 0.1)
    rec_id = _start(TestClient(app))
    deadline = time.monotonic() + 5
    while recordings.active_recording_ids() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert _load(rec_id).interrupted
    assert _load(rec_id).duration_seconds == pytest.approx(1, abs=0.01)


def test_stopping_twice_returns_the_same_recording():
    client = TestClient(app)
    rec_id = _start(client)
    first = client.post(f"/api/recordings/{rec_id}/stop")
    second = client.post(f"/api/recordings/{rec_id}/stop")
    assert first.json() == second.json()
    assert not first.json()["interrupted"]
    assert client.post("/api/recordings/unknown/stop").status_code == 404
