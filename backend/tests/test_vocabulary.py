from dataclasses import dataclass

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import library, main, transcription, vocabulary


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "DATA_DIR", tmp_path)
    return TestClient(main.app)


def test_words_are_trimmed_and_listed_once(client):
    assert client.get("/api/vocabulary").json() == {"terms": []}

    sent = {"terms": [" Priya ", "priya", "", "Project   Kestrel", "OKR"]}
    saved = {"terms": ["Priya", "Project Kestrel", "OKR"]}

    assert client.put("/api/vocabulary", json=sent).json() == saved
    assert client.get("/api/vocabulary").json() == saved


@pytest.mark.parametrize(
    ("heard", "written"),
    [
        ("ask priya about okr.", "ask Priya about OKR."),
        ("The LANGGRAPH demo", "The LangGraph demo"),
        # Not inside another word.
        ("priyanka's okra", "priyanka's okra"),
        # A term that is also an everyday word is left as heard.
        ("send it to us", "send it to us"),
    ],
)
def test_respell(heard, written):
    terms = ["Priya", "OKR", "LangGraph", "IT", "US"]
    assert vocabulary.respell(heard, terms) == written


@dataclass(frozen=True)
class _Options:
    hotwords: str | None = None


class _Whisper:
    options = _Options()

    def transcribe(self, audio, batch_size, language):
        return {"segments": [{"text": "hi priya"}], "language": language}


@pytest.mark.parametrize(
    ("terms", "hotwords", "text"),
    [(["Priya", "OKR"], "Priya, OKR", "hi Priya"), ([], None, "hi priya")],
)
def test_whisper_is_told_the_words(client, monkeypatch, terms, hotwords, text):
    model = _Whisper()
    monkeypatch.setattr(transcription, "_get_whisper_model", lambda _: model)
    library.save_vocabulary(terms)

    result = transcription._transcribe_whisper("large-v3", np.zeros(1))

    assert model.options.hotwords == hotwords
    assert result["segments"][0]["text"] == text
