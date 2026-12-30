# ADR 0010: Live transcription in pause-bounded clips

## Status
Accepted. Speaker labels are amended by
[ADR 0013](0013-live-speaker-labels.md). Builds on [ADR 0004](0004-per-track-transcription.md) and
[ADR 0009](0009-parakeet-default-model.md).

## Context
Transcription only started once the user clicked Transcribe after a meeting.
Users want the text to appear while they talk, and to be ready when they stop.

## Decision
- A "Real-time transcription" setting, on by default, is sent with each new
  recording. When off, nothing changes: the user clicks Transcribe afterwards.
- `Recorder.write_chunk` also hands each chunk to a `LiveTranscriber`
  (`backend/app/live.py`), which works on its own thread. A slow model delays
  the text, never the recording.
- Each track is cut into clips at pauses in speech, 3 to 15 seconds long, and
  each clip is transcribed whole. This works with both Parakeet and Whisper.
  A clip that follows a cut in unbroken speech is at least 8 seconds long,
  because Parakeet often drops capitals and punctuation from shorter ones that
  start mid-speech (14 of 20 clips at 3 seconds, none at 8, on a Mac).
  Parakeet's own streaming mode would show words sooner, but only on Apple
  Silicon and with a second code path.
- Live transcription always uses the default model, whatever is picked in
  Settings, because Whisper large-v3 can't keep up with speech on the CPU.
- Speakers are identified on the full tracks after the recording stops.
  Labelling voices clip by clip would give one person several numbers.
- If any clip fails, live transcription ends and the whole recording is
  transcribed on stop, rather than keeping a transcript with gaps.
- Retranscribe replaces the saved transcript, including renamed speakers, and
  uses the model picked in Settings.

## Consequences
- Text appears a few seconds after someone pauses, or up to about 15 seconds
  into unbroken speech, plus the time to transcribe the clip.
- The model runs throughout the meeting, which costs battery.
- Clips give the model less context than a full pass, so Retranscribe may be
  slightly more accurate.
- With Whisper, one segment can cover a whole clip and gets a single speaker,
  because live transcripts skip word alignment. Parakeet splits by sentence.
