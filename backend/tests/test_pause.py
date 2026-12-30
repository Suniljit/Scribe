import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from app import storage
from app.live import TrackSplitter
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    for module in ("app.storage", "app.recorder"):
        monkeypatch.setattr(f"{module}.RECORDINGS_DIR", tmp_path)
    return TestClient(app)


def _start(client) -> str:
    response = client.post("/api/recordings/start", json={"capture_source": "browser-push"})
    return response.json()["id"]


def _push(client, recording_id, seconds, level):
    url = f"/api/recordings/{recording_id}/stream?track=mic"
    with client.websocket_connect(url) as ws:
        ws.send_bytes(np.full(int(48_000 * seconds), level, dtype=np.float32).tobytes())


def test_audio_sent_while_paused_is_left_out(client):
    recording_id = _start(client)
    _push(client, recording_id, 2, 0.1)

    paused = client.post(f"/api/recordings/{recording_id}/pause").json()
    again = client.post(f"/api/recordings/{recording_id}/pause").json()
    _push(client, recording_id, 5, 0.9)
    mark = client.post(f"/api/recordings/{recording_id}/marks").json()
    resumed = client.post(f"/api/recordings/{recording_id}/resume").json()
    _push(client, recording_id, 1, 0.1)
    client.post(f"/api/recordings/{recording_id}/stop")

    assert paused["paused_at"] == again["paused_at"] is not None
    assert mark["at"] == 2.0
    assert resumed["paused_at"] is None and resumed["paused_seconds"] > 0
    meta = storage.load_meta(recording_id)
    assert meta is not None and meta.audio_path is not None
    audio, rate = sf.read(meta.audio_path)
    assert len(audio) / rate == pytest.approx(3.0, abs=0.01)
    assert np.abs(audio).max() < 0.2


def test_stopping_while_paused(client, monkeypatch):
    now = [100.0]
    monkeypatch.setattr("app.recorder.time.monotonic", lambda: now[0])
    recording_id = _start(client)
    _push(client, recording_id, 1, 0.1)
    now[0] = 110.0
    client.post(f"/api/recordings/{recording_id}/pause")
    now[0] = 200.0
    stopped = client.post(f"/api/recordings/{recording_id}/stop").json()

    assert stopped["duration_seconds"] == 10.0
    assert stopped["paused_at"] is None
    assert client.post(f"/api/recordings/{recording_id}/pause").status_code == 404
    assert client.post(f"/api/recordings/{recording_id}/resume").status_code == 404


def test_pause_ends_the_live_clip_and_keeps_later_times_right():
    splitter = TrackSplitter(1000)
    speech = np.full(1000, 0.5, dtype=np.float32)
    assert list(splitter.push(speech)) == []

    [(start, clip)] = list(splitter.pause())
    assert (start, len(clip)) == (0.0, 1000)

    assert list(splitter.push(speech)) == []
    [(start, _)] = list(splitter.flush())
    assert start == 1.0
