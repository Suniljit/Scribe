#!/bin/sh
# Tags the latest main on GitHub as a new version. GitHub then builds the app and
# publishes it (.github/workflows/package.yml). Local changes aren't included.
# Usage: release.sh 0.2.0
version=$1
# The full branch name matters: with `+main:...`, fetch.prune=true deletes origin/main.
git fetch --quiet --tags origin +refs/heads/main:refs/remotes/origin/main || exit 1
latest=$(git tag --list 'v[0-9]*' --sort=-version:refname | head -n 1)

if ! echo "$version" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+$'; then
  echo "The latest release is ${latest:-none yet}. Give the new number, such as:" >&2
  echo "  make release VERSION=0.2.0" >&2
  exit 1
fi
newest=$(printf '%s\n%s\n' "$latest" "v$version" | sort -t. -k1.2,1n -k2,2n -k3,3n | tail -n 1)
if [ "$latest" = "v$version" ] || [ "$newest" != "v$version" ]; then
  echo "$version must be higher than the latest release, $latest." >&2
  exit 1
fi

git tag "v$version" origin/main || exit 1
if ! git push --quiet origin "v$version"; then
  git tag -d "v$version" >/dev/null
  exit 1
fi
echo "Scribe $version is being built from the latest main. In a few minutes it will be at"
echo "https://github.com/Suniljit/Scribe/releases"
