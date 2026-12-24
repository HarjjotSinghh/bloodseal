#!/bin/sh
# Every place that names this repository's version names the same one.
# usage: scripts/check-version.sh [VERSION]   (package.blood's, unless given)
set -eu
cd "$(dirname "$0")/.."
version="${1:-$(sed -n 's/^ *version: "\(.*\)".*$/\1/p' package.blood)}"
[ -n "$version" ] || { echo "package.blood names no version" >&2; exit 1; }
# A line that is missing or written differently would hide a wrong version.
grep -qF "version: \"$version\"" package.blood || { echo "package.blood doesn't say version: \"$version\"" >&2; exit 1; }
grep -qF "VERSION: str = \"$version\"" src/main.blood || { echo "src/main.blood doesn't say VERSION: str = \"$version\"" >&2; exit 1; }
wrong="$(grep -HnE '^ *version: "' package.blood | grep -vF "\"$version\"" || true)
$(grep -HnE 'VERSION: str = "' src/main.blood | grep -vF "\"$version\"" || true)
$(grep -HnoE 'bloodseal(/tap)?@v[0-9]+[.][0-9]+[.][0-9]+' README.md docs/*.md | grep -v "@v$(echo "$version" | sed 's/[.]/[.]/g')\$" || true)"
wrong="$(echo "$wrong" | sed '/^$/d')"
[ -z "$wrong" ] || { echo "these should name version $version:" >&2; echo "$wrong" >&2; exit 1; }
