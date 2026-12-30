# Transcribe

A fully local meeting recorder and transcriber: record your microphone plus
speaker audio (e.g. Microsoft Teams calls), then transcribe with a local
speech model and speaker diarization — nothing leaves your
machine unless you choose a hosted model for summaries. The packaged app asks
GitHub whether a newer version is out, and sends nothing about you.

- Backend: Python / FastAPI, `sounddevice` for recording, NVIDIA Parakeet
  (via `parakeet-mlx`) or Whisper (via `whisperx`) for transcription, and
  NVIDIA Nemotron or pyannote for speaker diarization
- Frontend: Vite + React + TypeScript + shadcn/ui + Tailwind
- macOS app: Electron shell that spawns the same backend and loads the same
  frontend

## Prerequisites

To run Scribe from this repo. The [packaged app](#packaging-the-macos-app) needs
no other installs.

- [`uv`](https://docs.astral.sh/uv/) (Python package/venv manager)
- Node.js 20+
- No account for the models. Speaker labels while recording, and a backup for
  labels afterwards, come with Scribe
  ([ADR 0015](docs/adr/0015-bundled-speaker-model.md)). These are downloaded when
  first used:

  | Model | Parameters | Disk size |
  | --- | --- | --- |
  | [`mlx-community/parakeet-tdt-0.6b-v2`](https://huggingface.co/mlx-community/parakeet-tdt-0.6b-v2) (default on Apple Silicon) | ~0.6B | ~2.5 GB |
  | Whisper `large-v3-turbo` (default on other machines) | ~0.8B | ~1.6 GB |
  | [`Systran/faster-whisper-large-v3`](https://huggingface.co/Systran/faster-whisper-large-v3) | ~1.55B | ~3.1 GB |
  | [`mlx-community/Nemotron-3-Diarization`](https://huggingface.co/mlx-community/Nemotron-3-Diarization) (speaker labels after a recording, on Apple Silicon) | ~0.1B | ~200 MB |

- **Speaker audio** (e.g. Teams call audio) is captured automatically, no
  setup required — Scribe uses native OS capture (see
  [ADR 0007](docs/adr/0007-native-audio-capture.md)):

  - **macOS app**: the first time you record, macOS will prompt for a
    microphone and system-audio permission — accept both once. System audio
    is also used to remove the call's echo from your mic when you're on
    speakers (macOS 14.2+, see
    [ADR 0008](docs/adr/0008-system-wide-echo-cancellation.md)).
  - **Browser**: on Chrome or Edge, clicking Record will ask you to share
    your screen — audio is captured, no video is recorded or stored. Safari,
    Firefox, and older macOS/Chrome combinations don't support this, so
    recording falls back to microphone-only automatically (a banner in the
    app will say so).
  - If your browser doesn't support screen-share audio capture at all (very
    old browsers), Scribe falls back to the original manual device picker
    described in [ADR 0001](docs/adr/0001-system-audio-capture.md), which
    still works if you already have
    [BlackHole](https://github.com/ExistentialAudio/BlackHole) or a similar
    loopback driver installed and routed via a Multi-Output Device.

- **Summaries** (optional): download the model under Settings > Summaries (about
  7 GB). On a Mac without [Ollama](https://ollama.com/download), Scribe downloads
  that too, for its own use. On other systems, install it first. Scribe starts
  Ollama for each summary and stops it afterwards. You can instead use OpenAI,
  Anthropic or OpenRouter with your own API key, in which case the cleaned-up
  transcript and your notes are sent to that provider. See
  [ADR 0011](docs/adr/0011-ai-summaries.md).

## Setup

```bash
make setup
```

This installs every dependency. You only need to do this once. API keys for
summaries go in the app's Settings.

For development, `backend/.env` can hold keys and overrides instead. See
`backend/.env.example`. A key saved in Settings wins over one set there.

The first time Scribe opens on a Mac with no meetings, a short guide tests the
microphone and call audio, downloads the models and sets up summaries. Open it
again from Settings > Setup guide.

## Running

Run these from the repo root. Each one first installs dependencies that changed,
so after a `git pull` you only need the command itself.

| Command | What it does |
| --- | --- |
| `make app` | Builds the front end if it changed, then runs the macOS app |
| `make app-dev` | Runs the macOS app and reloads it as you edit the front end |
| `make web` | Runs Scribe at [http://localhost:5174](http://localhost:5174), reloading as you edit |

To free disk space, `make clean` deletes build output and test caches, and
`make clean-all` also deletes installed dependencies, which `make setup` brings
back. Neither touches your recordings. Close Scribe first.

Quit the macOS app with Cmd+Q, which also stops everything the command started.
Stop `make web` with Ctrl+C. Run only one of the three at a time, because they
share ports. `make` on its own lists every command.

To flag something important, press Control + Option + M from any app, or click
**Mark moment**. Afterwards, click the flag on the meeting to hear it from 15
seconds before. You can change the shortcut in Settings.

While recording, the bar at the top shows how loud you and the call are, and says
if one side has been silent. **Pause** leaves out everything until you click
**Resume**, though macOS still shows the microphone as in use. The menu bar shows
the recording time, with Pause and Stop commands. You can close the window: recording continues until you stop it or quit.

To correct a transcript, double-click a line to edit its words, or click the
speaker's name on a line to move it to someone else. An existing summary is then
marked out of date. Transcribing again discards the corrections.

When a Teams, Slack or Zoom call starts, the app asks whether to record it
(macOS 14.2+), and stops that recording when the call ends. Scribe must be running, but its window can be closed. Calls in a
browser tab aren't detected. Turn it off under Settings > Calls. See
[ADR 0012](docs/adr/0012-call-detection.md).

## Packaging the macOS app

```bash
make package
```

This writes a `.dmg` to `electron/dist/`. Open it and drag Scribe to
Applications. It needs an Apple Silicon Mac with macOS 15 or later, and nothing
else installed. The first launch downloads Python and its packages (about 400 MB),
which can take several minutes.

The packaged app keeps its recordings, transcripts and settings in
`~/Library/Application Support/Scribe`, separate from `backend/data/`. To move to
another Mac, quit Scribe and copy its `data` folder across.

The app isn't signed with an Apple certificate, so macOS blocks it on other Macs,
and may ask for microphone and system-audio permission again after you install a
new build. To allow it, try to open it, then click Open Anyway in System Settings >
Privacy & Security.

## Releasing a new version

```bash
make release VERSION=0.2.0
```

This tags the latest `main` on GitHub, which builds the `.dmg` and publishes it under
[Releases](https://github.com/Suniljit/Scribe/releases) a few minutes later. Local
changes aren't included. The installed apps then show that a new version is available.
To update a Mac, download the `.dmg`, quit Scribe, and drag the new one to
Applications, replacing the old one. Recordings and settings stay.

If a change means that older saved files can't be read as they are, add a conversion.
See [ADR 0014](docs/adr/0014-data-format-and-releases.md).

## Development setup

This repo uses [pre-commit](https://pre-commit.com) for lint hooks on commit
and type-check/test hooks on push. Install them once with `make hooks`. To run
every lint, type check and test yourself, use `make check`.

## Notes

- The first transcription downloads the speech model weights
  (over 2.5 GB) — this can take a while depending on your connection.
- On Apple Silicon, transcription defaults to Parakeet (English only) on the
  GPU. Other machines default to Whisper large-v3-turbo on the CPU. Pick
  Whisper large-v3 in Settings, or set `TRANSCRIBE_MODEL` in `backend/.env`
  to change the default. See
  [ADR 0009](docs/adr/0009-parakeet-default-model.md).
- On Apple Silicon, NVIDIA's Nemotron model tells speakers apart after a recording.
  If it can't be downloaded, or there may be more than its limit of 8 people, the
  bundled pyannote model does it. Set `TRANSCRIBE_SPEAKER_MODEL=community-1` in
  `backend/.env` to always use pyannote. See
  [ADR 0016](docs/adr/0016-nemotron-speaker-model.md).
- With Real-time transcription on in Settings (the default), text appears while
  you record with a first guess at who is speaking, which is checked again when
  you stop. See [ADR 0013](docs/adr/0013-live-speaker-labels.md) and
  [ADR 0010](docs/adr/0010-live-transcription.md).
- Name a speaker once and Scribe suggests that name when it hears the same voice
  in a later meeting. Voices are stored only on your computer, and Settings lists
  them so you can delete any. See [ADR 0017](docs/adr/0017-voice-memory.md).
- Add names, acronyms and product terms under Vocabulary in Settings, and new
  transcripts spell them your way. Transcribing takes about twice as long while the
  list is not empty. See [ADR 0018](docs/adr/0018-custom-vocabulary.md).
- Recordings are saved as FLAC, which loses nothing. Older WAV recordings are
  converted the next time Scribe opens. **Delete audio** on a meeting removes only
  its audio, and Settings can do that for audio older than a number of days. See
  [ADR 0020](docs/adr/0020-smaller-recordings.md).
- If Scribe quits or crashes while recording, it restores the audio so far the
  next time it opens. With Real-time transcription on, it transcribes it too.
- Whisper models are CPU-only (no MPS support in the underlying CTranslate2
  runtime), and large-v3 runs slower than real time. Their word alignment and
  speaker diarization run on plain PyTorch and default to MPS when
  available; set `TRANSCRIBE_AUX_DEVICE=cpu` to force them back to CPU. See
  [ADR 0006](docs/adr/0006-mps-alignment-diarization.md).
- Recordings, transcripts, summaries, to-dos, projects and options are stored under `backend/data/` and are never
  committed to git.
