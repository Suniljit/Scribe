# ADR 0026: Backup and restore

## Status
Accepted.

## Context
Meetings live on one Mac (ADR 0003). Moving to another, or keeping a copy, meant
finding the data folder and copying it, which replaces whatever is already there
and takes API keys with it.

## Decision
- Settings writes one zip to Downloads: each meeting's details, notes,
  transcript, summary, to-dos and, unless switched off, audio; also projects,
  templates, vocabulary and options. It is written to disk by the backend, since
  audio can be too large to pass through the page.
- API keys and the summary model choice (`summary-settings.json`) are never in
  it. Saved voiceprints are only when the user switches them on (ADR 0017).
- The zip isn't encrypted, and only its owner can read the file. Settings says to
  keep it private.
- Restoring only adds. A meeting whose id is already here is left as it is, even
  if the backup's copy was changed later: nothing says reliably which is newer,
  and replacing could lose work. The one exception is audio for a meeting that
  was restored from a backup without it.
- Options already set here win. Audio devices and automatic audio deletion are
  never brought over, and deletion counts a restored meeting's age from the day
  it was restored.
- The zip records the data format (ADR 0014). An older one is converted by the
  same migrations; a newer one is refused.

## Consequences
- This is a way to move meetings, not to sync them. Edits made on one Mac to a
  meeting that both have don't travel.
- Restoring a backup brings back meetings deleted since it was made.
- Restoring needs free space for the upload as well as the restored files.
