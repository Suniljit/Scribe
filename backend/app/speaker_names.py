"""Puts renamed speakers into text that a model wrote under their old names."""

import re

from app.models import SummaryResult, SummarySection, TranscriptSegment

_NUMBERED = re.compile(r"Speaker \d+")
# "Speakers 1 and 2" or "Speakers 1, 2 and 3".
_PLURAL = re.compile(r"\bspeakers (\d+(?:(?:,? and |, | & )\d+)+)\b", re.IGNORECASE)


def find_renames(
    before: list[str | None], segments: list[TranscriptSegment]
) -> dict[str, str] | None:
    """Old to new names, given each line's speaker before and the lines now.
    None if lines were reassigned, which renaming can't do."""
    if len(before) != len(segments):
        return None
    names: dict[str | None, str | None] = {}
    for old, segment in zip(before, segments, strict=True):
        if names.setdefault(old, segment.speaker) != segment.speaker:
            return None
    if names.get(None) is not None:
        return None
    return {old: new for old, new in names.items() if old and new and old != new}


def rename_in_text(text: str, renames: dict[str, str]) -> str:
    """Replaces all names in one pass, so two speakers can swap names."""
    if not renames:
        return text

    def spell_out(match: re.Match[str]) -> str:
        labels = [f"Speaker {n}" for n in re.findall(r"\d+", match.group(1))]
        if not any(label in renames for label in labels):
            return match.group(0)
        return f"{', '.join(labels[:-1])} and {labels[-1]}"

    text = _PLURAL.sub(spell_out, text)
    # New names map to themselves: with "Priya" now "Priya Shah", a "Priya Shah"
    # that is already in the text must not become "Priya Shah Shah".
    replacements = {new: new for new in renames.values()} | renames
    for old, new in renames.items():
        if _NUMBERED.fullmatch(old):
            replacements.setdefault(old.lower(), new)
    longest_first = sorted(replacements, key=len, reverse=True)
    pattern = "|".join(re.escape(name) for name in longest_first)
    text = re.sub(
        rf"(?<!\w)(?:{pattern})(?!\w)", lambda m: replacements[m.group(0)], text
    )
    # "Priya (Speaker 2)" said who the label was, which is now said twice.
    for new in renames.values():
        text = text.replace(f"{new} ({new})", new)
    return text


def rename_in_summary(summary: SummaryResult, renames: dict[str, str]) -> None:
    def rename(text: str) -> str:
        return rename_in_text(text, renames)

    def rename_section(section: SummarySection) -> None:
        section.text = rename(section.text)
        section.items = [rename(item) for item in section.items]
        for todo in section.todos:
            todo.task = rename(todo.task)
            todo.owner = rename(todo.owner) if todo.owner else None
            todo.due = rename(todo.due) if todo.due else None

    for section in summary.sections:
        rename_section(section)
