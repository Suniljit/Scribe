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
- **Runtime:** `mlx-lm`, in a helper process (`backend/app/summary_worker.py`) that
  loads the model for one summary and is then killed, which returns all of its
  memory.
- **Packages:** `mlx-lm` and `llguidance` are ordinary backend dependencies. They
  couldn't be until WhisperX was removed, which held `huggingface-hub` below 1.0.
- **Schema:** `llguidance` limits each token to those that keep the answer
  matching the schema.
- **Model:** `mlx-community/gemma-4-E4B-it-qat-4bit`, pinned to a revision. Settings
  offers a short list to choose from (`backend/app/model_lists.py`), and keeps
  showing a model saved by an earlier version. Ollama names saved by earlier versions fall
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
- With its own copies of the packages, the helper took 403 MB. It now shares the
  backend's, so it adds less.

## Consequences
- Local summaries need Apple Silicon. Other machines lose them.
- People who used the Ollama model download a new one, about 7 GB.
- `mlx-lm` is pinned, because the helper relies on how it generates.

## Prompt trials, 2027-01-01
Tried on the made-up meetings in `backend/evals`, three runs each, to miss fewer
to-dos. The main miss was work nobody took being filed under risks or left out.

The closest candidate (`r12_unowned`: one sentence added to the to-do guidance,
and two rules added to the system prompt for the local model) against the app's
prompt:

| | Dev, app | Dev, candidate | Test, app | Test, candidate |
|---|---|---|---|---|
| To-dos found | 53 of 60 | 59 of 60 | 36 of 45 | 39 of 45 |
| Right owner | 53 | 59 | 36 | 39 |
| Decisions found | 14 of 18 | 15 of 18 | 18 of 21 | 15 of 21 |
| Extra to-dos | 0 | 0 | 0 | 1 |
| Rejected or changed ideas recorded | 0 | 0 | 0 | 0 |
| Average time | 20 s | 21 s | 25 s | 20 s |

- **Not adopted.** On the test meetings it lost decisions, mostly on one meeting
  where it often recorded one of three.
- Also tried on the dev meetings, with to-dos found of 60: longer to-do
  instructions (52), a second request for the to-dos alone (51, three extras, one
  runaway answer), asking for to-dos last (53), the sentence alone (56), one rule
  alone (55 to 57), three rules (57).
- A request asking only for missing to-dos ran on until stopped every time. Its
  prompt asked for one field while the schema required two.
- "Nobody" is no longer shown as a to-do's owner.

### The candidate's to-dos from a second request (adopted)
The app's request, then the candidate's, keeping only the second answer's to-dos.
Tried on 2027-01-01 on five meetings written beforehand (`new` in the evals),
three runs each, on an M3 Pro:

| | One request | Two |
|---|---|---|
| To-dos found, of 120 | 91 | 108 |
| Right owner | 85 | 103 |
| Decisions found, of 48 | 32 | 32 |
| Extra to-dos | 0 | 3, one put-off idea in every run |
| Average time | 32 s | 52 s |
| Peak memory of the model process | 8.0 GB | 8.3 GB |

Adopted for the local model only; cloud models are asked once. Not tried: a
meeting long enough to be summarized in parts, where every part is asked about
twice, and notes, marked moments or other templates. If the second request
fails, the first answer's to-dos are kept.
