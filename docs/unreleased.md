# What is on main but not released

The latest release is 0.14.0, and the other pages here describe it. The code on `main` is further along. It calls itself 0.32.0, but that version was never released, and one of its tests, `crashed_app`, sometimes fails on GitHub's macOS 15: `bloodseal run` can [miss an app's error code](../SUPPORT.md#known-problems-in-0140). There is no date for a next release.

To try it, clone the repository, run `make build` and use `out/bloodseal`. It adds:

| Feature | How to use it |
| --- | --- |
| Command-line tools, packed as a `.tar.gz` with a Homebrew formula | [README](https://github.com/HarjjotSinghh/bloodseal/blob/2d4bf0204a18793885885722ea6e59a568a5729c/README.md#command-line-tools) |
| `run --watch`, which opens the app again after each saved file | [Running your app](https://github.com/HarjjotSinghh/bloodseal/blob/2d4bf0204a18793885885722ea6e59a568a5729c/docs/run.md#building-again-after-each-change) |
| `inspect`, which looks inside a finished `.dmg`, `.zip`, `.tar.gz` or `.app` | [README](https://github.com/HarjjotSinghh/bloodseal/blob/2d4bf0204a18793885885722ea6e59a568a5729c/README.md#finding-problems) |
| `bump` and `notes`, for version numbers and release notes | [Building on GitHub](https://github.com/HarjjotSinghh/bloodseal/blob/2d4bf0204a18793885885722ea6e59a568a5729c/docs/github.md) |
| `uninstall`, which takes away what `bloodseal install` put on this Mac | [README](https://github.com/HarjjotSinghh/bloodseal/blob/2d4bf0204a18793885885722ea6e59a568a5729c/README.md#command-line-tools) |
| Steps for a release workflow of your own | [Building on GitHub](https://github.com/HarjjotSinghh/bloodseal/blob/2d4bf0204a18793885885722ea6e59a568a5729c/docs/github.md#a-workflow-of-your-own) |
| A workflow that updates your Homebrew tap | [Installing with Homebrew](https://github.com/HarjjotSinghh/bloodseal/blob/2d4bf0204a18793885885722ea6e59a568a5729c/docs/homebrew.md) |
| Copied frameworks, translated names, pictures for your own file types and package licenses | [Settings](https://github.com/HarjjotSinghh/bloodseal/blob/2d4bf0204a18793885885722ea6e59a568a5729c/docs/config.md) |
| `updates`, a package that asks GitHub for a newer version of your app | [Telling people about a new version](https://github.com/HarjjotSinghh/bloodseal/blob/2d4bf0204a18793885885722ea6e59a568a5729c/docs/updates.md) |
| `login`, a package for an "Open at login" switch | [Opening at login](https://github.com/HarjjotSinghh/bloodseal/blob/2d4bf0204a18793885885722ea6e59a568a5729c/docs/login.md) |

Those pages are fixed at the commit they were written for. Where they name the tag `v0.32.0`, it doesn't exist. To add one of the two packages, put the commit in its place:

```sh
blood pkg add github:HarjjotSinghh/bloodseal@2d4bf0204a18793885885722ea6e59a568a5729c --path updates --caps Clock,Env,Fs,Process
blood pkg add github:HarjjotSinghh/bloodseal@2d4bf0204a18793885885722ea6e59a568a5729c --path login --allow-ffi
```

The [changelog](../CHANGELOG.md) lists every change.
