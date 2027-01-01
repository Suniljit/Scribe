"""The summary templates the user sees: the built-in ones, as the user changed
them, and the ones they made."""

import re
import threading
import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.library import load_file, save_file
from app.summary_templates import TEMPLATES, TODOS, SummaryTemplate, TemplateSection

DEFAULT_TEMPLATE_ID = "general"
MAX_SECTIONS = 12

_FILE = "summary-templates.json"
_lock = threading.Lock()
_BUILTIN = {template.id: template for template in TEMPLATES}

# A section that keeps a built-in title keeps its key, which the model sees and
# which lets a pasted summary use other names for the same heading.
_KNOWN_KEYS = {
    section.title.lower(): section.key
    for template in TEMPLATES
    for section in template.sections
}
# Used by Scribe itself, so no section of the user's may take them.
_RESERVED_KEYS = {"title", "marked", "todos"}
_RESERVED_TITLES = {"todos", "markedmoments"}


class Saved(BaseModel):
    templates: list[SummaryTemplate] = []


class SectionInput(BaseModel):
    title: str = Field(max_length=60)
    kind: Literal["text", "list", "todos"]
    guidance: str = Field(default="", max_length=600)
    always_show: bool = False


class TemplateInput(BaseModel):
    name: str = Field(max_length=40)
    description: str = Field(default="", max_length=120)
    sections: list[SectionInput] = Field(max_length=MAX_SECTIONS + 1)


class TemplateView(SummaryTemplate):
    builtin: bool
    # A built-in one that differs from how it came, so it can be put back.
    changed: bool


class InvalidTemplate(ValueError):
    pass


def _saved() -> dict[str, SummaryTemplate]:
    return {t.id: t for t in load_file(_FILE, Saved).templates}


def _write(saved: dict[str, SummaryTemplate]) -> None:
    save_file(_FILE, Saved(templates=list(saved.values())))


def _all(saved: dict[str, SummaryTemplate]) -> list[SummaryTemplate]:
    builtin = [saved.get(t.id, t) for t in TEMPLATES]
    return builtin + [t for t in saved.values() if t.id not in _BUILTIN]


def _view(template: SummaryTemplate) -> TemplateView:
    original = _BUILTIN.get(template.id)
    return TemplateView(
        **template.model_dump(),
        builtin=original is not None,
        changed=original is not None and template != original,
    )


def list_templates() -> list[TemplateView]:
    with _lock:
        return [_view(t) for t in _all(_saved())]


def get_template(template_id: str) -> SummaryTemplate | None:
    with _lock:
        return next((t for t in _all(_saved()) if t.id == template_id), None)


def create_template(new: TemplateInput) -> TemplateView:
    with _lock:
        saved = _saved()
        template = _build(f"custom-{uuid.uuid4().hex}", new, _all(saved))
        saved[template.id] = template
        _write(saved)
        return _view(template)


def update_template(template_id: str, changed: TemplateInput) -> TemplateView:
    with _lock:
        saved = _saved()
        existing = _all(saved)
        if all(t.id != template_id for t in existing):
            raise KeyError(template_id)
        template = _build(template_id, changed, existing)
        if template == _BUILTIN.get(template_id):
            saved.pop(template_id, None)
        else:
            saved[template_id] = template
        _write(saved)
        return _view(template)


def delete_template(template_id: str) -> None:
    """A built-in template goes back to how it came instead."""
    with _lock:
        saved = _saved()
        if saved.pop(template_id, None) is not None:
            _write(saved)
        elif template_id not in _BUILTIN:
            raise KeyError(template_id)


def add_templates(others: list[SummaryTemplate]) -> None:
    """Adds templates from a backup. One changed here stays as it is."""
    with _lock:
        saved = _saved()
        for template in others:
            if template.id in saved:
                continue
            taken = {t.name.lower() for t in _all(saved) if t.id != template.id}
            name, number = template.name, 2
            while name.lower() in taken:
                name, number = f"{template.name} ({number})", number + 1
            saved[template.id] = template.model_copy(update={"name": name})
        _write(saved)


def _line(text: str) -> str:
    return " ".join(text.split())


def _letters(title: str) -> str:
    """What tells two titles apart, as headings of a pasted summary."""
    return "".join(c for c in title.lower() if c.isalnum())


def _build(
    template_id: str, new: TemplateInput, existing: list[SummaryTemplate]
) -> SummaryTemplate:
    name = _line(new.name)
    if not name:
        raise InvalidTemplate("Give the template a name.")
    if any(t.id != template_id and t.name.lower() == name.lower() for t in existing):
        raise InvalidTemplate(f'There\'s already a template called "{name}".')

    sections: list[TemplateSection] = []
    titles: set[str] = set()
    keys = set(_RESERVED_KEYS)
    todos = None
    for section in new.sections:
        guidance = _line(section.guidance)
        # To-dos keep their title, which the To-dos page and pasted summaries
        # rely on. Only what to write in them can change.
        if section.kind == "todos":
            if todos is None:
                todos = TODOS.model_copy(
                    update={"guidance": guidance or TODOS.guidance}
                )
                sections.append(todos)
            continue
        title = _line(section.title)
        letters = _letters(title)
        if not letters:
            raise InvalidTemplate("Give every section a heading.")
        if letters in _RESERVED_TITLES:
            raise InvalidTemplate(f'Scribe adds "{title}" itself. Use another heading.')
        if letters in titles:
            raise InvalidTemplate(f'Two sections are called "{title}".')
        titles.add(letters)
        key = _key(title, keys)
        keys.add(key)
        sections.append(
            TemplateSection(
                key=key,
                title=title,
                kind=section.kind,
                guidance=guidance or title,
                always_show=section.always_show,
            )
        )
    if not titles:
        raise InvalidTemplate("Add at least one section besides To-dos.")
    if len(titles) > MAX_SECTIONS:
        raise InvalidTemplate(f"A template can have {MAX_SECTIONS} sections at most.")
    if todos is None:
        sections.append(TODOS)
    return SummaryTemplate(
        id=template_id,
        name=name,
        description=_line(new.description),
        sections=sections,
    )


def _key(title: str, taken: set[str]) -> str:
    """The name of the section's field in the model's answer."""
    base = _KNOWN_KEYS.get(title.lower())
    if base is None:
        base = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:40] or "section"
    key, number = base, 2
    while key in taken:
        key, number = f"{base}_{number}", number + 1
    return key
