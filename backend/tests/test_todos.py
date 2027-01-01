import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import storage, summarization, todos, transcription
from app.models import (
    RecordingMeta,
    RecordingStatus,
    SummaryResult,
    SummarySection,
    SummaryTodo,
)
from app.routers import recordings
from app.routers import todos as todos_router


@pytest.fixture
def client(tmp_path, monkeypatch):
    for module, name in (
        (storage, "RECORDINGS_DIR"),
        (transcription, "TRANSCRIPTS_DIR"),
        (summarization, "SUMMARIES_DIR"),
        (todos, "TODOS_DIR"),
    ):
        path = tmp_path / name.lower()
        path.mkdir()
        monkeypatch.setattr(module, name, path)
    monkeypatch.setattr(summarization, "_jobs", {})
    app = FastAPI()
    app.include_router(recordings.router)
    app.include_router(todos_router.router)
    return TestClient(app)


def write_summary(
    *tasks: str | tuple[str, str], version: int = 1, meeting: str = "m1"
) -> None:
    storage.save_meta(
        RecordingMeta(
            id=meeting,
            name=meeting,
            created_at="2026-01-01",
            status=RecordingStatus.STOPPED,
        )
    )
    pairs = [(t, "Speaker 1") if isinstance(t, str) else t for t in tasks]
    summary = SummaryResult(
        template_id="general",
        template_name="General",
        provider="local",
        model="m",
        created_at=f"v{version}",
        source_fingerprint="",
        trimmed=0,
        sections=[
            SummarySection(title="Decisions", kind="list", items=["x"]),
            SummarySection(
                title="To-dos",
                kind="todos",
                todos=[SummaryTodo(task=t, owner=o) for t, o in pairs],
            ),
        ],
    )
    path = summarization.SUMMARIES_DIR / f"{meeting}.json"
    path.write_text(summary.model_dump_json())


def listed(client) -> dict[str, str]:
    return {t["task"]: t["status"] for t in client.get("/api/todos").json()}


def mark(client, status: str, *tasks: str) -> None:
    ids = [t["id"] for t in client.get("/api/todos").json() if t["task"] in tasks]
    assert len(ids) == len(tasks)
    res = client.patch("/api/todos", json={"ids": ids, "status": status})
    assert res.status_code == 200
    assert {t["status"] for t in res.json()} == {status}


def test_several_todos_across_meetings_change_together_and_can_be_restored(client):
    write_summary("Email partners", "Book a room")
    write_summary("Send slides", meeting="m2")
    mark(client, "done", "Email partners", "Send slides")
    assert listed(client) == {
        "Email partners": "done",
        "Send slides": "done",
        "Book a room": "open",
    }

    mark(client, "open", "Email partners", "Send slides")
    assert set(listed(client).values()) == {"open"}


def test_handled_todos_stay_handled_when_the_summary_is_regenerated(client):
    write_summary("Email the partners about the launch date", "Book a room", "Hire")
    mark(client, "done", "Email the partners about the launch date")
    mark(client, "deleted", "Book a room")

    write_summary(
        "Book the room", "Call legal", "Email partners the launch date", version=2
    )
    assert listed(client) == {
        "Book the room": "deleted",
        "Call legal": "open",
        "Email partners the launch date": "done",
        "Hire": "replaced",
    }


def test_a_todo_restored_from_an_older_summary_stays(client):
    write_summary("Hire a designer")
    listed(client)
    write_summary("Call legal", version=2)
    mark(client, "open", "Hire a designer")
    write_summary("Fix the build", version=3)

    assert listed(client) == {
        "Hire a designer": "open",
        "Call legal": "replaced",
        "Fix the build": "open",
    }


def test_a_replaced_todo_reopens_when_a_later_summary_lists_it_again(client):
    write_summary("Hire a designer")
    listed(client)
    write_summary(version=2)
    assert listed(client) == {"Hire a designer": "replaced"}
    write_summary("Hire a designer", version=3)
    assert listed(client) == {"Hire a designer": "open"}


def test_the_same_task_for_two_people_stays_two_todos(client):
    write_summary(("Review the draft", "Priya"), ("Review the draft", "Tom"))
    tom = next(t for t in client.get("/api/todos").json() if t["owner"] == "Tom")
    client.patch("/api/todos", json={"ids": [tom["id"]], "status": "done"})
    write_summary(("Review the draft", "Tom"), ("Review the draft", "Priya"), version=2)

    after = {t["owner"]: t["status"] for t in client.get("/api/todos").json()}
    assert after == {"Tom": "done", "Priya": "open"}


def test_a_renamed_owner_is_shown_and_keeps_its_state(client):
    write_summary(("Email partners", "Speaker 2"))
    mark(client, "done", "Email partners")
    write_summary(("Email partners", "Priya"))  # Same summary, new names.

    [todo] = client.get("/api/todos").json()
    assert (todo["owner"], todo["status"]) == ("Priya", "done")


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        ("Write the report", "Write the incident report", True),
        ("Send the Q3 figures to finance", "Send the Q4 figures to finance", False),
        ("Email partners", "Email the client", False),
        ("Book a room by 31 March", "Book a room", False),
    ],
)
def test_which_wordings_count_as_the_same_todo(a, b, same):
    assert (todos._similarity(a, b) >= todos._SAME_TODO) is same


def test_deleting_a_meeting_deletes_its_todos(client):
    write_summary("Email partners")
    mark(client, "done", "Email partners")
    client.delete("/api/recordings/m1")

    assert listed(client) == {}
    assert list(todos.TODOS_DIR.iterdir()) == []


def test_unknown_ids_and_statuses_are_refused(client):
    url = "/api/todos"
    assert client.patch(url, json={"ids": ["x"], "status": "done"}).status_code == 404
    assert client.patch(url, json={"ids": [], "status": "done"}).status_code == 422
    bad = {"ids": ["x"], "status": "replaced"}
    assert client.patch(url, json=bad).status_code == 422


def test_a_due_date_the_user_sets_survives_a_new_summary(client):
    write_summary("Email partners")
    todo = client.get("/api/todos").json()[0]
    assert todo["due_date"] is None

    res = client.patch(f"/api/todos/{todo['id']}/due", json={"due": "2026-02-03"})
    assert res.json()["due_date"] == "2026-02-03"

    write_summary("Email partners", version=2)
    [after] = client.get("/api/todos").json()
    assert (after["due"], after["due_date"]) == ("2026-02-03", "2026-02-03")

    client.patch(f"/api/todos/{todo['id']}/due", json={"due": None})
    assert client.get("/api/todos").json()[0]["due_date"] is None


def test_the_day_is_worked_out_from_the_meeting(client):
    write_summary("Email partners")
    path = summarization.SUMMARIES_DIR / "m1.json"
    summary = SummaryResult.model_validate_json(path.read_text())
    summary.sections[1].todos[0].due = "tomorrow"
    path.write_text(summary.model_dump_json())

    assert client.get("/api/todos").json()[0]["due_date"] == "2026-01-02"


def test_a_due_date_must_be_a_date(client):
    assert client.patch("/api/todos/x/due", json={"due": "Friday"}).status_code == 422
    assert client.patch("/api/todos/x/due", json={"due": None}).status_code == 404
