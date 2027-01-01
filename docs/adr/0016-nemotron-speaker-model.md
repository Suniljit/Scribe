# ADR 0016: NVIDIA Nemotron for speaker labels on Apple Silicon

## Status
Accepted. Amends [ADR 0015](0015-bundled-speaker-model.md). The community-1 backup was
removed by [ADR 0028](0028-voice-model-on-onnx-runtime.md).

## Context
In the tests of ADR 0015, NVIDIA's Nemotron 3 Diarization put more of each transcript
under the right person than pyannote's community-1 (97.8% against 96.2%) and was
about 30 times faster. The package that runs it on a Mac, `mlx-audio`, needs newer
libraries than `whisperx` allows.

## Decision
- On Apple Silicon, use Nemotron to label speakers after a recording. Live labels are
  unchanged ([ADR 0013](0013-live-speaker-labels.md)).
- Keep the part of `mlx-audio` that Scribe needs in `backend/app/nemotron.py`, instead
  of adding the package. Its MIT licence allows this.
- Download the model (about 200 MB, no account needed) on first use, at a fixed
  version.
- Use community-1 when Nemotron fails, for example without an internet connection
  the first time, and when all of its 8 speakers are used, because there may be more
  people. Other machines always use community-1, since MLX needs Apple Silicon.

## Checks
`nemotron.py` gives the same result as `mlx-audio` on 200 s of meeting audio, with the
network cut to one layer so that it runs without a GPU.

## Consequences
- Scribe has to follow up on fixes in `mlx-audio` by hand.
- Nemotron can merge people: in one 5 minute test clip with four people, it found one.
  Setting `TRANSCRIBE_SPEAKER_MODEL=community-1` goes back to pyannote.
