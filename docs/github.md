# Building on GitHub

This repository is also a GitHub Action. It installs bloodseal and the Blood release your app asks for, builds the `.dmg`, and checks the result with `bloodseal doctor` and `bloodseal inspect`.

Run this in your app's folder:

```sh
bloodseal github
```

It needs the app's own `id` in `bloodseal.toml`, not the `com.example` one that `bloodseal init` may have filled in. It writes `.github/workflows/release.yml` at the top of your repository, unless [you have one](#a-workflow-of-your-own). Commit and push that file. From then on, each tag such as `v1.0.0` makes a release with the `.dmg` and its checksum. For a small app the file looks like this:

```yaml
name: Release
on:
  push:
    tags: ["v*"]
permissions:
  contents: write
jobs:
  mac:
    runs-on: macos-15
    steps:
      - uses: actions/checkout@v7
      - id: seal
        uses: HarjjotSinghh/bloodseal@v0.32.0
      - run: |
          [ "$TAG" = "v$VERSION" ] || { echo "::error::the tag is $TAG, but the app is version $VERSION"; exit 1; }
          [ -z "$CHANGES" ] || NOTES="$(cat "$CHANGES"; echo; echo "$NOTES")"
          gh release create "$TAG" --verify-tag --notes "$NOTES" --generate-notes "$DMG" "$CHECKSUM"
        env:
          GH_TOKEN: ${{ github.token }}
          TAG: ${{ github.ref_name }}
          VERSION: ${{ steps.seal.outputs.version }}
          DMG: ${{ steps.seal.outputs.dmg }}
          CHECKSUM: ${{ steps.seal.outputs.checksum }}
          CHANGES: ${{ steps.seal.outputs.changes }}
          NOTES: |
            This app needs an Apple silicon Mac with macOS 15.0 or later. Open the `.dmg` and drag the app to Applications.

            Apple has not checked this app, so macOS blocks the first open. Open it once, then go to System Settings, Privacy & Security, and choose Open Anyway.
```

The release starts with what your [changelog](#release-notes) says about the version. `NOTES` comes next, above the list of changes that GitHub writes. It tells people how to open an app that Apple hasn't checked. Change it as you like. Once you [notarize](signing.md) your app, the second paragraph can go.

If your settings have `homepage` and `about`, the release also gets the file for [Homebrew](homebrew.md). With `bloodseal github --tap you/homebrew-tap`, each release puts that file into your tap too; it needs [a key](homebrew.md#a-key-for-the-tap). If they have `sign_with`, the workflow signs with a certificate from your repository's [secrets](#signing).

The `.dmg` is named after the version in `bloodseal.toml` or, when there is none, the one in `package.blood`, so change that before you tag. If the tag and the version differ, the workflow stops before it makes a release.

It also stops when `bloodseal inspect` finds a problem in the finished `.dmg`: something that people on other Macs would meet, such as a broken signature or a library that only the runner has. The job's log says what it is and how to fix it. Notes, such as the one about the first open, don't stop it. If you have a good reason to publish the file anyway, give the action `inspect: false`:

```yaml
      - id: seal
        uses: HarjjotSinghh/bloodseal@v0.32.0
        with:
          inspect: false
```

For a [command-line tool](config.md#command-line-tools), the release gets the `.tar.gz` in place of the `.dmg`, and the formula for Homebrew if the settings are enough for one.

## A workflow of your own

When your repository already has a `release.yml` or `release.yaml`, `bloodseal github` leaves it alone. Add a job to it that builds the Mac app and puts it into the release the other jobs make. Here that job is called `release`:

```yaml
  mac:
    needs: release
    runs-on: macos-15
    permissions:
      contents: write
    steps:
      - uses: actions/checkout@v7
      - id: seal
        uses: HarjjotSinghh/bloodseal@v0.32.0
      - run: gh release upload "$TAG" "$FILE" "$CHECKSUM"
        env:
          GH_TOKEN: ${{ github.token }}
          TAG: ${{ github.ref_name }}
          FILE: ${{ steps.seal.outputs.dmg }}
          CHECKSUM: ${{ steps.seal.outputs.checksum }}
```

For a command-line tool, take `steps.seal.outputs.archive` in place of `dmg`. When the app isn't at the top of the repository, give the action its [`folder`](#settings).

A few things that the file from `bloodseal github` takes care of are up to you here:

- `TAG` is the tag only when a pushed tag starts the workflow. If something else starts yours, put the name of the release there.
- Nothing compares the tag with the version of your app. The action gives you that version as `steps.seal.outputs.version`.
- With `build = "git"` in `bloodseal.toml`, `actions/checkout` needs `fetch-depth: 0`, because the build number counts all commits.
- With a `min_macos` of 26 or later, the job needs `runs-on: macos-26`.

## Making a release

```sh
bloodseal bump minor
```

This raises the version for the next release, here from 1.2.0 to 1.3.0. Say `major`, `minor`, `patch`, or the new version itself. It changes the version:

- in `bloodseal.toml`, when it is set there, along with a `build` that is a whole number;
- in `package.blood`;
- in code in your package's `src` folder that says `const VERSION: str = "1.2.0"`;
- in your app's `README.md` and the `.md` files in its `docs` folder, where they name your own repository on GitHub with the version, such as `you/lamp@v1.2.0`. bloodseal takes the repository from the git remote `origin`.

An "Unreleased" heading in your `CHANGELOG.md` becomes the heading for the new version. It gets today's date when the headings below it have dates, and follows the way they are written if that is a common one. When several apps in a workspace share one changelog, the first of them that you raise gets everything under "Unreleased". If other lines of your code still have the old version in quotes, you get to see where. The same goes for lines in those pages that name your repository and the old version in another way, such as a link to a download. If a file can't be saved, none of them changes. Then come the git commands that commit the change, tag it and push it, which starts the release. bloodseal doesn't run them for you.

## Release notes

Keep a `CHANGELOG.md` with a heading for each version, and each release starts with what is below its heading:

```markdown
# Changelog

## 1.1.0

- The lamp can blink.

## 1.0.0

- First release.
```

`## [1.1.0] - 2026-12-24`, `## v1.1.0` and `## Lamp 1.1.0` work too, and so do underlined headings. The version has to come first in the heading, after your app's name, or after one other word or a date. Smaller headings below a version, such as `### Added`, belong to it, unless they start with a version themselves. The file can be in the app's folder, or at the top of its workspace or repository. If there are several, the one in the app's folder counts.

To see what a release will say, run this in your app's folder:

```sh
bloodseal notes
```

Without a changelog, without a word about the version, or with more than 100,000 characters about it, the release still goes ahead with the rest of its notes. `bloodseal doctor` tells you when your changelog lists other versions but not this one.

A `release.yml` written by bloodseal 0.19 or older doesn't do this yet. Move the file away and run `bloodseal github` again, or add the two lines with `CHANGES` shown above and use the newest version of the action.

## Settings

| Setting | Default | What it does |
| --- | --- | --- |
| `folder` | `.` | The folder with `package.blood` and `bloodseal.toml`. |
| `certificate` | none | A `.p12` file in base64. |
| `certificate-password` | none | The password of that file. |
| `sign` | none | Which certificate to use, like `--sign`. Only needed when the `.p12` file holds more than one. `"-"` makes an ad hoc signature. |
| `blood` | from `package.blood`, or else `package.lock` | The Blood release to build with. |
| `cask` | `false` | `true` also writes the file for [Homebrew](homebrew.md). Tools don't need it: they get their formula either way. |
| `inspect` | `true` | `false` leaves out the check with `bloodseal inspect`, so that a problem in the finished file no longer stops the job. |

It hands back `dmg`, `checksum` and `app`, each a full path, `cask` if you asked for it, and the app's `version`. `changes` is the path of a file with what your changelog says about this version, and empty when it says nothing. A tool has `archive` in place of `dmg`, and `formula` in place of `cask`; `app` is the program itself. If an earlier step put `blood` on the PATH, the action uses that one, unless you set `blood`.

The action needs an Apple silicon runner: `macos-15` or newer. GitHub doesn't charge public repositories for these.

## Signing

Without a certificate the app gets an ad hoc signature, the same as on your own Mac. To sign with a certificate:

1. In Keychain Access, find your certificate under My Certificates. Choose File, Export Items, and save it as `certificate.p12` with a password.
2. Put both in your repository's secrets:

   ```sh
   base64 -i certificate.p12 | gh secret set MAC_CERTIFICATE
   gh secret set MAC_CERTIFICATE_PASSWORD
   ```

3. Hand them to the action:

   ```yaml
      - id: seal
        uses: HarjjotSinghh/bloodseal@v0.32.0
        with:
          certificate: ${{ secrets.MAC_CERTIFICATE }}
          certificate-password: ${{ secrets.MAC_CERTIFICATE_PASSWORD }}
   ```

4. Delete `certificate.p12`. Anyone who has it and the password can sign as you.

The action puts the certificate in a temporary keychain and deletes it when it is done, also when the build fails. GitHub gives no secrets to pull requests from forks. If your settings have `sign_with`, use `sign: "-"` for those.

This was tested with self-made certificates, not yet with a Developer ID.
