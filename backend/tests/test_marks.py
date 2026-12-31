import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import storage
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    for module in ("app.storage", "app.recorder"):
        monkeypatch.setattr(f"{module}.RECORDINGS_DIR", tmp_path)
    return TestClient(app)


def _start(client) -> str:
    response = client.post("/api/recordings/start", json={"capture_source": "browser-push"})
    return response.json()["id"]


def _push(client, recording_id, seconds):
    with client.websocket_connect(f"/api/recordings/{recording_id}/stream?track=mic") as ws:
        ws.send_bytes(np.zeros(int(48_000 * seconds), dtype=np.float32).tobytes())


def test_mark_is_placed_at_the_audio_position_and_survives_stopping(client):
    recording_id = _start(client)
    _push(client, recording_id, 5)

    mark = client.post(f"/api/recordings/{recording_id}/marks").json()
    again = client.post(f"/api/recordings/{recording_id}/marks").json()
    client.post(f"/api/recordings/{recording_id}/stop")

    assert mark == {"at": 5.0, "marks": [5.0]}
    assert again == mark
    meta = storage.load_meta(recording_id)
    assert meta is not None and meta.marks == [5.0]


def test_mark_allows_for_silence_padded_before_the_mic_track(client):
    recording_id = _start(client)
    client.post(f"/api/recordings/{recording_id}/track-offset", json={"offset_ms": -1000})
    _push(client, recording_id, 2)

    assert client.post(f"/api/recordings/{recording_id}/marks").json()["at"] == 3.0
    client.post(f"/api/recordings/{recording_id}/stop")


def test_delete_mark_and_no_marking_after_stop(client):
    recording_id = _start(client)
    _push(client, recording_id, 1)
    client.post(f"/api/recordings/{recording_id}/marks")
    client.post(f"/api/recordings/{recording_id}/stop")

    assert client.post(f"/api/recordings/{recording_id}/marks").status_code == 404
    deleted = client.delete(f"/api/recordings/{recording_id}/marks", params={"at": 1.0})
    assert deleted.json()["marks"] == []


def test_a_stopped_recording_asks_to_be_finished_up_until_closed(client):
    recording_id = _start(client)
    meta = storage.load_meta(recording_id)
    assert meta is not None and not meta.needs_finish_up
    _push(client, recording_id, 1)

    assert client.post(f"/api/recordings/{recording_id}/stop").json()["needs_finish_up"]
    closed = client.delete(f"/api/recordings/{recording_id}/finish-up")

    assert closed.json()["needs_finish_up"] is False
    assert client.delete("/api/recordings/nope/finish-up").status_code == 404
