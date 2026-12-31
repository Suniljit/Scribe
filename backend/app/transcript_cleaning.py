"""Shrinks a transcript before it goes to a language model, using fixed rules
only. Rules err towards keeping text: a missed filler costs a few tokens, but
a dropped "yes" can lose a decision."""

import re

from app.models import TranscriptSegment

_FILLER = re.compile(
    r"(,\s*)?\b(?:u+h+m*|u+m+|e+r+m+|h+m+|m{2,}|uh[- ]huh|mm[- ]?hmm|mhm)\b(\s*,|\.{2,}|…)?",
    re.IGNORECASE,
)
# Only when set off by commas; "do you know the date" and "I mean it" stay.
_FILLER_PHRASE = re.compile(
    r",\s*(?:you know|i mean|sort of|kind of|like)\s*,", re.IGNORECASE
)
# Sounds the transcriber labels rather than speech, e.g. [Music], (laughs).
_NON_SPEECH = re.compile(
    r"[\[(](?:music|applause|laughter|laughs?|laughing|silence|noise|"
    r"background noise|inaudible|blank_audio|coughs?|crosstalk)[\])]",
    re.IGNORECASE,
)
# "I think, I think" and "the the", within a sentence. Number words are left
# alone, so "five five" in a phone number survives, and so are names, since
# "A and Kestrel, and Kestrel is" says two things.
_REPEAT = re.compile(r"\b([a-z']+(?: [a-z']+){0,3})(?:(?:,|\.{2,}|…)?\s+\1\b)+", re.IGNORECASE)
_NAME = re.compile(r"\b(?!I\b)[A-Z]")
_NUMBER_WORDS = {
    *("zero", "oh", "one", "two", "three", "four", "five", "six", "seven"),
    *("eight", "nine", "ten", "hundred", "thousand", "million", "double", "triple"),
}

_BACKCHANNEL = re.compile(
    r"(?:(?:yeah|yep|yup|okay|ok|right|cool|nice|great|alright|all right|"
    r"i see|gotcha|got it|oh|ah|wow|mm|exactly|true|sure|yes)[\s,.!]*)+",
    re.IGNORECASE,
)
_TECH_CHECK = re.compile(
    r"(?:(?:hello|hi|hey)[\s,.!?]*)*"
    r"(?:can (?:you|everyone|everybody) (?:hear|see) (?:me|my screen)(?: (?:now|okay|ok))?"
    r"|(?:you're|you are|i'm|i was) (?:still )?(?:on )?mute(?:d)?"
    r"|(?:i|we) can (?:hear|see) you(?: now)?)[\s,.!?]*",
    re.IGNORECASE,
)
# What a short "yeah" could be agreeing to. Such replies are kept.
_ASKS = re.compile(
    r"\?|\b(?:let's|lets|shall|should|could|can you|would you|will you|please|"
    r"agree|propose|suggest|i'll|we'll|you'll|going to|want to|need|deadline|"
    r"by (?:mon|tues|wednes|thurs|fri|satur|sun)day)\b",
    re.IGNORECASE,
)


def _collapse_repeat(match: re.Match[str]) -> str:
    phrase = match.group(1)
    starts_sentence = re.search(r"(?:^|[.!?]\s)$", match.string[: match.start()])
    if _NAME.search(phrase[1:] if starts_sentence else phrase) or any(
        word in _NUMBER_WORDS for word in phrase.lower().split()
    ):
        return match.group(0)
    return phrase


def _clean_text(text: str) -> str:
    text = _NON_SPEECH.sub(" ", text)
    text = _FILLER.sub(lambda m: ", " if m.group(1) and m.group(2) else " ", text)
    text = _FILLER_PHRASE.sub(",", text)
    text = re.sub(r"\s+", " ", text)
    text = _REPEAT.sub(_collapse_repeat, text)
    text = re.sub(r"\s+([,.!?])", r"\1", text)
    text = re.sub(r"^[\s,.…-]+", "", text).strip()
    return text[:1].upper() + text[1:] if re.search(r"\w", text) else ""


def clean_transcript(segments: list[TranscriptSegment]) -> str:
    """One line per speaker turn, as "Speaker 1: ..."."""
    turns: list[tuple[str, list[str]]] = []
    previous_text = ""
    # The last thing said that a "yeah" could be answering. Short replies don't
    # replace it, so everyone's answer to one question is kept.
    prompt = ""
    for segment in segments:
        text = _clean_text(segment.text)
        if not text or _TECH_CHECK.fullmatch(text):
            continue
        # Transcribers sometimes loop on one sentence.
        if text == previous_text:
            continue
        if _BACKCHANNEL.fullmatch(text) and not _ASKS.search(prompt):
            continue
        previous_text = text
        if len(text.split()) > 4 or _ASKS.search(text):
            prompt = text
        speaker = segment.speaker or "Unknown"
        if turns and turns[-1][0] == speaker:
            turns[-1][1].append(text)
        else:
            turns.append((speaker, [text]))
    return "\n".join(f"{speaker}: {' '.join(texts)}" for speaker, texts in turns)


# A moment is flagged after it was heard, so most of what it's about came before.
_BEFORE_MARK_SECONDS = 30
_AFTER_MARK_SECONDS = 5


def marked_excerpts(
    segments: list[TranscriptSegment], marks: list[float]
) -> list[str]:
    """What was being said around each mark, cleaned like the transcript."""
    excerpts = []
    for at in sorted(marks):
        near = [
            s
            for s in segments
            if s.end > at - _BEFORE_MARK_SECONDS and s.start <= at + _AFTER_MARK_SECONDS
        ]
        if text := clean_transcript(near):
            excerpts.append(text)
    return excerpts


def raw_transcript(segments: list[TranscriptSegment]) -> str:
    return "\n".join(f"{s.speaker or 'Unknown'}: {s.text.strip()}" for s in segments)
