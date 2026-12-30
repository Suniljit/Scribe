from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import storage
from app.models import RecordingMeta, RecordingStatus
from app.routers import recordings

URL = "/api/recordings/abc123/notes"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "RECORDINGS_DIR", tmp_path)
    storage.save_meta(
        RecordingMeta(
            id="abc123",
            name="Standup",
            created_at=datetime.now(UTC).isoformat(),
            status=RecordingStatus.RECORDING,
            mic_device_index=0,
        )
    )
    app = FastAPI()
    app.include_router(recordings.router)
    return TestClient(app)


def test_notes_are_empty_until_written(client):
    assert client.get(URL).json() == {"text": ""}


def test_notes_can_be_saved_while_recording(client):
    text = "Ask about café budget\r\n- follow up 🎯\n"

    assert client.put(URL, json={"text": text}).status_code == 200
    assert client.get(URL).json() == {"text": text}


def test_notes_can_be_cleared(client):
    client.put(URL, json={"text": "draft"})
    client.put(URL, json={"text": ""})

    assert client.get(URL).json() == {"text": ""}


def test_notes_for_unknown_recording_return_404(client, tmp_path):
    url = "/api/recordings/nope/notes"

    assert client.get(url).status_code == 404
    assert client.put(url, json={"text": "x"}).status_code == 404
    assert not list(tmp_path.glob("nope*"))


def test_deleting_a_recording_deletes_its_notes(client, tmp_path):
    client.put(URL, json={"text": "private"})

    assert client.delete("/api/recordings/abc123").status_code == 200
    assert not list(tmp_path.iterdir())
