import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import search, storage, summarization, transcription
from app.models import (
    RecordingMeta,
    RecordingStatus,
    SummaryResult,
    SummarySection,
    SummaryTodo,
    TranscriptResult,
    TranscriptSegment,
)
from app.routers import search as search_router


@pytest.fixture(autouse=True)
def data(tmp_path, monkeypatch):
    for name in ("recordings", "transcripts", "summaries"):
        (tmp_path / name).mkdir()
    for module in (storage, search):
        monkeypatch.setattr(module, "RECORDINGS_DIR", tmp_path / "recordings")
    for module in (transcription, search):
        monkeypatch.setattr(module, "TRANSCRIPTS_DIR", tmp_path / "transcripts")
    for module in (summarization, search):
        monkeypatch.setattr(module, "SUMMARIES_DIR", tmp_path / "summaries")
    monkeypatch.setattr(search, "_cache", {})
    return tmp_path


def add_meeting(data, id_, name="Weekly sync", day=1, said=(), notes="", summary=()):
    storage.save_meta(
        RecordingMeta(
            id=id_,
            name=name,
            created_at=f"2026-12-{day:02d}T10:00:00+00:00",
            status=RecordingStatus.STOPPED,
        )
    )
    if said:
        lines = [line if isinstance(line, tuple) else (None, line) for line in said]
        result = TranscriptResult(
            recording_id=id_,
            segments=[
                TranscriptSegment(start=i * 5, end=i * 5 + 4, speaker=speaker, text=t)
                for i, (speaker, t) in enumerate(lines)
            ],
        )
        (data / "transcripts" / f"{id_}.json").write_text(result.model_dump_json())
    if notes:
        storage.save_note(id_, notes)
    if summary:
        result = SummaryResult(
            template_id="general",
            template_name="General",
            provider="local",
            model="m",
            created_at="2026-12-01T10:00:00+00:00",
            source_fingerprint="",
            trimmed=0,
            sections=list(summary),
        )
        (data / "summaries" / f"{id_}.json").write_text(result.model_dump_json())


def ids(query):
    return [m.recording_id for m in search.search(query)]


def marked(parts):
    return "".join(f"[{p.text}]" if p.match else p.text for p in parts)


def shown(query):
    [meeting] = search.search(query)
    return [marked(m.parts) for m in meeting.matches]


def test_finds_words_in_every_kind_of_text(data):
    add_meeting(data, "t", day=4, said=["Hello.", "The budget is tight."])
    add_meeting(data, "n", day=3, notes="ask about\n\nbudget cuts")
    todos = SummarySection(
        title="To-dos",
        kind="todos",
        todos=[SummaryTodo(task="Send the budget", owner="Priya", due="Friday")],
    )
    add_meeting(data, "s", day=2, summary=[todos])
    add_meeting(data, "title", name="Budget review", day=1)
    add_meeting(data, "none", day=5, said=["Nothing here."])

    results = {m.recording_id: m for m in search.search("budget")}

    assert list(results) == ["title", "t", "n", "s"]
    assert marked(results["title"].name) == "[Budget] review"
    [line] = results["t"].matches
    assert (line.source, line.line, line.start) == ("transcript", 1, 5)
    assert marked(line.parts) == "The [budget] is tight."
    assert marked(results["n"].matches[0].parts) == "[budget] cuts"
    assert results["s"].matches[0].section == "To-dos"
    assert marked(results["s"].matches[0].parts) == "Send the [budget] · Priya · Friday"


def test_ignores_case_and_accents_and_accepts_unfinished_words(data):
    add_meeting(data, "a", said=["🎯 Résumé at the CAFÉ"])
    assert shown("resu cafe") == ["🎯 [Résu]mé at the [CAFÉ]"]
    assert shown("RÉSUMÉ") == ["🎯 [Résumé] at the CAFÉ"]


def test_only_matches_from_the_start_of_a_word(data):
    add_meeting(data, "a", said=["Let's start."])
    assert ids("art") == []
    assert ids("star") == ["a"]


def test_finds_text_without_spaces_between_words(data):
    add_meeting(data, "a", said=["今天讨论预算"])
    assert shown("预算") == ["今天讨论[预算]"]


def test_punctuation_does_not_matter(data):
    add_meeting(data, "a", said=["A follow-up: don’t use (regex)."])
    assert ids("follow up") == ids("don't") == ids("(regex") == ["a"]
    assert ids("") == ids("  ?! ") == []


def test_every_word_must_be_in_the_meeting(data):
    add_meeting(data, "a", said=["The pricing page.", "Nothing.", "Launch in May."])
    assert shown("pricing launch") == ["The [pricing] page.", "[Launch] in May."]
    assert ids("pricing june") == []


def test_shows_only_lines_with_all_words_when_there_are_any(data):
    add_meeting(data, "a", said=["The page.", "The launch.", "Launch soon."])
    assert shown("soon launch") == ["[Launch] [soon]."]


def test_a_word_in_the_name_counts_for_the_whole_meeting(data):
    add_meeting(data, "a", name="Acme call", said=["Pricing first.", "Then lunch."])
    assert shown("acme pricing") == ["[Pricing] first."]


def test_words_together_rank_above_words_apart(data):
    add_meeting(data, "apart", day=9, said=["The pricing.", "The launch."])
    add_meeting(data, "old", day=1, said=["Pricing at launch."])
    add_meeting(data, "new", day=2, said=["Pricing at launch."])
    assert ids("pricing launch") == ["new", "old", "apart"]


def test_finds_named_speakers_but_not_numbered_ones(data):
    add_meeting(
        data, "a", said=[("Priya", "It ships today."), ("Speaker 2", "It ships?")]
    )
    assert shown("priya ships") == ["It [ships] today."]
    assert ids("speaker") == []


def test_finds_summaries_by_the_new_name_of_a_renamed_speaker(data):
    owned = SummarySection(title="Decisions", kind="list", items=["Speaker 1 ships it"])
    add_meeting(data, "a", said=[("Speaker 1", "Hello.")], summary=[owned])
    path = data / "summaries" / "a.json"
    summary = SummaryResult.model_validate_json(path.read_text())
    transcript = transcription.get_result("a")
    assert transcript is not None
    summary.source_fingerprint = summarization._fingerprint(transcript, "")
    summary.transcript_fingerprint = summary.source_fingerprint
    summary.source_speakers = ["Speaker 1"]
    path.write_text(summary.model_dump_json())
    assert ids("priya") == []

    transcription.rename_speaker("a", "Speaker 1", "Priya")

    assert shown("priya ships") == ["[Priya] [ships] it"]


def test_long_text_is_cut_around_the_match(data):
    add_meeting(data, "a", notes="word " * 200 + "budget " + "more " * 200)
    [text] = shown("budget")
    assert text.startswith("…word ") and text.endswith(" more…")
    assert " [budget] " in text and len(text) < 230


def test_counts_matches_beyond_those_returned(data):
    add_meeting(data, "a", said=["budget"] * (search.MAX_MATCHES + 5))
    [meeting] = search.search("budget")
    assert len(meeting.matches) == search.MAX_MATCHES
    assert meeting.total == search.MAX_MATCHES + 5


def test_notices_changed_and_deleted_meetings(data):
    add_meeting(data, "a", notes="budget")
    assert ids("budget") == ["a"]
    storage.save_note("a", "holiday")
    assert (ids("budget"), ids("holiday")) == ([], ["a"])
    storage.delete_recording("a")
    assert ids("holiday") == []
    assert search._cache == {}


def test_a_damaged_transcript_does_not_break_search(data):
    add_meeting(data, "bad", name="Budget", said=["x"])
    (data / "transcripts" / "bad.json").write_text('{"recording')
    add_meeting(data, "good", said=["budget"])
    assert ids("budget") == ["bad", "good"]


def test_api(data):
    add_meeting(data, "a", said=["budget"])
    app = FastAPI()
    app.include_router(search_router.router)
    response = TestClient(app).get("/api/search", params={"q": "budget"})
    assert response.json()[0]["recording_id"] == "a"


def test_filler_words_need_not_be_in_the_meeting(data):
    assert [t.word for t in search._terms("What did we decide?")] == ["decide"]
    # With nothing else to go by, they are searched for.
    assert [t.word for t in search._terms("the who")] == ["the", "who"]
