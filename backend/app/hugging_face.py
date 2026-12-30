"""The user's Hugging Face token, which the gated speaker models need."""

import os
from pathlib import Path
from typing import Literal

import httpx

from app.config import DATA_DIR
from app.storage import write_private

SPEAKER_MODEL = "pyannote/speaker-diarization-3.1"
# Everything gated that the speaker pipeline downloads. pyannote.audio 4 takes one
# part from community-1 whichever pipeline is loaded.
GATED_MODELS = (
    SPEAKER_MODEL,
    "pyannote/segmentation-3.0",
    "pyannote/speaker-diarization-community-1",
)

KeySource = Literal["saved", "environment"]


def _path() -> Path:
    return DATA_DIR / "hugging-face-token"


def _saved_token() -> str | None:
    path = _path()
    return path.read_text().strip() or None if path.exists() else None


def get_token() -> str | None:
    """Read on every use, because it can change in Settings while the app runs."""
    return _saved_token() or os.environ.get("HF_TOKEN") or None


def token_source() -> KeySource | None:
    if _saved_token():
        return "saved"
    return "environment" if os.environ.get("HF_TOKEN") else None


def save_token(token: str) -> None:
    """An empty string forgets the saved token."""
    if token:
        write_private(_path(), token)
    else:
        _path().unlink(missing_ok=True)


def find_problem() -> str | None:
    """Ask Hugging Face whether the token can download the speaker models.
    Returns what the user should fix, or None when nothing is wrong."""
    token = get_token()
    if token is None:
        return None
    blocked = []
    try:
        with httpx.Client(timeout=10) as client:
            for model in GATED_MODELS:
                response = client.get(
                    f"https://huggingface.co/api/models/{model}/auth-check",
                    headers={"Authorization": f"Bearer {token}"},
                )
                if response.status_code == 401:
                    return "Hugging Face doesn't recognize this token. Create a new one and save it here."
                if response.status_code == 403:
                    blocked.append(model)
                else:
                    response.raise_for_status()
    except httpx.HTTPError:
        return "Couldn't reach Hugging Face to check this token."
    if blocked:
        return (
            f"This token can't open {', '.join(blocked)}. Accept the terms on each "
            "model's page, and make sure the token's type is \"Read\"."
        )
    return None
