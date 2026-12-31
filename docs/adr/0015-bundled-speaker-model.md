# ADR 0015: Ship the speaker model with Scribe

## Status
Accepted. Amends [ADR 0002](0002-transcription-stack.md). On Apple Silicon this model
is now the backup: see [ADR 0016](0016-nemotron-speaker-model.md).
The pipeline was removed by [ADR 0028](0028-voice-model-on-onnx-runtime.md).

## Context
The speaker pipeline used `pyannote/speaker-diarization-3.1`. Hugging Face only
gives it to signed-in users, so everyone needed an account, a token and the terms
of three models accepted before Scribe could label speakers.

## Decision
- Use `pyannote/speaker-diarization-community-1`, pyannote's newer pipeline, and
  keep its files (33 MB) in `backend/speaker-model/`. Its CC BY 4.0 licence allows
  this with credit, which the README there gives.
- Load it from disk. There is no token and no download.
- A token saved by an earlier version is deleted at launch.

## Results
Six AMI meetings (headset mix, four people each, about 3 hours in all) on a MacBook
Pro (M3 Pro, 18 GB). Error rate is DER without a collar, with overlapping speech
scored.

| | 3.1 | community-1 | Nemotron 3 Diarization |
|---|---|---|---|
| Speaking turns given to the right person | 89.7% | 90.4% | 94.0% |
| Error rate | 15.2% | 15.0% | 25.5% |
| Meetings with the right number of speakers | 4 of 6 | 4 of 6 | 5 of 6 |
| Time | 644 s | 622 s | 23 s |

NVIDIA's Nemotron 3 Diarization also needs no token. Its higher error rate is missed
speech, mostly pauses inside turns. That didn't show in Parakeet transcripts of 5
minutes from each meeting: 97.8% of transcript time got the right speaker with
Nemotron and 96.2% with community-1, and no segment went without one. Switching is
left for a separate change, because the package that runs it (`mlx-audio`) needs a
newer `huggingface-hub` than `whisperx` allows.

## Consequences
- Cloning the repository and the packaged app each grow by 33 MB.
- Speakers are labelled as fast as before.
