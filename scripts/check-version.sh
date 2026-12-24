#!/bin/sh
# The program names one version everywhere, and the guides name the newest release.
# usage: scripts/check-version.sh [VERSION]
# With VERSION, both have to be that one, as they are when it is released.
set -eu
cd "$(dirname "$0")/.."
version="${1:-$(sed -n 's/^ *version: "\(.*\)".*$/\1/p' package.blood)}"
[ -n "$version" ] || { echo "package.blood names no version" >&2; exit 1; }
# A line that is missing or written differently would hide a wrong version.
grep -qF "version: \"$version\"" package.blood || { echo "package.blood doesn't say version: \"$version\"" >&2; exit 1; }
grep -qF "VERSION: str = \"$version\"" src/main.blood || { echo "src/main.blood doesn't say VERSION: str = \"$version\"" >&2; exit 1; }
released="$(sed -n 's/^The newest release is \([0-9][0-9.]*[0-9]\)[.].*$/\1/p' CHANGELOG.md)"
[ -n "$released" ] || { echo "CHANGELOG.md has no line that starts with: The newest release is" >&2; exit 1; }
[ "$released" = "${1:-$released}" ] || { echo "CHANGELOG.md says the newest release is $released, not $1" >&2; exit 1; }
wrong="$(grep -HnE '^ *version: "' package.blood | grep -vF "\"$version\"" || true)
$(grep -HnE 'VERSION: str = "' src/main.blood | grep -vF "\"$version\"" || true)"
[ -z "$(echo "$wrong" | sed '/^$/d')" ] || { echo "these should name version $version:" >&2; echo "$wrong" | sed '/^$/d' >&2; exit 1; }
wrong="$(grep -HnoE 'bloodseal(/tap)?@v[0-9]+[.][0-9]+[.][0-9]+' README.md docs/*.md | grep -v "@v$(echo "$released" | sed 's/[.]/[.]/g')\$" || true)"
[ -z "$wrong" ] || { echo "these should name the newest release, $released:" >&2; echo "$wrong" >&2; exit 1; }
