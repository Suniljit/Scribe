# ADR 0014: Numbered data format, and releases on GitHub

## Status
Accepted.

## Context
The packaged app is installed on several Macs and updated by replacing it. Its
data stays (ADR 0003), so a new version meets files an older one wrote. Nothing
converted those files, one unreadable file stopped the meeting list from
loading, and every build was called 0.1.0. Projects and options lived in the
browser's storage, separate for each browser and for the app.

## Decision
**Data**
- `format.json` in the data folder holds the format number. At launch the
  backend runs the missing conversions from `MIGRATIONS` in `data_format.py`.
  There are none yet: data from before numbering is format 1.
- Before converting, it copies everything about the meetings except the audio to
  `backups/`. Files with keys aren't copied. A failed or interrupted conversion
  is undone from that copy. Only the latest backup is kept, and deleting a
  meeting also deletes it from there.
- A version that is too old for the data refuses to open it and says so.
- A meeting whose details can't be read is left out of the list, and a notice
  says where its files are.
- Audio is looked up beside the meeting's details, not at the full path saved in
  them, so a data folder can be copied to another Mac.
- Projects are in `projects.json` and options in `preferences.json`. The page
  moves what a browser still holds there once, adding to what is already saved.
  Only the light or dark theme stays in the browser.

**When to add a conversion**: when old files can't be read as they are, such as
after renaming a field or splitting a file. A new optional field or a new file
needs none.

**Releases**
- The version comes from the latest `v*` git tag, so a release changes no file.
- `make release VERSION=x.y.z` tags the latest `main`. GitHub Actions builds the
  `.dmg` on a Mac and publishes it as a GitHub release.
- The packaged app asks GitHub for the latest release at launch and once a day,
  and links to it when it's newer. It sends nothing about the user.

## Consequences
- Updates are installed by hand. Electron's updater needs an app signed with a
  paid Apple developer certificate.
- The repository is public, so the releases are too.
- The first packaged version with the check has to be installed by hand.
- Conversion runs before recordings are recovered. It doesn't wait for a backend
  left over from a crash, as recovery does (`_wait_for_other_backend`), so handle
  that along with the first conversion.
