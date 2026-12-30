from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from app import audio_files, library, storage, updates
from app.config import DATA_DIR

router = APIRouter(prefix="/api", tags=["library"])


class Library(library.Projects):
    preferences: dict[str, Any]


class AppInfo(BaseModel):
    # None when running from the repo.
    version: str | None
    data_dir: str
    # Meetings whose details can't be read, which are left out of the list.
    unreadable_recordings: list[str]


@router.get("/library", response_model=Library)
def get_library() -> Library:
    projects = library.load_projects()
    return Library(
        projects=projects.projects,
        assignments=projects.assignments,
        preferences=library.load_preferences(),
    )


@router.put("/library/projects", response_model=library.Projects)
def put_projects(projects: library.Projects) -> library.Projects:
    library.save_projects(projects)
    return projects


@router.patch("/library/preferences")
def patch_preferences(changes: dict[str, Any]) -> dict[str, Any]:
    library.update_preferences(changes)
    if audio_files.RETENTION_PREFERENCE in changes:
        audio_files.check_now()
    return library.load_preferences()


@router.get("/vocabulary", response_model=library.Vocabulary)
def get_vocabulary() -> library.Vocabulary:
    return library.Vocabulary(terms=library.load_vocabulary())


@router.put("/vocabulary", response_model=library.Vocabulary)
def put_vocabulary(vocabulary: library.Vocabulary) -> library.Vocabulary:
    return library.Vocabulary(terms=library.save_vocabulary(vocabulary.terms))


@router.get("/app", response_model=AppInfo)
def app_info() -> AppInfo:
    return AppInfo(
        version=updates.VERSION,
        data_dir=str(DATA_DIR),
        unreadable_recordings=storage.unreadable_ids(),
    )


@router.get("/app/update", response_model=updates.Update | None)
def available_update() -> updates.Update | None:
    return updates.find_update()
