# ADR 0012: Detect calls from which app is using the microphone

## Status
Proposed.

## Context
Recording depends on remembering to press Record. Scribe should ask when a
Teams or Slack call starts (Zoom is optional), without a noticeable cost while
it waits.

FluidVoice, the reference for this feature, combines microphone activity with
window lists and checks every 2 seconds while a meeting app is open. It leaves
Slack out of detection.

## Decision
- Ask CoreAudio which processes have audio input and output running (macOS
  14.2+). This reads no audio and needs no permission.
- Listen for changes instead of polling, and only on processes that belong to a
  known call app. Timers run only while a call is starting or ending.
- Teams and Zoom count as in a call when they use the microphone. Slack must
  also be playing audio, because it opens the microphone alone for voice clips.
- Wait 2 s before reporting a call and 10 s before ending it, so a device switch
  or reconnect doesn't ask twice.
- Run it in the Python backend through `ctypes`. That adds no native build step
  or dependency. Detection runs only while the app is connected to
  `/api/calls/events`, so turning the setting off stops it.
- Ask in a small floating window, not a macOS notification. Notifications need
  permission and can be hidden by a Focus mode, which is common during calls.
- Never start recording without a click.
- Stop a recording started from the prompt when its call ends, and say so.
  Recordings started in the main window run until stopped by hand. A call lasts
  while its app uses the microphone or plays audio, because muting can release
  the microphone.

## Evidence
Measured on an Apple Silicon Mac with macOS 27.3, one 60 s idle run per setup,
backend process only, on a minimal server without the rest of Scribe:

| Setup | CPU time | Average CPU | Memory footprint |
|---|---|---|---|
| No client connected | 99 ms | 0.16% | 41.2 MB |
| Detection on, a stand-in call app open | 95 ms | 0.16% | 42.3 MB |

Detection has no measurable idle CPU cost and uses about 1 MB of memory.

Listeners on `kAudioProcessPropertyIsRunningInput` and `IsRunningOutput` are
accepted there but never fire. Listeners on `kAudioProcessPropertyDevices` do,
so those trigger a read of the running state.

## Consequences
- Tested with real Teams calls. Not yet tested with Slack or Zoom.
- Scribe must be running. Its window can be closed.
- Calls in a browser tab aren't detected: the browser owns the microphone, so
  telling a call apart would mean reading the tab's address.
- Opening the Teams pre-join screen can trigger the prompt, because it already
  uses the microphone.
- A new call that starts within 10 s of the last one in the same app doesn't
  prompt again, and a recording continues into it.
