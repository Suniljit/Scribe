import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import (
    backup,
    disk_usage,
    library,
    storage,
    template_store,
    voice_memory,
)
from app.main import app
from app.models import RecordingMeta, RecordingStatus
from app.routers import recordings

OCTETS = {"Content-Type": "application/octet-stream"}
client = TestClient(app)


@pytest.fixture
def mac(tmp_path, monkeypatch):
    """Switches the data folder, to act as one Mac or another."""

    def use(name: str) -> Path:
        data = tmp_path / name
        dirs = {
            "RECORDINGS_DIR": data / "recordings",
            "TRANSCRIPTS_DIR": data / "transcripts",
            "SUMMARIES_DIR": data / "summaries",
            "TODOS_DIR": data / "todos",
        }
        for folder in dirs.values():
            folder.mkdir(parents=True, exist_ok=True)
        for constant, folder in dirs.items():
            monkeypatch.setattr(backup, constant, folder)
        for module in (storage, disk_usage):
            monkeypatch.setattr(module, "RECORDINGS_DIR", dirs["RECORDINGS_DIR"])
        monkeypatch.setattr(backup, "DATA_DIR", data)
        monkeypatch.setattr(library, "DATA_DIR", data)
        monkeypatch.setattr(voice_memory, "VOICES_PATH", data / "voices.json")
        return data

    monkeypatch.setattr(backup, "downloads_dir", lambda: tmp_path / "Downloads")
    return use


def meeting(data: Path, recording_id: str, name: str = "Weekly") -> None:
    audio = data / "recordings" / f"{recording_id}.flac"
    audio.write_bytes(b"sound")
    storage.save_meta(
        RecordingMeta(
            id=recording_id,
            name=name,
            named_by="user",
            created_at="2025-01-01T10:00:00+00:00",
            status=RecordingStatus.STOPPED,
            audio_path=str(audio),
        )
    )
    (data / "transcripts" / f"{recording_id}.json").write_text(f'"{name} words"')
    storage.save_note(recording_id, f"{name} notes")


def make(**request) -> Path:
    response = client.post("/api/backup", json=request)
    assert response.status_code == 200, response.text
    return Path(response.json()["path"])


def restore(path: Path) -> dict:
    response = client.post(
        "/api/backup/restore", content=path.read_bytes(), headers=OCTETS
    )
    assert response.status_code == 200, response.text
    return response.json()


def project(id_: str, name: str) -> library.Project:
    return library.Project(id=id_, name=name, createdAt="2025-01-01")


def test_restoring_on_another_mac_keeps_what_is_there(mac):
    old = mac("old")
    meeting(old, "one", "From old")
    meeting(old, "both", "Old copy")
    library.save_projects(
        library.Projects(
            projects=[project("p-old", "Atlas"), project("p2", "Zed")],
            assignments={"one": "p-old", "both": "p2"},
        )
    )
    library.update_preferences(
        {"callPrompt": False, "markShortcut": "", "audioRetentionDays": 7}
    )
    library.save_vocabulary(["Kubernetes", "Atlas"])
    file = make()

    new = mac("new")
    meeting(new, "both", "New copy")
    meeting(new, "mine", "Only here")
    library.save_projects(
        library.Projects(
            projects=[project("p-new", "atlas")], assignments={"mine": "p-new"}
        )
    )
    library.update_preferences({"markShortcut": "Control+Alt+K"})
    library.save_vocabulary(["atlas"])

    result = restore(file)

    assert result == {"added": 1, "already_here": 1, "audio_added": 0, "unreadable": 0}
    assert {m.id: m.name for m in storage.list_meta()} == {
        "one": "From old",
        "both": "New copy",
        "mine": "Only here",
    }
    assert storage.load_note("one") == "From old notes"
    assert storage.load_note("both") == "New copy notes"
    assert (new / "transcripts" / "one.json").read_text() == '"From old words"'
    restored = storage.load_meta("one")
    assert restored is not None and restored.restored_at
    assert restored.audio_path == str(new / "recordings" / "one.flac")
    assert Path(restored.audio_path).read_bytes() == b"sound"
    projects = library.load_projects()
    assert [p.name for p in projects.projects] == ["atlas", "Zed"]
    assert projects.assignments == {"mine": "p-new", "one": "p-new"}
    assert library.load_preferences() == {
        "callPrompt": False,
        "markShortcut": "Control+Alt+K",
    }
    assert library.load_vocabulary() == ["atlas", "Kubernetes"]
    assert restore(file)["added"] == 0
    assert not list(new.glob("restore*"))


def test_audio_can_be_added_by_a_later_backup(mac):
    old = mac("old")
    meeting(old, "one")
    without = make(audio=False)
    with zipfile.ZipFile(without) as archive:
        assert not any(n.endswith(".flac") for n in archive.namelist())
    without = without.rename(without.with_name("without.zip"))
    with_audio = make()

    mac("new")
    restore(without)
    meta = storage.load_meta("one")
    assert meta is not None
    assert meta.audio_path is None and meta.audio_left_out and meta.audio_deleted_at

    assert restore(with_audio)["audio_added"] == 1
    meta = storage.load_meta("one")
    assert meta is not None and meta.audio_path
    assert not meta.audio_left_out and meta.audio_deleted_at is None


def test_keys_are_left_out_and_voices_only_on_request(mac):
    old = mac("old")
    meeting(old, "one")
    (old / "summary-settings.json").write_text('{"api_keys": {"openai": "sk-secret"}}')
    sample = {
        "name": "Priya",
        "recording_id": "one",
        "heard_at": "2025-01-01",
        "model": "m",
        "vector": [1.0],
    }
    (old / "voices.json").write_text(json.dumps({"samples": [sample]}))

    path = make()
    with zipfile.ZipFile(path) as archive:
        assert "voices.json" not in archive.namelist()
        assert all(b"sk-secret" not in archive.read(n) for n in archive.namelist())
    assert path.stat().st_mode & 0o777 == 0o600
    path.unlink()

    file = make(voices=True)
    mac("new")
    restore(file)
    restore(file)
    assert [(v.name, v.meetings) for v in voice_memory.saved_voices()] == [("Priya", 1)]


def test_templates_keep_changes_made_here(mac):
    section = template_store.SectionInput(title="Risks", kind="list")

    def template(name: str) -> template_store.TemplateInput:
        return template_store.TemplateInput(name=name, sections=[section])

    mac("old")
    template_store.create_template(template("Standup"))
    file = make()
    mac("new")
    template_store.create_template(template("standup"))
    restore(file)
    names = [t.name for t in template_store.list_templates() if not t.builtin]
    assert names == ["standup", "Standup (2)"]


def test_refuses_other_files_and_newer_backups(mac, tmp_path):
    mac("new")
    other = tmp_path / "other.zip"
    other.write_bytes(b"not a zip")
    newer = tmp_path / "newer.zip"
    with zipfile.ZipFile(newer, "w") as archive:
        archive.writestr(
            "scribe-backup.json",
            json.dumps(
                {
                    "format": 99,
                    "created_at": "x",
                    "includes_audio": True,
                    "includes_voices": False,
                }
            ),
        )
    for path, words in ((other, "isn't a Scribe backup"), (newer, "newer version")):
        response = client.post(
            "/api/backup/restore", content=path.read_bytes(), headers=OCTETS
        )
        assert response.status_code == 400
        assert words in response.json()["detail"]


def test_names_in_the_file_cannot_leave_the_data_folder(mac, tmp_path):
    mac("old")
    file = make()
    with zipfile.ZipFile(file, "a") as archive:
        archive.writestr("recordings/../../escaped.json", "{}")
        archive.writestr("../escaped.json", "{}")
        archive.writestr("/tmp/escaped.json", "{}")
    mac("new")
    restore(file)
    assert not list(tmp_path.rglob("escaped.json"))


def test_no_restore_while_recording(mac, monkeypatch):
    mac("new")
    monkeypatch.setattr(recordings, "_active_recorders", {"x": object()})
    response = client.post("/api/backup/restore", content=b"", headers=OCTETS)
    assert response.status_code == 409
    assert client.post("/api/backup/restore", json={}).status_code == 415
