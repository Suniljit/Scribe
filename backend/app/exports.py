"""Turns transcripts and summaries into files to download."""

import re
from collections.abc import Callable
from datetime import datetime
from io import BytesIO
from typing import Literal

from docx import Document
from docx.document import Document as DocxDocument
from docx.shared import RGBColor

from app.due_dates import due_date
from app.models import (
    RecordingMeta,
    SummaryResult,
    SummarySection,
    SummaryTodo,
    TranscriptResult,
)

TranscriptFormat = Literal["txt", "docx", "srt", "vtt"]
SummaryFormat = Literal["docx", "md", "txt"]

MEDIA_TYPES: dict[TranscriptFormat | SummaryFormat, str] = {
    "txt": "text/plain; charset=utf-8",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "srt": "application/x-subrip; charset=utf-8",
    "vtt": "text/vtt; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
}

# Word files are XML, which can't hold these at all.
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")

_GREY = RGBColor(0x6B, 0x72, 0x80)


def export_transcript(
    meta: RecordingMeta, transcript: TranscriptResult, fmt: TranscriptFormat
) -> bytes:
    if fmt == "docx":
        return _transcript_docx(meta, transcript)
    if fmt == "txt":
        text = _transcript_text(meta, transcript)
    elif fmt == "srt":
        text = to_srt(transcript)
    else:
        text = to_vtt(transcript)
    return text.encode()


def export_summary(
    meta: RecordingMeta, summary: SummaryResult, fmt: SummaryFormat, note: str = ""
) -> bytes:
    """`note` is the user's own notes, added after the summary."""
    note = note.strip()
    if fmt == "docx":
        return _summary_docx(meta, summary, note)
    if fmt == "md":
        title = f"# {meta.name}"
        heading: Callable[[str], str] = "## {}".format
        marker = "- [ ] "
    else:
        title, heading, marker = meta.name, str.upper, "- "
    text = _summary_text(title, meta, summary, heading, marker)
    if note:
        text += "\n" + "\n".join([heading("My notes"), note]) + "\n"
    return text.encode()


def to_srt(transcript: TranscriptResult) -> str:
    return "\n".join(
        f"{number}\n{cue}"
        for number, cue in enumerate(_subtitle_cues(transcript, ","), 1)
    )


def to_vtt(transcript: TranscriptResult) -> str:
    return "\n".join(["WEBVTT\n", *_subtitle_cues(transcript, ".")])


def _subtitle_cues(transcript: TranscriptResult, decimal: str) -> list[str]:
    def timestamp(seconds: float) -> str:
        ms = round(seconds * 1000)
        return f"{_clock(ms // 1000)}{decimal}{ms % 1000:03d}"

    return [
        f"{timestamp(s.start)} --> {timestamp(s.end)}\n"
        f"{f'{s.speaker}: ' if s.speaker else ''}{s.text}\n"
        for s in transcript.segments
    ]


def _clock(seconds: float) -> str:
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def _when(meta: RecordingMeta) -> datetime:
    # Stored in UTC; the backend runs on the user's computer, so this is their time.
    return datetime.fromisoformat(meta.created_at).astimezone()


def _date(meta: RecordingMeta) -> str:
    when = _when(meta)
    return f"{when.day} {when:%B %Y, %H:%M}"


def _transcript_text(meta: RecordingMeta, transcript: TranscriptResult) -> str:
    lines = [
        f"[{_clock(s.start)}] {s.speaker or 'Unknown speaker'}: {s.text.strip()}"
        for s in transcript.segments
    ]
    return "\n".join([meta.name, _date(meta), "", *lines, ""])


def _printable(text: str) -> str:
    return _CONTROL_CHARS.sub("", text)


def _new_docx(meta: RecordingMeta) -> DocxDocument:
    doc = Document()
    title = _printable(meta.name)
    doc.core_properties.title = title[:255]  # The most that Word files allow.
    doc.core_properties.author = "Scribe"
    doc.add_heading(title, level=0)
    doc.add_paragraph().add_run(_date(meta)).font.color.rgb = _GREY
    return doc


def _docx_bytes(doc: DocxDocument) -> bytes:
    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def _transcript_docx(meta: RecordingMeta, transcript: TranscriptResult) -> bytes:
    doc = _new_docx(meta)
    for segment in transcript.segments:
        paragraph = doc.add_paragraph()
        paragraph.add_run(_printable(segment.speaker or "Unknown speaker")).bold = True
        paragraph.add_run(f"  {_clock(segment.start)}").font.color.rgb = _GREY
        paragraph.add_run().add_break()
        paragraph.add_run(_printable(segment.text.strip()))
    return _docx_bytes(doc)


def _shown_sections(summary: SummaryResult) -> list[SummarySection]:
    return [s for s in summary.sections if s.always_show or _has_content(s)]


def _has_content(section: SummarySection) -> bool:
    return bool(section.text or section.items or section.todos)


def _todo_text(todo: SummaryTodo, meta: RecordingMeta) -> str:
    day = due_date(todo.due, _when(meta).date())
    due = f"{day:%a} {day.day} {day:%B %Y}" if day else todo.due
    details = ", ".join(filter(None, [todo.owner, f"due {due}" if due else None]))
    return f"{todo.task} ({details})" if details else todo.task


def _summary_text(
    title: str,
    meta: RecordingMeta,
    summary: SummaryResult,
    heading: Callable[[str], str],
    todo_marker: str,
) -> str:
    blocks = [title, _date(meta)]
    for section in _shown_sections(summary):
        lines = [
            *([section.text] if section.text else []),
            *(f"- {item}" for item in section.items),
            *(f"{todo_marker}{_todo_text(todo, meta)}" for todo in section.todos),
        ]
        blocks.append("\n".join([heading(section.title), *(lines or ["None recorded"])]))
    return "\n\n".join(blocks) + "\n"


def _summary_docx(meta: RecordingMeta, summary: SummaryResult, note: str) -> bytes:
    doc = _new_docx(meta)
    for section in _shown_sections(summary):
        doc.add_heading(section.title, level=1)
        if not _has_content(section):
            doc.add_paragraph("None recorded")
        if section.text:
            doc.add_paragraph(_printable(section.text))
        todos = [_todo_text(todo, meta) for todo in section.todos]
        for line in [*section.items, *todos]:
            doc.add_paragraph(_printable(line), style="List Bullet")
    if note:
        doc.add_heading("My notes", level=1)
        for line in note.splitlines():
            doc.add_paragraph(_printable(line))
    return _docx_bytes(doc)
