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
- The user can rename a speaker during the recording. The name covers that
  voice's earlier and later lines.
- The full speaker pipeline still runs on stop and decides who said each line.
  Its speakers then take over the live names and numbers they share the most time
  with (`keep_live_labels`). A typed name is never dropped: if the pass merges
  that person with someone else, their lines keep the name. If the pipeline can't
  run, for example without a token, the live labels are kept.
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

The shipped code with Parakeet on a MacBook Pro (M3 Pro, 18 GB), on the first 10
minutes of headset meetings 1, 3 and 4: 100%, 89% and 99% right, with 1% to 4% of
speech unlabelled. In the first, one of the four people never got a label.
Labelling took under 5 s per 10 minutes. The process peaked at 2.2 GB, mostly
from transcription; loading the voice model showed no clear increase.

## Consequences
- Labels can change when the recording stops, since the final pass hears it all.
- The first recording after an update waits for the voice model to download before
  any text appears (77 s in the Mac test).
- With Whisper, a live segment can hold several people but gets one label.
