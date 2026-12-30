import httpx
import pytest
from fastapi.testclient import TestClient

from app import (
    library,
    main,
    storage,
    summarization,
    todos,
    transcription,
    updates,
)
from app.models import RecordingMeta, RecordingStatus

PROJECT = {"id": "p1", "name": "Acme", "description": "", "createdAt": "2026-12-30"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "DATA_DIR", tmp_path)
    monkeypatch.setattr(storage, "RECORDINGS_DIR", tmp_path)
    return TestClient(main.app)


def test_projects_and_preferences_are_kept(client):
    empty = {"projects": [], "assignments": {}, "preferences": {}}
    assert client.get("/api/library").json() == empty

    projects = {
        "projects": [PROJECT | {"added_later": 1}],
        "assignments": {"abc": "p1"},
    }
    client.put("/api/library/projects", json=projects)
    client.patch("/api/library/preferences", json={"callPrompt": False, "x": 1})
    client.patch("/api/library/preferences", json={"x": 2})

    saved = projects | {"preferences": {"callPrompt": False, "x": 2}}
    assert client.get("/api/library").json() == saved


def test_damaged_projects_file_is_set_aside(client, tmp_path):
    (tmp_path / "projects.json").write_text("{")
    assert client.get("/api/library").json()["projects"] == []
    client.put("/api/library/projects", json={"projects": [PROJECT]})
    [kept] = tmp_path.glob("projects.unreadable-*")
    assert kept.read_text() == "{"


def test_damaged_meeting_is_reported_and_the_rest_listed(client, tmp_path):
    good = (
        '{"id": "good", "name": "x", "created_at": "2026-12-30T00:00:00+00:00",'
        ' "status": "stopped", "audio_path": "/Users/other-mac/recordings/good.wav"}'
    )
    (tmp_path / "good.meta.json").write_text(good)
    (tmp_path / "cut.meta.json").write_text(good[:40])
    (tmp_path / "newer.meta.json").write_text(good.replace("stopped", "unheard-of"))
    (tmp_path / "good.wav").write_bytes(b"audio")

    assert [m["id"] for m in client.get("/api/recordings").json()] == ["good"]
    unreadable = client.get("/api/app").json()["unreadable_recordings"]
    assert sorted(unreadable) == ["cut", "newer"]
    # Copied from another Mac, where the data folder had a different path.
    assert client.get("/api/recordings/good/audio").content == b"audio"


def test_damaged_summary_transcript_or_todos_leave_the_lists_working(
    client, tmp_path, monkeypatch
):
    folders = {
        "summaries": (summarization, "SUMMARIES_DIR"),
        "transcripts": (transcription, "TRANSCRIPTS_DIR"),
        "todos": (todos, "TODOS_DIR"),
    }
    for name, (module, setting) in folders.items():
        (tmp_path / name).mkdir()
        (tmp_path / name / "a.json").write_text("{")
        monkeypatch.setattr(module, setting, tmp_path / name)
    storage.save_meta(
        RecordingMeta(
            id="a",
            name="x",
            created_at="2026-12-30T00:00:00+00:00",
            status=RecordingStatus.STOPPED,
        )
    )
    assert [m["id"] for m in client.get("/api/recordings").json()] == ["a"]
    assert client.get("/api/todos").json() == []
    assert client.get("/api/recordings/a/summary").status_code == 404
    assert (tmp_path / "todos/a.json").read_text() == "{"


def answer(monkeypatch, status, body=None):
    request = httpx.Request("GET", "https://api.github.com")
    monkeypatch.setattr(
        updates.httpx,
        "get",
        lambda *_, **__: httpx.Response(status, json=body, request=request),
    )


@pytest.mark.parametrize(
    ("current", "latest", "newer"),
    [
        ("0.2.0", "v0.10.0", True),
        ("0.2.0", "v0.2.0", False),
        ("0.3.0", "v0.2.0", False),
        ("0.2.0-3-g1a2b3c4", "v0.2.0", False),
        ("0.2.0-3-g1a2b3c4", "v0.2.1", True),
        ("0.2.0", "nightly", False),
        (None, "v9.0.0", False),
    ],
)
def test_finds_newer_versions(monkeypatch, current, latest, newer):
    monkeypatch.setattr(updates, "VERSION", current)
    answer(monkeypatch, 200, {"tag_name": latest, "html_url": "https://x"})
    found = updates.find_update()
    assert (found is not None) == newer
    if found:
        assert found.version == latest.removeprefix("v")


@pytest.mark.parametrize("status", [403, 404, 500])
def test_no_update_when_github_has_none_or_fails(monkeypatch, status):
    monkeypatch.setattr(updates, "VERSION", "0.2.0")
    answer(monkeypatch, status)
    assert updates.find_update() is None
