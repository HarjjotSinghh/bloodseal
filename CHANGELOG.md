# Changelog

## 0.1.0

First release.

- `init` writes a first `bloodseal.toml`.
- `build` makes a signed `.app` with an icon and `Info.plist`. The signature is ad hoc.
- `dmg` packs the app with an Applications shortcut and writes a SHA-256 file.
- `doctor` checks the project and the built app.
