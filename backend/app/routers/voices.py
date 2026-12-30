from fastapi import APIRouter

from app import voice_memory
from app.models import SavedVoice

router = APIRouter(prefix="/api", tags=["voices"])


@router.get("/voices", response_model=list[SavedVoice])
def list_voices() -> list[SavedVoice]:
    return voice_memory.saved_voices()


@router.delete("/voices", response_model=list[SavedVoice])
def delete_voice(name: str) -> list[SavedVoice]:
    voice_memory.forget(name)
    return voice_memory.saved_voices()


@router.get("/recordings/{recording_id}/speaker-suggestions")
def speaker_suggestions(recording_id: str) -> dict[str, str]:
    return voice_memory.suggest(recording_id)
