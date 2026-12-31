import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import library, template_store
from app.routers import summaries
from app.summary_import import parse_summary
from app.summary_settings import load_settings
from app.summary_templates import TEMPLATES, output_schema
from app.template_store import get_template

URL = "/api/summary/templates"


@pytest.fixture
def client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setattr(library, "DATA_DIR", tmp_path)
    monkeypatch.setattr("app.summary_settings.DATA_DIR", tmp_path)
    app = FastAPI()
    app.include_router(summaries.router)
    return TestClient(app)


def body(name: str = "Retro", *titles: str) -> dict:
    return {
        "name": name,
        "description": "What went well",
        "sections": [
            {"title": t, "kind": "list", "guidance": ""}
            for t in titles or ("Went well",)
        ],
    }


def as_input(template: dict) -> dict:
    return {k: template[k] for k in ("name", "description", "sections")}


def test_a_new_template_is_listed_and_always_has_todos(client: TestClient) -> None:
    created = client.post(URL, json=body("  Retro ", "Went well", "Decisions")).json()

    assert created["name"] == "Retro" and not created["builtin"]
    assert [s["key"] for s in created["sections"]] == [
        "went_well",
        "decisions",
        "todos",
    ]
    assert created["sections"][0]["guidance"] == "Went well"
    assert client.get(URL).json()[-1] == created
    template = get_template(created["id"])
    assert template and "todos" in output_schema(template)["properties"]
    pasted = parse_summary(
        "## Went well\n- Shipping\n## Action items\n- Book a room", template, []
    )
    assert [s.title for s in pasted.sections] == ["Went well", "To-dos"]
    assert pasted.sections[1].todos[0].task == "Book a room"


def test_keys_are_unique_and_never_taken_by_scribes_own(client: TestClient) -> None:
    created = client.post(URL, json=body("T", "Title", "Marked", "A b", "A_b c")).json()
    keys = [s["key"] for s in created["sections"]]
    assert len(set(keys)) == len(keys)
    assert keys == ["title_2", "marked_2", "a_b", "a_b_c", "todos"]


def test_saving_a_builtin_unchanged_leaves_it_as_it_came(client: TestClient) -> None:
    for template in client.get(URL).json():
        saved = client.put(f"{URL}/{template['id']}", json=as_input(template)).json()
        assert saved == template and not saved["changed"]


def test_a_builtin_can_be_changed_and_put_back(client: TestClient) -> None:
    general = client.get(URL).json()[0]
    edited = as_input(general) | {"description": "Mine"}

    saved = client.put(f"{URL}/general", json=edited).json()

    assert saved["changed"] and saved["builtin"]
    general_now = get_template("general")
    assert general_now and general_now.description == "Mine"
    assert len(client.get(URL).json()) == len(TEMPLATES)
    after = client.delete(f"{URL}/general").json()
    assert after[0] == general


def test_deleting_the_default_template_goes_back_to_general(client) -> None:
    created = client.post(URL, json=body()).json()
    client.patch("/api/summary/settings", json={"template_id": created["id"]})

    client.delete(f"{URL}/{created['id']}")

    assert get_template(created["id"]) is None
    assert load_settings().template_id == template_store.DEFAULT_TEMPLATE_ID
    assert client.delete(f"{URL}/{created['id']}").status_code == 404
    assert client.put(f"{URL}/{created['id']}", json=body()).status_code == 404


@pytest.mark.parametrize(
    "invalid",
    [
        body(" "),
        body("general"),
        body("T", " "),
        body("T", "Risks", "risks:"),
        body("T", "To-dos"),
        body("T", "Marked moments"),
        body("T", *[f"S{i}" for i in range(13)]),
        {"name": "T", "sections": []},
    ],
)
def test_templates_that_would_not_work_are_refused(client, invalid) -> None:
    assert client.post(URL, json=invalid).status_code == 422
    assert len(client.get(URL).json()) == len(TEMPLATES)


def test_a_damaged_file_is_kept_and_the_builtins_still_work(client, tmp_path) -> None:
    (tmp_path / "summary-templates.json").write_text("nonsense")

    assert len(client.get(URL).json()) == len(TEMPLATES)
    assert list(tmp_path.glob("summary-templates.unreadable-*"))
