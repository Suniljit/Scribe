import stat
import time
from contextlib import nullcontext

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import (
    library,
    llm,
    local_model,
    storage,
    summarization,
    summary_settings,
    todos,
    transcription,
)
from app.errors import LLMError
from app.models import (
    RecordingMeta,
    RecordingStatus,
    TranscriptResult,
    TranscriptSegment,
)
from app.routers import recordings, summaries
from app.summary_settings import DEFAULT_MODELS, SummarySettings, save_settings
from app.summary_sources import find_sources
from app.summary_templates import TEMPLATES, output_schema
from app.template_store import get_template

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
    monkeypatch.setattr(library, "DATA_DIR", tmp_path)
    for module, name in (
        (transcription, "TRANSCRIPTS_DIR"),
        (summarization, "SUMMARIES_DIR"),
        (todos, "TODOS_DIR"),
    ):
        path = tmp_path / name.lower()
        path.mkdir()
        monkeypatch.setattr(module, name, path)
    for env in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(env, raising=False)
    monkeypatch.setattr(summarization, "_jobs", {})
    monkeypatch.setattr(local_model, "is_supported", lambda: True)
    monkeypatch.setattr(local_model, "model_size", lambda model: 6_000_000_000)
    monkeypatch.setattr(local_model, "session", lambda model: nullcontext())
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
        raise LLMError("The local model stopped.")

    monkeypatch.setattr(summarization, "generate_json", fail)
    client.post(URL, json={"template_id": "general"})

    job = wait_for_job(client)
    assert (job["status"], job["error"]) == ("failed", "The local model stopped.")


def answer_in_turn(monkeypatch, *answers) -> list[str]:
    """Gives each request the next answer. Returns the system prompts sent."""
    systems: list[str] = []

    def answer(provider, model, api_key, system, prompt, schema):
        systems.append(system)
        reply = answers[len(systems) - 1]
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(summarization, "generate_json", answer)
    return systems


SECOND = ANSWER | {
    "decisions": [],
    "todos": [{"task": "Order the cake", "owner": "Anyone", "due": ""}],
}


def todos_of(summary: dict) -> list[tuple[str, str | None]]:
    return [(t["task"], t["owner"]) for s in summary["sections"] for t in s["todos"]]


def test_the_local_model_is_asked_again_for_the_todos_only(client, monkeypatch):
    systems = answer_in_turn(monkeypatch, ANSWER, SECOND)
    summary = summarize(client)

    assert len(systems) == 2
    assert summarization.UNCLAIMED_RULES not in systems[0]
    assert summarization.UNCLAIMED_RULES in systems[1]
    assert todos_of(summary) == [("Order the cake", None)]
    decisions = next(s for s in summary["sections"] if s["title"] == "Decisions")
    assert decisions["items"]


def test_the_first_todos_are_kept_if_asking_again_fails(client, monkeypatch):
    answer_in_turn(monkeypatch, ANSWER, LLMError("ran on"))

    assert ("Email partners", "Speaker 2") in todos_of(summarize(client))


def test_a_cloud_model_is_asked_once(client, monkeypatch):
    client.patch("/api/summary/settings", json={"provider": "openai"})
    client.patch("/api/summary/settings", json={"api_key": "sk-test"})
    systems = answer_in_turn(monkeypatch, ANSWER)
    summarize(client)

    assert len(systems) == 1


def test_long_meetings_are_summarized_in_parts_locally(client, prompts, monkeypatch):
    monkeypatch.setattr(summarization, "_LOCAL_TRANSCRIPT_TOKENS", 40)
    write_transcript(*[f"Point number {i} is about budgets." for i in range(12)])
    storage.save_note(ID, "my note")
    summarize(client)

    # The parts and their merge, then all of it again for the to-dos.
    first, again = prompts[: len(prompts) // 2], prompts[len(prompts) // 2 :]
    assert len(first) == len(again)
    *parts, merge = first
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


@pytest.mark.parametrize(
    ("chosen", "used"), [("one-on-one", "one-on-one"), ("deleted", "standup")]
)
def test_a_projects_own_template_is_used(client, chosen, used):
    client.patch("/api/summary/settings", json={"template_id": "standup"})
    project = library.Project(id="p", name="P", createdAt="", templateId=chosen)
    library.save_projects(library.Projects(projects=[project], assignments={ID: "p"}))
    summarization.summarize_automatically(ID)

    assert wait_for_job(client)["status"] == "done"
    assert client.get(URL).json()["template_id"] == used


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
    [
        ("is_supported", False, "Apple Silicon"),
        ("model_size", None, "isn't downloaded"),
    ],
)
def test_waits_for_the_user_when_setup_is_missing(
    client, monkeypatch, missing, value, reason
):
    monkeypatch.setattr(local_model, missing, lambda *args: value)
    summarization.summarize_automatically(ID)

    assert reason in wait_for_job(client)["error"]


def test_an_ollama_model_name_from_before_falls_back_to_the_default():
    settings = SummarySettings(models={"local": "gemma4:e4b"})
    assert settings.model_for("local") == DEFAULT_MODELS["local"]
    settings.models["local"] = "mlx-community/gemma-4-E2B-it-qat-4bit"
    assert settings.model_for("local") == DEFAULT_MODELS["local"]
    settings.models["local"] = "mlx-community/some-model"
    assert settings.model_for("local") == "mlx-community/some-model"


def test_waits_while_another_meeting_is_recorded(client, monkeypatch):
    monkeypatch.setitem(recordings._active_recorders, "other", None)
    summarization.summarize_automatically(ID)

    assert "Another recording" in wait_for_job(client)["error"]


@pytest.mark.parametrize("owner", ["Nobody", "No one", "Unassigned"])
def test_a_todo_nobody_took_has_no_owner(client, monkeypatch, owner):
    write_transcript(f"{owner} has picked that up.")
    todo = {"task": "Redo the screenshots", "owner": owner, "due": ""}
    monkeypatch.setitem(ANSWER, "todos", [todo])

    todos_section = section(summarize(client), "To-dos")

    assert todos_section["todos"][0]["owner"] is None


def test_hosted_models_need_a_key_but_no_memory(client, monkeypatch):
    set_free_memory(monkeypatch, 0)
    client.patch("/api/summary/settings", json={"provider": "openai"})
    summarization.summarize_automatically(ID)
    assert "API key" in wait_for_job(client)["error"]

    client.patch("/api/summary/settings", json={"api_key": "sk-test"})
    summarization.summarize_automatically(ID)
    assert wait_for_job(client)["status"] == "done"


def test_speakers_named_while_a_summary_is_written_show_in_it(client, monkeypatch):
    """A summary doesn't wait for names, so they often arrive while it runs."""

    def answer(*args, **kwargs):
        transcription.rename_speaker(ID, "Speaker 1", "Priya")
        return {"overview": "Speaker 1 will send the report."}

    monkeypatch.setattr(summarization, "generate_json", answer)
    summarization.summarize_automatically(ID)
    assert wait_for_job(client)["status"] == "done"

    summary = client.get(URL).json()
    assert "Priya will send the report." in [s["text"] for s in summary["sections"]]
    assert not summary["outdated"]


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


def test_the_local_model_is_given_the_schema(monkeypatch):
    sent = []

    def generate(*args, **kwargs):
        sent.append(args)
        return '{"a": 1}'

    monkeypatch.setattr(local_model, "generate", generate)
    schema = {"type": "object"}
    result = llm.generate_json("local", "org/model", None, "sys", "prompt", schema)

    assert result == {"a": 1}
    assert sent == [("sys", "prompt", schema, llm.MAX_OUTPUT_TOKENS)]


@pytest.mark.parametrize("provider", ["openai", "openrouter"])
def test_chat_completions_request(monkeypatch, provider):
    reply = {"choices": [{"message": {"content": '{"a": 1}'}, "finish_reason": "stop"}]}
    request, result = call(provider, monkeypatch, reply)

    assert result == {"a": 1}
    assert request["headers"]["Authorization"] == "Bearer key"
    assert request["json"]["response_format"]["json_schema"]["strict"] is True
    assert ("provider" in request["json"]) == (provider == "openrouter")


@pytest.mark.parametrize(
    ("status", "message"),
    [(401, "rejected the API key"), (404, "no model"), (429, "limit")],
)
def test_provider_errors_are_explained(monkeypatch, status, message):
    with pytest.raises(LLMError, match=message):
        call("openai", monkeypatch, {"error": {"message": "x"}}, status)


def test_cut_off_or_invalid_answers_are_errors(monkeypatch):
    cut = {"choices": [{"message": {"content": '{"a"'}, "finish_reason": "length"}]}
    with pytest.raises(LLMError, match="complete summary"):
        call("openai", monkeypatch, cut)
    bad = {"choices": [{"message": {"content": "hello"}, "finish_reason": "stop"}]}
    with pytest.raises(LLMError, match="wasn't usable"):
        call("openai", monkeypatch, bad)


def test_hosted_provider_without_a_key(monkeypatch):
    with pytest.raises(LLMError, match="Add your Anthropic API key"):
        llm.generate_json("anthropic", "m", None, "s", "p", {})


def test_settings_file_round_trips(prompts):
    save_settings(SummarySettings(provider="anthropic", auto=False))
    loaded = summary_settings.load_settings()
    assert (loaded.provider, loaded.auto) == ("anthropic", False)


PASTED = """# Launch plan
## Summary
Speaker 2 will email partners.
## To-dos
- [ ] Email partners (owner: Speaker 2)
"""


def paste(client, text=PASTED):
    return client.put(URL, json={"template_id": "general", "text": text})


def test_a_pasted_summary_replaces_the_meetings_summary(client):
    prompt = client.get(f"{URL}/prompt", params={"template_id": "general"})
    assert "Yes, I'll email partners." in prompt.text

    meta = storage.load_meta(ID)
    assert meta
    meta.named_by = "default"
    storage.save_meta(meta)

    body = paste(client).json()
    assert body["provider"] == "imported"
    assert not body["outdated"]
    assert body["sections"][1]["todos"][0]["owner"] == "Speaker 2"
    meta = storage.load_meta(ID)
    assert meta and meta.name == "Launch plan"
    job = client.get("/api/summary/jobs").json()[ID]
    assert job["status"] == "done" and job["has_summary"]


def test_pasting_nothing_keeps_the_summary(client):
    summarize(client)
    assert paste(client, "  ").status_code == 422
    assert client.get(URL).json()["provider"] == "local"


def test_an_automatic_summary_leaves_a_pasted_one_alone(client, prompts):
    paste(client)
    save_settings(SummarySettings())
    summarization.summarize_automatically(ID)
    assert client.get(URL).json()["provider"] == "imported"
    assert not prompts


def section(summary: dict, title: str) -> dict:
    return next(s for s in summary["sections"] if s["title"] == title)


def edit(client, expected: dict, origins: list | None = None, **changes):
    body = {
        "expected": expected,
        "section": {**expected, **changes},
        "todo_origins": origins or [],
    }
    return client.patch(f"{URL}/sections/{expected['title']}", json=body)


def statuses() -> dict[str, str]:
    return {t.task: t.status for t in todos.list_todos()}


def test_editing_a_line_keeps_the_summary_current(client):
    summary = summarize(client)

    res = edit(client, section(summary, "Decisions"), items=["Launch on 1 April", "  "])

    assert res.status_code == 200
    saved = client.get(URL).json()
    assert section(saved, "Decisions")["items"] == ["Launch on 1 April"]
    assert saved["edited"] is True
    assert saved["outdated"] is False


def test_an_edit_of_a_section_that_changed_is_refused(client):
    old = section(summarize(client), "Decisions")
    edit(client, old, items=["First"])

    assert edit(client, old, items=["Second"]).status_code == 409


def test_done_todos_stay_done_when_others_are_added_removed_and_reworded(client):
    old = section(summarize(client), "To-dos")
    ids = {t.task: t.id for t in todos.list_todos()}
    todos.set_status([ids["Write the report"]], todos.TodoStatus.DONE)
    _, report, _, slides = old["todos"]

    res = edit(
        client,
        old,
        origins=[1, 3, None],
        todos=[
            report,
            {**slides, "task": "Send the final slides"},
            {"task": "Order lunch", "owner": "Priya", "due": None},
        ],
    )

    assert res.status_code == 200
    assert statuses() == {
        "Write the report": "done",
        "Send the final slides": "open",
        "Order lunch": "open",
        "Email partners": "deleted",
        "Book a room": "deleted",
    }
    listed = {t.task: t for t in todos.list_todos()}
    assert listed["Send the final slides"].id == ids["Send slides"]
    assert listed["Write the report"].position == 0
    assert listed["Order lunch"].position == 2


def test_a_todo_the_user_added_stays_open_after_regenerating(client):
    old = section(summarize(client), "To-dos")
    added = {"task": "Order lunch", "owner": None, "due": None}
    edit(client, old, origins=[0, 1, 2, 3, None], todos=[*old["todos"], added])

    summarize(client)

    assert statuses()["Order lunch"] == "open"
    assert client.get(URL).json()["edited"] is False


def test_an_edited_summary_is_not_replaced_automatically(client):
    old = section(summarize(client), "Decisions")
    edit(client, old, items=["Mine"])

    summarization.summarize_automatically(ID)

    assert section(client.get(URL).json(), "Decisions")["items"] == ["Mine"]


def test_marked_moments_are_sent_and_get_a_section(client, prompts, monkeypatch):
    meta = storage.load_meta(ID)
    assert meta is not None
    meta.marks = [1.5]
    storage.save_meta(meta)
    monkeypatch.setitem(ANSWER, "marked", ["The launch date was agreed."])

    summary = summarize(client)

    assert "<marked>" in prompts[-1]
    assert section(summary, "Marked moments")["items"] == [
        "The launch date was agreed."
    ]


def test_without_marks_nothing_is_said_about_them(client, prompts):
    titles = [s["title"] for s in summarize(client)["sections"]]

    assert "<marked>" not in prompts[-1]
    assert "Marked moments" not in titles


def lines(*texts: str) -> list[TranscriptSegment]:
    return [
        TranscriptSegment(start=i * 5, end=i * 5 + 4, speaker="Speaker 1", text=t)
        for i, t in enumerate(texts)
    ]


def test_sources_are_the_lines_sharing_the_rarest_words():
    segments = lines(
        "Morning, how was the weekend?",
        "Pretty good, we went hiking.",
        "So when are we launching the billing page?",
        "I think the thirty first of March works.",
        "Fine, ship the billing page on 31 March.",
        "Anyway, the coffee machine is broken again.",
        "Someone should call facilities.",
    )

    (passage,) = find_sources("Launch the billing page on 31 March", segments)

    assert [line.line for line in passage] == [2, 3, 4]


def test_no_source_is_shown_for_words_nobody_said():
    segments = lines("Morning all.", "The weather is nice.")

    assert find_sources("Renegotiate the supplier contract", segments) == []


def test_sources_are_served_for_a_line(client):
    res = client.get(f"{URL}/sources", params={"text": "Email partners"})

    assert [line["line"] for line in res.json()[0]] == [1]
