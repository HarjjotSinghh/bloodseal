#!/bin/bash
# Puts a cask or formula into a Homebrew tap on GitHub, with a deploy key.
# It takes its settings from the environment; action.yml describes them.
set -euo pipefail

stop() { echo "::error title=bloodseal::$1"; exit 1; }
# This runs after the release is out, and the workflow can't make the same release twice.
rest="The release itself is fine, but running the job again won't help"

here="$(cd "$(dirname "$0")" && pwd -P)"
umask 077
work="$(mktemp -d "${RUNNER_TEMP:-/tmp}/tap.XXXXXX")"
trap 'rm -rf "$work"' EXIT

[ -n "$FILE" ] || stop "there is no cask or formula. It takes a homepage and an about in bloodseal.toml, and for an app also cask: true in the step that builds it. $rest"
[ -f "$FILE" ] || stop "there is no file $FILE"
name="$(basename "$FILE")"
by_hand="$rest; put $name from the release into the tap by hand this time"
if grep -qE '^cask "' "$FILE"; then kind=Casks
elif grep -qE '^class [A-Za-z0-9]+ < Formula' "$FILE"; then kind=Formula
else stop "$name is neither a cask nor a formula"; fi

# Homebrew calls the repository you/homebrew-tap you/tap, so both will do.
[[ "$TAP" =~ ^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$ ]] || stop "the tap has to look like you/homebrew-tap, not $TAP"
owner="${TAP%%/*}"
repository="${TAP#*/}"
repository="${repository%.git}"
shopt -s nocasematch
[[ "$repository" = homebrew-* ]] || repository="homebrew-$repository"
shopt -u nocasematch

[ -n "$TAP_KEY" ] || stop "there is no key for $owner/$repository; put the private half of a deploy key into the secret HOMEBREW_TAP_KEY. $by_hand"
# ssh wants a line break at the end, which a secret may have lost.
printf '%s\n' "$TAP_KEY" | tr -d '\r' >"$work/key"
unset TAP_KEY
ssh-keygen -y -P "" -f "$work/key" >/dev/null 2>&1 || stop "the key for $owner/$repository is not a private key without a password; use the file that ssh-keygen wrote, not the one that ends in .pub. $by_hand"
# Only this key, and only the GitHub that these host keys belong to.
export GIT_SSH_COMMAND="ssh -F /dev/null -i '$work/key' -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o GlobalKnownHostsFile=/dev/null -o 'UserKnownHostsFile=\"$here/known_hosts\"'"
export GIT_TERMINAL_PROMPT=0

version_in() { sed -nE "s/^[[:space:]]*version[[:space:]]+[\"']([^\"']+)[\"'].*/\1/p" "$1" | head -n 1; }
version="$(version_in "$FILE")"

# Where Homebrew looks: in the folder for the kind, or for formulas in the top folder when there is none.
# A tap can hold other files with the same name, such as a command in cmd.
place_in() {
    local folder found=""
    if [ $kind = Casks ]; then folder="$1/Casks"
    elif [ -d "$1/Formula" ]; then folder="$1/Formula"
    elif [ -d "$1/HomebrewFormula" ]; then folder="$1/HomebrewFormula"
    elif [ -n "$(find "$1" -maxdepth 1 -name '*.rb')" ]; then echo "$1/$name"; return
    else folder="$1/Formula"; fi
    [ ! -d "$folder" ] || found="$(find "$folder" -name "$name" -print | head -n 1)"
    echo "${found:-$folder/$name}"
}

# Writing through a link would change another file, and git would not see it.
refuse_links() {
    local at="$1"
    while [ "$at" != "$tap" ]; do
        [ ! -L "$at" ] || stop "${at#"$tap"/} in $owner/$repository is a link, so $name can't go there. $by_hand"
        at="$(dirname "$at")"
    done
}

# Whether version $1 is newer than $2. Only plain numbers can be compared: 1.10.0-beta comes before 1.10.0.
is_newer() {
    [[ "$1" =~ ^[0-9]+(\.[0-9]+)*$ && "$2" =~ ^[0-9]+(\.[0-9]+)*$ ]] || return 1
    [ "$1" != "$2" ] && [ "$(printf '%s\n%s\n' "$1" "$2" | sort -V | tail -n 1)" = "$1" ]
}

# Another release may push to the same tap at the same moment. Then it starts over with what is there now.
for try in 1 2 3 4 5; do
    tap="$work/tap$try"
    git clone --quiet --depth 1 "git@github.com:$owner/$repository.git" "$tap" || stop "could not read $owner/$repository; check that it exists and has the public half of the key as a deploy key. $by_hand"
    place="$(place_in "$tap")"
    refuse_links "$place"
    if [ -f "$place" ]; then
        there="$(version_in "$place")"
        if is_newer "$there" "$version"; then
            echo "::notice title=bloodseal::$owner/$repository already has $name for version $there, so it stays"
            exit 0
        fi
        if cmp -s "$FILE" "$place"; then echo "$owner/$repository already has this $name"; exit 0; fi
    fi
    mkdir -p "$(dirname "$place")"
    cat "$FILE" >"$place"
    git -C "$tap" add --force -- "$place"
    git -C "$tap" -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" -c commit.gpgsign=false \
        commit --quiet -m "${name%.rb}${version:+ $version}"
    if git -C "$tap" push --quiet origin HEAD; then
        echo "Updated $name in $owner/$repository"
        exit 0
    fi
    # Not all at the same moment again.
    sleep "$((try + RANDOM % 3))"
done
stop "could not write to $owner/$repository; check that its deploy key has write access. $by_hand"
