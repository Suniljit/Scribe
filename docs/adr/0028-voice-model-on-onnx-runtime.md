# ADR 0028: Run the voice model on ONNX Runtime and remove pyannote

## Status
Accepted. Amends [ADR 0013](0013-live-speaker-labels.md),
[ADR 0015](0015-bundled-speaker-model.md) and
[ADR 0016](0016-nemotron-speaker-model.md).

## Context
`pyannote.audio` and PyTorch were more than half of the Python packages Scribe
installs. After [ADR 0016](0016-nemotron-speaker-model.md) they did two things: run
the small voice model behind live labels and remembered voices, and run community-1
when Nemotron failed or heard 8 people.

## Decision
- Convert the voice model to ONNX and run it on ONNX Runtime, on the CPU. Its
  features are computed with numpy in `app/fbank.py`.
- Remove community-1, `pyannote.audio` and PyTorch. There is no backup speaker model.
- When Nemotron fails, keep the transcript, with the labels made during the recording
  if there are any, and say so. With 8 or more people, keep Nemotron's labels.
- Hold ONNX Runtime at 1.28.0. From 1.29 it reports usage to Microsoft by default,
  also on macOS. The 1.28.0 build for macOS has no reporting code in it. Before
  upgrading, check that `ORT_DISABLE_TELEMETRY=1`, which `app/config.py` sets, stops
  all of it.
- `TRANSCRIBE_SPEAKER_MODEL` and `TRANSCRIBE_AUX_DEVICE` no longer do anything.

MLX, which Scribe already uses, also reproduced the voice model. It was too slow on a
CPU, and on the GPU it would have competed with live transcription.

## Results
- Twelve 10 minute AMI recordings (1,302 lines): every live label was the same as
  with PyTorch, and voiceprints had a cosine similarity of 1.000000. Saved voices
  keep working.
- Installed Python packages for Apple Silicon: about 1.07 GB before, 0.57 GB after.
  Download: about 310 MB before, 190 MB after. SciPy, which only came with pyannote
  but which `app/recorder.py` uses, is now listed by name.

## Consequences
- A meeting where Nemotron merges two people can only be fixed by hand.
- More than 8 people in a call can't be told apart.
- uv keeps what it downloaded earlier in its cache, so a Mac that already had Scribe
  doesn't get the space back until that cache is cleared.
