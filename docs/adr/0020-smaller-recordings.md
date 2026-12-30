# ADR 0020: Smaller recordings and deleting old audio

## Status
Accepted.

## Context
Each recording keeps three 16 kHz 16-bit WAV files (the mix, the mic and the call),
about 345 MB an hour. Most of that audio is not needed once the meeting is transcribed.

## Decision
- Finished recordings are saved as FLAC, which keeps every sample. The temp files
  written while recording stay WAV, so recovery is unchanged.
- WAV recordings from earlier versions are converted in the background at launch. A
  WAV is removed only after its FLAC copy reads back identical.
- A meeting's audio can be deleted, keeping its transcript, summary and notes.
- Settings can delete audio older than a chosen number of days. It is off until the
  user turns it on, and only takes recordings that have a transcript.

## Consequences
- How much smaller depends on the meeting: about 40% on continuous speech, more
  where a track is quiet.
- This is not a data format conversion (ADR 0014). The new version reads WAV and
  FLAC. An older version can still play a FLAC, but deleting the meeting there would
  leave the file behind.
- Without audio, a meeting cannot be played or transcribed again, and no new voice
  can be learned from it.
