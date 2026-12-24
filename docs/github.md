# Building on GitHub

This repository is also a GitHub Action. It installs bloodseal and the Blood release your app asks for, builds the `.dmg`, and runs `bloodseal doctor` on the result.

Save this as `.github/workflows/release.yml` in your app's repository. Each time you push a tag such as `v1.0.0`, it makes a release with the `.dmg` and its checksum.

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
        uses: HarjjotSinghh/bloodseal@v0.4.0
      - run: gh release create "$TAG" --verify-tag --generate-notes "$DMG" "$CHECKSUM"
        env:
          GH_TOKEN: ${{ github.token }}
          TAG: ${{ github.ref_name }}
          DMG: ${{ steps.seal.outputs.dmg }}
          CHECKSUM: ${{ steps.seal.outputs.checksum }}
```

The `.dmg` is named after the version in `package.blood`, so change that before you tag.

## Settings

| Setting | Default | What it does |
| --- | --- | --- |
| `folder` | `.` | The folder with `package.blood` and `bloodseal.toml`. |
| `certificate` | none | A `.p12` file in base64. |
| `certificate-password` | none | The password of that file. |
| `sign` | none | Which certificate to use, like `--sign`. Only needed when the `.p12` file holds more than one. `"-"` makes an ad hoc signature. |
| `blood` | from `package.blood` | The Blood release to build with. |
| `cask` | `false` | `true` also writes the file for [Homebrew](homebrew.md). |

It hands back `dmg`, `checksum` and `app`, each a full path, and `cask` if you asked for it. If an earlier step put `blood` on the PATH, the action uses that one, unless you set `blood`.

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
        uses: HarjjotSinghh/bloodseal@v0.4.0
        with:
          certificate: ${{ secrets.MAC_CERTIFICATE }}
          certificate-password: ${{ secrets.MAC_CERTIFICATE_PASSWORD }}
   ```

4. Delete `certificate.p12`. Anyone who has it and the password can sign as you.

The action puts the certificate in a temporary keychain and deletes it when it is done, also when the build fails. GitHub gives no secrets to pull requests from forks. If your settings have `sign_with`, use `sign: "-"` for those.

This was tested with self-made certificates, not yet with a Developer ID.
