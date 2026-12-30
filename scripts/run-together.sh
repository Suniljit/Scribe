#!/bin/sh
# Runs two shell commands side by side. When either one ends, or on Ctrl+C,
# stops the other, so that no half of the app is left holding a port.
# Usage: run-together.sh "<command>" "<command>"
sh -c "$1" &
first=$!
sh -c "$2" &
second=$!

trap 'trap - EXIT; kill "$first" "$second" 2>/dev/null; wait' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# macOS's sh has no `wait -n`, so check on both once a second.
while kill -0 "$first" 2>/dev/null && kill -0 "$second" 2>/dev/null; do
  sleep 1
done

if kill -0 "$first" 2>/dev/null; then wait "$second"; else wait "$first"; fi
exit $?
