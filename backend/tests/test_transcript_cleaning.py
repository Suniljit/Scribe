import pytest

from app.models import TranscriptSegment
from app.transcript_cleaning import clean_transcript


def clean(*lines: str) -> str:
    """Each line is "Speaker: text"."""
    segments = []
    for i, line in enumerate(lines):
        speaker, text = line.split(": ", 1)
        segments.append(
            TranscriptSegment(start=i, end=i + 1, speaker=speaker, text=text)
        )
    return clean_transcript(segments)


@pytest.mark.parametrize(
    ("spoken", "expected"),
    [
        ("So, um, we ship on Friday.", "So, we ship on Friday."),
        ("Uh, we ship, uh, on Friday.", "We ship, on Friday."),
        ("I think, I think the the plan works.", "I think the plan works."),
        ("It was, you know, late. [Music]", "It was, late."),
        ("We need, we need more time.", "We need more time."),
    ],
)
def test_noise_is_removed(spoken, expected):
    assert clean(f"A: {spoken}") == f"A: {expected}"


@pytest.mark.parametrize(
    "spoken",
    [
        "Do you know the date?",
        "I mean it.",
        "I like Kestrel, and Kestrel likes us.",
        "Two partners, Northwind and Kestrel, and Kestrel is on Android.",
        "Me and Priya. Priya, is that okay?",
        "Call five five one two.",
        "Room 10 10 is free.",
        "The umbrella costs 20.",
    ],
)
def test_meaning_is_kept(spoken):
    assert clean(f"A: {spoken}") == f"A: {spoken}"


def test_consecutive_lines_from_one_speaker_are_merged():
    assert clean("A: We ship Friday.", "B: Mm-hmm.", "A: Tests pass.") == (
        "A: We ship Friday. Tests pass."
    )


def test_small_replies_are_dropped_unless_they_answer_something():
    assert clean("A: The build finished last night.", "B: Yeah, okay.") == (
        "A: The build finished last night."
    )
    assert clean("A: Can you do it by Wednesday?", "B: Yes.") == (
        "A: Can you do it by Wednesday?\nB: Yes."
    )


def test_everyone_who_answers_a_question_is_kept():
    lines = ["A: Everyone okay with the new date?", "B: Yes.", "C: Yep, works.", "D: Yeah."]
    assert clean(*lines) == "\n".join(lines)


def test_audio_checks_and_repeated_lines_are_dropped():
    assert (
        clean(
            "A: Hello? Can you hear me?",
            "B: You're on mute.",
            "A: Thanks for watching this.",
            "A: Thanks for watching this.",
        )
        == "A: Thanks for watching this."
    )
