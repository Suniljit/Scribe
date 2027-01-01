# Transcribe

A fully local meeting recorder and transcriber: record your microphone plus
speaker audio (e.g. Microsoft Teams calls), then transcribe with a local
speech model and speaker diarization — nothing leaves your
machine unless you choose a hosted model for summaries. The packaged app asks
GitHub whether a newer version is out, and sends nothing about you.

- Backend: Python / FastAPI, `sounddevice` for recording, NVIDIA Parakeet
  (via `parakeet-mlx`) for transcription, and NVIDIA Nemotron for
  speaker diarization
- Frontend: Vite + React + TypeScript + shadcn/ui + Tailwind
- macOS app: Electron shell that spawns the same backend and loads the same
  frontend

## Prerequisites

To run Scribe from this repo. The [packaged app](#packaging-the-macos-app) needs
no other installs.

- A Mac with Apple Silicon. Transcription runs on MLX, so it works nowhere else,
  and only for English.
- [`uv`](https://docs.astral.sh/uv/) (Python package/venv manager)
- Node.js 26 (the version in `.nvmrc`)
- No account for the models. Speaker labels while recording, and a backup for
  labels afterwards, come with Scribe
  ([ADR 0015](docs/adr/0015-bundled-speaker-model.md)). These are downloaded when
  first used:

  | Model | Parameters | Disk size |
  | --- | --- | --- |
  | [`mlx-community/parakeet-tdt-0.6b-v2`](https://huggingface.co/mlx-community/parakeet-tdt-0.6b-v2) (transcription) | ~0.6B | ~2.5 GB |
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
  7 GB). It runs on a Mac with Apple Silicon, in a helper that only lives while a
  summary is being written, and there is nothing else to install. You can instead
  use OpenAI, Anthropic or OpenRouter with your own API key, in which case the
  cleaned-up transcript and your notes are sent to that provider. If an earlier
  version used Ollama for you, you can remove its models with `ollama rm` or
  delete `~/.ollama`, if nothing else uses them. See
  [ADR 0019](docs/adr/0019-mlx-summaries.md).
- **Summaries from another AI** (optional): on a meeting, **Use another AI**
  copies the transcript, your notes and the template's instructions to paste into
  ChatGPT, GitHub Copilot or similar, and saves the answer you paste back as the
  meeting's summary. Scribe sends nothing anywhere for this.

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

What you can do in the app, including the shortcuts, is in
[Using Scribe](docs/using-scribe.md).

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
every lint, type check and test yourself, use `make check`. Features still to be
tried on a Mac are listed in [docs/mac-testing.md](docs/mac-testing.md).

## Credits

Scribe is built on these models. The app lists them under Settings > Help and about.

| Model | By | Used for | Licence |
| --- | --- | --- | --- |
| [WeSpeaker ResNet34 voice model](https://huggingface.co/pyannote/wespeaker-voxceleb-resnet34-LM) | [WeSpeaker](https://github.com/wenet-e2e/wespeaker), packaged by [pyannoteAI](https://www.pyannote.ai) | Telling voices apart while you record, and remembering named voices. [Comes with Scribe](backend/speaker-model/README.md), converted to ONNX | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [Parakeet TDT 0.6B v2](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2) | NVIDIA | Transcription, [converted to MLX](https://huggingface.co/mlx-community/parakeet-tdt-0.6b-v2) by mlx-community | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [Nemotron 3 Diarization](https://huggingface.co/nvidia/Nemotron-3-Diarization) | NVIDIA | Speaker labels after a recording, [converted to MLX](https://huggingface.co/mlx-community/Nemotron-3-Diarization) by mlx-community | [OpenMDW 1.1](https://openmdw.ai/license/1-1/) |
| [Gemma 4 E4B](https://huggingface.co/google/gemma-4-E4B-it) | Google DeepMind | Summaries on your Mac, [quantized and converted to MLX](https://huggingface.co/mlx-community/gemma-4-E4B-it-qat-4bit) by mlx-community | [Apache 2.0](https://ai.google.dev/gemma/docs/gemma_4_license) |

The voice model is described by Wang et al., 2023. The code that runs
Nemotron is adapted from [mlx-audio](https://github.com/Blaizzy/mlx-audio) by Prince
Canuma ([MIT](backend/app/nemotron-license.txt)).
