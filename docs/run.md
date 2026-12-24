# Running your app while you work on it

`bloodseal run` builds the app and opens it the way Finder does, so macOS shows your app's own permission questions and not your terminal's. What the app prints appears in your terminal.

- Ctrl-C stops the app. So does closing the terminal, or ending bloodseal with `kill`. To keep the app open after the terminal closes, start it with `nohup bloodseal run`.
- When whatever reads the output leaves, as in `bloodseal run | head -1`, the app is stopped the next time it prints something. An app that prints nothing more stays open.
- What comes after `--` goes to the app: `bloodseal run -- --verbose`.
- `--no-build` opens the app as it was last built.

## When the app stops by itself

If the app crashes, bloodseal reads the report macOS writes about it and says what happened. After a crash, or when the app quits with an error code, `bloodseal run` exits with 1. When you stop the app with Ctrl-C it exits with 130, as other commands do, with 143 after `kill`, with 129 when the terminal closes, and with 141 when nobody reads its output any more. With `--watch` it exits with 0 when you end it.

When the app was ended from outside, or quit within moments of opening, bloodseal looks in the macOS log for what happened. That takes about a second, and only administrators may read the log. On another account, bloodseal says that it can't tell.

## Building again after each change

```sh
bloodseal run --watch
```

When you save a file, bloodseal builds the app again and opens the new copy in place of the old one, behind the window you are typing in. When a build fails, the last copy that did build stays open. After a crash, bloodseal waits for your next change. Quit the app or press Ctrl-C to end it.

The old copy is stopped the way Ctrl-C stops it, so it may not ask to save anything.

Every file in the project counts, not only code, and in a workspace those of the other packages too. These don't count, unless they are among your `resources`:

- hidden files and the backups an editor makes
- linked folders
- folders named `dist`, `out` or `node_modules`

When the app itself writes a file in its project soon after it opens, bloodseal notices after about three builds and leaves that file out. One that it writes later opens the app again each time, so keep such a file outside the project. If only your `before_build` script reads a file, save it after the script has run, or the change waits for the next build.

`--watch` is for apps. A tool runs in your terminal, and `bloodseal run` hands the terminal over to it.
