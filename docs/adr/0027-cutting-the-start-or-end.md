# ADR-0027: Cutting the start or end off a meeting

Status: accepted

## Context

A recording often holds private chat from before or after the meeting. It has to
be possible to remove it for real, not only hide it.

## Decisions

**Only the start and end can be cut**, by choosing the first and last transcript
lines to keep. A cut from the middle would leave a jump that the player, marks
and speaker drift would all have to know about. A meeting therefore has to be
transcribed before it can be cut.

**The audio files and transcript are rewritten**, and everything after the new
start moves earlier, so that playback, marks and source lines keep working with
one timeline.

**Everything made from the whole meeting is deleted**: the summary and its edits,
the meeting's to-dos, its backups, a meeting name taken from the summary, and the
voiceprints learned from it. Voiceprints are then made again from what is left,
which is not possible once the audio has been deleted. Nothing writes a new
summary by itself. Notes the user typed are kept, as they weren't made from the
recording.

**Where the two choices conflict, more is cut.** If someone talks over the first
or last kept line from the part being removed, the cut takes the whole of what
they said. The speaker track's clock drift (ADR 0005) widens the cut by the same
amount. The app lists the lines that will go before anything happens.

**A cut finishes even if interrupted.** The shortened files are written first,
then a journal of what is left to do, which is repeated at the next launch if
needed.

**Backups don't bring cut parts back.** A backup made after a cut holds only
what was kept, and one made while a cut is unfinished leaves that meeting out.
Restoring a backup from before a cut never changes the meeting, and takes no
audio or voiceprints for it. If the meeting has since been deleted, restoring the
old backup brings it back whole.

**The old audio is not cached.** The audio is served with `no-store`, and the app
clears the page's cache at launch, because earlier versions allowed copies.

## Limits

Files are replaced and deleted, not overwritten on disk. Copies outside Scribe's
data folder, such as exports, Scribe backup files, system backups or text already sent to a hosted
summary model, are not affected.
