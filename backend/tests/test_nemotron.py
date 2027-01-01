import numpy as np
import pytest

from app import transcription


@pytest.fixture
def speakers(monkeypatch):
    """Labels one segment, with `nemotron` standing in for the model."""

    def run(nemotron) -> str | None:
        monkeypatch.setattr(transcription, "_run_nemotron", nemotron)
        result = transcription._assign_speakers(
            np.zeros(16000, np.float32),
            [{"start": 2.0, "end": 4.0, "text": "hello"}],
        )
        return result[0].get("speaker")

    return run


def test_labels_come_from_whoever_talks_most(speakers):
    turns = [(0.0, 2.5, 0), (2.5, 4.0, 1)]
    assert speakers(lambda audio: turns) == "SPEAKER_01"


def test_a_speakers_turns_are_added_up(speakers):
    turns = [(3.2, 4.0, 0), (2.0, 2.7, 0), (2.7, 3.7, 1)]
    assert speakers(lambda audio: turns) == "SPEAKER_00"


def test_silence_gets_no_label(speakers):
    assert speakers(lambda audio: []) is None


def test_text_is_kept_when_speakers_cant_be_identified(monkeypatch):
    def fail(audio):
        raise OSError("no internet")

    monkeypatch.setattr(transcription, "_run_nemotron", fail)
    monkeypatch.setattr(transcription, "load_audio", lambda _: np.zeros(16000))
    monkeypatch.setattr(
        transcription,
        "_transcribe_parakeet",
        lambda _: [{"start": 0.0, "end": 1.0, "text": "hello"}],
    )
    errors: list[str] = []

    segments = transcription._run_single_track_pipeline("id", "x", None, errors)

    assert [(seg.text, seg.speaker) for seg in segments] == [("hello", None)]
    assert errors == ["no internet"]


def test_all_eight_speakers_are_kept(speakers):
    turns = [(float(i), i + 1.0, i) for i in range(8)]
    assert speakers(lambda audio: turns) == "SPEAKER_02"


def test_segments_are_in_seconds_and_can_overlap():
    pytest.importorskip("mlx.core")
    from app.nemotron import _segments

    talking = np.zeros((500, 8), bool)
    talking[100:300, 1] = True
    talking[250:500, 0] = True
    assert _segments(talking) == [(1.0, 3.0, 1), (2.5, 5.0, 0)]


def test_a_quiet_speaker_is_still_remembered():
    pytest.importorskip("mlx.core")
    from app.nemotron import _CACHE, _compress

    activity = np.zeros((600, 8), np.float32)
    activity[:580, 0] = 0.99
    activity[580:590, 1] = 0.6
    steps = np.repeat(np.arange(600, dtype=np.float32)[:, None], 512, axis=1)
    kept, kept_activity = _compress(steps, activity, np.full(512, -1, np.float32))
    assert len(kept) == len(kept_activity) == _CACHE
    assert set(range(580, 590)) <= set(kept[:, 0])
