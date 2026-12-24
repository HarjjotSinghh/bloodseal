#!/bin/sh
# Downloads the Blood compiler this repository is pinned to, checks it, and unpacks it into a folder.
# usage: scripts/install-blood.sh FOLDER
set -eu
version=0.0.21
sha256=6e9ab48ee402bbec2d22ac5fcf414ab01d2fe5faec5a52c6204df1d299245f5a

folder="$1"
mkdir -p "$folder"
archive="$folder/blood.tar.gz"
curl -fsSL --retry 3 -o "$archive" "https://github.com/anomalyco/blood/releases/download/v$version/blood-$version-macos-arm64.tar.gz"
echo "$sha256  $archive" | shasum -a 256 -c -
tar -xzf "$archive" -C "$folder"
rm "$archive"
