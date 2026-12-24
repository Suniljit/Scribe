#!/bin/sh
# Runs the app in development. On macOS, launch through LaunchServices so that
# system-audio permission is checked against Electron.app, which declares
# NSAudioCaptureUsageDescription, and not against the terminal running this.
# Most terminals don't declare it, and capture then fails without an error.
cd "$(dirname "$0")/.." || exit 1

if [ "$(uname)" != "Darwin" ]; then
  exec npx electron . "$@"
fi

set -- node_modules/electron/dist/Electron.app --args "$PWD" "$@"
# LaunchServices opens the log target itself, so it needs a real device path.
if terminal=$(tty); then
  set -- --stdout "$terminal" --stderr "$terminal" "$@"
fi

exec open -n -W --env "PATH=$PATH" --env "ELECTRON_START_URL=$ELECTRON_START_URL" "$@"
