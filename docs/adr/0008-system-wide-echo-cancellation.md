# ADR 0008: Live system-wide echo cancellation on Electron 39

## Status
Proposed. Amends [ADR 0005](0005-bleed-transcript-dedup.md) (which rejected
echo cancellation) and [ADR 0007](0007-native-audio-capture.md) (how the
Electron app captures system audio).

## Context
On a MacBook's built-in speakers, call audio re-enters the mic, so the remote
voice is transcribed twice and doubled on playback. ADR 0005 handled this only
in the transcript, by matching text. That leaves playback doubled and can drop
the user's own words.

Chromium 141+ can cancel echo using all system audio as the reference, not just
audio it plays itself. See
[the research](../research/call-audio-capture-and-echo.md).

## Decision
- Upgrade to Electron 39 (Chromium 142) and open the mic with
  `echoCancellation: "all"`.
- If the mic track ends, reopen it with ordinary echo cancellation. Chromium
  ends the track, without an error, when it can't read system audio.
- Shift the speaker track by 275 ms, the measured mic delay in this mode.
- Answer `getDisplayMedia` from `main.js` with `audio: "loopback"` and the app's
  own frame as the video source. This replaces `electron-audio-loopback`, which
  listed screens. That needed Screen Recording permission, and a refusal left
  recording hanging.
- Launch the dev app through LaunchServices (`electron/scripts/launch.sh`), so
  macOS checks Electron's own system-audio permission, not the terminal's.

## Evidence
One 40-second test on a MacBook Pro's built-in speakers and mic, recording the
mic with and without cancellation at once: echo fell by a median of 31 dB after
about 1.5 s, and the user's level stayed within about 1 dB during overlap.

## Consequences
- Only the processed mic is saved, so a bad result can't be reprocessed.
- Needs macOS 14.2+. Older versions fall back to ordinary echo cancellation.
- Transcript dedup from ADR 0005 stays until transcripts of real calls show it
  is no longer needed.
- Not yet tested: a real call app, transcription of the cleaned mic, and a
  mid-call fallback.
- Electron 39 is not the latest release. Move to a supported version before
  shipping.
