import time
from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import storage
from app.models import RecordingMeta, RecordingStatus
from app.routers import recordings


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "RECORDINGS_DIR", tmp_path)
    app = FastAPI()
    app.include_router(recordings.router)
    return TestClient(app)


def _load_meta(recording_id: str) -> RecordingMeta:
    meta = storage.load_meta(recording_id)
    assert meta is not None
    return meta


def _make_meta(recording_id: str, name: str) -> RecordingMeta:
    return RecordingMeta(
        id=recording_id,
        name=name,
        created_at=datetime.now(UTC).isoformat(),
        status=RecordingStatus.STOPPED,
        mic_device_index=0,
    )


def test_rename_updates_and_persists_name(client):
    meta = _make_meta("abc123", "Old Name")
    storage.save_meta(meta)

    res = client.patch("/api/recordings/abc123", json={"name": "New Name"})

    assert res.status_code == 200
    assert res.json()["name"] == "New Name"
    assert _load_meta("abc123").name == "New Name"


def test_rename_nonexistent_recording_returns_404(client):
    res = client.patch("/api/recordings/does-not-exist", json={"name": "New Name"})

    assert res.status_code == 404


def test_rename_with_blank_name_is_rejected(client):
    meta = _make_meta("abc123", "Old Name")
    storage.save_meta(meta)

    res = client.patch("/api/recordings/abc123", json={"name": "   "})

    assert res.status_code == 422
    assert _load_meta("abc123").name == "Old Name"


def test_old_default_names_are_shown_in_local_time(client, monkeypatch):
    monkeypatch.setenv("TZ", "Asia/Singapore")
    time.tzset()
    try:
        for name in ("Recording 2026-01-01 20:30:00", "Recording 7"):
            meta = RecordingMeta(
                id="abc123",
                name=name,
                created_at="2026-01-01T20:30:00.123456+00:00",
                status=RecordingStatus.STOPPED,
            )
            storage.save_meta(meta)
            is_default = name != "Recording 7"
            assert meta.name == (
                "Recording 2 Jan 2026, 04:30" if is_default else "Recording 7"
            )
            assert meta.named_by == ("default" if is_default else "user")
            # The same after a round trip through the file.
            assert _load_meta("abc123") == meta
    finally:
        monkeypatch.undo()
        time.tzset()
