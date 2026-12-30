"""Keeps saved files usable when a new version stores them differently (ADR 0013).

`format.json` in the data folder says which format its files are in. At launch,
older data goes through the conversions it's missing, after a backup."""

import logging
import shutil
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ValidationError

from app.config import DATA_DIR
from app.storage import replace_text

_log = logging.getLogger(__name__)

# Conversions in order: the first turns format 1 into 2, the next 2 into 3. Add
# one when old files need changing to be read; a new optional field or a new
# file doesn't. They get the data folder, and may only touch what `_details`
# lists: audio and keys aren't backed up. Never edit or remove one.
MIGRATIONS: list[Callable[[Path], None]] = []

_BACKUPS = "backups"


class _Marker(BaseModel):
    format: int
    # The backup made for a conversion that hasn't finished.
    converting: str | None = None


class DataProblem(Exception):
    """Why Scribe must not use the data folder, in words for the user."""


def prepare(data_dir: Path = DATA_DIR, migrations: list | None = None) -> None:
    """Brings the data folder to this version's format."""
    migrations = MIGRATIONS if migrations is None else migrations
    current = len(migrations) + 1
    marker = data_dir / "format.json"
    state = _read_marker(marker)
    if state is None:
        # Formats were first numbered at 1. A new folder has nothing to convert.
        state = _Marker(format=1 if _details(data_dir) else current)
        _write_marker(marker, state)
    found = state.format
    if found > current:
        raise DataProblem(
            "Your Scribe data was saved by a newer version of Scribe. "
            "Install the latest version to open it. Nothing was changed."
        )
    try:
        if state.converting:
            # The last attempt was cut off, so its files may be half converted.
            _restore(data_dir, data_dir / _BACKUPS / state.converting)
            _write_marker(marker, _Marker(format=found))
        if found == current:
            return
        backup = _back_up(data_dir, found)
        _write_marker(marker, _Marker(format=found, converting=backup.name))
    except OSError as exc:
        raise DataProblem(
            f"Scribe couldn't back up your data before updating it: {exc}. "
            "Free up some disk space and open Scribe again."
        ) from exc
    _keep_only(backup)

    try:
        for migrate in migrations[found - 1 :]:
            migrate(data_dir)
        _write_marker(marker, _Marker(format=current))
    except Exception as exc:
        _log.exception("Converting the data folder failed")
        _restore(data_dir, backup)
        _write_marker(marker, _Marker(format=found))
        raise DataProblem(
            "Scribe couldn't update your saved meetings for this version, so it put "
            "them back as they were. Install the previous version to keep using them. "
            f"There is also a copy in {backup}."
        ) from exc


def delete_from_backups(recording_id: str) -> None:
    """So that a deleted meeting is really gone."""
    for path in (DATA_DIR / _BACKUPS).glob(f"*/*/{recording_id}.*"):
        path.unlink(missing_ok=True)


def _read_marker(marker: Path) -> _Marker | None:
    if not marker.exists():
        return None
    try:
        return _Marker.model_validate_json(marker.read_bytes())
    except ValidationError as exc:
        raise DataProblem(
            f"Scribe can't read {marker}, so it can't tell how to open your data."
        ) from exc


def _write_marker(marker: Path, state: _Marker) -> None:
    replace_text(marker, state.model_dump_json())


def _details(data_dir: Path) -> list[Path]:
    """Everything about the meetings except the audio, which is large and never
    converted. The files that hold keys or voiceprints are left out, so no copies
    are made and deleting them leaves none behind."""
    return [
        path
        for path in data_dir.rglob("*")
        if path.suffix in (".json", ".md")
        and path.is_file()
        and path.relative_to(data_dir).parts[0] != _BACKUPS
        and path
        not in (
            data_dir / "format.json",
            data_dir / "summary-settings.json",
            data_dir / "voices.json",
        )
    ]


def _back_up(data_dir: Path, found: int) -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
    backup = data_dir / _BACKUPS / f"{stamp}-format-{found}"
    backup.mkdir(parents=True)
    for path in _details(data_dir):
        _copy(path, backup / path.relative_to(data_dir))
    return backup


def _restore(data_dir: Path, backup: Path) -> None:
    saved = [path for path in backup.rglob("*") if path.is_file()]
    for path in saved:
        _copy(path, data_dir / path.relative_to(backup))
    kept = {data_dir / path.relative_to(backup) for path in saved}
    for path in _details(data_dir):
        if path not in kept:
            path.unlink()


def _copy(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def _keep_only(backup: Path) -> None:
    for other in backup.parent.iterdir():
        if other != backup:
            shutil.rmtree(other, ignore_errors=True)
