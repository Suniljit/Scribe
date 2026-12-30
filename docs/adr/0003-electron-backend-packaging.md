# ADR 0003: Electron shells out to a uv-managed Python backend

## Status
Accepted

## Context
The macOS app needs the same Python backend (FastAPI + whisperx + torch +
pyannote) as the browser version. Bundling a full Python + PyTorch + CUDA/MPS
runtime inside an Electron app (e.g. via PyInstaller) is possible but adds
significant packaging complexity and multi-GB app size, and duplicates what
`uv` already does well.

## Decision
The Electron main process (`electron/src/backend.js`) spawns the backend as
a subprocess via `uv run uvicorn app.main:app --port 8000`, polls
`/api/health` until it responds, then loads the frontend. This requires `uv`
to be installed on the host machine — the same requirement as running the
backend directly for local development.

## Consequences
- Simpler build: the Electron app packages the frontend build output and the
  backend source tree (see `electron/package.json` `extraResources`), not a
  frozen Python interpreter.
- The end user (or installer) must have `uv` on `PATH`. This is acceptable
  for a local-first developer/power-user tool; revisit with a bundled Python
  runtime (e.g. PyInstaller or `python-build-standalone`) if wider
  non-technical distribution is needed later.
- Electron and the browser frontend hit the exact same local API, so there is
  no behavioral drift between the two frontends.

## Amendment (2026-12-30): what the packaged app reads and writes
- The packaged app installs its Python packages on launch with `uv sync` and
  writes nothing inside its bundle. The venv, recordings and settings live in
  `~/Library/Application Support/Scribe`, so an update doesn't delete them and
  the bundle's signature stays valid.
- Only the backend's code and lockfile are packaged. `backend/.env` and
  `backend/data/` hold tokens, API keys and meetings, and are left out.
- The page is served from `scribe://app`, which the backend accepts requests
  from. A `file://` page can't load its assets or call the backend.

## Amendment (2026-12-30): nothing else to install
- The packaged app ships its own `uv` (about 15 MB compressed), pinned by
  `electron/scripts/fetch-uv.sh`. `uv` downloads its own Python too, into
  `~/Library/Application Support/Scribe`. Running from the repo still needs `uv`.
- The Python packages stay out of the `.dmg`. They unpack to over 1 GB, and PyAV,
  which WhisperX brings in, includes the x264 and x265 libraries. Those are GPL,
  which would put conditions on a public download.
- Recordings are read with `soundfile` instead of the `ffmpeg` command.
- macOS 15 is the minimum, because the locked MLX has no builds for older versions.
