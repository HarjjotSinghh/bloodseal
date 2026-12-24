# Signing

Every app needs a signature to run on Apple silicon. There are three kinds that matter here.

| Kind | What you need | What you get |
| --- | --- | --- |
| Ad hoc | Nothing. This is the default. | The app runs. Each build counts as a new app when macOS decides about permissions. |
| Your own certificate | `bloodseal certificate`, free | macOS on your Mac keeps the app's permissions between builds. Other Macs treat the app like an unsigned one. |
| Developer ID | A paid Apple developer account | Apple can check the app (notarize it), and then it opens on other Macs without the warning. |

## Choosing the certificate

```sh
security find-identity -p codesigning     # lists what you have
```

Name one in `bloodseal.toml`:

```toml
sign_with = "Developer ID Application"
```

or for one build with `--sign`. Both take the name, a part of it, or the 40-character fingerprint. If more than one certificate matches, bloodseal stops and lists them. `--sign -` makes an ad hoc signature whatever the settings say. Give `bloodseal doctor` the same `--sign`, so it checks for that certificate.

Programs, libraries and nested apps among your resources get the same signature, from the inside out. They keep their own identifiers and entitlements.

With a certificate from Apple, bloodseal turns on the hardened runtime, which notarizing requires. It stays off for a certificate you made yourself: that has no team, and the hardened runtime would stop the app from loading its own libraries.

With any certificate, bloodseal also adds the entitlement that goes with each permission in your settings, because without it macOS refuses the microphone, for example, and never asks the person. Add others under [`[entitlements]`](config.md#entitlements).

A Developer ID signature gets a timestamp from Apple's server, so it needs a network connection. The others don't.

## Making your own certificate

```sh
bloodseal certificate              # or: bloodseal certificate "A name you like"
```

This adds a certificate called "My Mac apps" to your keychain. It is good for ten years, costs nothing and uses no account. Then put this line in `bloodseal.toml`, above any `[table]`:

```toml
sign_with = "My Mac apps"
```

The first time you build, macOS asks for your Mac's password so that `codesign` can use the key. Choose Always Allow. One certificate does for all your apps.

The key stays in your keychain, and bloodseal keeps no copy. If you lose it, make another one: macOS then asks for the app's permissions once more. To remove the certificate, delete it in Keychain Access.

## Notarizing

bloodseal doesn't do this step yet. Its author has no paid account to test it with, so these are Apple's own commands, to run after `bloodseal dmg --sign "Developer ID Application"`:

```sh
xcrun notarytool store-credentials lamp     # once; asks for your Apple account
xcrun notarytool submit dist/lamp-1.0.0-arm64.dmg --keychain-profile lamp --wait
xcrun stapler staple dist/lamp-1.0.0-arm64.dmg
```

`submit` uploads the `.dmg` to Apple. If Apple refuses it, `xcrun notarytool log` with the submission's id says why. Stapling changes the file, so make a new checksum afterwards:

```sh
cd dist && shasum -a 256 lamp-1.0.0-arm64.dmg > lamp-1.0.0-arm64.dmg.sha256
```
