"""Finds words in the names, transcripts, summaries and notes of all meetings."""

import logging
import re
import threading
import unicodedata
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel

from app import storage
from app.config import RECORDINGS_DIR, SUMMARIES_DIR, TRANSCRIPTS_DIR
from app.models import RecordingMeta
from app.summarization import get_summary
from app.transcription import get_result

_log = logging.getLogger(__name__)

# Matches returned for one meeting. `total` still counts the rest.
MAX_MATCHES = 50
# Long passages, such as a paragraph of notes, are cut around the first match.
_SNIPPET_CHARS = 220
_SNIPPET_LEAD = 60

_WORD = re.compile(r"\w+(?:'\w+)*")
# Words of a question that a meeting needn't contain. English only, like transcripts.
_FILLER = frozenset(
    (
        "a",
        "about",
        "an",
        "and",
        "are",
        "at",
        "be",
        "did",
        "do",
        "does",
        "for",
        "from",
        "how",
        "i",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "our",
        "that",
        "the",
        "this",
        "to",
        "us",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "with",
        "you",
    )
)
# Labels Scribe gives by itself. Matching them would find every meeting.
_NUMBERED_SPEAKER = re.compile(r"Speaker \d+")

Source = Literal["transcript", "summary", "notes"]


class TextPart(BaseModel):
    text: str
    match: bool


class SearchMatch(BaseModel):
    source: Source
    parts: list[TextPart]
    # Of a summary match.
    section: str | None = None
    # Of a transcript match. `line` is its position in the transcript.
    speaker: str | None = None
    line: int | None = None
    start: float | None = None


class MeetingMatches(BaseModel):
    recording_id: str
    name: list[TextPart]
    matches: list[SearchMatch]
    total: int


@dataclass(frozen=True)
class _Term:
    word: str
    pattern: re.Pattern[str]

    def is_in(self, folded: str) -> bool:
        # Most lines don't have the word, and this rules them out much faster.
        return self.word in folded and self.pattern.search(folded) is not None


@dataclass(frozen=True, slots=True)
class _Passage:
    source: Source
    text: str
    folded: str
    folded_speaker: str = ""
    section: str | None = None
    speaker: str | None = None
    line: int | None = None
    start: float | None = None

    def covers(self, terms: Iterable[_Term]) -> set[_Term]:
        return {
            t for t in terms if t.is_in(self.folded) or t.is_in(self.folded_speaker)
        }


def search(query: str) -> list[MeetingMatches]:
    """Meetings that contain every word of the query, filler words aside, best matches first. The
    last letters of a word can be left out, so results can show as you type."""
    terms = _terms(query)
    if not terms:
        return []
    metas = storage.list_meta()
    found = [
        result
        for meta in metas
        if (result := _search_meeting(meta, _passages(meta.id), terms))
    ]
    _forget_all_but({meta.id for meta in metas})
    # Stable, so meetings that match equally well stay newest first.
    found.sort(key=lambda result: result[0])
    return [matches for _, matches in found]


def _search_meeting(
    meta: RecordingMeta, passages: list[_Passage], terms: list[_Term]
) -> tuple[int, MeetingMatches] | None:
    name = _normalize(meta.name)
    folded_name = _fold(name)
    not_in_name = [t for t in terms if not t.is_in(folded_name)]

    # Words in the name count for the whole meeting: "acme pricing" finds
    # "pricing" in a meeting called "Acme call".
    needed = not_in_name or terms
    covered = [(p, c) for p in passages if (c := p.covers(needed))]
    hits = [p for p, c in covered if len(c) == len(needed)]
    if not not_in_name:
        rank = 0
    elif hits:
        rank = 1
    else:
        rank = 2
        hits = _spread_out(covered, needed)
        if not hits:
            return None
    return rank, MeetingMatches(
        recording_id=meta.id,
        name=_parts(name, folded_name, terms),
        matches=[_match(p, terms) for p in hits[:MAX_MATCHES]],
        total=len(hits),
    )


def _spread_out(
    covered: list[tuple[_Passage, set[_Term]]],
    needed: list[_Term],
) -> list[_Passage]:
    """The fewest passages that have all the words between them, or none."""
    missing = set(needed)
    chosen = []
    while missing:
        best = max(covered, key=lambda pc: len(pc[1] & missing), default=None)
        if best is None or not best[1] & missing:
            return []
        chosen.append(best[0])
        missing -= best[1]
    return [p for p, _ in covered if p in chosen]


def _match(passage: _Passage, terms: list[_Term]) -> SearchMatch:
    return SearchMatch(
        source=passage.source,
        parts=_snippet(passage.text, passage.folded, terms),
        section=passage.section,
        speaker=passage.speaker,
        line=passage.line,
        start=passage.start,
    )


def _snippet(text: str, folded: str, terms: list[_Term]) -> list[TextPart]:
    if len(text) <= _SNIPPET_CHARS:
        return _parts(text, folded, terms)
    first = min(
        (m.start() for t in terms if (m := t.pattern.search(folded))), default=0
    )
    start = max(0, min(first - _SNIPPET_LEAD, len(text) - _SNIPPET_CHARS))
    end = start + _SNIPPET_CHARS
    # Cut between words, but never into the match itself.
    if start and (space := text.find(" ", start, first)) != -1:
        start = space + 1
    if end < len(text) and (space := text.rfind(" ", first + 1, end)) != -1:
        end = space
    parts = _parts(text[start:end], folded[start:end], terms)
    if start:
        parts.insert(0, TextPart(text="…", match=False))
    if end < len(text):
        parts.append(TextPart(text="…", match=False))
    return parts


def _parts(text: str, folded: str, terms: list[_Term]) -> list[TextPart]:
    """Splits the text into what matched and what didn't. Offsets would not do:
    JavaScript counts characters such as emoji differently."""
    parts = []
    position = 0
    for start, end in sorted(
        m.span() for t in terms for m in t.pattern.finditer(folded)
    ):
        if end <= position:
            continue
        start = max(start, position)
        if start > position:
            parts.append(TextPart(text=text[position:start], match=False))
        parts.append(TextPart(text=text[start:end], match=True))
        position = end
    if position < len(text):
        parts.append(TextPart(text=text[position:], match=False))
    return parts


def _terms(query: str) -> list[_Term]:
    words = dict.fromkeys(_WORD.findall(_fold(_normalize(query))))
    # Unless there is nothing else to go by.
    telling = [word for word in words if word not in _FILLER]
    return [_term(word) for word in telling or words]


def _term(word: str) -> _Term:
    # Only at the start of a word, so "art" doesn't find "start". Scripts from
    # Thai onwards, such as Chinese, don't put spaces between words.
    boundary = r"(?<!\w)" if word[0] < "\u0e00" else ""
    return _Term(word, re.compile(boundary + re.escape(word)))


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _fold(text: str) -> str:
    """Drops case and accents. Keeps the length, so positions still fit the text."""
    if text.isascii():
        return text.lower()
    return "".join(map(_fold_char, text))


@lru_cache(maxsize=4096)
def _fold_char(char: str) -> str:
    if char == "’":
        return "'"
    # Hangul syllables come apart into letters, which aren't accents.
    decomposed = unicodedata.normalize("NFD", char)
    if len(decomposed) > 1 and unicodedata.combining(decomposed[1]):
        char = decomposed[0]
    lower = char.lower()
    return lower if len(lower) == 1 else char


# What each meeting says, kept until one of its files changes. Reading every
# transcript again for each letter typed would be too slow.
_cache: dict[str, tuple[tuple, list[_Passage]]] = {}
_cache_lock = threading.Lock()


def _passages(recording_id: str) -> list[_Passage]:
    stamp = _stamp(recording_id)
    with _cache_lock:
        cached = _cache.get(recording_id)
        if cached and cached[0] == stamp:
            return cached[1]
        try:
            passages = [p for p in _read(recording_id) if p.text]
        except (OSError, ValueError):
            # Being written or deleted right now, or damaged. One bad file
            # must not break the search of all other meetings.
            _log.warning("Could not search meeting %s", recording_id, exc_info=True)
            return []
        _cache[recording_id] = (stamp, passages)
        return passages


def _forget_all_but(recording_ids: set[str]) -> None:
    with _cache_lock:
        for deleted in _cache.keys() - recording_ids:
            del _cache[deleted]


def _stamp(recording_id: str) -> tuple:
    def stamp_of(path):
        try:
            stat = path.stat()
        except FileNotFoundError:
            return None
        return stat.st_mtime_ns, stat.st_size

    return (
        stamp_of(TRANSCRIPTS_DIR / f"{recording_id}.json"),
        stamp_of(SUMMARIES_DIR / f"{recording_id}.json"),
        stamp_of(RECORDINGS_DIR / f"{recording_id}.notes.md"),
    )


def _passage(source: Source, text: str, **where) -> _Passage:
    text = _normalize(text.strip())
    return _Passage(source=source, text=text, folded=_fold(text), **where)


def _read(recording_id: str) -> Iterator[_Passage]:
    """What the user wrote, then the summary, then every line that was said."""
    for line in storage.load_note(recording_id).splitlines():
        yield _passage("notes", line)

    summary = get_summary(recording_id)
    for section in summary.sections if summary else []:
        todos = [
            " · ".join(filter(None, [todo.task, todo.owner, todo.due]))
            for todo in section.todos
        ]
        for text in [section.text, *section.items, *todos]:
            yield _passage("summary", text, section=section.title)

    transcript = get_result(recording_id)
    for i, segment in enumerate(transcript.segments if transcript else []):
        speaker = segment.speaker or ""
        named = not _NUMBERED_SPEAKER.fullmatch(speaker)
        yield _passage(
            "transcript",
            segment.text,
            folded_speaker=_fold(_normalize(speaker)) if named else "",
            speaker=segment.speaker,
            line=i,
            start=segment.start,
        )
