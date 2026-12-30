from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from app import ollama, storage
from app.exports import MEDIA_TYPES, SummaryFormat, export_summary
from app.hugging_face import KeySource
from app.models import SummarizeRequest, SummaryJob, SummaryResult
from app.summarization import get_summary, list_jobs, start_summary
from app.summary_settings import (
    DEFAULT_MODELS,
    Provider,
    load_settings,
    save_settings,
)
from app.summary_templates import TEMPLATES, SummaryTemplate, get_template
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


@router.get("/summary/templates", response_model=list[SummaryTemplate])
def list_templates() -> list[SummaryTemplate]:
    return TEMPLATES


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


@router.get("/summary/local")
def local_model_status() -> dict[str, Any]:
    return ollama.status(load_settings().model_for("local"))


@router.post("/summary/local/download")
def download_local_model() -> dict[str, Any]:
    model = load_settings().model_for("local")
    ollama.start_download(model)
    return ollama.status(model)


@router.get("/summary/jobs", response_model=dict[str, SummaryJob])
def summary_jobs() -> dict[str, SummaryJob]:
    return list_jobs()


@router.post("/recordings/{recording_id}/summary", response_model=SummaryJob)
def summarize(recording_id: str, body: SummarizeRequest) -> SummaryJob:
    transcript = get_result(recording_id)
    if transcript is None:
        raise HTTPException(status_code=404, detail="Transcript not found")
    template = get_template(body.template_id)
    if template is None:
        raise HTTPException(status_code=422, detail="Unknown template")
    return start_summary(recording_id, transcript, template)


@router.get("/recordings/{recording_id}/summary", response_model=SummaryResult)
def read_summary(recording_id: str) -> SummaryResult:
    summary = get_summary(recording_id)
    if summary is None:
        raise HTTPException(status_code=404, detail="Summary not found")
    return summary


@router.get("/recordings/{recording_id}/summary/download")
def download_summary(recording_id: str, format: SummaryFormat) -> Response:
    meta = storage.load_meta(recording_id)
    summary = get_summary(recording_id)
    if meta is None or summary is None:
        raise HTTPException(status_code=404, detail="Summary not found")
    return Response(
        content=export_summary(meta, summary, format),
        media_type=MEDIA_TYPES[format],
    )
