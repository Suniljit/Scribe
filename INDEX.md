---
indexed_commit: f2b9235504549797d7d00cda19c9bb8d1e5c9a38
last_updated: 2026-12-30
---

# INDEX.md

High-level map of this repo — what each top-level folder and root file covers. Read this first when navigating; update it when a change adds, removes, or repurposes a folder or file.

## Folders

- `.claude/` — Claude Code project config; `launch.json` defines the `frontend` dev-server preview target.
- `backend/` — Python/FastAPI service: recording, transcription (Parakeet), diarization, and the HTTP/WS API.
  - `app/` — application code: `main.py` (FastAPI app), `recorder.py` (audio capture/mixdown), `recovery.py` (finishes recordings, including ones cut off by a crash), `transcription.py` (Parakeet transcription and speaker labels), `live.py` (transcription during recording), `nemotron.py` (speaker labels after a recording), `voices.py` (live speaker labels), `voice_memory.py` (voices of named speakers, to suggest names later), `call_detection.py` (notices Teams/Slack/Zoom calls), `audio.py` (reads recordings), `audio_files.py` (compresses and deletes saved audio), `media_import.py` (takes the sound out of an imported file), `model_downloads.py` (fetches the models for the first launch guide), `audio_devices.py`, `storage.py`, `data_format.py` (converts older saved files), `library.py` (projects, options and vocabulary), `vocabulary.py` (makes transcripts spell the user's words), `updates.py` (checks for a newer version), `exports.py` (files to download), `search.py` (words in all meetings), `models.py`, `config.py`, `errors.py`. Summaries: `summarization.py` (jobs, prompts), `summary_import.py` (summaries written by another AI tool), `summary_templates.py` (the built-in ones), `template_store.py` (the user's changes and own templates), `summary_settings.py`, `transcript_cleaning.py`, `speaker_names.py` (puts renamed speakers into saved summaries), `summary_sources.py` (finds the transcript lines behind a line of a summary), `recap.py` (recaps the last minutes of a call in progress), `llm.py` (model providers), `model_lists.py` (the models Settings offers), `local_model.py` (downloads the local model and runs the helper that uses it), `summary_worker.py` (the helper: runs the model with MLX in its own process). `todos.py` keeps the to-dos of all summaries and what the user did to each.
    - `routers/` — API route modules: `calls.py`, `devices.py`, `imports.py`, `library.py`, `recordings.py`, `search.py`, `setup.py`, `transcripts.py`, `summaries.py`, `todos.py`, `voices.py`.
  - `speaker-model/` — the model that labels speakers after a recording, shipped with Scribe.
  - `tests/` — pytest suite covering drift correction, bleed dedup, downloads, storage, and the routers.
  - `data/` — local runtime data (recordings/transcripts output).
- `docs/` — project documentation: PRD, ADRs, and research notes (see sections below).
- `electron/` — Electron shell (`src/main.js`, `preload.js`, `backend.js`, `setup.js` for the packaged app's first launch, `page.js` which serves the frontend build) that spawns the Python backend and loads the frontend build as a macOS app. `call-prompt*` is the floating "record this call?" window, `mark-moment.js` and `mark-notice*` the shortcut that flags a moment and its confirmation, `menu-bar.js` the menu bar item, `app-menu.js` the app's menu and its shortcuts, `note-window.js` the small notes box over a call, and `recording-shortcut.js` the shortcuts taken only while recording. `scripts/fetch-uv.sh` downloads the `uv` that the packaged app ships.
- `frontend/` — Vite + React + TypeScript UI (shadcn/ui + Tailwind). App shell: sidebar (projects/unassigned/settings nav) + topbar + screen router in `App.tsx`, glassmorphic theme tokens in `index.css`.
  - `src/components/` — `AudioPlayer`, `CatchUp` (the recap button on the live transcript), `DeviceSelector`, `NewRecordingModal`, `ProjectDialog`, `ChatPanel`, `DownloadMenu` (format choice for transcripts and summaries), `SummarySettingsCard`, `ModelPicker` (the drop-down of summary models), `SecretField` (write-only key input), `NameSpeakersDialog` (asks who spoke before a summary), `MeetingRow` (one meeting in a list, used by Home and the meeting lists), `LastTimeCard` (the previous meeting of a project), `OpenTodoList` (to-dos that can be checked off where they are shown, used by it and Home), `OwnerPicker` (changes who owns a to-do), `AttentionList` (meetings stuck or unfinished, on Home), `MarkedMoments` (moments flagged during a call), `ManualNotesPanel` (notes typed by the user, docked beside a meeting), `NoteBox` (the same notes in the small window over a call), `LibraryGate` (loads projects and options before the app shows), `AboutCard`, `CreditsCard` (who made the models Scribe uses), `SetupGuide` (first launch), `LiveTranscriptView`, `TranscriptView` and `TranscriptLine` (the transcript and its editing), `SpeakerNames` (renames speakers), `SummaryView` with `SummarySectionCard` (one section, edited in place) and `SummarySources` (the transcript lines behind a line), `ExternalAiDialog` (copy to another AI and paste its summary back), `SavedVoicesCard` (remembered voices in Settings), `VocabularyCard` (words to spell the user's way), `common.tsx` (Spinner/StatusChip/EmptyState), plus `ui/` (shadcn primitives) and:
    - `settings/` — `SettingsNav` (the list of sections beside Settings, and the section wrapper).
    - `layout/` — `AppNotices` (updates and unreadable meetings), `AppSidebar`, `AppTopbar`, `RecordingBanner`, `SkippedSummaryNotice` (why a meeting wasn't summarized).
    - `screens/` — `HomeScreen`, `MeetingListScreen` (project detail/unassigned), `MeetingScreen`, `TodosScreen` (to-dos of all meetings, with history), `TemplatesScreen` (summary templates, edited in `TemplateDialog`), `SearchScreen` (results while the sidebar search box has text), `SettingsScreen`.
  - `src/lib/` — `api.ts` (backend client), `capture.ts` (browser audio capture), `utils.ts`, `theme.tsx` (light/dark), `dates.ts` (local days, times and lengths), `manualNotes.ts` (autosaves typed notes to the backend), `summaries.ts` (summary jobs), `todos.ts` (to-dos of all meetings), `lastTime.ts` (which meeting and to-dos a recap shows), `attention.ts` (which meetings need attention), `speakerSuggestions.ts` (saved names that sound like a meeting's speakers), `library.ts` (loads and saves projects and options), `projects.ts`/`settings.ts`, `speakers.ts` (speaker colours and labels), `unnamedSpeakers.ts` (speakers still to be named), `meetingStatus.ts` (a meeting's state), `chat.ts` (frontend-only). Chat is hidden by `CHAT_ENABLED` in `chat.ts`.
- `scripts/` — `run-together.sh`, which the Makefile uses to run two processes and stop both together. `version.sh` names a build and `release.sh` publishes one.
- `.github/workflows/` — `package.yml` builds the macOS app on GitHub and publishes releases.

## Root files

| File | Description |
|---|---|
| `README.md` | Setup and usage: prerequisites, model downloads, running backend/frontend/Electron app. |
| `Makefile` | The commands to install, run, package and check Scribe. Run `make` to list them. |
| `pyproject.toml` / `uv.lock` | Root Python project/lockfile (uv-managed). |
| `.pre-commit-config.yaml` | Pre-commit hook configuration. |

## Design

<!-- docs/design/ — rows written by /tech-docs -->

| Document | Status | Depends on | Description |
|---|---|---|---|
| [PRD](docs/design/prd.md) | draft | — | Problem, persona, scope, user stories, success metrics for Scribe |
| [App Flow](docs/design/app-flow.md) | draft | PRD | Onboarding, core loops, screen map, edge logic for Scribe |

## ADRs

<!-- docs/adr/ — records written by /domain-modeling -->

| ADR | Status | Description |
|---|---|---|
| [ADR-0001](docs/adr/0001-system-audio-capture.md) | superseded by 0007 | System audio capture via loopback device (BlackHole) |
| [ADR-0002](docs/adr/0002-transcription-stack.md) | amended by 0009, 0015, 0021 | Transcription stack — whisperx (faster-whisper large-v3 + pyannote) |
| [ADR-0003](docs/adr/0003-electron-backend-packaging.md) | accepted | Electron shells out to a uv-managed Python backend |
| [ADR-0004](docs/adr/0004-per-track-transcription.md) | accepted | Per-track transcription with independent diarization |
| [ADR-0005](docs/adr/0005-bleed-transcript-dedup.md) | accepted | Post-hoc transcript-level dedup for mic/speaker bleed |
| [ADR-0006](docs/adr/0006-mps-alignment-diarization.md) | accepted | Use MPS for word alignment and speaker diarization |
| [ADR-0007](docs/adr/0007-native-audio-capture.md) | accepted | Native OS audio capture, replacing BlackHole (supersedes ADR-0001) |
| [ADR-0008](docs/adr/0008-system-wide-echo-cancellation.md) | proposed | Live system-wide echo cancellation on Electron 39 (amends ADR-0005, ADR-0007) |
| [ADR-0009](docs/adr/0009-parakeet-default-model.md) | accepted | Parakeet as the default transcription model on Apple Silicon (amends ADR-0002) |
| [ADR-0010](docs/adr/0010-live-transcription.md) | accepted | Live transcription in pause-bounded clips |
| [ADR-0011](docs/adr/0011-ai-summaries.md) | accepted | Meeting summaries with a local model or a hosted one (runtime replaced by ADR-0018) |
| [ADR-0012](docs/adr/0012-call-detection.md) | proposed | Detect calls from which app is using the microphone |
| [ADR-0013](docs/adr/0013-live-speaker-labels.md) | accepted | Live speaker labels from voiceprints (amends ADR-0010) |
| [ADR-0014](docs/adr/0014-data-format-and-releases.md) | accepted | Numbered data format with backups, and releases on GitHub |
| [ADR-0015](docs/adr/0015-bundled-speaker-model.md) | accepted | Speaker model shipped with Scribe, without a Hugging Face token (amends ADR-0002) |
| [ADR-0016](docs/adr/0016-nemotron-speaker-model.md) | accepted | NVIDIA Nemotron for speaker labels on Apple Silicon (amends ADR-0015) |
| [ADR-0017](docs/adr/0017-voice-memory.md) | accepted | Remembering named speakers' voices to suggest their names in later meetings |
| [ADR-0018](docs/adr/0018-custom-vocabulary.md) | accepted | Custom vocabulary through Parakeet phrase boosting (amends ADR-0009) |
| [ADR-0019](docs/adr/0019-mlx-summaries.md) | accepted | Local summaries with MLX instead of Ollama (amends ADR-0011) |
| [ADR-0020](docs/adr/0020-smaller-recordings.md) | accepted | FLAC recordings, and deleting old audio |
| [ADR-0021](docs/adr/0021-remove-whisper.md) | accepted | Remove Whisper and whisperx; Parakeet is the only transcription model |
| [ADR-0022](docs/adr/0022-import-files.md) | accepted | Importing audio and video files, decoded with PyAV |
| [ADR-0023](docs/adr/0023-catch-me-up.md) | accepted | Recaps of the last few minutes during a call, with the summary model |
| [ADR-0024](docs/adr/0024-editing-and-checking-summaries.md) | accepted | Editing summaries, finding the transcript lines behind them, and marked moments |
| [ADR-0025](docs/adr/0025-editing-summary-templates.md) | accepted | Changing the built-in summary templates and adding new ones |

## Research

| Document | Description |
|---|---|
| [System audio capture options](docs/research/system-audio-capture-options.md) | Alternatives to BlackHole for macOS system audio capture, feeding ADR-0007 |
| [Mic/speaker bleed dedup](docs/research/mic-speaker-bleed-dedup.md) | Deduplicating acoustic mic/speaker bleed in the merged transcript, feeding ADR-0005 |
| [Call audio capture and echo](docs/research/call-audio-capture-and-echo.md) | How VoiceBox, FluidVoice, Granola and others capture call audio and handle speaker echo, with ranked fixes for Scribe |
