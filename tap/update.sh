#!/bin/bash
# Puts a cask or formula into a Homebrew tap on GitHub, with a deploy key.
# It takes its settings from the environment; action.yml describes them.
set -euo pipefail

stop() { echo "::error title=bloodseal::$1"; exit 1; }

here="$(cd "$(dirname "$0")" && pwd -P)"
umask 077
work="$(mktemp -d "${RUNNER_TEMP:-/tmp}/tap.XXXXXX")"
trap 'rm -rf "$work"' EXIT

[ -n "$FILE" ] || stop "there is no cask or formula; bloodseal github says what the settings lack for one"
[ -f "$FILE" ] || stop "there is no file $FILE"
name="$(basename "$FILE")"
if grep -qE '^cask "' "$FILE"; then kind=Casks
elif grep -qE '^class [A-Za-z0-9]+ < Formula' "$FILE"; then kind=Formula
else stop "$name is neither a cask nor a formula"; fi

# Homebrew calls the repository you/homebrew-tap you/tap, so both will do.
[[ "$TAP" =~ ^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$ ]] || stop "the tap has to look like you/homebrew-tap, not $TAP"
owner="${TAP%%/*}"
repository="${TAP#*/}"
repository="homebrew-${repository#homebrew-}"

[ -n "$TAP_KEY" ] || stop "there is no key for $owner/$repository; put the private half of a deploy key into the secret HOMEBREW_TAP_KEY"
# ssh wants a line break at the end, which a secret may have lost.
printf '%s\n' "$TAP_KEY" | tr -d '\r' >"$work/key"
unset TAP_KEY
ssh-keygen -y -P "" -f "$work/key" >/dev/null 2>&1 || stop "the key for $owner/$repository is not a private key without a password; use the file that ssh-keygen wrote, not the one that ends in .pub"
# Only this key, and only the GitHub that these host keys belong to.
export GIT_SSH_COMMAND="ssh -F /dev/null -i '$work/key' -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o GlobalKnownHostsFile=/dev/null -o 'UserKnownHostsFile=\"$here/known_hosts\"'"
export GIT_TERMINAL_PROMPT=0

version_in() { sed -nE 's/^  version "([^"]+)".*/\1/p' "$1" | head -n 1; }
version="$(version_in "$FILE")"

# Where Homebrew looks: in the folder for the kind, or for formulas in the top folder when there is none.
place_in() {
    local found
    found="$(find "$1" -name .git -prune -o -type f -name "$name" -print)"
    if [ $kind = Casks ]; then found="$(grep -F "$1/Casks/" <<<"$found" || true)"
    else found="$(grep -vF "$1/Casks/" <<<"$found" || true)"; fi
    if [ -n "$found" ]; then head -n 1 <<<"$found"
    elif [ $kind = Casks ] || [ -d "$1/Formula" ]; then echo "$1/$kind/$name"
    elif [ -d "$1/HomebrewFormula" ]; then echo "$1/HomebrewFormula/$name"
    elif [ -n "$(find "$1" -maxdepth 1 -name '*.rb')" ]; then echo "$1/$name"
    else echo "$1/Formula/$name"; fi
}

# Another release may push to the same tap at the same moment. Then it starts over with what is there now.
for try in 1 2 3; do
    tap="$work/tap$try"
    git clone --quiet --depth 1 "git@github.com:$owner/$repository.git" "$tap" || stop "could not read $owner/$repository; check that it exists and has the public half of the key as a deploy key"
    place="$(place_in "$tap")"
    if [ -f "$place" ]; then
        there="$(version_in "$place")"
        if [ -n "$version" ] && [ -n "$there" ] && [ "$there" != "$version" ] && [ "$(printf '%s\n%s\n' "$there" "$version" | sort -V | tail -n 1)" = "$there" ]; then
            echo "::notice title=bloodseal::$owner/$repository already has $name for version $there, so it stays"
            exit 0
        fi
    fi
    mkdir -p "$(dirname "$place")"
    cat "$FILE" >"$place"
    git -C "$tap" add --force -- "$place"
    if git -C "$tap" diff --cached --quiet; then echo "$owner/$repository already has this $name"; exit 0; fi
    git -C "$tap" -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" -c commit.gpgsign=false \
        commit --quiet -m "${name%.rb}${version:+ $version}"
    if git -C "$tap" push --quiet origin HEAD; then
        echo "Updated $name in $owner/$repository"
        exit 0
    fi
    sleep "$try"
done
stop "could not write to $owner/$repository; check that its deploy key has write access. The release has $name, so you can also put it there by hand"
