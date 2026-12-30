from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import data_format
from app.recovery import recover_in_background
from app.routers import (
    calls,
    devices,
    hugging_face,
    library,
    recordings,
    search,
    summaries,
    todos,
    transcripts,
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
        recover_in_background()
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

app.include_router(calls.router)
app.include_router(devices.router)
app.include_router(hugging_face.router)
app.include_router(library.router)
app.include_router(recordings.router)
app.include_router(transcripts.router)
app.include_router(summaries.router)
app.include_router(search.router)
app.include_router(todos.router)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}
