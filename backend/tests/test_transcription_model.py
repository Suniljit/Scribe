import math
import platform
import sys
from itertools import pairwise
from types import SimpleNamespace

import numpy as np
import pytest

from app import config, transcription


@pytest.mark.parametrize(
    ("system", "machine", "expected"),
    [
        ("darwin", "arm64", True),
        ("darwin", "x86_64", False),
        ("linux", "aarch64", False),
    ],
)
def test_mlx_needs_apple_silicon(monkeypatch, system, machine, expected):
    monkeypatch.setattr(sys, "platform", system)
    monkeypatch.setattr(platform, "machine", lambda: machine)
    assert config._has_mlx() is expected


def test_parakeet_segments_keep_times_text_and_confidence():
    sentences = [
        SimpleNamespace(start=0.5, end=1.5, text=" Hello there.", confidence=0.5),
        SimpleNamespace(start=2.0, end=2.1, text=" ", confidence=0.9),
        SimpleNamespace(start=3.0, end=4.0, text=" Bye.", confidence=0.0),
    ]
    segments = transcription._parakeet_segments(sentences)
    assert [(s["start"], s["end"], s["text"]) for s in segments] == [
        (0.5, 1.5, " Hello there."),
        (3.0, 4.0, " Bye."),
    ]
    assert segments[0]["avg_logprob"] == pytest.approx(math.log(0.5))
    assert math.isfinite(segments[1]["avg_logprob"])


def test_parakeet_segments_rejoin_sentences_split_after_a_title():
    segments = transcription._parakeet_segments(
        [
            SimpleNamespace(start=0.3, end=0.7, text=" Mr.", confidence=0.9),
            SimpleNamespace(start=0.7, end=4.9, text=" Quilter is here.", confidence=0.5),
        ]
    )
    assert [(s["start"], s["end"], s["text"]) for s in segments] == [
        (0.3, 4.9, " Mr. Quilter is here.")
    ]


def test_parakeet_segments_join_a_stray_full_stop_to_the_sentence_before():
    segments = transcription._parakeet_segments(
        [
            SimpleNamespace(start=0.0, end=2.0, text=" It is good", confidence=0.9),
            SimpleNamespace(start=2.9, end=3.0, text=".", confidence=0.5),
        ]
    )
    assert [(s["start"], s["end"], s["text"]) for s in segments] == [
        (0.0, 2.0, " It is good.")
    ]


def _speech(seconds: int, pauses: list[int]) -> np.ndarray:
    """Noise with a one second silence starting at each given second."""
    audio = np.random.default_rng(0).uniform(-0.5, 0.5, seconds * config.SAMPLE_RATE)
    for pause in pauses:
        audio[pause * config.SAMPLE_RATE : (pause + 1) * config.SAMPLE_RATE] = 0
    return audio.astype(np.float32)


def _segment(chunk: np.ndarray, text: str) -> list[dict]:
    end = len(chunk) / config.SAMPLE_RATE
    return [{"start": 0.0, "end": end, "text": text, "avg_logprob": -0.1}]


def test_long_audio_is_cut_in_pauses_without_gaps():
    audio = _speech(300, pauses=[50, 100, 200, 210])
    segments = transcription._decode_in_chunks(audio, lambda c: _segment(c, "Hi."))

    cuts = [seg["start"] for seg in segments[1:]]
    assert len(cuts) == 2
    assert 100 < cuts[0] < 101
    assert 200 < cuts[1] < 201 or 210 < cuts[1] < 211
    assert [seg["end"] for seg in segments] == pytest.approx([*cuts, 300.0])


def test_unpunctuated_chunk_is_decoded_again_in_smaller_pieces():
    words = "word " * 40

    def decode(chunk):
        seconds = len(chunk) / config.SAMPLE_RATE
        return _segment(chunk, words if seconds > 60 else words + ".")

    segments = transcription._decode_in_chunks(_speech(100, pauses=[48]), decode)
    assert len(segments) == 2
    assert 48 < segments[1]["start"] < 49
    assert all(seg["text"].endswith(".") for seg in segments)


@pytest.mark.parametrize(
    ("text", "lost"),
    [
        ("", False),
        ("word " * 19, False),
        ("word " * 20, True),
        ("Fine. " + "word " * 40 + ".", False),
        ("Fine. " + "word " * 60 + ". Fine.", True),
    ],
)
def test_lacks_punctuation(text, lost):
    assert transcription._lacks_punctuation([{"text": text}]) is lost


def test_chunk_that_never_gets_punctuation_still_keeps_its_text():
    audio = _speech(100, pauses=[])
    segments = transcription._decode_in_chunks(
        audio, lambda c: _segment(c, "word " * 40)
    )
    assert segments[0]["start"] == 0.0
    assert segments[-1]["end"] == pytest.approx(100.0)
    for before, after in pairwise(segments):
        assert before["end"] == pytest.approx(after["start"])


def test_empty_audio_has_no_segments():
    empty = np.zeros(0, dtype=np.float32)
    assert transcription._decode_in_chunks(empty, lambda c: _segment(c, "Hi.")) == []


def test_transcribing_elsewhere_says_it_needs_apple_silicon(monkeypatch):
    monkeypatch.setattr(transcription, "HAS_MLX", False)
    monkeypatch.setattr(transcription, "_parakeet_model", None)
    with pytest.raises(RuntimeError, match="Apple Silicon"):
        transcription._get_parakeet_model()
