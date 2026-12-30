import stat

import httpx
import pytest
from fastapi.testclient import TestClient

from app import hugging_face
from app.main import app

URL = "/api/hugging-face/token"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(hugging_face, "DATA_DIR", tmp_path)
    monkeypatch.delenv("HF_TOKEN", raising=False)
    return TestClient(app)


def answer_checks(monkeypatch, respond):
    """Replace Hugging Face with `respond(request)`."""
    real = httpx.Client
    monkeypatch.setattr(
        hugging_face.httpx,
        "Client",
        lambda **kw: real(transport=httpx.MockTransport(respond), **kw),
    )


def test_the_token_is_stored_privately_and_never_returned(client, tmp_path):
    response = client.put(URL, json={"token": " hf_secret "})
    assert response.json() == {"source": "saved"}
    path = tmp_path / "hugging-face-token"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert hugging_face.get_token() == "hf_secret"


def test_the_environment_is_used_until_a_token_is_saved(client, monkeypatch):
    assert client.get(URL).json() == {"source": None}
    monkeypatch.setenv("HF_TOKEN", "hf_env")
    assert client.get(URL).json() == {"source": "environment"}
    assert hugging_face.get_token() == "hf_env"

    client.put(URL, json={"token": "hf_saved"})
    assert hugging_face.get_token() == "hf_saved"

    assert client.put(URL, json={"token": ""}).json() == {"source": "environment"}
    assert hugging_face.get_token() == "hf_env"


def test_check_names_only_the_models_still_blocked(client, monkeypatch):
    def respond(request):
        assert request.headers["Authorization"] == "Bearer hf_x"
        return httpx.Response(403 if "community-1" in request.url.path else 200)

    answer_checks(monkeypatch, respond)
    client.put(URL, json={"token": "hf_x"})
    problem = client.get(f"{URL}/check").json()["problem"]
    assert "community-1" in problem
    assert "segmentation" not in problem


@pytest.mark.parametrize(
    ("status", "expected"), [(200, None), (401, "recognize"), (500, "reach")]
)
def test_check_explains_what_is_wrong(client, monkeypatch, status, expected):
    answer_checks(monkeypatch, lambda request: httpx.Response(status))
    client.put(URL, json={"token": "hf_x"})
    problem = client.get(f"{URL}/check").json()["problem"]
    assert problem is None if expected is None else expected in problem


def test_check_works_offline(client, monkeypatch):
    def respond(request):
        raise httpx.ConnectError("offline")

    answer_checks(monkeypatch, respond)
    client.put(URL, json={"token": "hf_x"})
    assert "reach" in client.get(f"{URL}/check").json()["problem"]
