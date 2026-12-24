#!/bin/sh
# Downloads the Blood compiler this repository is pinned to, checks it, and unpacks it into a folder.
# usage: scripts/install-blood.sh FOLDER
set -eu
version=0.0.22
sha256=c25990eff1787df0a1be04a66173f5f46c32d0c9c90766ec3b28a70d6f17d5c4

folder="$1"
mkdir -p "$folder"
archive="$folder/blood.tar.gz"
curl -fsSL --retry 3 -o "$archive" "https://github.com/anomalyco/blood/releases/download/v$version/blood-$version-macos-arm64.tar.gz"
echo "$sha256  $archive" | shasum -a 256 -c -
tar -xzf "$archive" -C "$folder"
rm "$archive"
