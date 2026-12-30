# ADR 0013: Live speaker labels from voiceprints

## Status
Accepted. Amends [ADR 0010](0010-live-transcription.md).

## Context
Live transcripts had no speakers until the recording stopped, because the
speaker pipeline needs the whole recording. Rerunning it every few seconds
would cost more the longer the call gets.

## Decision
- Each transcribed segment gets a voiceprint from
  `pyannote/wespeaker-voxceleb-resnet34-LM`, on the CPU. The speaker pipeline
  already uses this model. It is about 26 MB and needs no Hugging Face token.
- `backend/app/voices.py` compares each voiceprint with the voices heard so far
  (cosine similarity) and either adds to the closest one or starts a new one.
- A new voice is labelled after 5 seconds of speech, so one odd-sounding
  sentence doesn't become an extra speaker. Its earlier lines get the label then.
- One set of voices covers both tracks. A call played out loud also reaches the
  mic, and would otherwise turn each remote person into two speakers.
- The full speaker pipeline still runs on stop and replaces the live labels. If
  it can't run, for example without a token, the live labels are kept.
- If labelling fails, the live text carries on without speakers.

To swap the model, replace `load_embedder` and retune `_SAME_VOICE_SIMILARITY`.

## Results
Six AMI meetings with four participants each, 6 to 12 minutes per meeting. The
share of labelled speech time given to the right person:

| Recording | Right speaker | Labels shown | People heard |
|---|---|---|---|
| Headset mix 1 | 98% | 4 | 4 |
| Headset mix 2 | 97% | 5 | 4 |
| Headset mix 3 | 86% | 4 | 4 |
| Headset mix 4 | 98% | 5 | 4 |
| Single room mic 1 | 94% | 2 | 2 |
| Single room mic 2 | 93% | 3 | 2 |

The similarity threshold was chosen on these same recordings, so expect somewhat
less on others. Segments came from Whisper base.en word timestamps, split into
sentences the way Parakeet does. Voiceprints took about 0.6 s of processing per
minute of audio on a 4-core cloud machine.

## Consequences
- Labels can change when the recording stops, since the final pass hears it all.
- The final pass still numbers each track's voices separately (ADR 0004), so it
  can show more speakers than the live view did.
- With Whisper, a live segment can hold several people but gets one label.
