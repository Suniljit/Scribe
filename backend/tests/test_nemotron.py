import numpy as np
import pytest

from app import transcription


@pytest.fixture
def speakers(monkeypatch):
    """Labels one segment, with `nemotron` standing in for the model."""

    def run(nemotron) -> str | None:
        monkeypatch.setattr(transcription, "SPEAKER_MODEL", "nemotron")
        monkeypatch.setattr(transcription, "_run_nemotron", nemotron)
        monkeypatch.setattr(
            transcription,
            "_find_speakers_community",
            lambda audio: [(0.0, 9.0, "community-1")],
        )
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


def test_community_1_takes_over_when_nemotron_fails(speakers):
    def fail(audio):
        raise OSError("no internet")

    assert speakers(fail) == "community-1"


def test_community_1_takes_over_when_there_may_be_too_many_people(speakers):
    turns = [(float(i), i + 1.0, i) for i in range(8)]
    assert speakers(lambda audio: turns) == "community-1"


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
