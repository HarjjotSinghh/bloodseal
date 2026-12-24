# bloodseal

[![Latest release](https://img.shields.io/github/v/release/HarjjotSinghh/bloodseal?label=release&color=275ac5)](https://github.com/HarjjotSinghh/bloodseal/releases/latest)
[![Blood 0.0.22](https://img.shields.io/badge/Blood-0.0.22-275ac5)](https://github.com/anomalyco/blood/releases/tag/v0.0.22)
[![License: MIT](https://img.shields.io/badge/license-MIT-26734d)](LICENSE)

**Turn a Blood program into a Mac app you can send to people.** bloodseal gives a program written in [Blood](https://github.com/anomalyco/blood) an icon, a signed `.app` that opens from Finder, and a `.dmg` to share.

<img src="docs/dmg.png" width="500" alt="The window of a finished .dmg: the Lamp app with its light bulb icon on the left, the Applications folder on the right">

In the folder with your `package.blood`:

```sh
bloodseal icon      # draws an icon, if you have none
bloodseal init      # writes bloodseal.toml; check the name and id in it
bloodseal run       # builds the app and opens it
bloodseal dmg       # packs dist/lamp-1.0.0-arm64.dmg
```

`blood build` stops at a bare executable. A Mac app also needs an `Info.plist`, an `.icns` file with up to ten sizes and a signature that covers all of it. bloodseal makes them from four lines of settings. When something would keep the app from opening, it says what and how to fix it.

Apple doesn't check these apps, so a downloaded one is [blocked the first time](#what-people-see-when-they-open-it) someone opens it.

## Install

You need an Apple silicon Mac with macOS 15 or later, the Xcode Command Line Tools and [Blood](https://github.com/anomalyco/blood). Your app can use any Blood release.

```sh
curl -fLO https://github.com/HarjjotSinghh/bloodseal/releases/latest/download/bloodseal-macos-arm64.tar.gz
curl -fLO https://github.com/HarjjotSinghh/bloodseal/releases/latest/download/bloodseal-macos-arm64.tar.gz.sha256
shasum -a 256 -c bloodseal-macos-arm64.tar.gz.sha256
tar -xzf bloodseal-macos-arm64.tar.gz
sudo install -d /usr/local/bin
sudo install bloodseal /usr/local/bin/
bloodseal --version
```

If `blood` isn't on your PATH, set `BLOOD=/path/to/blood`.

<details>
<summary>Build it from source</summary>

```sh
git clone --branch v0.14.0 https://github.com/HarjjotSinghh/bloodseal.git
cd bloodseal
scripts/install-blood.sh .tools
make build
out/bloodseal --version
```

The third line downloads Blood 0.0.22 into `.tools`. Leave it out if you have that version on your PATH.

</details>

Starting from nothing? [A first app](docs/first-app.md) goes from an empty folder to a `.dmg`.

## Settings

`bloodseal init` writes `bloodseal.toml`, and most apps need no more than this:

```toml
name = "Lamp"
id = "com.yourname.lamp"
icon = "icon.png"
min_macos = "15.0"
```

Settle the `id` before you share the app, because it can't change once people have it. The version comes from `package.blood`.

[Every setting](docs/config.md) covers permissions, bundled files and libraries, menu bar apps, a terminal command, links such as `lamp://`, the files your app opens and any other `Info.plist` key.

bloodseal puts everything it makes in `dist`. Add `dist/` to your `.gitignore`.

## Commands

| Command | What it does |
| --- | --- |
| `bloodseal init` | Writes a first `bloodseal.toml` |
| `bloodseal icon` | Draws a letter on a color and saves it as `icon.png` |
| `bloodseal build` | Makes `dist/Lamp.app` |
| `bloodseal run` | Builds the app and opens it, with [its output in your terminal](docs/run.md) |
| `bloodseal install` | Builds the app and puts it in your Applications folder |
| `bloodseal dmg` | Builds the app and packs it in a `.dmg`, with a checksum |
| `bloodseal zip` | The same, in a `.zip` |
| `bloodseal doctor` | Looks for problems and changes nothing |
| `bloodseal github` | Writes a workflow that [makes a release from each tag](docs/github.md) |
| `bloodseal cask` | Writes the file for [installing your app with Homebrew](docs/homebrew.md) |
| `bloodseal certificate` | Makes [a certificate of your own](docs/signing.md#making-your-own-certificate), free |

`bloodseal COMMAND --help` lists the options.

## Finding problems

`bloodseal doctor` prints one line per check. It exits with 1 when it finds a problem, so it works in CI too.

```
ok       the Mac tools are here
ok       Blood 0.0.22, the version the app's packages are for
ok       Lamp 0.1.0, com.example.lamp, for macOS 15.0 and later
problem  the id com.example.lamp is a placeholder
         fix: use your own domain backwards; the id can't change once people have the app
ok       icon icon.png
note     not built yet
         fix: run bloodseal build
```

## What people see when they open it

bloodseal doesn't notarize apps, so Apple hasn't checked them. A Mac that downloads one blocks the first open. The person has to open it once, then go to System Settings, Privacy & Security, and choose Open Anyway.

Apple's check needs a paid developer account. If you have one, bloodseal can sign with your Developer ID, and [the signing guide](docs/signing.md#notarizing) has Apple's commands for the rest. That path hasn't been tested with a real account.

## Limits

- Only Apple silicon. Blood 0.0.22 has no compiler for Intel Macs.
- Only apps with windows or a menu bar icon. For a program that runs in the terminal, `blood build --release` is enough.
- The default signature names nobody, so macOS forgets the permissions people gave your app each time you build a new version. [A certificate](docs/signing.md) solves that on your own Mac.
- `.framework` folders aren't copied into the app.
- 0.14.0 has a few [known problems](SUPPORT.md#known-problems-in-0140).

## What it won't do

- Upload your app. Signing with a Developer ID asks Apple for a timestamp, which sends a fingerprint of the signature. The Blood compiler may download your app's packages.
- Replace an app with another id, or a `.dmg` or `.zip` it didn't make for your app.
- Leave you without an app when a build or an install fails. The last good one stays until the new one takes its place.
- Pack an app that won't open on other Macs because it needs a newer macOS than its settings say, or a library those Macs don't have. [`bundle_libraries`](docs/config.md#libraries) copies such libraries into the app.

## Status

0.14.0 is the latest release, and it works for the uses above. No further release is planned at the moment. The code on `main` has [more features that were never released](docs/unreleased.md).

## Documentation

- [A first app](docs/first-app.md), from an empty folder to a `.dmg`
- [Every setting](docs/config.md) in `bloodseal.toml`
- [Running your app](docs/run.md) while you work on it
- [Signing](docs/signing.md) and notarizing
- [Building on GitHub](docs/github.md) with the GitHub Action
- [Installing with Homebrew](docs/homebrew.md)
- [The example app](example), the one in the picture

[Changelog](CHANGELOG.md) · [Contribute](CONTRIBUTING.md) · [Get help](SUPPORT.md) · [Report a security problem](SECURITY.md)

Independent project, not made by the Blood team. [MIT license](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
