"""To-dos from every meeting's summary, with what the user did to each.

A summary is replaced as a whole when it's regenerated, and the model words the
same to-do differently each time. So each meeting has its own file of to-dos,
and a new summary is matched against it: a to-do that was checked off or deleted
stays that way instead of coming back as new. Nothing is dropped from the file,
so everything can be restored."""

import re
import threading
import uuid
from datetime import UTC, date, datetime
from pathlib import Path

from pydantic import BaseModel

from app import library, storage
from app.config import TODOS_DIR
from app.due_dates import due_date
from app.models import (
    EditSectionRequest,
    People,
    PeopleSpeaker,
    SummaryResult,
    SummaryTodo,
    Todo,
    TodoStatus,
)
from app.summarization import edit_section, get_summary, set_dues, set_owners
from app.transcription import get_result

_lock = threading.Lock()

# Share of words two to-dos have in common, 0 to 1, to count as the same one.
# Too low hides a new to-do behind a finished one, which is worse than having to
# check something off twice.
_SAME_TODO = 0.7

_UNNAMED = re.compile(r"Speaker \d+")

# Long enough to tell who is speaking, unlike a "yeah".
_SAMPLE_SECONDS = 2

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


def set_owner(todo_id: str, owner: str | None) -> Todo | None:
    """Who the user says will do it. None if there is no such to-do."""
    owner = (owner or "").strip() or None
    with _lock:
        for path in TODOS_DIR.glob("*.json"):
            meeting = _load(path)
            if meeting is None or all(t.id != todo_id for t in meeting.todos):
                continue
            todo = next((t for t in _synced(path.stem) if t.id == todo_id), None)
            if todo is None:
                return None
            _choose(todo, owner)
            if todo.position is not None:
                set_owners(path.stem, {todo.position: owner})
            meeting = _load(path)
            if meeting is None:
                return None
            meeting.todos = [todo if t.id == todo_id else t for t in meeting.todos]
            _save(path, meeting)
            return todo
    return None


def set_due(todo_id: str, due: date | None) -> Todo | None:
    """The day the user says it is due. None if there is no such to-do."""
    said = due.isoformat() if due else None
    with _lock:
        for path in TODOS_DIR.glob("*.json"):
            meeting = _load(path)
            if meeting is None or all(t.id != todo_id for t in meeting.todos):
                continue
            todo = next((t for t in _synced(path.stem) if t.id == todo_id), None)
            if todo is None:
                return None
            todo.due, todo.due_date, todo.due_chosen = said, said, True
            if todo.position is not None:
                set_dues(path.stem, {todo.position: said})
            meeting = _load(path)
            if meeting is None:
                return None
            meeting.todos = [todo if t.id == todo_id else t for t in meeting.todos]
            _save(path, meeting)
            return todo
    return None


def rename_owner(recording_id: str, old_label: str, new_name: str) -> None:
    """Call after a speaker is renamed. A summary follows by itself, but not for
    the to-dos it no longer lists, or an owner picked after it went out of date."""
    with _lock:
        path = _path(recording_id)
        meeting = _load(path)
        if meeting is None:
            return
        owned = [
            t
            for t in meeting.todos
            if t.owner == old_label and (t.owner_chosen or t.position is None)
        ]
        if not owned:
            return
        for todo in owned:
            todo.owner = new_name
        _save(path, meeting)
        listed: dict[int, str | None] = {
            t.position: new_name for t in owned if t.position is not None
        }
        if listed:
            set_owners(recording_id, listed)


def people(recording_id: str) -> People:
    transcript = get_result(recording_id)
    lines: dict[str, list[tuple[float, str]]] = {}
    for segment in transcript.segments if transcript else []:
        if segment.speaker:
            lines.setdefault(segment.speaker, []).append(
                (segment.end - segment.start, segment.text)
            )
    speakers = [
        PeopleSpeaker(
            label=label,
            line=next(
                (text for seconds, text in said if seconds >= _SAMPLE_SECONDS),
                max(said)[1],
            ),
        )
        for label, said in lines.items()
    ]

    assignments = library.load_projects().assignments
    project = assignments.get(recording_id)
    meetings = [recording_id]
    if project is not None:
        meetings += [m for m, p in assignments.items() if p == project]
    names: set[str] = set()
    for meeting_id in set(meetings):
        saved = get_result(meeting_id)
        if saved:
            names.update(s.speaker for s in saved.segments if s.speaker)
        meeting = _load(_path(meeting_id))
        if meeting is not None:
            names.update(t.owner for t in meeting.todos if t.owner)
    return People(
        speakers=speakers,
        names=sorted(
            (n for n in names if n not in lines and not _UNNAMED.fullmatch(n)),
            key=str.lower,
        ),
    )


def _choose(todo: Todo, owner: str | None) -> None:
    todo.owner, todo.owner_chosen, todo.owner_heard = owner, True, None
    if owner and _UNNAMED.fullmatch(owner):
        transcript = get_result(todo.recording_id)
        segments = transcript.segments if transcript else []
        todo.owner_heard = next((s.start for s in segments if s.speaker == owner), None)


def _still_means_them(todo: Todo) -> bool:
    if not todo.owner or not _UNNAMED.fullmatch(todo.owner):
        return True
    transcript = get_result(todo.recording_id)
    return transcript is not None and any(
        s.speaker == todo.owner and s.start == todo.owner_heard
        for s in transcript.segments
    )


def edit_summary(recording_id: str, title: str, edit: EditSectionRequest) -> None:
    """Saves the user's changes to a section of a summary. To-dos keep what was
    done to them while they are reworded, added or removed around them."""
    todos = [(t, o) for t, o in _tidy(edit) if t.task]
    edit.section.todos = [t for t, _ in todos]
    with _lock:
        _synced(recording_id)
        summary = get_summary(recording_id)
        edit_section(recording_id, title, edit)
        if edit.section.kind != "todos" or summary is None:
            return
        path = _path(recording_id)
        meeting = _load(path)
        if meeting is None:
            return
        _move(recording_id, meeting, summary, title, edit, [o for _, o in todos])
        _save(path, meeting)


def _tidy(edit: EditSectionRequest) -> list[tuple[SummaryTodo, int | None]]:
    """Trims what the user typed and drops lines left blank."""
    section = edit.section
    section.text = section.text.strip()
    section.items = [item.strip() for item in section.items if item.strip()]
    origins = [*edit.todo_origins, *[None] * len(section.todos)]
    return [
        (
            SummaryTodo(
                task=todo.task.strip(),
                owner=(todo.owner or "").strip() or None,
                due=(todo.due or "").strip() or None,
            ),
            origin,
        )
        for todo, origin in zip(section.todos, origins)
    ]


def _move(
    recording_id: str,
    meeting: _MeetingTodos,
    before: SummaryResult,
    title: str,
    edit: EditSectionRequest,
    origins: list[int | None],
) -> None:
    """Gives each to-do its place in the edited summary. `before` is the summary
    the edit was made to."""
    # Positions count the to-dos of all sections, in the order they are shown.
    start = 0
    for section in before.sections:
        if section.title == title:
            break
        start += len(section.todos)
    old = edit.expected.todos if edit.expected else []
    change = len(edit.section.todos) - len(old)

    listed = {t.position: t for t in meeting.todos if t.position is not None}
    for position, todo in listed.items():
        if position >= start + len(old):
            todo.position = position + change
        elif position >= start:
            todo.position = None

    for offset, (new, origin) in enumerate(zip(edit.section.todos, origins)):
        known = listed.pop(start + origin, None) if origin is not None else None
        if known is None:
            known = Todo(
                id=uuid.uuid4().hex,
                recording_id=recording_id,
                task=new.task,
                by_user=True,
            )
            meeting.todos.append(known)
        elif (new.task, new.owner, new.due) != (known.task, known.owner, known.due):
            known.by_user = True
        if new.owner != known.owner:
            _choose(known, new.owner)
        if new.due != known.due:
            known.due_chosen = True
        known.task, known.due = new.task, new.due
        known.position = start + offset

    # What is left in the section was removed by the user.
    for position, todo in listed.items():
        if start <= position < start + len(old) and todo.status == TodoStatus.OPEN:
            todo.status, todo.changed_at = TodoStatus.DELETED, _now()


def meeting_todo_count(recording_id: str) -> int:
    """How many to-dos deleting this meeting's would take off the list."""
    with _lock:
        return sum(
            t.status in (TodoStatus.OPEN, TodoStatus.DONE)
            for t in _synced(recording_id)
        )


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
    before = meeting.model_dump()
    summary = get_summary(recording_id)
    if summary is not None:
        current = [todo for section in summary.sections for todo in section.todos]
        if meeting.summary_created_at != summary.created_at:
            _match_to_new_summary(recording_id, meeting, summary, current)
        # Also when the summary is the same one, for speakers renamed since.
        for todo in meeting.todos:
            if todo.position is not None:
                latest = current[todo.position]
                todo.task, todo.owner, todo.due = latest.task, latest.owner, latest.due
    _date(recording_id, meeting.todos)
    if meeting.model_dump() != before:
        _save(path, meeting)
    return meeting.todos


def _date(recording_id: str, todos: list[Todo]) -> None:
    meta = storage.load_meta(recording_id)
    if meta is None:
        return
    # Stored in UTC; the backend runs on the user's computer, so this is their day.
    day = datetime.fromisoformat(meta.created_at).astimezone().date()
    for todo in todos:
        found = due_date(todo.due, day)
        todo.due_date = found.isoformat() if found else None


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
        elif (
            known.position is None
            and was_listed
            and known.status == TodoStatus.OPEN
            and not known.by_user
        ):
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
    _keep_chosen_owners(recording_id, listed, current)
    _keep_chosen_dues(recording_id, listed, current)


def _keep_chosen_owners(
    recording_id: str, listed: list[Todo], current: list[SummaryTodo]
) -> None:
    """Writes the owners the user picked over those of a new summary."""
    owners = {}
    for position, todo in enumerate(listed):
        if not todo.owner_chosen:
            continue
        if not _still_means_them(todo):
            todo.owner_chosen = False
        elif current[position].owner != todo.owner:
            current[position].owner = owners[position] = todo.owner
    if owners:
        set_owners(recording_id, owners)


def _keep_chosen_dues(
    recording_id: str, listed: list[Todo], current: list[SummaryTodo]
) -> None:
    """Writes the dates the user set over those of a new summary."""
    dues = {}
    for position, todo in enumerate(listed):
        if todo.due_chosen and current[position].due != todo.due:
            current[position].due = dues[position] = todo.due
    if dues:
        set_dues(recording_id, dues)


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
