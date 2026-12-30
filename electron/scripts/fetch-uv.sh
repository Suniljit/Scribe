#!/bin/sh
# Downloads the uv that the packaged app ships, into vendor/uv. Does nothing if
# this version is already there.
set -eu

VERSION=0.14.0
SHA256=9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1

cd "$(dirname "$0")/.."
[ "$(cat vendor/uv/VERSION 2>/dev/null)" != "$VERSION" ] || exit 0

echo "Downloading uv $VERSION"
rm -rf vendor/uv
mkdir -p vendor/uv
archive=vendor/uv.tar.gz
curl -fsSL -o "$archive" \
  "https://github.com/astral-sh/uv/releases/download/$VERSION/uv-aarch64-apple-darwin.tar.gz"
echo "$SHA256  $archive" | shasum -a 256 -c - >/dev/null
tar -xzf "$archive" -C vendor/uv --strip-components 1 uv-aarch64-apple-darwin/uv
rm "$archive"
# Its licence must come with every copy.
curl -fsSL -o vendor/uv/LICENSE "https://raw.githubusercontent.com/astral-sh/uv/$VERSION/LICENSE-MIT"
# Written last, so that an interrupted download is repeated.
echo "$VERSION" > vendor/uv/VERSION
