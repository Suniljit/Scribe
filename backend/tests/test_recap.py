from contextlib import nullcontext

import pytest

from app import local_model, recap, summary_settings
from app.errors import LLMError
from app.models import TranscriptSegment


def segment(start: float, text: str) -> TranscriptSegment:
    return TranscriptSegment(start=start, end=start + 5, speaker="Speaker 1", text=text)


@pytest.fixture
def prompts(monkeypatch, tmp_path):
    """Runs recaps with a made-up local model, and collects what it was asked."""
    asked: list[str] = []

    def generate(system, prompt, *args, **kwargs):
        asked.append(prompt)
        return '{"now": "The launch.", "points": ["They moved the launch.", " "]}'

    monkeypatch.setattr(summary_settings, "DATA_DIR", tmp_path)
    monkeypatch.setattr(local_model, "session", lambda model: nullcontext())
    monkeypatch.setattr(local_model, "generate", generate)
    return asked


def test_only_the_last_few_minutes_are_summed_up(prompts):
    result = recap.recap(
        [segment(10, "We picked the venue."), segment(600, "Move the launch.")], 5
    )

    assert "Move the launch." in prompts[0]
    assert "venue" not in prompts[0]
    assert result.now == "The launch."
    assert result.points == ["They moved the launch."]
    assert (result.start, result.end) == (600, 605)


def test_nothing_transcribed_yet(prompts):
    with pytest.raises(LLMError, match="Nothing has been transcribed"):
        recap.recap([], 5)


def test_does_not_wait_for_a_summary(prompts, monkeypatch):
    monkeypatch.setattr(local_model, "is_busy", lambda: True)

    with pytest.raises(LLMError, match="summary is being written"):
        recap.recap([segment(0, "Move the launch.")], 5)
    assert prompts == []
    # The lock is free again for the next try.
    monkeypatch.setattr(local_model, "is_busy", lambda: False)
    assert recap.recap([segment(0, "Move the launch.")], 5).points


def test_a_hosted_provider_needs_its_key(prompts, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    summary_settings.save_settings(summary_settings.SummarySettings(provider="openai"))

    with pytest.raises(LLMError, match="API key"):
        recap.recap([segment(0, "Move the launch.")], 5)
