# Using Scribe

Add notes about new features here, not in the README. For setup and running, see
the [README](../README.md).

## In the app

**New Recording** starts straight away in the macOS app, as does **Start
Recording** in the menu bar. When a summary is ready and Scribe isn't in front, a
notification opens the meeting. Closing the window keeps Scribe running.

**All meetings** in the sidebar lists every meeting, newest first. **My notes**
opens beside a meeting while you record and when it has notes. In a
narrow window the sidebar makes way for it. A meeting's **...** menu exports the
summary or transcript and deletes its audio. An exported summary ends with your
notes; **Copy** on the Summary tab leaves them out.

The installed app opens at login, in the menu bar with no window, so that it
notices calls. Turn this off under Settings > Recording.

| Shortcut | What it does |
| --- | --- |
| Command + N | New recording |
| Command + K | Search all meetings |
| Command + Shift + N | Show or hide **My notes** |
| Control + Option + N | While recording, from any app: a small box to write notes over your call |
| Control + Option + M | While recording, from any app: mark a moment |

The last two can be changed in Settings.

To flag something important, press Control + Option + M from any app, or click
**Mark moment**. Afterwards, click the flag on the meeting to hear it from 15
seconds before. You can change the shortcut in Settings.

While recording, the bar at the top shows how loud you and the call are, and says
if one side has been silent. **Pause** leaves out everything until you click
**Resume**, though macOS still shows the microphone as in use. The menu bar shows
the recording time, with Pause and Stop commands. You can close the window: recording continues until you stop it or quit.

If you and the call have both been quiet for 10 minutes, Scribe asks **Still
recording?** over whatever app you're in. It never stops the recording by itself.
Change the time, or turn it off, under Settings > Recording.

Lost track during a call? With Real-time transcription on, **Catch me up** above
the live transcript says what is being talked about and sums up the last 5 minutes. It uses the model chosen for summaries. The one on your Mac takes 15 to 35
seconds and about 7 GB of memory while it writes. See
[ADR 0023](adr/0023-catch-me-up.md).

A to-do's due date is worked out from what was said and the meeting's date, so
"by Friday" becomes that Friday. Words that don't name a day, like "soon", are
shown as they were said. Click a due date to change it. On the **To-dos** page,
**By due date** lists the soonest first.

To fix a misheard word or name, open **Find** on a transcript, click
**Replace**, and replace it everywhere at once. Only whole words change.
**Add to vocabulary** helps later transcripts spell it your way.

To correct a transcript, double-click a line to edit its words, or click the
speaker's name on a line to move it to someone else. **Select lines** moves
several at once: tick them, or Shift-click to tick a run. An existing summary is then
marked out of date. Transcribing again discards the corrections.

To remove private chat from before or after a meeting, choose **Cut start or
end…** in its menu and pick the first and last lines to keep. The rest is cut
from the audio and transcript for good, and the meeting's summary and to-dos are
deleted with it. See [ADR 0027](adr/0027-cutting-the-start-or-end.md).

A project can have its own summary template, chosen when you create or edit it.
Automatic summaries use it for meetings that are in the project before the
transcript is ready.

The model on your Mac reads the meeting a second time for the to-dos, which finds
more of them and adds some time to each summary. Cloud models are asked once.

On the Summary tab you can edit any line, add to-dos and check them off. Click a
decision or to-do to see and play the closest lines of the transcript. Moments
you marked during the call are covered in the summary.

To move your meetings to another Mac, or keep a copy, use **Settings > Storage
and backup**. **Back up** saves one file to Downloads. **Restore from a backup**
on the other Mac adds its meetings and leaves the ones already there as they are.
API keys are never in the file. See
[ADR 0026](adr/0026-backup-and-restore.md).

**Weekly recap** in the sidebar shows a week's decisions and open to-dos by
project, read from the meeting summaries, with anything still open from earlier.
**Copy** puts it on the clipboard as plain text.

To transcribe a meeting recorded elsewhere, click **Import File** and pick an audio
or video file. Scribe keeps only the sound, not the file itself.

When a Teams, Slack or Zoom call starts, the app asks whether to record it
(macOS 14.2+), and stops that recording when the call ends. **Record** starts at
once and leaves the meeting unassigned; pick a project first to file it there. Scribe must be running, but its window can be closed. Calls in a
browser tab aren't detected. Turn it off under Settings > Calls. See
[ADR 0012](adr/0012-call-detection.md).

## How it behaves

- The first transcription downloads the speech model weights
  (over 2.5 GB) — this can take a while depending on your connection.
- Transcription uses Parakeet on the GPU (English only). See
  [ADR 0021](adr/0021-remove-whisper.md).
- NVIDIA's Nemotron model tells speakers apart after a recording, up to 8 of
  them. If it can't run, for example because it couldn't be downloaded, the
  transcript is saved without new speaker labels. See
  [ADR 0016](adr/0016-nemotron-speaker-model.md) and
  [ADR 0028](adr/0028-voice-model-on-onnx-runtime.md).
- With Real-time transcription on in Settings (the default), text appears while
  you record with a first guess at who is speaking, which is checked again when
  you stop. See [ADR 0013](adr/0013-live-speaker-labels.md) and
  [ADR 0010](adr/0010-live-transcription.md).
- Name a speaker once and Scribe suggests that name when it hears the same voice
  in a later meeting. Voices are stored only on your computer, and Settings lists
  them so you can delete any. See [ADR 0017](adr/0017-voice-memory.md).
- Add names, acronyms and product terms under Vocabulary in Settings, and new
  transcripts spell them your way. Transcribing takes about twice as long while the
  list is not empty. See [ADR 0018](adr/0018-custom-vocabulary.md).
- Recordings are saved as FLAC, which loses nothing. Older WAV recordings are
  converted the next time Scribe opens. **Delete audio** on a meeting removes only
  its audio, and Settings can do that for audio older than a number of days. See
  [ADR 0020](adr/0020-smaller-recordings.md).
- Storage in Settings shows what the models and recordings take up, and removes
  them. It only ever offers models Scribe itself used, since other apps share the
  same model folders.
- If Scribe quits or crashes while recording, it restores the audio so far the
  next time it opens. With Real-time transcription on, it transcribes it too.
- Recordings, transcripts, summaries, to-dos, projects and options are stored under `backend/data/` and are never
  committed to git.
