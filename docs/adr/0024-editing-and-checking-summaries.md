# ADR-0024: Editing summaries and finding where their lines came from

Status: accepted

## Context

Summaries could not be corrected, and there was no way to check a decision or a
to-do against what was said. Small local models get things wrong often enough
that both matter. Moments flagged during a call did not affect the summary.

## Decisions

**Edits are saved into the summary file**, one section at a time, with the
section as the user saw it so a change meanwhile is refused instead of
overwritten. Writing the summary again replaces edits, so the app asks first and
never does it automatically. To-dos keep their identity and status through
edits. Ones the user added or reworded stay on the To-dos page even if a new
summary leaves them out.

**A to-do's owner can be picked wherever the to-do is shown.** The choices are
the meeting's speakers, names used elsewhere in its project, or a typed one.
Speaker numbers belong to one meeting, so they are not offered across meetings,
and there is no separate list of people to keep. A picked owner is written into
the summary and kept when a new summary is matched to the same to-do. A picked
"Speaker N" is dropped after transcribing again, because the number may then
mean someone else.

**Sources are matched afterwards by shared words**, weighted by how rare each
word is in the transcript. The alternative was to have the model cite line
numbers. Matching works for summaries written before this, pasted in from
another tool or edited by hand, adds nothing to the prompt and cannot name a
line that doesn't exist. It can miss a line that says the same thing in other
words, so the app calls them the closest lines rather than the source. Citing by
the local model was not measured: it needs a Mac.

**Marked moments** are sent to the model as excerpts, from 30 seconds before the
mark to 5 after, and get their own section. A meeting without marks is asked
exactly what it was before.

To-dos and decisions are shown first on the meeting page. The saved file and
downloads keep the template's order.
