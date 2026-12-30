import pytest
from fastapi.testclient import TestClient

from app import library, main, vocabulary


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
