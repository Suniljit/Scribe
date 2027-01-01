from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field

from app import local_model, model_lists, storage, template_store
from app.errors import LLMError
from app.exports import MEDIA_TYPES, SummaryFormat, export_summary
from app.models import (
    EditSectionRequest,
    SourceLine,
    SummarizeRequest,
    SummaryJob,
    SummaryResult,
    TranscriptResult,
)
from app.summarization import (
    SummaryChanged,
    get_summary,
    import_summary,
    list_jobs,
    prompt_for_another_ai,
    start_summary,
)
from app.summary_settings import (
    DEFAULT_MODELS,
    KeySource,
    Provider,
    load_settings,
    save_settings,
)
from app.summary_sources import find_sources
from app.summary_templates import SummaryTemplate
from app.template_store import (
    DEFAULT_TEMPLATE_ID,
    InvalidTemplate,
    TemplateInput,
    TemplateView,
    get_template,
)
from app.todos import edit_summary
from app.transcription import get_result

router = APIRouter(prefix="/api", tags=["summaries"])


class ProviderInfo(BaseModel):
    model: str
    default_model: str
    key_source: KeySource | None


class SettingsView(BaseModel):
    """What the UI may see. API keys are write-only."""

    provider: Provider
    auto: bool
    template_id: str
    providers: dict[Provider, ProviderInfo]


class SettingsPatch(BaseModel):
    provider: Provider | None = None
    auto: bool | None = None
    template_id: str | None = None
    # Applied to `target`, or to the current provider without one. An empty
    # string goes back to the default model, or forgets the key.
    target: Provider | None = None
    model: str | None = None
    api_key: str | None = None


def _view() -> SettingsView:
    settings = load_settings()
    return SettingsView(
        provider=settings.provider,
        auto=settings.auto,
        template_id=settings.template_id,
        providers={
            p: ProviderInfo(
                model=settings.model_for(p),
                default_model=default,
                key_source=settings.key_source(p),
            )
            for p, default in DEFAULT_MODELS.items()
        },
    )


@router.get("/summary/templates", response_model=list[TemplateView])
def list_templates() -> list[TemplateView]:
    return template_store.list_templates()


@router.post("/summary/templates", response_model=TemplateView)
def create_template(body: TemplateInput) -> TemplateView:
    try:
        return template_store.create_template(body)
    except InvalidTemplate as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.put("/summary/templates/{template_id}", response_model=TemplateView)
def update_template(template_id: str, body: TemplateInput) -> TemplateView:
    try:
        return template_store.update_template(template_id, body)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Template not found") from exc
    except InvalidTemplate as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/summary/templates/{template_id}", response_model=list[TemplateView])
def delete_template(template_id: str) -> list[TemplateView]:
    """Deletes a template the user made, or puts a built-in one back as it was."""
    try:
        template_store.delete_template(template_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Template not found") from exc
    settings = load_settings()
    if get_template(settings.template_id) is None:
        settings.template_id = DEFAULT_TEMPLATE_ID
        save_settings(settings)
    return template_store.list_templates()


@router.get("/summary/settings", response_model=SettingsView)
def get_settings() -> SettingsView:
    return _view()


@router.patch("/summary/settings", response_model=SettingsView)
def update_settings(patch: SettingsPatch) -> SettingsView:
    settings = load_settings()
    if patch.provider is not None:
        settings.provider = patch.provider
    if patch.auto is not None:
        settings.auto = patch.auto
    if patch.template_id is not None:
        if get_template(patch.template_id) is None:
            raise HTTPException(status_code=422, detail="Unknown template")
        settings.template_id = patch.template_id
    target = patch.target or settings.provider
    if patch.model is not None:
        settings.models[target] = patch.model.strip()
    if patch.api_key is not None:
        settings.api_keys[target] = patch.api_key.strip()
    save_settings(settings)
    return _view()


@router.get("/summary/models", response_model=list[model_lists.ModelChoice])
def list_models(provider: Provider) -> list[model_lists.ModelChoice]:
    try:
        return model_lists.list_models(provider, load_settings().key_for(provider))
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/summary/local")
def local_model_status() -> dict[str, Any]:
    return local_model.status(load_settings().model_for("local"))


@router.post("/summary/local/download")
def download_local_model() -> dict[str, Any]:
    model = load_settings().model_for("local")
    local_model.start_download(model)
    return local_model.status(model)


@router.get("/summary/jobs", response_model=dict[str, SummaryJob])
def summary_jobs() -> dict[str, SummaryJob]:
    return list_jobs()


@router.post("/recordings/{recording_id}/summary", response_model=SummaryJob)
def summarize(recording_id: str, body: SummarizeRequest) -> SummaryJob:
    transcript, template = _inputs(recording_id, body.template_id)
    return start_summary(recording_id, transcript, template)


class ImportRequest(BaseModel):
    text: str = Field(max_length=500_000)
    template_id: str


def _inputs(
    recording_id: str, template_id: str
) -> tuple[TranscriptResult, SummaryTemplate]:
    transcript = get_result(recording_id)
    if transcript is None:
        raise HTTPException(status_code=404, detail="Transcript not found")
    template = get_template(template_id)
    if template is None:
        raise HTTPException(status_code=422, detail="Unknown template")
    return transcript, template


@router.get("/recordings/{recording_id}/summary/prompt")
def summary_prompt(recording_id: str, template_id: str) -> PlainTextResponse:
    transcript, template = _inputs(recording_id, template_id)
    return PlainTextResponse(prompt_for_another_ai(recording_id, transcript, template))


@router.put("/recordings/{recording_id}/summary", response_model=SummaryResult)
def save_imported_summary(recording_id: str, body: ImportRequest) -> SummaryResult:
    transcript, template = _inputs(recording_id, body.template_id)
    try:
        import_summary(recording_id, transcript, template, body.text)
    except LLMError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return read_summary(recording_id)


@router.get("/recordings/{recording_id}/summary", response_model=SummaryResult)
def read_summary(recording_id: str) -> SummaryResult:
    summary = get_summary(recording_id)
    if summary is None:
        raise HTTPException(status_code=404, detail="Summary not found")
    return summary


@router.patch(
    "/recordings/{recording_id}/summary/sections/{title:path}",
    response_model=SummaryResult,
)
def edit_summary_section(
    recording_id: str, title: str, body: EditSectionRequest
) -> SummaryResult:
    try:
        edit_summary(recording_id, title, body)
    except SummaryChanged as exc:
        raise HTTPException(
            status_code=409,
            detail="The summary changed while you were editing it. Try again.",
        ) from exc
    return read_summary(recording_id)


@router.get(
    "/recordings/{recording_id}/summary/sources", response_model=list[list[SourceLine]]
)
def summary_sources(recording_id: str, text: str) -> list[list[SourceLine]]:
    """The passages of the transcript closest to a line of the summary."""
    transcript = get_result(recording_id)
    if transcript is None:
        raise HTTPException(status_code=404, detail="Transcript not found")
    return find_sources(text, transcript.segments)


@router.get("/recordings/{recording_id}/summary/download")
def download_summary(
    recording_id: str, format: SummaryFormat, notes: bool = False
) -> Response:
    meta = storage.load_meta(recording_id)
    summary = get_summary(recording_id)
    if meta is None or summary is None:
        raise HTTPException(status_code=404, detail="Summary not found")
    return Response(
        content=export_summary(
            meta, summary, format, storage.load_note(recording_id) if notes else ""
        ),
        media_type=MEDIA_TYPES[format],
    )
