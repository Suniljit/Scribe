import pytest
from test_todos import write_summary

from app import library, summarization, todos, transcription
from app.models import TranscriptResult, TranscriptSegment
from app.routers import summaries, transcripts

from test_todos import client  # noqa: F401  # isort: skip


@pytest.fixture
def api(client, monkeypatch, tmp_path):  # noqa: F811
    client.app.include_router(summaries.router)
    client.app.include_router(transcripts.router)
    monkeypatch.setattr(library, "DATA_DIR", tmp_path)
    monkeypatch.setattr(transcripts.voice_memory, "rename", lambda *a: None)
    return client


def write_transcript(*speakers: str, meeting: str = "m1", start: float = 0) -> None:
    segments = [
        TranscriptSegment(
            start=start + i * 5, end=start + i * 5 + 3, text=f"I am {s}", speaker=s
        )
        for i, s in enumerate(speakers)
    ]
    result = TranscriptResult(recording_id=meeting, language="en", segments=segments)
    (transcription.TRANSCRIPTS_DIR / f"{meeting}.json").write_text(
        result.model_dump_json()
    )


def first(api) -> dict:
    return api.get("/api/todos").json()[0]


def choose(api, owner: str | None) -> None:
    res = api.patch(f"/api/todos/{first(api)['id']}/owner", json={"owner": owner})
    assert res.status_code == 200
    assert res.json()["owner"] == owner


def in_summary(meeting: str = "m1") -> str | None:
    summary = summarization.get_summary(meeting)
    assert summary is not None
    return summary.sections[1].todos[0].owner


def rename(api, old: str, new: str) -> None:
    body = {"old_label": old, "new_name": new}
    res = api.patch("/api/recordings/m1/transcript/speakers", json=body)
    assert res.status_code == 200


def test_a_chosen_owner_shows_in_the_summary_and_survives_a_new_one(api):
    write_transcript("Speaker 1", "Speaker 2")
    write_summary(("Send the budget", ""))
    choose(api, "Speaker 2")
    assert in_summary() == "Speaker 2"

    write_summary(("Send the budget", "Speaker 1"), version=2)
    assert first(api)["owner"] == "Speaker 2"
    assert in_summary() == "Speaker 2"


def test_nobody_can_be_chosen(api):
    write_summary("Send the budget")
    choose(api, None)
    write_summary("Send the budget", version=2)
    assert first(api)["owner"] is None
    assert in_summary() is None


def test_naming_the_speaker_renames_the_chosen_owner(api):
    write_transcript("Speaker 1", "Speaker 2")
    write_summary(("Send the budget", ""))
    choose(api, "Speaker 2")
    rename(api, "Speaker 2", "Priya")
    assert first(api)["owner"] == "Priya"
    assert in_summary() == "Priya"


def test_a_speaker_number_is_not_kept_after_transcribing_again(api):
    write_transcript("Speaker 1", "Speaker 2")
    write_summary(("Send the budget", ""))
    choose(api, "Speaker 2")

    write_transcript("Speaker 2", "Speaker 1", start=1)
    write_summary(("Send the budget", "Speaker 1"), version=2)
    assert first(api)["owner"] == "Speaker 1"


def test_a_todo_the_summary_dropped_can_still_be_given_an_owner(api):
    write_transcript("Speaker 1")
    write_summary(("Send the budget", ""))
    choose(api, "Speaker 1")
    write_summary(("Book a room", ""), version=2)
    dropped = next(t for t in todos.list_todos() if t.task == "Send the budget")
    rename(api, "Speaker 1", "Sam")
    owners = {t.task: t.owner for t in todos.list_todos()}
    assert owners["Send the budget"] == "Sam"
    res = api.patch(f"/api/todos/{dropped.id}/owner", json={"owner": " Ana "})
    assert res.json()["owner"] == "Ana"


def test_people_are_this_meetings_speakers_and_the_projects_names(api):
    write_transcript("Speaker 1", "Priya")
    write_transcript("Speaker 1", "Tom", meeting="m2")
    write_transcript("Zed", meeting="other")
    write_summary(("Call the bank", "Ana"), meeting="m2")
    api.get("/api/todos")
    library.save_projects(
        library.Projects(assignments={"m1": "p", "m2": "p", "other": "q"})
    )
    body = api.get("/api/todos/people/m1").json()
    assert [s["label"] for s in body["speakers"]] == ["Speaker 1", "Priya"]
    assert body["names"] == ["Ana", "Tom"]


def test_an_unknown_todo_is_refused(api):
    res = api.patch("/api/todos/nope/owner", json={"owner": "Sam"})
    assert res.status_code == 404
