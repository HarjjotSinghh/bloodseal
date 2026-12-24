# bloodseal

Turns a program written in [Blood](https://github.com/anomalyco/blood) into a Mac app you can share: an icon, an `.app` that opens from Finder, and a `.dmg` to send people.

<img src="docs/lamp.png" width="391" alt="Lamp, the example app: a small dark window with a yellow lamp and a switch">

`blood build` gives you a bare executable. A Mac app is a folder with an `Info.plist`, an `.icns` icon in up to ten sizes and a signature that covers all of it. bloodseal makes those from a few lines of settings, and tells you what to fix when something would stop the app from opening.

## Install

You need an Apple silicon Mac with macOS 15 or later, Xcode Command Line Tools and [Blood 0.0.21](https://github.com/anomalyco/blood/releases/tag/v0.0.21).

```sh
curl -fLO https://github.com/HarjjotSinghh/bloodseal/releases/latest/download/bloodseal-macos-arm64.tar.gz
curl -fLO https://github.com/HarjjotSinghh/bloodseal/releases/latest/download/bloodseal-macos-arm64.tar.gz.sha256
shasum -a 256 -c bloodseal-macos-arm64.tar.gz.sha256
tar -xzf bloodseal-macos-arm64.tar.gz
sudo install -d /usr/local/bin
sudo install bloodseal /usr/local/bin/
```

To build it yourself, clone the repository and run `make build`. The program lands in `out/bloodseal`.

## Use

In the folder with your `package.blood`:

```sh
bloodseal init      # writes bloodseal.toml; check the name and id in it
bloodseal build     # makes dist/Lamp.app
bloodseal dmg       # builds, then packs dist/lamp-1.0.0-arm64.dmg
bloodseal doctor    # looks for problems and changes nothing
```

The settings file is short:

```toml
name = "Lamp"
id = "com.yourname.lamp"
icon = "icon.png"
min_macos = "15.0"
```

The version comes from `package.blood`. [docs/config.md](docs/config.md) has every setting, including permissions, bundled files and menu bar apps.

`doctor` prints one line per check and exits with 1 if it finds a problem, so it works in CI:

```
ok       the Mac tools are here
ok       Blood 0.0.21, the version the app asks for
ok       Lamp 1.0.0, com.example.lamp, for macOS 15.0 and later
problem  the id com.example.lamp is a placeholder
         fix: use your own domain backwards; the id can't change once people have the app
ok       icon icon.png
note     not built yet
         fix: run bloodseal build
```

If `blood` isn't on your PATH, set `BLOOD=/path/to/blood`. To package a program you already compiled, pass `--binary path/to/program`.

## What people see when they open it

Apps made with this version are not notarized, so Apple hasn't checked them. A Mac that downloads one blocks the first open. The person has to open it once, then go to System Settings, Privacy & Security, and choose Open Anyway. `bloodseal dmg` reminds you of this.

Signing with a Developer ID and notarizing are planned. They need a paid Apple developer account.

## What it won't do

- Upload anything. It makes no network requests. The Blood compiler may download your app's packages when it builds.
- Build into an Applications folder, or replace an app or `.dmg` it didn't make for the same id.
- Leave you without an app when a build fails. The last good one stays until the new one is ready.
- Pack a `.dmg` around an app whose signature is broken, whose version is out of date, or that needs a newer macOS than its settings say. The same goes for apps that link to libraries other Macs don't have, such as Homebrew's.

Intel Macs aren't supported, because Blood 0.0.21 has no Intel build.

## Example

[example/](example) is the app in the picture. `make example` packages it and checks the result.

## Development

`make test` runs the unit tests, then packages small apps with the real Mac tools and inspects what came out. See [CONTRIBUTING.md](CONTRIBUTING.md). bloodseal is written in Blood and pinned to 0.0.21, because the language still changes between releases.

bloodseal is an independent project, not made by the Blood team. [MIT license](LICENSE).
