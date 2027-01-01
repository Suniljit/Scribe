"""Projects, which meetings are in them, and the page's options.

The page used to keep these in the browser's own storage, so each browser and
the app had a separate set, and a copy of the data folder didn't include them."""

import logging
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.config import DATA_DIR
from app.storage import replace_text

_log = logging.getLogger(__name__)
_lock = threading.Lock()

T = TypeVar("T", bound=BaseModel)


class Project(BaseModel):
    # Fields from a newer version survive being saved by this one.
    model_config = ConfigDict(extra="allow")

    id: str
    name: str
    description: str = ""
    createdAt: str
    # The template automatic summaries use for its meetings, if not the usual one.
    templateId: str | None = Field(default=None, exclude_if=lambda v: v is None)


class Projects(BaseModel):
    projects: list[Project] = []
    # Meeting id to project id. A meeting without a project isn't listed.
    assignments: dict[str, str] = {}


class Preferences(BaseModel):
    """What the user changed. The page knows the options and their defaults."""

    values: dict[str, Any] = {}


class Vocabulary(BaseModel):
    """Names, acronyms and product terms, spelled as transcripts should have them."""

    terms: list[str] = []


def load_file(name: str, model: type[T]) -> T:
    path = DATA_DIR / name
    if not path.exists():
        return model()
    try:
        return model.model_validate_json(path.read_text(encoding="utf-8"))
    except (ValidationError, UnicodeDecodeError):
        _set_aside(path)
        return model()


def _set_aside(path: Path) -> None:
    # Kept, because the next save would otherwise overwrite it.
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    path.replace(path.with_name(f"{path.stem}.unreadable-{stamp}"))
    _log.error("Couldn't read %s, so it was renamed", path)


def save_file(name: str, value: BaseModel) -> None:
    replace_text(DATA_DIR / name, value.model_dump_json(indent=2))


def load_projects() -> Projects:
    with _lock:
        return load_file("projects.json", Projects)


def save_projects(projects: Projects) -> None:
    with _lock:
        save_file("projects.json", projects)


def add_projects(other: Projects, meetings: set[str]) -> None:
    """Adds projects from a backup, and puts its new `meetings` in theirs. A
    project made separately on both Macs is matched by name."""
    with _lock:
        saved = load_file("projects.json", Projects)
        ids = {p.id for p in saved.projects}
        names = {p.name.casefold(): p.id for p in saved.projects}
        renamed: dict[str, str] = {}
        for project in other.projects:
            if project.id in ids:
                continue
            if same := names.get(project.name.casefold()):
                renamed[project.id] = same
            else:
                saved.projects.append(project)
        for meeting, project in other.assignments.items():
            if meeting in meetings:
                saved.assignments[meeting] = renamed.get(project, project)
        save_file("projects.json", saved)


def add_preferences(other: dict[str, Any]) -> None:
    """Takes the options from a backup that weren't changed here."""
    with _lock:
        values = other | load_file("preferences.json", Preferences).values
        save_file("preferences.json", Preferences(values=values))


def project_template(meeting_id: str) -> str | None:
    saved = load_projects()
    project_id = saved.assignments.get(meeting_id)
    return next((p.templateId for p in saved.projects if p.id == project_id), None)


def load_preferences() -> dict[str, Any]:
    with _lock:
        return load_file("preferences.json", Preferences).values


def update_preferences(changes: dict[str, Any]) -> None:
    with _lock:
        values = load_file("preferences.json", Preferences).values | changes
        save_file("preferences.json", Preferences(values=values))


def load_vocabulary() -> list[str]:
    with _lock:
        return load_file("vocabulary.json", Vocabulary).terms


def save_vocabulary(terms: list[str]) -> list[str]:
    """Trims the terms and drops blanks and repeats, keeping the first spelling."""
    unique: dict[str, str] = {}
    for term in terms:
        term = " ".join(term.split())
        if term:
            unique.setdefault(term.lower(), term)
    value = Vocabulary(terms=list(unique.values()))
    with _lock:
        save_file("vocabulary.json", value)
    return value.terms
