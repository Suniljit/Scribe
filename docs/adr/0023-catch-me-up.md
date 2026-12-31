# ADR 0023: Recaps during a call

## Status
Accepted.

## Context
Someone who loses track during a call wants to know what was just said. A recap
has to be made while Scribe records and transcribes, next to Teams or Slack, on a
Mac with 16 GB of memory.

## Decision
- **On demand only.** A button on the live transcript. Nothing runs or holds
  memory until it is clicked.
- **The summary model and provider.** No second model to download. The local model
  is loaded for one recap and then quit, as for summaries (ADR 0019).
- **Last 5 minutes.** Taken from the live transcript, so it needs Real-time
  transcription. A 15 minute recap was tried and dropped: asked for 6 to 10
  points the model wrote 18, and capped at 8 it lost the end of the meeting.
- **The end is given twice.** Asked only for a summary, the model often left out
  what was being talked about last. It now gets the last minute on its own as
  well, and answers it in a field of its own.
- **Never waits for a summary.** It says one is being written instead.
- **Not saved.** A recap is stale within minutes.

No free-memory check: the click is the user's choice, as with the summary button.

## Measurements
M3 Pro, 18 GB, gemma-4-E4B QAT 4-bit, made-up talk, first version of the prompt,
Teams and Slack closed. The final prompt took 37 s for a first recap.

| | 5 minutes | 15 minutes |
|---|---|---|
| Time | 14 s (35 s for the first) | 17 s |
| Model memory, peak | 6.6 GB | 6.7 GB |

- Parakeet's process adds 2.7 GB, so about 9.4 GB is in use during a recap.
  Swap grew from 1.7 to 4.8 GB over the test, partly from other apps.
- A 10 s clip took 0.17 s to transcribe alone. During a recap the median was
  0.17 to 0.31 s and the worst 1.1 s. Audio is queued, so none is lost.

## Consequences
- On a 16 GB Mac with a call app open, a local recap will likely make macOS swap.
  A smaller model or a hosted provider would avoid that.
- Local recaps need Apple Silicon, like local summaries.
