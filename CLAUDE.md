# Working on Scribe

- `make check` runs every lint, type check and test. Run it before opening or
  merging a pull request, because CI does not run it. On Linux it needs
  `libportaudio2`.
- Some dependencies install only on a Mac, so the type check can pass on Linux and
  fail there.
- Run `make install` after pulling, to update installed dependencies.
- There is no `INDEX.md`. It was removed on purpose.
- Decision records in `docs/adr/` are numbered. After merging `main`, check that no
  two share a number, and renumber yours if they do.
- API calls and types go in `frontend/src/lib/api/`, one file per feature. App
  state and handlers go in `frontend/src/hooks/`, not `App.tsx`.
- Notes about features go in `docs/using-scribe.md`, not the README.
- When you merge something that hasn't been tried on a Mac, add it to
  `docs/mac-testing.md`.
