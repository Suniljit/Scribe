# ADR 0002: Transcription stack — whisperx (faster-whisper large-v3 + pyannote)

## Status
Accepted. The default model is amended by
[ADR 0009](0009-parakeet-default-model.md), and the speaker model and its token by
[ADR 0015](0015-bundled-speaker-model.md). Whisper was later removed: see
[ADR 0020](0020-remove-whisper.md).

## Context
Requirements: fully local transcription, accuracy prioritized over speed,
speaker diarization, and a peak RAM budget of ~10GB. CTranslate2 (used by
faster-whisper) has no Apple GPU (MPS) backend, so inference runs on CPU.

## Decision
Use [whisperx](https://github.com/m-bain/whisperX), which bundles:
- `faster-whisper` running the Whisper **large-v3** model for transcription
  accuracy,
- forced word-level alignment,
- a `pyannote.audio` speaker-diarization pipeline, wired together via
  `whisperx.assign_word_speakers` to produce per-segment speaker labels.

`WHISPER_COMPUTE_TYPE=int8` (backend/app/config.py) keeps large-v3's peak RAM
around 3-4GB on CPU, well within the 10GB budget, while keeping accuracy
close to float32.

Diarization requires a Hugging Face access token, set in the app's Settings
(`HF_TOKEN` in the environment is a fallback), with access to the gated
`pyannote/speaker-diarization-3.1` model and the models it loads — the model
weights are still downloaded once and run entirely locally afterward; no
audio ever leaves the machine.

## Consequences
- First transcription run downloads the whisper and pyannote model weights
  (several GB) and requires that token; documented in the README.
- Transcription is CPU-bound and slower than real-time, which is an accepted
  tradeoff given the stated preference for accuracy over speed.
- Swapping to a smaller Whisper model later only requires changing the
  `TRANSCRIBE_MODEL`/`TRANSCRIBE_WHISPER_COMPUTE` env vars. The
  whisper stage itself stays on CPU as long as it runs on CTranslate2 — see
  [ADR 0006](0006-mps-alignment-diarization.md) for the alignment/diarization
  stages, which are plain-PyTorch and do use MPS.
