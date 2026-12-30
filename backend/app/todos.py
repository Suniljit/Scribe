"""To-dos from every meeting's summary, with what the user did to each.

A summary is replaced as a whole when it's regenerated, and the model words the
same to-do differently each time. So each meeting has its own file of to-dos,
and a new summary is matched against it: a to-do that was checked off or deleted
stays that way instead of coming back as new. Nothing is dropped from the file,
so everything can be restored."""

import re
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

from app import storage
from app.config import TODOS_DIR
from app.models import SummaryResult, SummaryTodo, Todo, TodoStatus
from app.summarization import get_summary

_lock = threading.Lock()

# Share of words two to-dos have in common, 0 to 1, to count as the same one.
# Too low hides a new to-do behind a finished one, which is worse than having to
# check something off twice.
_SAME_TODO = 0.7

_FILLER_WORDS = frozenset(
    {"a", "an", "and", "at", "by", "for", "from", "in", "into", "it", "its"}
    | {"of", "on", "that", "the", "their", "them", "they", "this", "to", "up"}
    | {"will", "with"}
)


class _MeetingTodos(BaseModel):
    # The summary that `position` refers to.
    summary_created_at: str | None = None
    todos: list[Todo] = []


def _path(recording_id: str) -> Path:
    return TODOS_DIR / f"{recording_id}.json"


def _load(path: Path) -> _MeetingTodos | None:
    """None if the file is damaged. It must not be saved over then."""
    if not path.exists():
        return _MeetingTodos()
    return storage.read_model(path, _MeetingTodos)


def _save(path: Path, meeting: _MeetingTodos) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(meeting.model_dump_json(indent=2), encoding="utf-8")
    tmp.replace(path)


def list_todos() -> list[Todo]:
    """To-dos of all meetings and all statuses, newest meeting first."""
    with _lock:
        return [t for meta in storage.list_meta() for t in _synced(meta.id)]


def set_status(ids: list[str], status: TodoStatus) -> list[Todo]:
    """Returns the to-dos that were found."""
    wanted = set(ids)
    found = []
    with _lock:
        for path in TODOS_DIR.glob("*.json"):
            meeting = _load(path)
            if meeting is None:
                continue
            matches = [t for t in meeting.todos if t.id in wanted]
            for todo in matches:
                if todo.status != status:
                    todo.status = status
                    todo.changed_at = _now()
            if matches:
                _save(path, meeting)
                found += matches
    return found


def delete_todos(recording_id: str) -> None:
    with _lock:
        _path(recording_id).unlink(missing_ok=True)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _synced(recording_id: str) -> list[Todo]:
    path = _path(recording_id)
    meeting = _load(path)
    if meeting is None:
        return []
    summary = get_summary(recording_id)
    if summary is None:
        return meeting.todos

    before = meeting.model_dump()
    current = [todo for section in summary.sections for todo in section.todos]
    if meeting.summary_created_at != summary.created_at:
        _match_to_new_summary(recording_id, meeting, summary, current)
    # Also when the summary is the same one, for speakers renamed since.
    for todo in meeting.todos:
        if todo.position is not None:
            latest = current[todo.position]
            todo.task, todo.owner, todo.due = latest.task, latest.owner, latest.due
    if meeting.model_dump() != before:
        _save(path, meeting)
    return meeting.todos


def _match_to_new_summary(
    recording_id: str,
    meeting: _MeetingTodos,
    summary: SummaryResult,
    current: list[SummaryTodo],
) -> None:
    pairs = []
    for known in meeting.todos:
        for position, new in enumerate(current):
            score = _similarity(known.task, new.task)
            if score >= _SAME_TODO:
                rank = (
                    score,
                    known.owner == new.owner,
                    known.position is not None,
                    known.status != TodoStatus.REPLACED,
                )
                pairs.append((rank, known, position))
    pairs.sort(key=lambda pair: pair[0], reverse=True)

    positions: dict[str, int] = {}
    for _, known, position in pairs:
        if known.id not in positions and position not in positions.values():
            positions[known.id] = position

    for known in meeting.todos:
        was_listed = known.position is not None
        known.position = positions.get(known.id)
        if known.position is not None and known.status == TodoStatus.REPLACED:
            known.status, known.changed_at = TodoStatus.OPEN, _now()
        # One the user restored from an older summary isn't replaced again.
        elif known.position is None and was_listed and known.status == TodoStatus.OPEN:
            known.status, known.changed_at = TodoStatus.REPLACED, _now()

    known_todos = {t.position: t for t in meeting.todos if t.position is not None}
    listed = [
        known_todos.get(position)
        or Todo(
            id=uuid.uuid4().hex,
            recording_id=recording_id,
            task=new.task,
            position=position,
        )
        for position, new in enumerate(current)
    ]
    meeting.todos = listed + [t for t in meeting.todos if t.position is None]
    meeting.summary_created_at = summary.created_at


def _similarity(a: str, b: str) -> float:
    words_a, words_b = _words(a), _words(b)
    if not words_a or not words_b:
        return float(a.strip().lower() == b.strip().lower())
    numbers_a, numbers_b = _with_digits(words_a), _with_digits(words_b)
    # "Send the Q3 figures" and "Send the Q4 figures" are different work.
    if numbers_a and numbers_b and not numbers_a & numbers_b:
        return 0.0
    return 2 * len(words_a & words_b) / (len(words_a) + len(words_b))


def _words(text: str) -> set[str]:
    words = set(re.findall(r"\w+", text.lower())) - _FILLER_WORDS
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words}


def _with_digits(words: set[str]) -> set[str]:
    return {w for w in words if any(c.isdigit() for c in w)}
