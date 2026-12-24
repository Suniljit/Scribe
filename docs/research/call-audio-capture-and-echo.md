# Research: Call audio capture and speaker echo

## Question

How do VoiceBox, FluidVoice and Granola capture both sides of a call
(microphone and system audio), how does Scribe compare, and what should Scribe
change? The case to solve: a MacBook on its built-in speakers with the mic
open. The remote voice plays out of the speakers, re-enters the mic, and
appears twice.

Based on source code and vendor docs as of 2026-12-24. Nothing was built or
run: no echo canceller has been tried on a Scribe recording yet. "Inferred"
marks a conclusion the source does not state directly.

## Short answer

- **Everyone who solves this keeps mic and system audio separate and uses the
  system track as the reference for removing echo from the mic.** Scribe
  already has both tracks on disk, so it can do the same after the recording
  stops.
- **Electron 33 is not cancelling this echo.** Scribe asks for
  `getUserMedia({ audio: true })`, whose canceller in Chromium 130 only
  references audio Chromium itself plays, not Zoom or Teams.
- **Recommendation:** (1) make transcript dedup always remove the *mic* copy,
  word by word; (2) run WebRTC AEC3 offline in `Recorder.stop()`, which also
  fixes doubled playback. Later, Electron 39+ with
  `echoCancellation: "all"` can do it live.
- **Two corrections to the premise:** Granola is closed source, and VoiceBox is
  not a call recorder. FluidVoice is the useful open-source reference.

## 1. How each product does it

### VoiceBox: no call capture, no echo handling

[jamiepine/voicebox](https://github.com/jamiepine/voicebox) is a voice cloning,
speech generation and dictation app.

- System audio on macOS uses ScreenCaptureKit at 48 kHz stereo
  ([macos.rs L42-53](https://github.com/jamiepine/voicebox/blob/3448b18eb769349bf64a1e54737aa368a1446678/tauri/src-tauri/src/audio_capture/macos.rs#L42-L53)).
  It is used to record voice-profile samples.
- The mic is a separate recording path
  ([useAudioRecording.ts L90-94](https://github.com/jamiepine/voicebox/blob/3448b18eb769349bf64a1e54737aa368a1446678/app/src/lib/hooks/useAudioRecording.ts#L90-L94)).
- Recording both at once is only on the roadmap
  ([README L437](https://github.com/jamiepine/voicebox/blob/3448b18eb769349bf64a1e54737aa368a1446678/README.md#L437)). No echo handling was found in the code.

### FluidVoice: AEC3 on speakers, skipped on headphones, text check afterwards

[altic-dev/FluidVoice](https://github.com/altic-dev/FluidVoice) (GPLv3) is best
known for dictation but also
[records meetings](https://github.com/altic-dev/FluidVoice/blob/752ed44f08d024ce59254812a768de97c6a4e7d1/README.md#L98-L108). It is the closest match to Scribe's
problem. GPLv3 means its design can be studied, but copying its code into
Scribe has licence consequences.

- **Capture:** one ScreenCaptureKit stream delivers app audio and mic at 48 kHz
  ([L3153-3168](https://github.com/altic-dev/FluidVoice/blob/752ed44f08d024ce59254812a768de97c6a4e7d1/Sources/Fluid/Services/Meeting/MeetingCaptureEngine.swift#L3153-L3168)),
  written to separate tracks.
- **Echo, default path:** WebRTC AEC3 with the app audio as reference. It is on
  unless `FLUIDVOICE_DISABLE_AEC3=1`
  ([L2751-2760](https://github.com/altic-dev/FluidVoice/blob/752ed44f08d024ce59254812a768de97c6a4e7d1/Sources/Fluid/Services/Meeting/MeetingCaptureEngine.swift#L2751-L2760)).
  Comments in the same file still call it
  ["pre-production"](https://github.com/altic-dev/FluidVoice/blob/752ed44f08d024ce59254812a768de97c6a4e7d1/Sources/Fluid/Services/Meeting/MeetingCaptureEngine.swift#L572-L585)
  and one says release builds must never use it, but the code has no such
  build check. The
  [v1.6.12 release notes](https://github.com/altic-dev/FluidVoice/releases/tag/v1.6.12)
  mention echo filtering. Inferred: it ships enabled.
- **Alignment:** mic and reference frames are paired by timestamp, and gaps in
  the reference are never filled with zeros
  ([MeetingAECStreamJoiner.swift L4-37](https://github.com/altic-dev/FluidVoice/blob/752ed44f08d024ce59254812a768de97c6a4e7d1/Sources/Fluid/Services/Meeting/AEC/MeetingAECStreamJoiner.swift#L4-L37)).
- **Tuning:** noise suppression and gain control are off, and AEC3 is relaxed to
  protect quiet local speech under loud playback
  ([fluid_aec3_bridge.cc L22-53](https://github.com/altic-dev/FluidVoice/blob/752ed44f08d024ce59254812a768de97c6a4e7d1/Vendor/WebRTCAudioProcessing/BridgeSources/fluid_aec3_bridge.cc#L22-L53)).
- **Echo, alternative path:** with AEC3 disabled, built-in speakers use Apple's
  voice processing at minimum ducking
  ([MeetingMicrophoneCapture.swift L1000-1029](https://github.com/altic-dev/FluidVoice/blob/752ed44f08d024ce59254812a768de97c6a4e7d1/Sources/Fluid/Services/Meeting/MeetingMicrophoneCapture.swift#L1000-L1029)).
- **Headphones:** a positively identified headphone output skips AEC. Bluetooth
  alone is treated as possibly a room speaker
  ([MeetingAECOutputRouteClassifier.swift L10-32](https://github.com/altic-dev/FluidVoice/blob/752ed44f08d024ce59254812a768de97c6a4e7d1/Sources/Fluid/Services/Meeting/AEC/MeetingAECOutputRouteClassifier.swift#L10-L32)).
- **Safety net:** a mic turn is flagged as echo when at least half its content
  words appear in the remote text
  ([MeetingEchoDetector.swift L4-47](https://github.com/altic-dev/FluidVoice/blob/752ed44f08d024ce59254812a768de97c6a4e7d1/Sources/Fluid/Services/Meeting/MeetingEchoDetector.swift#L4-L47)),
  alongside a signal-based score. The mic copy is the one suppressed.

### Granola: filters echo, method not published

No public source repository was found, and its
[terms](https://docs.granola.ai/help-center/policies/terms-of-service/user-terms-of-service)
prohibit reverse engineering. From its own documentation:

- It transcribes the mic and system audio, shows them as separate sides of the
  transcript, and needs the Microphone and "Screen & System Audio Recording"
  permissions
  ([transcription issues](https://docs.granola.ai/help-center/troubleshooting/transcription-issues)).
- The same page says "Granola normally filters this echo out of your
  microphone". It names Teams desktop on Windows as an exception and
  recommends headphones there.
- It [does not save audio](https://docs.granola.ai/article/transcription), so
  it has no doubled-playback problem to solve.
- The capture API and the echo method are **not publicly documented**.

### Additions beyond the three named

**Anarlog** ([fastrepl/anarlog](https://github.com/fastrepl/anarlog), formerly
Hyprnote, MIT) is an open-source Granola-style notetaker.

- Captures system audio with a Core Audio process tap
  ([macos.rs L54-55](https://github.com/fastrepl/anarlog/blob/9bbb7ab19c379b246b253877747171ed287dec34/crates/audio-actual/src/speaker/macos.rs#L54-L55)).
- Aligns the reference to the mic, then runs a neural echo canceller. It keeps
  the raw mic, raw speaker and cleaned mic
  ([stream.rs L315-335](https://github.com/fastrepl/anarlog/blob/9bbb7ab19c379b246b253877747171ed287dec34/crates/audio-actual/src/capture/stream.rs#L315-L335)).
  AEC is [off on headphones](https://github.com/fastrepl/anarlog/blob/9bbb7ab19c379b246b253877747171ed287dec34/crates/listener-core/src/actors/source/stream.rs#L42-L65).
- After transcription it removes matching runs of two or more words, **always
  from the mic side**, keeping the user's other words
  ([bleed.rs L113-245](https://github.com/fastrepl/anarlog/blob/9bbb7ab19c379b246b253877747171ed287dec34/crates/listener2-core/src/batch/bleed.rs#L113-L245)).
- Its newer capture helper measured Apple voice processing making the call
  [8 dB quieter](https://github.com/fastrepl/anarlog/blob/9bbb7ab19c379b246b253877747171ed287dec34/tools/meeting-capture/README.md#L49-L57) on built-in
  speakers, even at the lowest ducking level. That helper is not in release
  builds yet.

**Meetily** ([Zackriya-Solutions/meetily](https://github.com/Zackriya-Solutions/meetily))
is the counter-example. It
[mixes mic and system audio](https://github.com/Zackriya-Solutions/meetily/blob/82e72c28362254831c2bdf3bf6f4af3111196ba8/frontend/src-tauri/src/audio/pipeline.rs#L371-L415)
before transcription. No echo cancellation was found, and once mixed the two
copies can no longer be compared.

## 2. Comparison with Scribe

| | System audio | Tracks kept apart | Echo removed from audio | Transcript fallback | Skips on headphones |
|---|---|---|---|---|---|
| VoiceBox | ScreenCaptureKit | n/a, not simultaneous | No | No | n/a |
| FluidVoice | ScreenCaptureKit | Yes | AEC3, or Apple voice processing | Yes, drops mic copy | Yes |
| Granola | Not documented | Yes, in transcript | Yes, method not documented | Not documented | Not documented |
| Anarlog (added) | Core Audio tap | Yes | Neural AEC | Yes, drops mic words | Yes |
| Meetily (added) | Core Audio tap | No, mixed | None found | None found | None found |
| **Scribe** | ScreenCaptureKit, through Chromium | **Yes** | **No** | **Partial, may keep the mic copy** | **No** |

What Scribe does today:

- **Capture:** the mic uses `getUserMedia({ audio: true })`
  (`frontend/src/lib/capture.ts:128`). System audio uses
  `getDisplayMedia` loopback. Each track has its own `AudioContext` and
  WebSocket.
- **Alignment:** one start offset, computed from when each pipeline became
  "ready" (`capture.ts:126-143`). Audio chunks carry no timestamps.
- **At stop:** both raw tracks are read, padded and resampled to 16 kHz, then
  summed for playback (`backend/app/recorder.py:163-231`). **The summed file
  contains the remote voice twice**, whatever the transcript does.
- **Dedup:** `_dedup_bleed_segments` (`backend/app/transcription.py:310-414`)
  works on whole segments. It drops the side with fewer segments, or the one
  with lower `avg_logprob`. That has two failure modes:
  - It can keep the mic echo and drop the clean speaker copy.
  - When it drops a mic segment that holds both echo and the user's own words,
    the user's words go too.

Scribe's two-track design is right. What is missing is using one track to clean
the other.

## 3. Options for the bleed problem

### 3.1 Browser echo cancellation

The W3C spec defines
[`"all"` and `"remote-only"`](https://w3c.github.io/mediacapture-main/#def-constraint-echoCancellation).
`"all"` must attempt to remove all sound the system plays. Plain `true` only
has to cover remote WebRTC audio, and leaves the rest to the browser.

| Version | What the canceller hears as reference |
|---|---|
| Electron 33 (Chromium 130, Scribe today) | Audio [Chromium itself plays](https://github.com/chromium/chromium/blob/130.0.6723.191/media/base/media_switches.cc#L486-L491) |
| Chromium 141+ with `true` | Same: [`true` selects the Chrome-wide canceller](https://github.com/chromium/chromium/blob/142.0.7444.265/third_party/blink/renderer/platform/mediastream/media_stream_audio_processor_options.cc#L131-L146) by default |
| Chromium 141+ with `"all"`, macOS 14.2+ | [System loopback](https://github.com/chromium/chromium/blob/142.0.7444.265/third_party/blink/renderer/platform/mediastream/media_stream_audio_processor_options.cc#L149-L157), so other apps' audio too |

- The loopback reference is
  [on by default in 142](https://github.com/chromium/chromium/blob/142.0.7444.265/media/base/media_switches.cc#L453-L469)
  ([intent to ship, milestone 141](https://groups.google.com/a/chromium.org/g/blink-dev/c/x5nfoaUAUWY)).
  **Electron 39** (Chromium 142) is the first stable Electron line to include
  it ([release list](https://releases.electronjs.org/)).
- **An upgrade alone does nothing.** Scribe must request `"all"`.
- Chromium delays the mic by
  [170 ms](https://github.com/chromium/chromium/blob/142.0.7444.265/media/base/media_switches.cc#L460-L468) so the reference arrives
  first. Scribe's track offset would need to account for that.
- From Electron 39, a missing `NSAudioCaptureUsageDescription` gives
  [silent system audio with no error](https://github.com/electron/electron/blob/54b8578b4db6f629df14f2ee884235863ef710c8/docs/breaking-changes.md#L1116-L1128).
  Scribe's `electron/package.json` does not set it.
- `electron-audio-loopback` 1.0.6 on Electron 39+ is untested here.
- The cancelled mic is all you get: no raw track to reprocess.

### 3.2 Apple voice processing

- Apple says voice processing removes
  ["any audio that is coming from the device"](https://developer.apple.com/videos/play/wwdc2019/510/).
  It does not explicitly mention other apps' output. FluidVoice and Anarlog
  both use it for that.
- It also applies noise suppression and gain control, and
  [ducks other apps' audio](https://developer.apple.com/videos/play/wwdc2023/10235/),
  including the call the user is listening to. Anarlog measured 8 dB.
- Scribe would need a native helper. Behaviour when Zoom is using voice
  processing at the same time was not verified.

Not recommended: most work, and it changes what the user hears.

### 3.3 Offline AEC in Python

AEC does not have to be live. With both tracks on disk, Scribe can feed them
through a canceller at stop.

| Library | Licence | macOS arm64 wheel | Notes |
|---|---|---|---|
| [pywebrtc-audio 0.2.0](https://pypi.org/project/pywebrtc-audio/) | Apache-2.0 | Yes, Python 3.11 and 3.12 | WebRTC AEC3. Takes whole numpy arrays |
| [pyaec 1.0.1](https://pypi.org/project/pyaec/) | MIT | Yes | SpeexDSP |
| [aec-audio-processing 1.0.1](https://pypi.org/project/aec-audio-processing/) | BSD-3 | No, source only | WebRTC |
| [DTLN-aec](https://github.com/breizhn/DTLN-aec) | MIT | Models only, TF-Lite | Neural. Last pushed 2022. Needs integration work |

**pywebrtc-audio is the best fit.** It supports Scribe's 16 kHz mono format and
Python range.

- **Delay:** AEC3 estimates delay continuously, and
  [flags clock drift](https://github.com/altic-dev/FluidVoice/blob/752ed44f08d024ce59254812a768de97c6a4e7d1/Vendor/WebRTCAudioProcessing/UpstreamSources/src/modules/audio_processing/aec3/block_processor.cc#L165-L184).
  From its default configuration, the search range is at most about 0.6 s (own
  calculation). `_estimate_drift` can supply a coarse correction if the tracks
  are further apart.
- **Order matters:** the reference must come *before* its echo. Scribe's start
  offset is approximate, so delay the mic by a guard (170 ms, following
  Chromium), then trim it from the output.
- **Drift:** slow drift should be tracked. Sudden jumps from dropped audio force
  it to re-converge, letting some echo through (inferred).
- **Speed:** the project
  [claims 622 µs per 100 ms of audio](https://github.com/strands-labs/pywebrtc-audio/blob/1bc860a2051c2b9b3c10b8c778770794b9321d84/README.md)
  on an M3 Pro. That extrapolates to about 22 s for a one-hour call (estimate).
- **Limits:** it uses
  [default AEC3 settings](https://github.com/strands-labs/pywebrtc-audio/blob/1bc860a2051c2b9b3c10b8c778770794b9321d84/bindings/webrtc_audio_bindings.cpp#L426-L431),
  so FluidVoice's quiet-speech tuning is not available. The project is young.

### 3.4 Transcript dedup

Cheap, and tolerant of timing errors. It cannot fix playback, and it cannot
recover words the recogniser misheard because two voices overlapped.

### 3.5 When both people talk at once

| Option | Result during overlap |
|---|---|
| Segment dedup (today) | Can delete the user's words along with the echo |
| Word-level dedup | Keeps the user's distinct words. Recognition still runs on mixed audio |
| AEC3, live or offline | Reduces echo, but may soften the user or leave some behind. FluidVoice says [residual echo remains possible](https://github.com/altic-dev/FluidVoice/blob/752ed44f08d024ce59254812a768de97c6a4e7d1/Vendor/WebRTCAudioProcessing/README.md#L35-L42) |
| Neural AEC | Anarlog's synthetic tests require [30 dB reduction for echo alone but only 5 dB in overlap](https://github.com/fastrepl/anarlog/blob/9bbb7ab19c379b246b253877747171ed287dec34/crates/audio-actual/src/native_meeting/echo.rs#L268-L316) |
| Apple voice processing | Not documented |

No option is clean here, which is why FluidVoice and Anarlog use both audio
cancellation and a transcript check.

### 3.6 Headphones and Bluetooth

- With closed headphones there is no meaningful echo. System capture still
  works: Granola says it captures the output stream
  ["whether built-in speakers or headphones"](https://www.granola.ai/blog/how-to-use-granola-with-zoom).
- Output type can be detected through Core Audio, using transport type, data
  source and terminal type
  ([Anarlog's version](https://github.com/fastrepl/anarlog/blob/9bbb7ab19c379b246b253877747171ed287dec34/tools/meeting-capture/Sources/CaptureCore/OutputRoute.swift#L19-L44)).
  Chromium does not expose these, so Scribe would need native code or
  guesswork from device names (inferred).
- **Scribe can skip detection at first.** With no echo in the mic, AEC3 has
  little to remove. Check that on a headphone recording before relying on it.

## 4. Do Scribe's earlier decisions still hold?

| Earlier premise | Status |
|---|---|
| Keep the tracks separate and diarize both ([ADR 0004](../adr/0004-per-track-transcription.md)) | **Holds.** It is what makes echo removal possible |
| AEC needs capture rebuilt around a shared clock ([ADR 0005](../adr/0005-bleed-transcript-dedup.md)) | **No longer holds for offline AEC3**, which estimates delay itself. It was argued against real-time AEC |
| Speex "will not work" across different clocks ([bleed research](mic-speaker-bleed-dedup.md)) | **Holds for Speex.** Not evidence against AEC3 |
| Acoustic `bleed_detected` is unreliable (ADR 0005) | **Holds.** Do not use it to switch AEC on or off |
| Dedup may keep either copy (ADR 0005) | **Should change.** Echo only travels from speaker to mic, so the mic copy is the duplicate |
| Transcript dedup is enough (ADR 0005) | **Incomplete.** Playback is still doubled |
| Tracks have independent clocks ([ADR 0007](../adr/0007-native-audio-capture.md)) | **Still untested.** Both now pass through Web Audio, so mismatch may show up as [dropped or silent blocks](https://github.com/chromium/chromium/blob/142.0.7444.265/third_party/blink/renderer/modules/mediastream/webaudio_media_stream_audio_sink.cc#L208-L240) rather than smooth drift (inferred) |
| macOS 14.2+ uses a Core Audio tap (ADR 0007) | **Doubtful on Electron 33.** Chromium 130 sends loopback capture to [ScreenCaptureKit](https://github.com/chromium/chromium/blob/130.0.6723.191/media/audio/mac/audio_manager_mac.cc#L881-L884), and the loopback package selects that by default |

## 5. Recommendation

### 1. Remove the mic copy, word by word (do first)

The smallest change, with no new dependency. It fixes the transcript only.

- `backend/app/transcription.py`: keep the word timings WhisperX already
  returns (discarded at lines 249-258). Apply drift correction to them too.
- Replace the keep/drop logic in `_dedup_bleed_segments`: match normalised words
  within about 1 s, in order, in runs of two or more, and remove them **from the
  mic only**. Rebuild mic segments from what is left. Some words may have no
  timestamp, so handle that.
- Keep a looser fallback for echo the recogniser misheard, such as FluidVoice's
  content-word overlap. Exact word matching alone would miss it.
- **Trade-off:** if the user really repeats the remote speaker's words within a
  second, they are lost.
- **Test:** update `test_dedup_drops_lower_confidence_speaker_copy` and
  `test_dedup_drops_run_on_speaker_segment_covering_many_mic_segments`, which
  pin the opposite behaviour. Add a segment holding both echo and local words,
  and a genuine short "yes".

### 2. Offline AEC3 at stop (the actual fix)

Fixes playback and gives the recogniser a cleaner mic track.

- `backend/pyproject.toml`: add `pywebrtc-audio`.
- `backend/app/recorder.py`: after `_read_tracks`, pad both tracks to equal
  length, delay the mic by the guard, run `EchoCanceller(16000).process(mic,
  speaker)`, and trim. Use the result for the mixdown and as the mic track for
  transcription.
- Compute `bleed_detected` and `drift_offsets` from the **raw** mic, because
  cancellation removes the signal they rely on.
- Keep the raw mic as an extra file, and fall back to it if AEC fails.
- Keep step 1 as the safety net for leftover echo.
- **Test (unit):** mix a delayed, filtered copy of one voice into another. Check
  that echo drops and local speech survives, with offsets of both signs and
  with a silent reference.
- **Test (real):** record the same short call on speakers and on headphones,
  including overlap. Compare duplicated words, lost local words and playback.
  **Do this before merging: it decides whether this step ships.**

Also try turning off `noiseSuppression` and `autoGainControl` in
`capture.ts:128`. Changing gain makes echo harder to model (inferred), and
FluidVoice disables both. The cost may be a quieter mic.

### 3. Tighten track timing (if step 2 shows misalignment)

- `frontend/src/lib/capture.ts` and `worklet-processor.js`: run both tracks
  through one `AudioContext`, or send a frame position with each chunk, instead
  of relying on "ready" times.
- **Test:** play a click through the speakers at the start and end of a long
  recording, and check that the gap between tracks stays constant.

### 4. Live cancellation on Electron 39+ (later)

- Upgrade Electron, request `echoCancellation: "all"`, and add
  `NSAudioCaptureUsageDescription` and a mic usage string to
  `electron/package.json`.
- Worth doing if Scribe adds live captions, or if step 2 disappoints. Use
  **either** this or step 2, not both.
- **Cheap trial:** Scribe's browser mode in Chrome 141+ on macOS 14.2+ needs
  only the constraint change, with no Electron upgrade.
- **Test:** check `track.getSettings().echoCancellation`, then play audio from
  another app over the speakers and listen to the mic track.

Until step 2 ships, headphones are the only complete fix. The existing advisory
relies on `bleed_detected`, which misses real bleed, so a general tip before
recording would be more dependable.

### Concrete changes implied

| Step | Files | Fixes transcript | Fixes playback |
|---|---|---|---|
| 1 | `transcription.py`, `test_dedup_bleed_segments.py` | Yes | No |
| 2 | `recorder.py`, `pyproject.toml`, recording metadata, new tests | Yes | Yes |
| 3 | `capture.ts`, `worklet-processor.js`, `recorder.py` | Helps 1 and 2 | Helps 2 |
| 4 | `electron/package.json`, `capture.ts` | Yes | Yes |

Steps 1 and 2 change ADR 0005, so they need a new ADR.

## 6. Open questions

- How well does AEC3 with default settings work on Scribe's real recordings,
  especially when both people talk?
- How far do the two tracks drift, or jump, over an hour?
- Does the browser's own noise suppression and gain control hurt offline AEC?
- Does `electron-audio-loopback` work on Electron 39+?
- Granola's capture API and echo method remain unknown.
- Whether FluidVoice's shipped builds behave as its source suggests was not
  checked by running the app.
