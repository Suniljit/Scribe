from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import audio_files, backup, data_format, local_model, media_import, trim
from app.config import DATA_DIR
from app.recovery import recover_in_background
from app.routers import (
    backups,
    calls,
    devices,
    imports,
    library,
    recordings,
    search,
    setup,
    storage_usage,
    summaries,
    todos,
    transcripts,
    voices,
)

_data_problem: str | None = None


@asynccontextmanager
async def _lifespan(_: FastAPI) -> AsyncIterator[None]:
    global _data_problem
    try:
        data_format.prepare()
    except data_format.DataProblem as exc:
        # Keep running to say what's wrong, but without touching the data.
        _data_problem = str(exc)
    else:
        # Saved by earlier versions, which needed it for speaker labels.
        (DATA_DIR / "hugging-face-token").unlink(missing_ok=True)
        local_model.remove_ollama_copy(DATA_DIR)
        media_import.delete_leftovers()
        # Before anything else reads or converts the audio.
        trim.finish_interrupted()
        backup.delete_leftovers()
        recover_in_background()
        audio_files.maintain_in_background()
    yield


app = FastAPI(title="Transcribe", lifespan=_lifespan)


@app.middleware("http")
async def _refuse_unusable_data(request: Request, call_next):
    if _data_problem is not None:
        return JSONResponse({"detail": _data_problem}, status_code=503)
    return await call_next(request)


# Added last so that it runs first, and the page can read the refusal above.
app.add_middleware(
    CORSMiddleware,
    # The dev server, then the page as the Electron app serves it.
    allow_origins=["http://localhost:5174", "http://127.0.0.1:5174", "scribe://app"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(backups.router)
app.include_router(calls.router)
app.include_router(devices.router)
app.include_router(imports.router)
app.include_router(library.router)
app.include_router(recordings.router)
app.include_router(transcripts.router)
app.include_router(summaries.router)
app.include_router(search.router)
app.include_router(setup.router)
app.include_router(storage_usage.router)
app.include_router(todos.router)
app.include_router(voices.router)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}
