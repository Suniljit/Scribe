import json

import pytest
from fastapi.testclient import TestClient

from app import data_format, main
from app.data_format import DataProblem, prepare


@pytest.fixture
def old_data(tmp_path):
    """A data folder from before formats were numbered."""
    files = {
        "recordings/a.meta.json": "old",
        "recordings/a.notes.md": "note",
        "recordings/a.wav": "audio",
        "transcripts/a.json": "old",
        "summary-settings.json": "api key",
        "hugging-face-token": "token",
    }
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)
    return tmp_path


def convert(data_dir):
    (data_dir / "recordings/a.meta.json").write_text("new")
    (data_dir / "recordings/extra.json").write_text("new")


def fail(data_dir):
    convert(data_dir)
    raise ValueError("broken")


def format_of(data_dir):
    return json.loads((data_dir / "format.json").read_text())


def backups(data_dir):
    return list((data_dir / "backups").glob("*"))


def test_new_folder_starts_at_the_current_format(tmp_path):
    prepare(tmp_path, [fail])
    assert format_of(tmp_path)["format"] == 2
    assert not backups(tmp_path)


def test_converts_old_data_once_after_a_backup_without_audio_or_keys(old_data):
    calls = []
    migrations = [convert, lambda _: calls.append(1)]
    prepare(old_data, migrations)
    prepare(old_data, migrations)

    assert format_of(old_data) == {"format": 3, "converting": None}
    assert calls == [1]
    assert (old_data / "recordings/a.meta.json").read_text() == "new"
    [backup] = backups(old_data)
    saved = {str(p.relative_to(backup)) for p in backup.rglob("*") if p.is_file()}
    assert saved == {
        "recordings/a.meta.json",
        "recordings/a.notes.md",
        "transcripts/a.json",
    }
    assert (backup / "recordings/a.meta.json").read_text() == "old"


def test_only_the_missing_conversions_run(old_data):
    prepare(old_data, [convert])
    prepare(old_data, [fail, lambda _: None])
    assert format_of(old_data)["format"] == 3
    assert len(backups(old_data)) == 1


def test_failed_conversion_puts_everything_back(old_data):
    with pytest.raises(DataProblem, match="put them back"):
        prepare(old_data, [fail])
    assert (old_data / "recordings/a.meta.json").read_text() == "old"
    assert not (old_data / "recordings/extra.json").exists()
    assert (old_data / "recordings/a.wav").read_text() == "audio"
    assert format_of(old_data) == {"format": 1, "converting": None}


@pytest.mark.parametrize("next_launch", [[], [lambda _: None]])
def test_conversion_cut_off_midway_is_undone_first(old_data, next_launch):
    """Also when the next launch is of the older version."""

    def crash(data_dir):
        convert(data_dir)
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        prepare(old_data, [crash])
    prepare(old_data, next_launch)
    assert (old_data / "recordings/a.meta.json").read_text() == "old"
    assert not (old_data / "recordings/extra.json").exists()
    assert format_of(old_data) == {"format": len(next_launch) + 1, "converting": None}


def test_data_from_a_newer_version_is_refused_with_a_reason(old_data, monkeypatch):
    prepare(old_data, [convert])
    monkeypatch.setattr(data_format, "prepare", lambda real=prepare: real(old_data, []))
    monkeypatch.setattr(main, "_data_problem", None)
    origin = "http://localhost:5174"
    with TestClient(main.app) as client:
        response = client.get("/api/health", headers={"Origin": origin})
    assert response.status_code == 503
    assert "newer version" in response.json()["detail"]
    # Without this the page couldn't read the reason.
    assert response.headers["access-control-allow-origin"] == origin


def test_deleting_a_meeting_removes_it_from_the_backup(old_data, monkeypatch):
    prepare(old_data, [convert])
    monkeypatch.setattr(data_format, "DATA_DIR", old_data)
    data_format.delete_from_backups("a")
    [backup] = backups(old_data)
    assert not [p for p in backup.rglob("*") if p.is_file()]
