# ADR 0009: Parakeet as the default transcription model on Apple Silicon

## Status
Accepted. Amends [ADR 0002](0002-transcription-stack.md).

## Context
ADR 0002 chose Whisper large-v3 for accuracy and accepted slower than real
time transcription on the CPU. In use, that wait is too long.

Published English word error rates, averaged over the Open ASR Leaderboard
datasets (lower is better):

| Model | Parameters | Average WER |
|---|---|---|
| Parakeet TDT 0.6B v2 (English only) | 0.6B | 6.05% |
| Parakeet TDT 0.6B v3 (25 languages) | 0.6B | 6.34% |
| Whisper large-v3 | 1.55B | about 7.4% |
| Whisper large-v3-turbo | 0.8B | 7.83% |

Sources: the [v2](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2) and
[v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) model cards,
[OpenWhispr](https://openwhispr.com/blog/parakeet-vs-whisper-vs-nemotron) for
large-v3, and
[Whisper Notes](https://whispernotes.app/blog/parakeet-v3-default-mac-model)
for turbo. Whisper Notes also measured a 5 minute podcast on an M4 Pro at
2.9 s for Parakeet v3 and 20.9 s for turbo.

## Decision
- On Apple Silicon, default to Parakeet TDT 0.6B v2 through `parakeet-mlx`,
  which runs on the GPU. v2 over v3 because Scribe only transcribes English.
- Elsewhere, default to Whisper large-v3-turbo through whisperx, since MLX
  needs Apple Silicon.
- Use Parakeet's own timestamps and skip the wav2vec2 alignment stage.
  Diarization is unchanged.
- Keep Whisper large-v3 as a choice in Settings. `TRANSCRIBE_MODEL` replaces
  `TRANSCRIBE_WHISPER_MODEL` for changing the backend's default.

## Consequences
- Diarization is likely the slowest stage now.
- Transcribing another language needs a Whisper model or Parakeet v3, plus a
  change to the hard-coded `"en"`.
- `avg_logprob` on Parakeet segments is the log of its confidence score, which
  isn't comparable with Whisper's. Bleed dedup (ADR 0005) only compares the
  two tracks of one job, which always use the same model.
