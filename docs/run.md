# Running your app while you work on it

`bloodseal run` builds the app and opens it the way Finder does, so macOS shows your app's own permission questions and not your terminal's. What the app prints appears in your terminal.

- Ctrl-C stops the app.
- What comes after `--` goes to the app: `bloodseal run -- --verbose`.
- `--no-build` opens the app as it was last built.

## When the app stops by itself

If the app crashes, bloodseal reads the report macOS writes about it and says what happened. After a crash, or when the app quits with an error code, `bloodseal run` exits with 1.

The error code comes from the macOS log, which only administrators may read. On another account, bloodseal says that it can't tell. macOS sometimes writes the code a moment late. Version 0.14.0 can then miss it and exit with 0, so don't let a script depend on it.
