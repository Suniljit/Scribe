import stat
import time

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import llm, ollama, storage, summarization, summary_settings, transcription
from app.errors import LLMError
from app.models import (
    RecordingMeta,
    RecordingStatus,
    TranscriptResult,
    TranscriptSegment,
)
from app.routers import recordings, summaries
from app.summary_settings import DEFAULT_MODELS, SummarySettings, save_settings
from app.summary_templates import TEMPLATES, get_template, output_schema

ID = "abc123"
URL = f"/api/recordings/{ID}/summary"
ANSWER = {
    "overview": "They agreed a date.",
    "decisions": ["Launch on 31 March", " "],
    "todos": [
        {"task": "Email partners", "owner": "Speaker 2", "due": "tomorrow"},
        {"task": "Write the report", "owner": "", "due": "N/A"},
        {"task": "Book a room", "owner": "Zelda", "due": ""},
        {"task": "Send slides", "owner": "you", "due": ""},
    ],
    "key_points": [],
    "open_questions": [],
    "risks": [],
    "title": "Launch date and\npartner emails.",
}


def write_transcript(*texts: str) -> None:
    result = TranscriptResult(
        recording_id=ID,
        segments=[
            TranscriptSegment(
                start=i, end=i + 1, speaker=f"Speaker {i % 2 + 1}", text=t
            )
            for i, t in enumerate(texts)
        ],
    )
    (transcription.TRANSCRIPTS_DIR / f"{ID}.json").write_text(result.model_dump_json())


@pytest.fixture
def prompts(tmp_path, monkeypatch):
    """Isolated storage and a stand-in model. Returns the prompts it was sent."""
    monkeypatch.setattr(storage, "RECORDINGS_DIR", tmp_path)
    monkeypatch.setattr(summary_settings, "DATA_DIR", tmp_path)
    for module, name in (
        (transcription, "TRANSCRIPTS_DIR"),
        (summarization, "SUMMARIES_DIR"),
    ):
        path = tmp_path / name.lower()
        path.mkdir()
        monkeypatch.setattr(module, name, path)
    for env in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(env, raising=False)
    monkeypatch.setattr(summarization, "_jobs", {})
    monkeypatch.setattr(ollama, "find_binary", lambda: "/bin/ollama")
    monkeypatch.setattr(ollama, "is_up", lambda: True)
    monkeypatch.setattr(ollama, "is_loaded", lambda model: False)
    monkeypatch.setattr(ollama, "model_size", lambda model: 6_000_000_000)
    monkeypatch.setattr(ollama, "_unload", lambda model: None)
    set_free_memory(monkeypatch, 12_000_000_000)

    sent: list[str] = []

    def answer(provider, model, api_key, system, prompt, schema):
        sent.append(prompt)
        return ANSWER

    monkeypatch.setattr(summarization, "generate_json", answer)
    storage.save_meta(
        RecordingMeta(
            id=ID, name="Sync", created_at="2026-01-01", status=RecordingStatus.STOPPED
        )
    )
    write_transcript("Shall we launch on 31 March?", "Yes, I'll email partners.")
    return sent


def set_free_memory(monkeypatch, free: int) -> None:
    memory = type("Memory", (), {"available": free})
    monkeypatch.setattr(summarization.psutil, "virtual_memory", lambda: memory)


@pytest.fixture
def client(prompts):
    app = FastAPI()
    app.include_router(recordings.router)
    app.include_router(summaries.router)
    return TestClient(app)


def wait_for_job(client) -> dict:
    for _ in range(200):
        job = client.get("/api/summary/jobs").json().get(ID)
        if job and job["status"] != "running":
            return job
        time.sleep(0.01)
    raise AssertionError("summary never finished")


def summarize(client, template="general") -> dict:
    assert client.post(URL, json={"template_id": template}).status_code == 200
    assert wait_for_job(client)["status"] == "done"
    return client.get(URL).json()


def test_summary_is_stored_by_section(client):
    sections = {s["title"]: s for s in summarize(client)["sections"]}

    assert sections["Summary"]["text"] == "They agreed a date."
    assert sections["Decisions"]["items"] == ["Launch on 31 March"]
    # Blank and invented owners both show as nobody.
    assert [t["owner"] for t in sections["To-dos"]["todos"]] == [
        "Speaker 2",
        None,
        None,
        "You",
    ]
    assert [t["due"] for t in sections["To-dos"]["todos"]] == [
        "tomorrow",
        None,
        None,
        None,
    ]


def name_of_meeting(client) -> str:
    return client.get("/api/recordings").json()[0]["name"]


def make_default_named() -> None:
    storage.save_meta(
        RecordingMeta(
            id=ID,
            name="Recording 2026-01-01 09:30:00",
            created_at="2026-01-01T09:30:00+00:00",
            status=RecordingStatus.STOPPED,
        )
    )


def test_a_summary_names_the_meeting_and_gives_its_overview(client):
    make_default_named()
    summarize(client)

    listed = client.get("/api/recordings").json()[0]
    assert listed["name"] == "Launch date and partner emails"
    assert listed["overview"] == "They agreed a date."


def test_a_summary_never_replaces_a_typed_name(client):
    assert name_of_meeting(client) == "Sync"
    summarize(client)
    assert name_of_meeting(client) == "Sync"

    make_default_named()
    summarize(client)
    client.patch(f"/api/recordings/{ID}", json={"name": "Typed"})
    summarize(client)
    assert name_of_meeting(client) == "Typed"


@pytest.mark.parametrize("title", ["", None, "N/A", "Catch-up with Speaker 2"])
def test_an_unusable_title_leaves_the_name_alone(client, monkeypatch, title):
    make_default_named()
    before = name_of_meeting(client)
    monkeypatch.setitem(ANSWER, "title", title)
    summarize(client)

    assert name_of_meeting(client) == before


def test_a_very_long_title_is_cut_between_words():
    title = summarization._title({"title": "budget " * 40})
    assert len(title) <= 81
    assert title.endswith("budget…")


def test_an_unreadable_summary_does_not_hide_the_meetings(client):
    (summarization.SUMMARIES_DIR / f"{ID}.json").write_text("{")
    assert client.get("/api/recordings").json()[0]["overview"] is None


def test_typed_notes_are_sent_with_the_transcript(client, prompts):
    storage.save_note(ID, "Ask Aisha about cover")
    summarize(client)

    assert "Ask Aisha about cover" in prompts[0]
    assert "31 March" in prompts[0]


@pytest.mark.parametrize("change", ["transcript", "notes"])
def test_changing_the_source_marks_the_summary_outdated(client, change):
    assert summarize(client)["outdated"] is False
    if change == "notes":
        storage.save_note(ID, "One more thing")
    else:
        write_transcript("Shall we launch in May?", "Yes, I'll email partners.")

    assert client.get(URL).json()["outdated"] is True


def test_deleting_a_recording_deletes_its_summary(client):
    summarize(client)
    client.delete(f"/api/recordings/{ID}")

    assert client.get(URL).status_code == 404
    assert client.get("/api/summary/jobs").json() == {}


def test_unknown_template_or_transcript_is_refused(client):
    assert client.post(URL, json={"template_id": "nope"}).status_code == 422
    missing = "/api/recordings/nope/summary"
    assert client.post(missing, json={"template_id": "general"}).status_code == 404


def test_model_errors_reach_the_user(client, monkeypatch):
    def fail(*args):
        raise LLMError("Ollama isn't installed.")

    monkeypatch.setattr(summarization, "generate_json", fail)
    client.post(URL, json={"template_id": "general"})

    job = wait_for_job(client)
    assert (job["status"], job["error"]) == ("failed", "Ollama isn't installed.")


def test_long_meetings_are_summarized_in_parts_locally(client, prompts, monkeypatch):
    monkeypatch.setattr(summarization, "_LOCAL_TRANSCRIPT_TOKENS", 40)
    write_transcript(*[f"Point number {i} is about budgets." for i in range(12)])
    storage.save_note(ID, "my note")
    summarize(client)

    *parts, merge = prompts
    assert len(parts) > 1
    joined = "".join(parts)
    assert all(f"Point number {i} " in joined for i in range(12))
    assert "They agreed a date." in merge
    assert "my note" in merge


def test_one_very_long_turn_is_split():
    text = "Speaker 1: " + " ".join(f"Sentence number {i}." for i in range(100))
    parts = summarization._split(text, 100)

    assert " ".join(parts) == text
    assert all(llm.estimate_tokens(p) <= 100 for p in parts)


# --- Automatic summaries ---


def test_runs_automatically_with_the_chosen_template(client):
    client.patch("/api/summary/settings", json={"template_id": "standup"})
    summarization.summarize_automatically(ID)

    assert wait_for_job(client)["status"] == "done"
    assert client.get(URL).json()["template_id"] == "standup"


def test_does_not_run_automatically_when_turned_off(client, prompts):
    client.patch("/api/summary/settings", json={"auto": False})
    summarization.summarize_automatically(ID)

    assert client.get("/api/summary/jobs").json() == {}
    assert prompts == []


def test_waits_for_the_user_when_memory_is_short(client, prompts, monkeypatch):
    set_free_memory(monkeypatch, 3_000_000_000)
    summarization.summarize_automatically(ID)

    job = wait_for_job(client)
    assert job["status"] == "skipped"
    assert "Not enough free memory" in job["error"]
    assert "3.0 GB is free" in job["error"]
    assert prompts == []

    # Asking for it runs it anyway.
    summarize(client)


@pytest.mark.parametrize(
    ("missing", "value", "reason"),
    [("find_binary", None, "isn't installed"), ("model_size", None, "isn't downloaded")],
)
def test_waits_for_the_user_when_setup_is_missing(
    client, monkeypatch, missing, value, reason
):
    monkeypatch.setattr(ollama, "is_up", lambda: False)
    monkeypatch.setattr(ollama, missing, lambda *args: value)
    summarization.summarize_automatically(ID)

    assert reason in wait_for_job(client)["error"]


def test_waits_while_another_meeting_is_recorded(client, monkeypatch):
    monkeypatch.setitem(recordings._active_recorders, "other", None)
    summarization.summarize_automatically(ID)

    assert "Another recording" in wait_for_job(client)["error"]


def test_hosted_models_need_a_key_but_no_memory(client, monkeypatch):
    set_free_memory(monkeypatch, 0)
    client.patch("/api/summary/settings", json={"provider": "openai"})
    summarization.summarize_automatically(ID)
    assert "API key" in wait_for_job(client)["error"]

    client.patch("/api/summary/settings", json={"api_key": "sk-test"})
    summarization.summarize_automatically(ID)
    assert wait_for_job(client)["status"] == "done"


# --- Settings ---


def test_api_keys_are_stored_privately_and_never_returned(client, tmp_path):
    body = {"provider": "openai", "api_key": " sk-secret "}
    response = client.patch("/api/summary/settings", json=body)

    assert response.json()["providers"]["openai"]["key_source"] == "saved"
    assert "sk-secret" not in response.text
    path = tmp_path / "summary-settings.json"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert summary_settings.load_settings().key_for("openai") == "sk-secret"

    cleared = client.patch("/api/summary/settings", json={"api_key": ""}).json()
    assert cleared["providers"]["openai"]["key_source"] is None


def test_a_key_from_the_environment_is_reported_as_such(client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-env")
    view = client.get("/api/summary/settings").json()
    assert view["providers"]["openai"]["key_source"] == "environment"


def test_blank_model_goes_back_to_the_default(client):
    url = "/api/summary/settings"
    for model, expected in (("gpt-x", "gpt-x"), ("", DEFAULT_MODELS["openai"])):
        view = client.patch(url, json={"target": "openai", "model": model}).json()
        assert view["providers"]["openai"]["model"] == expected
    assert view["provider"] == "local"


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda t: t.id)
def test_schemas_meet_strict_mode_rules(template):
    def check(node):
        if node.get("type") == "object":
            assert node["additionalProperties"] is False
            assert node["required"] == list(node["properties"])
            for child in node["properties"].values():
                check(child)
        elif node.get("type") == "array":
            check(node["items"])

    check(output_schema(template))
    assert get_template(template.id) is template


# --- Requests to each provider ---


def call(provider, monkeypatch, reply, status=200):
    captured = {}

    def post(url, **kwargs):
        captured.update(url=url, **kwargs)
        return httpx.Response(status, json=reply, request=httpx.Request("POST", url))

    monkeypatch.setattr(llm.httpx, "post", post)
    schema = {"type": "object"}
    result = llm.generate_json(provider, "some-model", "key", "sys", "prompt", schema)
    return captured, result


def test_ollama_request_fits_the_prompt_and_output(monkeypatch):
    reply = {"message": {"content": '{"a": 1}'}, "done_reason": "stop"}
    request, result = call("local", monkeypatch, reply)

    assert result == {"a": 1}
    assert request["json"]["format"] == {"type": "object"}
    assert request["json"]["options"]["num_ctx"] > llm.MAX_OUTPUT_TOKENS


@pytest.mark.parametrize("provider", ["openai", "openrouter"])
def test_chat_completions_request(monkeypatch, provider):
    reply = {
        "choices": [{"message": {"content": '{"a": 1}'}, "finish_reason": "stop"}]
    }
    request, result = call(provider, monkeypatch, reply)

    assert result == {"a": 1}
    assert request["headers"]["Authorization"] == "Bearer key"
    assert request["json"]["response_format"]["json_schema"]["strict"] is True
    assert ("provider" in request["json"]) == (provider == "openrouter")


@pytest.mark.parametrize(
    ("status", "message"), [(401, "rejected the API key"), (404, "no model"), (429, "limit")]
)
def test_provider_errors_are_explained(monkeypatch, status, message):
    with pytest.raises(LLMError, match=message):
        call("openai", monkeypatch, {"error": {"message": "x"}}, status)


def test_cut_off_or_invalid_answers_are_errors(monkeypatch):
    cut = {"message": {"content": '{"a"'}, "done_reason": "length"}
    with pytest.raises(LLMError, match="too long"):
        call("local", monkeypatch, cut)
    bad = {"message": {"content": "hello"}, "done_reason": "stop"}
    with pytest.raises(LLMError, match="wasn't usable"):
        call("local", monkeypatch, bad)


def test_hosted_provider_without_a_key(monkeypatch):
    with pytest.raises(LLMError, match="Add your Anthropic API key"):
        llm.generate_json("anthropic", "m", None, "s", "p", {})


# --- Ollama's lifetime ---


@pytest.fixture
def lifecycle(monkeypatch):
    events: list[str] = []
    monkeypatch.setattr(ollama, "_process", None)
    monkeypatch.setattr(ollama, "is_loaded", lambda model: False)
    monkeypatch.setattr(ollama, "_unload", lambda model: events.append("unload"))

    def start():
        events.append("start")
        monkeypatch.setattr(ollama, "_process", object())

    def stop():
        events.append("stop")
        ollama._process = None

    monkeypatch.setattr(ollama, "_start", start)
    monkeypatch.setattr(ollama, "_stop", stop)
    return events


def test_ollama_is_started_and_stopped_around_overlapping_work(lifecycle, monkeypatch):
    monkeypatch.setattr(ollama, "is_up", lambda: ollama._process is not None)
    with ollama.session("m"):
        with ollama.session("m"):
            pass
        assert lifecycle == ["start"]
    assert lifecycle == ["start", "stop"]


def test_ollama_is_stopped_when_the_work_fails(lifecycle, monkeypatch):
    monkeypatch.setattr(ollama, "is_up", lambda: False)
    with pytest.raises(LLMError), ollama.session("m"):
        raise LLMError("x")
    assert lifecycle == ["start", "stop"]


def test_an_ollama_the_user_runs_is_left_running(lifecycle, monkeypatch):
    monkeypatch.setattr(ollama, "is_up", lambda: True)
    with ollama.session("m"):
        pass
    assert lifecycle == ["unload"]


def test_model_size_starts_ollama_only_to_ask(lifecycle, monkeypatch):
    monkeypatch.setattr(ollama, "is_up", lambda: ollama._process is not None)
    reply = {"models": [{"name": "gemma4:e4b", "size": 7}]}

    def get(url, **kwargs):
        return httpx.Response(200, json=reply, request=httpx.Request("GET", url))

    monkeypatch.setattr(ollama.httpx, "get", get)
    assert ollama.model_size("gemma4:e4b") == 7
    assert ollama.model_size("gemma4:12b") is None
    assert lifecycle == ["start", "stop"] * 2


def test_settings_file_round_trips(prompts):
    save_settings(SummarySettings(provider="anthropic", auto=False))
    loaded = summary_settings.load_settings()
    assert (loaded.provider, loaded.auto) == ("anthropic", False)
