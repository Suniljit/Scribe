"""Finds where in the transcript a line of a summary comes from, by the words
they share.

Matching afterwards, instead of asking the model to cite lines, works for every
summary: ones written before, pasted in from another tool or edited by hand. It
costs nothing when summarizing, and can't name a line that doesn't exist. It
can miss a line that says the same thing in other words."""

import math
import re

from app.models import SourceLine, TranscriptSegment

# Lines said together. What a summary states in one sentence is often agreed
# over a question and its answers.
_WINDOW = 3
# Share of the summary line's words, weighted by how rare they are, that a
# passage must have to be shown at all.
_MIN_SCORE = 0.25
# A second passage is shown when it is nearly as close as the first.
_NEARLY = 0.8

_COMMON_WORDS = frozenset(
    re.findall(
        r"\w+",
        """a about after again all also am an and any are as at be because been
    before being but by can could did do does for from get go going got had has
    have he her here him his how i if in into is it its just know let like me
    meeting more my need needs no not now of on one or our out over she should so
    some speaker team than that the their them then there these they thing think
    this those to up us was we well were what when where which who will with
    would yeah yes you your agreed decided discussed""",
    )
)


def _words(text: str) -> set[str]:
    words = set()
    for word in re.findall(r"\w+", text.lower().replace("’", "'")):
        if word in _COMMON_WORDS or (len(word) < 2 and not word.isdigit()):
            continue
        # Enough to match "ships", "shipped" and "shipping" to "ship".
        for ending in ("ing", "ed", "es", "s"):
            if word.endswith(ending) and len(word) - len(ending) >= 3:
                word = word[: -len(ending)]
                if len(word) > 3 and word[-1] == word[-2]:
                    word = word[:-1]
                break
        words.add(word.removesuffix("e") if len(word) > 3 else word)
    return words


def find_sources(
    text: str, segments: list[TranscriptSegment]
) -> list[list[SourceLine]]:
    """Up to two passages, in the order they were said."""
    speakers = {w for s in segments if s.speaker for w in _words(s.speaker)}
    wanted = _words(text) - speakers
    if not wanted:
        return []
    lines = [_words(s.text) & wanted for s in segments]
    weight = {
        w: math.log(1 + len(segments) / max(1, sum(w in found for found in lines)))
        for w in wanted
    }
    total = sum(weight.values())
    # One shared word is chance, unless there is hardly more to share.
    needed = min(2, len(wanted))

    windows = []
    for start in range(len(segments)):
        found = [i for i in range(start, min(start + _WINDOW, len(segments))) if lines[i]]
        if not found or found[0] != start:
            continue
        shared = set().union(*(lines[i] for i in found))
        score = sum(weight[w] for w in shared) / total
        if len(shared) >= needed and score >= _MIN_SCORE:
            windows.append((score, start, found[-1]))
    # The closest first, and of equally close ones the shortest.
    windows.sort(key=lambda w: (-w[0], w[2] - w[1], w[1]))

    chosen: list[tuple[int, int]] = []
    for score, first, last in windows:
        if score < windows[0][0] * _NEARLY or len(chosen) == 2:
            break
        if all(last < a or first > b for a, b in chosen):
            chosen.append((first, last))
    return [
        [
            SourceLine(
                line=i,
                start=segments[i].start,
                end=segments[i].end,
                speaker=segments[i].speaker,
                text=segments[i].text.strip(),
            )
            for i in range(first, last + 1)
        ]
        for first, last in sorted(chosen)
    ]
