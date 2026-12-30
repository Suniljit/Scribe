import math
import platform
import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import config, storage, transcription
from app.main import app


@pytest.mark.parametrize(
    ("system", "machine", "expected"),
    [
        ("darwin", "arm64", "parakeet"),
        ("darwin", "x86_64", "large-v3-turbo"),
        ("linux", "aarch64", "large-v3-turbo"),
    ],
)
def test_default_model_depends_on_platform(monkeypatch, system, machine, expected):
    monkeypatch.setattr(sys, "platform", system)
    monkeypatch.setattr(platform, "machine", lambda: machine)
    assert config._default_transcription_model() == expected


def test_parakeet_segments_match_whisper_shape():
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


def _capture_pipeline_model(monkeypatch) -> list[str]:
    used: list[str] = []

    class InlineThread:
        def __init__(self, target, args, daemon):
            self._run = lambda: target(*args)

        def start(self):
            self._run()

    monkeypatch.setattr(transcription, "_jobs", {})
    monkeypatch.setattr(transcription, "_run_pipeline", lambda *a: used.append(a[-1]))
    monkeypatch.setattr(
        transcription, "threading", SimpleNamespace(Thread=InlineThread)
    )
    monkeypatch.setattr(
        storage,
        "load_meta",
        lambda _id: SimpleNamespace(
            audio_path="a.wav",
            mic_audio_path=None,
            speaker_audio_path=None,
            drift_offsets=None,
        ),
    )
    return used


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (None, transcription.TRANSCRIPTION_MODEL),
        ({"model": None}, transcription.TRANSCRIPTION_MODEL),
        ({"model": "large-v3"}, "large-v3"),
    ],
)
def test_requested_model_reaches_pipeline(monkeypatch, body, expected):
    used = _capture_pipeline_model(monkeypatch)
    res = TestClient(app).post("/api/recordings/rec-model/transcript", json=body)
    assert res.status_code == 200
    assert used == [expected]


def test_unknown_model_is_rejected(monkeypatch):
    used = _capture_pipeline_model(monkeypatch)
    res = TestClient(app).post(
        "/api/recordings/rec-model/transcript", json={"model": "nope"}
    )
    assert res.status_code == 422
    assert used == []
