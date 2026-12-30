# ADR 0011: Meeting summaries with a local model through Ollama

## Status
Accepted. [ADR 0019](0019-mlx-summaries.md) replaces Ollama with MLX: the
Runtime, Installing it, Lifetime and Model decisions below no longer apply.

## Context
Summaries should run on a 16 GB MacBook by default, with larger hosted models
as an option. The Mac is often short of memory right after a call, so whatever
runs the model must not hold on to it.

Two models that fit were each run once through this pipeline, on the same made-up
meeting: 12 minutes, four people, a reversed decision, a to-do nobody owned and
a rejected idea (Q4_K_M weights, 4 CPU cores, no GPU).

| | Gemma 4 E4B | Qwen3.5 9B |
|---|---|---|
| Time | 116 s | 181 s |
| To-dos found, of 9 | 9 | 6 |
| Reversed launch date right | yes | yes |
| Unowned to-do | listed without an owner | only under open questions |

Three more Gemma runs through the app, with typed notes added, used the notes
and each caught eight of the nine to-dos, missing a different one. One of them
wrote "staging" where the speaker meant production. Summaries need a check
against the transcript, and the app says so.
One meeting can't rank models in general, but it shows Gemma is good enough to
start with. Times on a Mac's GPU will differ. Gemma's process took 6.0 GB with
a 32K context.

## Decision
- **Runtime:** Ollama. It runs on the Mac's GPU, enforces a JSON schema and
  downloads models. It is a separate process, so stopping it returns all of the
  memory, which an in-process runtime can't promise.
- **Installing it:** if the Mac has no Ollama, downloading the model in Settings
  first downloads a pinned Ollama (about 200 MB, checked against its SHA-256) into
  Scribe's data folder. An Ollama the user installed is used instead when there is
  one. It isn't in the `.dmg`, since summaries are optional.
- **Lifetime:** Scribe starts `ollama serve` for a summary and stops it after.
  If the user already runs Ollama, Scribe leaves it running and unloads only a
  model that wasn't loaded before.
- **Model:** `gemma4:e4b`, changeable in Settings.
- **Hosted models:** OpenAI, Anthropic or OpenRouter with the user's own key,
  stored in `backend/data/summary-settings.json` with mode 0600. The API never
  returns a key.
- **Cleaning:** fixed rules drop fillers, stutters, sound labels, audio checks
  and "yeah" replies that answer nothing, and merge consecutive lines from one
  speaker. On the meeting above, tokens fell 23%, from 2,255 to 1,726. When in
  doubt the rules keep text, because losing a "yes" can lose a decision.
- **Templates:** a list of sections, from which both the prompt and the output
  schema are built.
- **Grounding:** the user's typed notes are included and win on spelling. A
  to-do owner who appears in neither the transcript nor the notes is removed.
- **Meeting names:** the same request also asks for a short title, so naming costs
  no extra model run. It replaces the default name or an earlier generated one,
  never a name the user typed. Titles with a speaker label are dropped, because
  renaming the speaker later would leave the title wrong.
- **Renamed speakers:** the saved summary keeps the names the model wrote, plus
  who spoke each transcript line at the time. Reading a summary compares that
  with the transcript now and puts the current names in the text. So a rename
  needs no model, can be corrected or undone, and works while a summary is still
  being written. If the transcript was redone, old names stay as they were.
- **Automatic runs:** a summary starts when a transcript is ready. With a local
  model it is skipped, with the reason shown in the app, when Ollama or the
  model is missing, another recording is running, or free memory is below the
  model's size plus 512 MB. The transcription models are released first.
  Clicking Generate skips these checks.
- **Speaker names:** automatic summaries use whatever labels the transcript has.
  Clicking Generate first asks for the names of speakers still called
  "Speaker N", with a line of each to play. It can be skipped.
- **Long meetings:** above a 32K context (roughly two hours), a local summary is
  made in parts and then merged.

## Consequences
- Users download about 7 GB once.
- Transcribers already drop some fillers, so real savings may be below 23%.
- Small talk stays in, since rules can't tell it from content. The prompt asks
  the model to ignore it.
- The first transcription after a local summary reloads its model.
