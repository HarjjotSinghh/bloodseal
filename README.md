# bloodseal

Turns a program written in [Blood](https://github.com/anomalyco/blood) into a Mac app you can share: an icon, an `.app` that opens from Finder, and a `.dmg` to send people. Programs for the terminal get an archive and a Homebrew formula instead.

<img src="docs/lamp.png" width="391" alt="Lamp, the example app: a small dark window with a yellow lamp and a switch">

`blood build` gives you a bare executable. A Mac app is a folder with an `Info.plist`, an `.icns` icon in up to ten sizes and a signature that covers all of it. bloodseal makes those from a few lines of settings, and tells you what to fix when something would stop the app from opening.

## Install

You need an Apple silicon Mac with macOS 15 or later, Xcode Command Line Tools and [Blood](https://github.com/anomalyco/blood). Your app can use any Blood release; bloodseal runs whichever compiler you have.

```sh
curl -fLO https://github.com/HarjjotSinghh/bloodseal/releases/latest/download/bloodseal-macos-arm64.tar.gz
curl -fLO https://github.com/HarjjotSinghh/bloodseal/releases/latest/download/bloodseal-macos-arm64.tar.gz.sha256
shasum -a 256 -c bloodseal-macos-arm64.tar.gz.sha256
tar -xzf bloodseal-macos-arm64.tar.gz bloodseal
sudo install -d /usr/local/bin
sudo install bloodseal /usr/local/bin/
```

To build it yourself, clone the repository and run `make build`. The program lands in `out/bloodseal`.

## Use

In the folder with your `package.blood`:

```sh
bloodseal init      # writes bloodseal.toml; check the name and id in it
bloodseal build     # makes dist/Lamp.app
bloodseal run       # builds it and opens it, with its output in your terminal
bloodseal install   # builds it and puts it in your Applications folder
bloodseal dmg       # builds, then packs dist/lamp-1.0.0-arm64.dmg
bloodseal doctor    # looks for problems and changes nothing
bloodseal inspect dist/lamp-1.0.0-arm64.dmg   # tells what people will meet when they open it
```

The `.dmg` opens as a small window with your app on the left and the Applications folder on the right, so people can see where to drag it. While it's open, its disk shows your app's icon. If you'd rather send a `.zip`, use `bloodseal zip`. Finder and `unzip` open it as it was; if your app has files with accented names, some other unpacking tools misspell them, which breaks the signature.

The settings file is short:

```toml
name = "Lamp"
id = "com.yourname.lamp"
icon = "icon.png"
min_macos = "15.0"
```

The version comes from `package.blood`. [docs/config.md](docs/config.md) has every setting, including permissions, texts in other languages, bundled files, menu bar apps, a command for the terminal, links such as `lamp://`, the files your app opens, and any other `Info.plist` key.

`doctor` prints one line per check and exits with 1 if it finds a problem, so it works in CI:

```
ok       the Mac tools are here
ok       Blood 0.0.22, the version the app asks for
ok       Lamp 1.0.0, com.example.lamp, for macOS 15.0 and later
problem  the id com.example.lamp is a placeholder
         fix: use your own domain backwards; the id can't change once people have the app
ok       icon icon.png
note     not built yet
         fix: run bloodseal build
```

`inspect` does the same for a finished file, before you send it to anyone. It takes a `.dmg`, `.zip`, `.tar.gz` or `.app`, or a program for the terminal, from any project. It says which macOS and processors the app is for, whose signature it has, what macOS does when someone opens it after a download, and whether it needs a library that only your Mac has. It doesn't run the app or change the file, and it asks nothing over the network. It exits with 1 if it finds a problem.

`bloodseal run` opens the app the way Finder does, so macOS shows your app's own permission questions and not your terminal's. Ctrl-C stops the app. What comes after `--` goes to the app: `bloodseal run -- --verbose`. If the app crashes, bloodseal reads the report macOS writes about it and says what happened. After a crash, or when the app quits with an error code, `bloodseal run` exits with 1. The error code comes from the macOS log, which only administrators may read. On another account, bloodseal says that it can't tell.

With `bloodseal run --watch`, you see each change right away. When you save a file, bloodseal builds the app again and opens the new copy in place of the old one, behind the window you are typing in. When a build fails, the last copy that did build stays open. Quit the app or press Ctrl-C to end it. The old copy is stopped the way Ctrl-C stops it, so it may not ask to save anything. After a crash, bloodseal waits for your next change. Every file in the project counts, not only code, and in a workspace those of the other packages too. Hidden files, an editor's backups, linked folders, and folders named `dist`, `out` or `node_modules` don't count, unless they are among your `resources`. When the app itself keeps writing a file in its project, bloodseal notices after three builds and leaves that file out. If only your `before_build` script reads a file, save it after the script has run, or the change waits for the next build.

`bloodseal install --to ~/Applications` installs the app for you alone. If an earlier version is open, quit it first: bloodseal won't change an app while it, or a helper inside it, still runs.

No icon yet? `bloodseal icon` draws one, the first letter of the app's name on a color, saves it as `icon.png` and adds it to `bloodseal.toml`. `--letters QJ --color 2f6fed` picks your own.

If `blood` isn't on your PATH, set `BLOOD=/path/to/blood`. Your app is built with the Blood release it names in `toolchain`, or else the one its packages in `package.lock` are for; Blood downloads that release when you don't have it. To package a program you already compiled, pass `--binary path/to/program`.

## Command-line tools

A program without windows needs no app around it. For one of those, start with `bloodseal init --tool`, which puts `kind = "tool"` in the settings:

```sh
bloodseal run -- --help   # builds it and runs it in this terminal
bloodseal install         # builds it and puts it in a folder on your PATH
bloodseal tar             # builds it, then packs dist/count-macos-arm64.tar.gz
```

`bloodseal run` hands your terminal over to the tool, so input, pipes, Ctrl-C and exit codes work as they will for everyone else. The build prints a few lines first, so add `--no-build` when another program reads the output. `tar` puts your `LICENSE` file and the [licenses of the packages you use](docs/config.md#licenses-of-others) in the archive, and writes a checksum next to it. With a `homepage` and an `about` in the settings, it also writes the formula for [Homebrew](docs/homebrew.md#command-line-tools).

## On GitHub

GitHub can make the `.dmg` or the `.tar.gz` for a release, on its own Macs. Run this once and commit the file it writes:

```sh
bloodseal github
```

Each tag you push, such as `v1.0.0`, then makes a release with that file. For the next one, `bloodseal bump minor` raises the version wherever your app has it and tells you what to type. If you keep a `CHANGELOG.md`, the release starts with what it says about the version; `bloodseal notes` shows you that text. The work is done by a GitHub Action in this repository, which you can also use in a workflow of your own. [docs/github.md](docs/github.md) has its settings, and shows how to sign there.

## With Homebrew

`bloodseal cask` writes the file that lets people install your app with `brew install --cask you/tap/lamp`. It needs two more settings:

```toml
homepage = "https://github.com/you/lamp"
about = "Switches a lamp on and off"
```

[docs/homebrew.md](docs/homebrew.md) has the steps. `bloodseal github --tap you/homebrew-tap` has every release update your tap by itself.

## When you release a new version

People who have your app don't hear about the next version by themselves. This repository also holds `updates`, a small Blood package that lets your app or tool ask GitHub, once a day at most, whether there is a newer release:

```sh
blood pkg add github:HarjjotSinghh/bloodseal@v0.27.0 --path updates --caps Clock,Env,Fs,Process
```

It downloads and installs nothing. [docs/updates.md](docs/updates.md) has a full example of each kind and says what is sent.

## Opening at login

`login`, another small Blood package in this repository, gives your app an "Open at login" switch. [docs/login.md](docs/login.md) shows how to add it.

## Signing

By default the signature is ad hoc: the app runs, but the signature names nobody, and macOS forgets the permissions people gave the app each time you build a new version.

If you have a certificate for signing code, name it in `bloodseal.toml` or on the command line:

```sh
bloodseal dmg --sign "Developer ID Application"
```

Part of the name is enough if only one certificate matches. bloodseal then adds the entitlements your app's permissions need, and signs the `.dmg` too. With a certificate from Apple it also turns on the hardened runtime. `bloodseal certificate` makes one of your own, which works as well. Other people's Macs won't trust it, but yours will remember the app's permissions between builds.

[docs/signing.md](docs/signing.md) has the details, and the steps to have Apple check the app.

## What people see when they open it

bloodseal doesn't notarize apps yet, so Apple hasn't checked them. A Mac that downloads one blocks the first open. The person has to open it once, then go to System Settings, Privacy & Security, and choose Open Anyway. The `.dmg` has a file called "How to open.txt" that takes people through it. `open_help = false` leaves it out.

## What it won't do

- Upload your app. The only network request is for a timestamp from Apple when you sign with a Developer ID, which sends a fingerprint of the signature. When it builds, the Blood compiler may download your app's packages, and Git the licenses of those packages.
- Replace an app with another id, or a `.dmg` or `.zip` it didn't make for your app.
- Leave you without an app when a build or an install fails or is stopped. The last good one stays until the new one takes its place.
- Pack or install an app whose signature is broken, or that was built before its settings, icon or resources last changed.
- Pack an app that won't open on other Macs: one that needs a newer macOS than its settings say, or that links to libraries those Macs don't have, such as Homebrew's. [`bundle_libraries`](docs/config.md#libraries) copies such libraries into the app.

Intel Macs aren't supported: Blood 0.0.22 has no compiler for them, and building for Intel from Apple silicon fails in the compiler.

## Example

[example/](example) is the app in the picture. `make example` packages it and checks the result.

## Development

`make test` runs the unit tests, then packages small apps with the real Mac tools and inspects what came out. See [CONTRIBUTING.md](CONTRIBUTING.md). bloodseal is written in Blood and pinned to 0.0.22, because the language still changes between releases.

bloodseal is an independent project, not made by the Blood team. [MIT license](LICENSE).
