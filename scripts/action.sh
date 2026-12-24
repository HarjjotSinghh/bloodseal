#!/bin/bash
# What the GitHub Action does: gets bloodseal and Blood, packs the app or command-line tool, and
# checks the result.
# It takes its settings from the environment; action.yml describes them.
set -euo pipefail

stop() { echo "::error title=bloodseal::$1"; exit 1; }

here="$(cd "$(dirname "$0")/.." && pwd -P)"
[ "$(uname -sm)" = "Darwin arm64" ] || stop "this needs an Apple silicon Mac; set runs-on: macos-15"
[ -f "$APP_FOLDER/package.blood" ] || stop "there is no package.blood in the folder $APP_FOLDER"
# usage: setting NAME   What the app's settings say above their first [table], when it is one plain word.
setting() { sed -nE -e '/^[[:space:]]*\[/q' -e "s/^[[:space:]]*[\"']?$1[\"']?[[:space:]]*=[[:space:]]*[\"']([A-Za-z0-9+/=]+)[\"'].*/\1/p" "$APP_FOLDER/bloodseal.toml" 2>/dev/null || true; }
# From here on only this script knows the key, and no program it starts, such as before_build.
update_key="${UPDATE_KEY:-}"
unset UPDATE_KEY
# People's apps could never install this version, so nothing gets built or released without the key.
if [ -n "$(setting update_key)" ] && [ -z "$update_key" ]; then
    stop "bloodseal.toml has an update_key, but the input update-key is empty. Put the private half in the secret UPDATE_KEY and pass it on, as docs/github.md says"
fi
work="$(mktemp -d "${RUNNER_TEMP:-/tmp}/bloodseal.XXXXXX")"
keychain=""
before=()

clean_up() {
    if [ -n "$keychain" ]; then
        security list-keychains -d user -s ${before[@]+"${before[@]}"} || true
        security delete-keychain "$keychain" || true
    fi
    rm -rf "$work"
}
trap clean_up EXIT

# usage: fetch URL FILE SHA256
fetch() {
    curl -fsSL --retry 5 --retry-connrefused -o "$2" "$1" || stop "could not download $1"
    [ "$(shasum -a 256 "$2" | cut -d ' ' -f 1)" = "$3" ] || stop "$1 does not match its checksum"
}

# bloodseal: the release this copy of the action belongs to. Its own tests build one first.
seal="$here/out/bloodseal"
if [ ! -x "$seal" ]; then
    version="$(sed -nE 's/^ *version: "([^"]+)".*/\1/p' "$here/package.blood")"
    from="https://github.com/HarjjotSinghh/bloodseal/releases/download/v$version/bloodseal-macos-arm64.tar.gz"
    sum="$(curl -fsSL --retry 5 --retry-connrefused "$from.sha256" | cut -d ' ' -f 1)" || stop "bloodseal $version has no release; use a version tag, such as bloodseal@v0.3.0"
    fetch "$from" "$work/bloodseal.tar.gz" "$sum"
    tar -xzf "$work/bloodseal.tar.gz" -C "$work"
    seal="$work/bloodseal"
fi

# The Blood release the app asks for, in its package.blood or the workspace around it, as doctor has it.
toolchain_in() { sed -nE -e '/^[[:space:]]*\/\//d' -e 's/^(.*[^A-Za-z0-9_])?toolchain[[:space:]]*:[[:space:]]*"([^"]+)".*/\2/p' "$1"; }
# Blood's own packages carry the tag of the release they came with, and no other release takes them.
locked_in() {
    awk '$1 == "LockedDep" { url = "" } $1 == "url:" { url = $2 }
         $1 == "ref:" && url == "\"https://github.com/anomalyco/blood.git\"" && sub(/^"refs\/tags\/v/, "", $2) { sub(/"$/, "", $2); print $2 }' "$1" | sort -u
}
asked_version() {
    local at found
    at="$(cd "$APP_FOLDER" && pwd -P)"
    found="$(toolchain_in "$at/package.blood")"
    while [ -z "$found" ]; do
        if [ -f "$at/workspace.blood" ]; then found="$(toolchain_in "$at/workspace.blood")"; break; fi
        if [ "$at" = / ]; then at="$(cd "$APP_FOLDER" && pwd -P)"; break; fi
        at="$(dirname "$at")"
    done
    if [ -z "$found" ] && [ -f "$at/package.lock" ]; then found="$(locked_in "$at/package.lock")"; fi
    echo "$found"
}

# Blood: what an earlier step installed, or the release the app asks for.
if [ -z "${BLOOD:-}" ]; then
    if [ -z "$BLOOD_VERSION" ] && command -v blood >/dev/null; then
        BLOOD="$(command -v blood)"
    else
        version="${BLOOD_VERSION:-$(asked_version)}"
        version="${version#v}"
        [[ "$version" =~ ^[0-9]+(\.[0-9]+)+$ ]] || stop "neither package.blood nor package.lock names one Blood release; set the input called blood, such as blood: 0.0.22"
        archive="blood-$version-macos-arm64.tar.gz"
        from="https://github.com/anomalyco/blood/releases/download/v$version"
        sum="$(curl -fsSL --retry 5 --retry-connrefused "$from/SHA256SUMS.txt" | awk -v f="$archive" '$2 == f || $2 == "*" f {print $1}')" || stop "could not find Blood $version"
        fetch "$from/$archive" "$work/blood.tar.gz" "$sum"
        mkdir "$work/blood"
        tar -xzf "$work/blood.tar.gz" -C "$work/blood"
        BLOOD="$work/blood/blood"
    fi
fi
export BLOOD

# The certificate goes into a keychain of its own, which is gone again when this ends.
if [ -n "$CERTIFICATE" ]; then
    base64 -D <<<"$CERTIFICATE" >"$work/certificate.p12" || stop "the certificate is not base64; make it with: base64 -i certificate.p12"
    while IFS= read -r line; do before+=("$line"); done < <(security list-keychains -d user | sed -E 's/^ *"(.*)"$/\1/')
    keychain="$work/signing.keychain-db"
    password="$(uuidgen)"
    security create-keychain -p "$password" "$keychain"
    security set-keychain-settings "$keychain"
    security unlock-keychain -p "$password" "$keychain"
    security import "$work/certificate.p12" -k "$keychain" -P "$CERTIFICATE_PASSWORD" -T /usr/bin/codesign >/dev/null || stop "could not open the certificate; check certificate-password"
    rm "$work/certificate.p12"
    security set-key-partition-list -S apple-tool:,apple: -s -k "$password" "$keychain" >/dev/null
    security list-keychains -d user -s "$keychain" ${before[@]+"${before[@]}"}
    found="$(security find-identity -p codesigning "$keychain" | sed -nE 's/^ +[0-9]+\) ([0-9A-F]{40}) .*/\1/p' | sort -u)"
    [ -n "$found" ] || stop "the .p12 file has no certificate for signing code together with its private key"
    if [ -z "$SIGN" ] && [ "$(wc -l <<<"$found")" -eq 1 ]; then SIGN="$found"; fi
fi
unset CERTIFICATE CERTIFICATE_PASSWORD

if [ "$(setting kind)" = tool ]; then pack=tar; else pack=dmg; fi
"$seal" $pack ${SIGN:+--sign "$SIGN"} "$APP_FOLDER" | tee "$work/said"
"$seal" doctor ${SIGN:+--sign "$SIGN"} "$APP_FOLDER" | tee "$work/said-doctor"
# usage: last WORDS FILE   The rest of the last line that starts with WORDS. A script that
# `before_build` runs may print such lines too, always before bloodseal's own.
last() { sed -n "s/^$1 //p" "$2" | tail -n 1; }
packed="$(last Packed "$work/said")"
# Doctor knows the project. This looks at the file itself, as another Mac gets it. A later step publishes
# it, so a problem has to stop the job here.
# YAML also knows False and FALSE. Anything else leaves it on.
case "${INSPECT:-true}" in false | False | FALSE) look="" ;; *) look=yes ;; esac
if [ -n "$look" ]; then
    [ -f "$packed" ] || stop "bloodseal did not say which file it packed, so nothing could look at it. To go on anyway, set inspect: false"
    "$seal" inspect "$packed" || stop "people on other Macs would have a problem with $(basename "$packed"); the lines above say which. To publish it anyway, set inspect: false"
fi
# What the changelog says about this version. A later step reads it, so it can't be in $work.
changes=""
if ! "$seal" notes "$APP_FOLDER" >"$work/changes" 2>/dev/null; then
    : # The release goes ahead without it.
elif [ "$(LC_ALL=en_US.UTF-8 wc -m <"$work/changes")" -gt 100000 ]; then
    # GitHub takes 125000 characters, and other notes follow.
    echo "::warning title=bloodseal::the changelog says too much about this version for a release, so its text is left out"
else
    changes="$(mktemp "${RUNNER_TEMP:-/tmp}/changes.XXXXXX")"
    cat "$work/changes" >"$changes"
fi
: >"$work/said-cask"
if [ "${CASK:-false}" = true ] && [ $pack = dmg ]; then "$seal" cask "$APP_FOLDER" | tee "$work/said-cask"; fi
: >"$work/said-zip"
if [ -n "$update_key" ]; then
    # The same app once more, as the .zip that people's apps download, and the signed file about it.
    # The key's file goes away with $work.
    (umask 077 && printf '%s\n' "$update_key" >"$work/update.key")
    "$seal" zip --no-build --update-key "$work/update.key" "$APP_FOLDER" | tee "$work/said-zip"
fi
app="$(last Built "$work/said")"
{
    echo "app=$app"
    if [ $pack = tar ]; then
        echo "archive=$packed"
        # bloodseal only writes one after it packed the archive, and not always.
        echo "formula=$(awk '/^Packed /{at=""} /^Wrote /{at=substr($0, 7)} END{print at}' "$work/said")"
    else
        echo "dmg=$packed"
    fi
    echo "checksum=$(last "Checksum in" "$work/said")"
    echo "changes=$changes"
    if [ $pack = dmg ]; then echo "cask=$(last Wrote "$work/said-cask")"; fi
    if [ -n "$update_key" ]; then echo "zip=$(last Packed "$work/said-zip")"; echo "update=$(last "Signed update in" "$work/said-zip")"; fi
    # Doctor's line about the settings: the name, the version, the id and the oldest macOS.
    echo "version=$(sed -nE 's/^ok +.* ([0-9]+(\.[0-9]+)*), [A-Za-z0-9.-]+, for macOS [0-9.]+ and later$/\1/p' "$work/said-doctor" | head -n 1)"
} >>"${GITHUB_OUTPUT:-/dev/stdout}"
