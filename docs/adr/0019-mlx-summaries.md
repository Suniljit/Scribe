# ADR 0019: Local summaries with MLX instead of Ollama

## Status
Accepted. Amends [ADR 0011](0011-ai-summaries.md). Which build of the model to
default to is still being compared.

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
- **Model:** `mlx-community/gemma-4-e4b-it-4bit`, pinned to a revision. Settings
  takes any MLX model on Hugging Face. Ollama names saved by earlier versions fall
  back to the default.
- **One at a time:** a second local summary waits for the first.
- **Cleanup:** the copy of Ollama that Scribe downloaded is deleted on start. An
  Ollama the user installed, and its models, are left alone.

## Measurements
M3 Pro, 18 GB, on made-up meetings of about 1,100 and 7,400 tokens:
- 22 to 29 s a summary when the Mac had free memory, about 40 s when it was
  already swapping. Peak MLX memory 5.0 to 5.3 GB.
- The helper's packages take 403 MB and the model 5.2 GB.
- **Quality is weak.** In six runs, a rejected idea was recorded once, a to-do
  nobody took was missed or given to someone every time, and 4 to 6 of 7 to-dos
  were right. One run got three ticket counts wrong. Ollama was not run on the
  same meetings, so this doesn't show which runtime is better.

## Consequences
- Local summaries need Apple Silicon. Other machines lose them.
- People who used the Ollama model download a new one, about 5 GB.
- Scribe has to keep a second lockfile up to date.
