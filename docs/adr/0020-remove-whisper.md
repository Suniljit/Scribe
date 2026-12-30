# ADR 0020: Remove Whisper

## Status
Accepted. Amends [ADR 0002](0002-transcription-stack.md) and
[ADR 0009](0009-parakeet-default-model.md).

## Context
Parakeet has been the default since ADR 0009, and Whisper large-v3 stayed as a
slow choice in Settings. It came through `whisperx`, which added packages to the
first launch download and held `huggingface-hub` below 1.0, so newer MLX
packages could not be installed next to it.

## Decision
- Parakeet TDT 0.6B v2 is the only transcription model. The model choice in
  Settings and the `TRANSCRIBE_MODEL` setting are gone.
- Remove `whisperx`. Scribe now depends on `pyannote.audio` directly, runs the
  community-1 pipeline itself and matches speakers to transcript lines itself.

## Consequences
- Only English can be transcribed.
- Transcription needs a Mac with Apple Silicon. The packaged app is built only
  for that.
- 14 packages fewer to install.
- A large-v3 model downloaded earlier stays in the Hugging Face cache until the
  user deletes it.
