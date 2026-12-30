#!/bin/sh
# Prints the version to build. It comes from the latest release tag, so no file has
# to be changed for a release: v0.2.0 gives 0.2.0, and three commits later it gives
# 0.2.0-3-g1a2b3c4.
if described=$(git describe --tags --match 'v[0-9]*' 2>/dev/null); then
  echo "${described#v}"
else
  echo "0.0.0-$(git rev-list --count HEAD)-g$(git rev-parse --short HEAD)"
fi
