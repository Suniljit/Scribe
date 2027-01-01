from io import BytesIO

import pytest
from docx import Document
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import storage, summarization, transcription
from app.exports import to_srt, to_vtt
from app.models import (
    RecordingMeta,
    RecordingStatus,
    SummaryResult,
    SummarySection,
    SummaryTodo,
    TranscriptResult,
    TranscriptSegment,
)
from app.routers import summaries, transcripts

ID = "abc123"
TRANSCRIPT = TranscriptResult(
    recording_id=ID,
    segments=[
        TranscriptSegment(start=0, end=1.5, speaker="Speaker 1", text="Um, hello there"),
        TranscriptSegment(start=3661.25, end=3662, text="Größe 会議"),
    ],
)
SUMMARY = SummaryResult(
    template_id="general",
    template_name="General",
    provider="local",
    model="m",
    created_at="2026-12-30T10:00:00+00:00",
    source_fingerprint="",
    trimmed=0,
    sections=[
        SummarySection(title="Overview", kind="text", text="They met."),
        SummarySection(title="Decisions", kind="list", always_show=True),
        SummarySection(title="Risks", kind="list"),
        SummarySection(
            title="To-dos",
            kind="todos",
            todos=[
                SummaryTodo(task="Email partners", owner="Ana", due="Friday"),
                SummaryTodo(task="Book a room"),
            ],
        ),
    ],
)


@pytest.fixture
def client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setattr(storage, "RECORDINGS_DIR", tmp_path)
    monkeypatch.setattr(transcription, "TRANSCRIPTS_DIR", tmp_path / "t")
    monkeypatch.setattr(summarization, "SUMMARIES_DIR", tmp_path / "s")
    (tmp_path / "t").mkdir()
    (tmp_path / "s").mkdir()
    storage.save_meta(
        RecordingMeta(
            id=ID,
            name="Planning",
            created_at="2026-12-15T12:00:00+00:00",
            status=RecordingStatus.STOPPED,
        )
    )
    (tmp_path / "t" / f"{ID}.json").write_text(TRANSCRIPT.model_dump_json())
    (tmp_path / "s" / f"{ID}.json").write_text(SUMMARY.model_dump_json())
    app = FastAPI()
    app.include_router(transcripts.router)
    app.include_router(summaries.router)
    return TestClient(app)


def download(client: TestClient, kind: str, fmt: str) -> bytes:
    response = client.get(f"/api/recordings/{ID}/{kind}/download?format={fmt}")
    assert response.status_code == 200
    return response.content


def docx_lines(content: bytes) -> list[str]:
    return [p.text for p in Document(BytesIO(content)).paragraphs]


def test_subtitles():
    assert to_vtt(TRANSCRIPT) == (
        "WEBVTT\n\n"
        "00:00:00.000 --> 00:00:01.500\nSpeaker 1: Um, hello there\n\n"
        "01:01:01.250 --> 01:01:02.000\nGröße 会議\n"
    )
    assert to_srt(TRANSCRIPT) == (
        "1\n00:00:00,000 --> 00:00:01,500\nSpeaker 1: Um, hello there\n\n"
        "2\n01:01:01,250 --> 01:01:02,000\nGröße 会議\n"
    )


def test_transcript_text_keeps_every_word(client):
    lines = download(client, "transcript", "txt").decode().splitlines()
    assert lines[0] == "Planning"
    assert "15 December 2026" in lines[1]
    assert lines[3:] == [
        "[00:00:00] Speaker 1: Um, hello there",
        "[01:01:01] Unknown speaker: Größe 会議",
    ]


def test_transcript_docx(client):
    lines = docx_lines(download(client, "transcript", "docx"))
    assert lines[0] == "Planning"
    assert lines[2:] == [
        "Speaker 1  00:00:00\nUm, hello there",
        "Unknown speaker  01:01:01\nGröße 会議",
    ]


def test_summary_markdown(client):
    text = download(client, "summary", "md").decode()
    assert text.startswith("# Planning\n\n15 December 2026")
    assert text.endswith(
        "## Overview\nThey met.\n\n"
        "## Decisions\nNone recorded\n\n"
        "## To-dos\n- [ ] Email partners (Ana, due Fri 18 December 2026)\n- [ ] Book a room\n"
    )


def test_summary_text_and_docx(client):
    text = download(client, "summary", "txt").decode()
    assert "TO-DOS\n- Email partners (Ana, due Fri 18 December 2026)\n- Book a room" in text
    assert "#" not in text
    assert docx_lines(download(client, "summary", "docx"))[2:] == [
        "Overview",
        "They met.",
        "Decisions",
        "None recorded",
        "To-dos",
        "Email partners (Ana, due Fri 18 December 2026)",
        "Book a room",
    ]


def test_docx_survives_odd_names(client):
    meta = storage.load_meta(ID)
    assert meta is not None
    storage.save_meta(meta.model_copy(update={"name": "A\x0b" + "b" * 300}))
    lines = docx_lines(download(client, "summary", "docx"))
    assert lines[0] == "A" + "b" * 300


def test_missing_and_unknown(client):
    url = "/api/recordings/nope/{}/download?format=txt"
    assert client.get(url.format("transcript")).status_code == 404
    assert client.get(url.format("summary")).status_code == 404
    bad = client.get(f"/api/recordings/{ID}/transcript/download?format=pdf")
    assert bad.status_code == 422


def test_my_notes_are_added_when_asked_for(client):
    storage.save_note(ID, "Ask Ana about budget\n")

    assert b"My notes" not in download(client, "summary", "md")
    url = f"/api/recordings/{ID}/summary/download?notes=true&format="
    assert client.get(url + "md").text.endswith(
        "\n\n## My notes\nAsk Ana about budget\n"
    )
    assert "MY NOTES\nAsk Ana about budget" in client.get(url + "txt").text
    assert docx_lines(client.get(url + "docx").content)[-2:] == [
        "My notes",
        "Ask Ana about budget",
    ]
