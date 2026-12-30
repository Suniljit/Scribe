import json

import pytest
from test_summaries import ANSWER, ID, URL, summarize, write_transcript
from test_summaries import client as client  # noqa: PLC0414
from test_summaries import prompts as prompts  # noqa: PLC0414

from app import storage, summarization, transcription
from app.speaker_names import find_renames, rename_in_text


def owner(client) -> str | None:
    sections = {s["title"]: s for s in client.get(URL).json()["sections"]}
    return sections["To-dos"]["todos"][0]["owner"]


def rename(old: str, new: str) -> None:
    assert transcription.rename_speaker(ID, old, new) is not None


def test_a_rename_reaches_every_section_without_regenerating(
    client, prompts, monkeypatch
):
    answer = ANSWER | {
        "overview": "Speaker 2 will email partners.",
        "key_points": ["Speaker 1 asked Speaker 2 about dates"],
        "todos": [{"task": "Send Speaker 2 the list", "owner": "Speaker 2", "due": ""}],
    }
    monkeypatch.setattr(summarization, "generate_json", lambda *args: answer)
    summarize(client)
    rename("Speaker 2", "Priya")

    summary = client.get(URL).json()
    sections = {s["title"]: s for s in summary["sections"]}
    assert summary["outdated"] is False
    assert sections["Summary"]["text"] == "Priya will email partners."
    assert sections["Key points"]["items"] == ["Speaker 1 asked Priya about dates"]
    todo = sections["To-dos"]["todos"][0]
    assert (todo["task"], todo["owner"]) == ("Send Priya the list", "Priya")
    exported = client.get(f"{URL}/download", params={"format": "md"}).text
    assert "Priya" in exported
    assert "Speaker 2" not in exported


def test_names_can_be_corrected_merged_and_undone(client):
    summarize(client)
    for old, new in (
        ("Speaker 2", "Pria"),
        ("Pria", "Priya"),
        ("Speaker 1", "Priya"),
        ("Priya", "Speaker 2"),
    ):
        rename(old, new)
        assert owner(client) == new
        assert client.get(URL).json()["outdated"] is False


def test_a_rename_while_the_summary_is_being_written_is_kept(client, monkeypatch):
    def rename_meanwhile(*args):
        rename("Speaker 2", "Priya")
        return ANSWER

    monkeypatch.setattr(summarization, "generate_json", rename_meanwhile)

    assert summarize(client)["outdated"] is False
    assert owner(client) == "Priya"


def test_changed_notes_do_not_stop_a_rename(client):
    summarize(client)
    storage.save_note(ID, "One more thing")
    rename("Speaker 2", "Priya")

    assert owner(client) == "Priya"
    assert client.get(URL).json()["outdated"] is True


def test_names_from_a_new_transcript_stay_out_of_an_old_summary(client):
    summarize(client)
    write_transcript("Something else entirely.", "By different people.")
    rename("Speaker 2", "Tom")

    assert owner(client) == "Speaker 2"
    assert client.get(URL).json()["outdated"] is True


@pytest.mark.parametrize("renamed_first", [False, True])
def test_summaries_from_before_speakers_were_stored(client, renamed_first):
    if renamed_first:
        rename("Speaker 1", "Tom")
    summarize(client)
    path = summarization._path(ID)
    saved = json.loads(path.read_text())
    del saved["source_speakers"], saved["transcript_fingerprint"]
    path.write_text(json.dumps(saved))
    assert client.get(URL).json()["outdated"] is False

    if not renamed_first:
        rename("Speaker 2", "Priya")
        assert owner(client) == "Priya"
        assert client.get(URL).json()["outdated"] is False


def test_only_a_consistent_relabelling_counts_as_a_rename(prompts):
    write_transcript("a", "b", "c")
    transcript = transcription.get_result(ID)
    assert transcript is not None
    lines = transcript.segments  # Speakers 1, 2, 1

    assert find_renames(["A", "B", "A"], lines) == {"A": "Speaker 1", "B": "Speaker 2"}
    assert find_renames(["A", "A", "A"], lines) is None
    assert find_renames([None, None, None], lines) is None
    assert find_renames(["A", "B"], lines) is None


@pytest.mark.parametrize(
    ("text", "renames", "expected"),
    [
        ("Speaker 1 and Speaker 10", {"Speaker 1": "Ana"}, "Ana and Speaker 10"),
        ("Speaker 1's plan, per speaker 1", {"Speaker 1": "Ana"}, "Ana's plan, per Ana"),
        (
            "Speakers 1, 2 and 3 agreed",
            {"Speaker 2": "Ana"},
            "Speaker 1, Ana and Speaker 3 agreed",
        ),
        ("Speakers 1 and 3 agreed", {"Speaker 2": "Ana"}, "Speakers 1 and 3 agreed"),
        ("Ana met Bo", {"Ana": "Bo", "Bo": "Ana"}, "Bo met Ana"),
        ("Ana Li met Ana", {"Ana": "Ana Li"}, "Ana Li met Ana Li"),
        ("Ana (Speaker 2) agreed", {"Speaker 2": "Ana"}, "Ana agreed"),
        ("Will says Mark will", {"Will": "Bill"}, "Bill says Mark will"),
        ("Speaker 1", {"Speaker 1": r"A\1"}, r"A\1"),
    ],
)
def test_rename_in_text(text, renames, expected):
    assert rename_in_text(text, renames) == expected
