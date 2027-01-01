import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_summaries import ID, URL, summarize, write_transcript
from test_summaries import prompts as prompts  # noqa: PLC0414

from app import summarization, transcription
from app.models import TranscriptionStatus, TranscriptJob
from app.routers import summaries, transcripts

LINES = f"/api/recordings/{ID}/transcript/lines"


@pytest.fixture
def client(prompts):
    app = FastAPI()
    app.include_router(summaries.router)
    app.include_router(transcripts.router)
    return TestClient(app)


def line(index: int) -> dict:
    result = transcription.get_result(ID)
    assert result is not None
    return result.segments[index].model_dump()


def edit(client, index: int, **changes):
    return client.patch(f"{LINES}/{index}", json={"expected": line(index), **changes})


def owner(client) -> str | None:
    sections = {s["title"]: s for s in client.get(URL).json()["sections"]}
    return sections["To-dos"]["todos"][0]["owner"]


def test_words_and_speaker_of_one_line_can_be_corrected(client):
    other = line(1)

    assert edit(client, 0, text="  Corrected words.  ").status_code == 200
    response = edit(client, 0, speaker="Priya")

    assert response.json()["edited"] is True
    assert (line(0)["text"], line(0)["speaker"]) == ("Corrected words.", "Priya")
    assert line(1) == other
    assert (
        "Priya: Corrected words."
        in client.get(
            f"/api/recordings/{ID}/transcript/download", params={"format": "txt"}
        ).text
    )


def test_saving_a_line_unchanged_does_not_mark_anything(client):
    summarize(client)

    assert edit(client, 0, text=line(0)["text"]).json()["edited"] is False
    assert client.get(URL).json()["outdated"] is False


def test_a_line_that_changed_meanwhile_is_left_alone(client):
    seen = line(0)
    edit(client, 0, text="First correction.")

    stale = client.patch(f"{LINES}/0", json={"expected": seen, "text": "Second."})
    missing = client.patch(f"{LINES}/99", json={"expected": seen, "text": "Second."})

    assert (stale.status_code, missing.status_code) == (409, 409)
    assert line(0)["text"] == "First correction."


@pytest.mark.parametrize("changes", [{"text": " "}, {"speaker": ""}])
def test_blank_words_and_names_are_refused(client, changes):
    assert edit(client, 0, **changes).status_code == 422


def test_no_edits_while_the_transcript_is_being_made(client, monkeypatch):
    job = TranscriptJob(recording_id=ID, status=TranscriptionStatus.RUNNING)
    monkeypatch.setitem(transcription._jobs, ID, job)

    assert edit(client, 0, text="Too soon.").status_code == 409


@pytest.mark.parametrize("changes", [{"text": "New words."}, {"speaker": "Speaker 9"}])
def test_a_summary_keeps_renamed_speakers_after_a_correction(client, changes):
    summarize(client)
    transcription.rename_speaker(ID, "Speaker 2", "Priya")

    edit(client, 0, **changes)

    assert client.get(URL).json()["outdated"] is True
    assert owner(client) == "Priya"
    transcription.rename_speaker(ID, "Priya", "Priya Shah")
    assert owner(client) == "Priya Shah"


def test_a_correction_leaves_a_summary_of_an_older_transcript_alone(client):
    summarize(client)
    write_transcript("Something else entirely.", "By different people.")
    path = summarization._path(ID)
    before = path.read_bytes()

    edit(client, 0, text="Fixed.")

    assert path.read_bytes() == before
    assert client.get(URL).json()["outdated"] is True


def move(client, speaker: str, *indexes: int):
    lines = [{"index": i, "expected": line(i)} for i in indexes]
    return client.patch(LINES, json={"lines": lines, "speaker": speaker})


def test_several_lines_move_to_one_speaker(client):
    summarize(client)
    transcription.rename_speaker(ID, "Speaker 2", "Priya")

    response = move(client, "Sam", 0, 1)

    assert response.status_code == 200
    assert response.json()["edited"] is True
    assert (line(0)["speaker"], line(1)["speaker"]) == ("Sam", "Sam")
    assert client.get(URL).json()["outdated"] is True
    assert owner(client) == "Priya"


def test_no_line_moves_if_one_of_them_changed(client):
    first, second = line(0), line(1)
    edit(client, 1, text="Changed meanwhile.")

    response = client.patch(
        LINES,
        json={
            "lines": [
                {"index": 0, "expected": first},
                {"index": 1, "expected": second},
            ],
            "speaker": "Sam",
        },
    )

    assert response.status_code == 409
    assert line(0)["speaker"] == first["speaker"]


def test_a_misheard_word_is_replaced_everywhere(client):
    edit(client, 0, text="Ann said the annual plan. ann agreed.")
    edit(client, 1, text="Thanks, Ann's notes help.")
    url = f"/api/recordings/{ID}/transcript/words"

    res = client.patch(url, json={"find": " ann ", "replace": "Anne\\1"})

    assert res.status_code == 200
    assert line(0)["text"] == "Anne\\1 said the annual plan. Anne\\1 agreed."
    assert line(1)["text"] == "Thanks, Anne\\1's notes help."
    assert res.json()["edited"] is True
    assert client.patch(url, json={"find": "  ", "replace": "x"}).status_code == 422
