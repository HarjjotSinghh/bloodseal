#!/bin/sh
# Moves bloodseal, its example and its tests to another Blood release, and installs that in .tools.
# usage: scripts/use-blood.sh VERSION
set -eu
cd "$(dirname "$0")/.."
version="${1#v}"
sum="$(curl -fsSL --retry 3 "https://github.com/anomalyco/blood/releases/download/v$version/SHA256SUMS.txt" | awk -v f="blood-$version-macos-arm64.tar.gz" '$2 == f || $2 == "*" f {print $1}')"
[ "${#sum}" -eq 64 ] || { echo "no checksum for Blood $version" >&2; exit 1; }
sed -i '' -E "s/^version=.*/version=$version/; s/^sha256=.*/sha256=$sum/" scripts/install-blood.sh
sed -i '' -E "s/toolchain: \"[0-9.]+\"/toolchain: \"$version\"/" package.blood example/package.blood tests/e2e.py
rm -rf .tools
scripts/install-blood.sh .tools
.tools/blood pkg update
cd example
../.tools/blood pkg update
