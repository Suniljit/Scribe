# ADR 0022: Importing audio and video files

## Status
Accepted.

## Context
A meeting recorded elsewhere (a Teams download, a phone memo) should be transcribed
like one Scribe recorded. Scribe must not need an ffmpeg command (ADR 0003).

## Decision
- Decode with PyAV, a Python package that carries its own FFmpeg libraries. macOS's
  `afconvert` was the other choice, but it reads no MKV or WebM and only runs on a Mac.
- Keep only the sound, saved as mono 16 kHz FLAC like a recording (ADR 0020). The
  picture and the original file are not kept.
- One file has one track, so speakers are told apart by the speaker model alone.
  Of several sound tracks in a file, the first is used.
- The meeting is dated by the file's own recording date, else when the file was last
  changed. `imported_at` is when it arrived, and automatic audio deletion counts from it.

## Consequences
- The PyAV wheel includes x264 and x265, which are GPL. It is downloaded from PyPI on
  first launch and must stay out of the .dmg unless the licences are dealt with.
