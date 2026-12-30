# ADR 0019: Local summaries with MLX instead of Ollama

## Status
Accepted. Amends [ADR 0011](0011-ai-summaries.md).

## Context
Ollama is a second program that exists only to run one model. Scribe already
runs its transcription and speaker models with MLX, which can run language
models too.

Other options:
- **llama.cpp:** enforces a JSON schema itself, but is still a separate program
  to download, and had an open report of that failing with Gemma 4
  ([issue 22396](https://github.com/ggml-org/llama.cpp/issues/22396)).
- **Swift:** `mlx-swift-lm` runs on the same engine, so a rewrite gains little.
- **Apple's built-in model:** its 8,192-token window is too small for long
  meetings.

## Decision
- **Runtime:** `mlx-lm`, in a helper process (`backend/summarizer/worker.py`) that
  loads the model for one summary and is then killed, which returns all of its
  memory.
- **Its own environment:** `mlx-lm` needs `huggingface-hub` 1.3 or newer and
  `whisperx` needs one older than 1.0. Installing both together moves pyannote
  back a major version, which breaks speaker labels. The helper has its own
  lockfile, and `uv` installs it when the model is downloaded.
- **Schema:** `llguidance` limits each token to those that keep the answer
  matching the schema.
- **Model:** `mlx-community/gemma-4-E4B-it-qat-4bit`, pinned to a revision. Settings
  takes any MLX model on Hugging Face. Ollama names saved by earlier versions fall
  back to the default.
- **One at a time:** a second local summary waits for the first.
- **Cleanup:** the copy of Ollama that Scribe downloaded is deleted on start. An
  Ollama the user installed, and its models, are left alone.

## Measurements
M3 Pro, 18 GB, three runs each on two made-up meetings of about 1,100 and 7,400
tokens. Ollama ran `gemma4:e4b`, the model Scribe used before.

| | MLX 4-bit | MLX QAT 4-bit | Ollama |
|---|---|---|---|
| To-dos right, of 42 | 29 | 34 | 33 |
| Short meeting | 22-24 s | 29-37 s | 11-15 s |
| Long meeting | 25-29 s | 25-53 s | 9-18 s |
| Memory | 5.0-5.3 GB | 6.7-6.9 GB | 9.6 GB |
| Model download | 5.2 GB | 6.8 GB | 9.5 GB |

- The QAT build is the default: it matches Ollama on to-dos. It is slower than
  Ollama, for reasons not yet looked into.
- No setup was reliable. A to-do nobody took was never right, and a rejected idea
  was recorded once in 18 runs. That is for the prompt to improve, not the
  runtime.
- Two meetings are too few to read much into a few points. MLX's memory is its own
  peak count and Ollama's is what `ollama ps` reports, so compare them loosely.
- The helper's packages take 403 MB.

## Consequences
- Local summaries need Apple Silicon. Other machines lose them.
- People who used the Ollama model download a new one, about 7 GB.
- Scribe has to keep a second lockfile up to date.
