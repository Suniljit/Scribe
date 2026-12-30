from typing import Any

from fastapi import APIRouter

from app import model_downloads

router = APIRouter(prefix="/api/setup", tags=["setup"])


@router.get("/models")
def model_status() -> dict[str, Any]:
    return model_downloads.status()


@router.post("/models/download")
def download_models() -> dict[str, Any]:
    model_downloads.start_download()
    return model_downloads.status()
