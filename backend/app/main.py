from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import (
    calls,
    devices,
    hugging_face,
    recordings,
    search,
    summaries,
    todos,
    transcripts,
)

app = FastAPI(title="Transcribe")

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
app.include_router(recordings.router)
app.include_router(transcripts.router)
app.include_router(summaries.router)
app.include_router(search.router)
app.include_router(todos.router)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}
