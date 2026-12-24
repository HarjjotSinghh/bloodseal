# Get help

Run `bloodseal doctor` first. It names the usual problems and says how to fix each one. The [settings](docs/config.md) and [signing](docs/signing.md) guides cover most of the rest.

- [Report a bug or ask for a feature](https://github.com/HarjjotSinghh/bloodseal/issues/new/choose). Include the output of `bloodseal --version`, the command and what it printed.
- [Report a security problem privately](SECURITY.md).
- For the language, the compiler or its packages, ask the [Blood project](https://github.com/anomalyco/blood/issues).

This is a volunteer project. Nobody promises an answer by a certain time, and no further release is planned at the moment.

## An app won't open on another Mac

The message that Apple could not check the app is expected for a download. Open the app once, then go to System Settings, Privacy & Security, and choose Open Anyway. The README says [why](README.md#what-people-see-when-they-open-it).

For any other message, run `bloodseal doctor` in the app's folder on the Mac you built it on.

## Known problems in 0.14.0

| What happens | What to do |
| --- | --- |
| `bloodseal dmg` stops with "Resource busy" or "detach failed" on a busy Mac | Run it again |
| `bloodseal run` sometimes exits with 0 although the app quit at once with an error code. The code on `main` can still do this | Read what the app printed, and don't let a script depend on the exit code |
| Only your account can read the settings, cask and workflow files that bloodseal writes | Run `chmod 644` on the file if another account needs it |
| An app among your `resources` that has no `Info.plist` gets a broken signature, without a warning | Give that app an `Info.plist` |

None of them is known to lose data.
