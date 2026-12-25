# Changelog

The newest release is 0.14.0. The parts above it, 0.15.0 to 0.32.0, describe [work on `main` that was never released](docs/unreleased.md).

## 0.32.0

This version was tried on the Blood projects that are public on GitHub, and what went wrong there is fixed.

- `bloodseal init` names a program after what people call it: a package called `lamp.cli` gives Lamp and the command `lamp`, not Lamp Cli and `lamp.cli`. A package called only `app`, `cli` or `app.cli` gets the name of its repository. Accents and apostrophes in a folder's name stay.
- `bloodseal init` no longer writes settings for a package without an `entry`, such as a library or code for a web page. It says so, and names the folders in the project that have a program. `doctor` and the build say the same. In a top folder without a `package.blood`, you get to see those folders too.
- The hint to use `bloodseal init --tool` now also comes when the code only mentions a word such as Metal or SDL without opening a window.
- `bloodseal init` tells you when the version in the settings is its own guess, fills in the address of your repository for a tool's `homepage`, and also finds an icon in a `logo` folder or an `.icns` file named after the package.
- `bloodseal github` no longer tells you to delete a `release.yml` that it didn't write, and leaves a `release.yaml` alone too. It points to [the steps for a workflow of your own](https://github.com/HarjjotSinghh/bloodseal/blob/main/docs/github.md#a-workflow-of-your-own).
- When no Blood release is set, `bloodseal github` names the file to put it in, which in a workspace is `workspace.blood`.
- On a busy Mac `bloodseal run` could take an app that quit at once with an error for one that ended well, and `run --watch` stopped without a word. macOS sometimes notes the error in its log a moment late, and bloodseal now waits for it.

## 0.31.0

- `bloodseal run` ends as soon as the app has quit. It took about a second longer, to look for the error code in the macOS log. Now the code comes from macOS directly, so accounts that may not read the log get it too.
- `bundle_libraries = true` is much quicker with many libraries: a build with 300 small ones takes 8 seconds and no longer a minute. The app is the same.
- `bloodseal run | head -1` ends and stops the app, the next time the app prints something. It used to wait forever with an app that prints a lot. The exit code is 141, as for other commands.
- `bloodseal run 2>&-`, with its error output closed, opens the app. It used to wait forever.
- `bloodseal run` reports the error code of an app that quits at once and leaves a copy of itself running. It used to take that for a good end.
- Vietnamese letters become plain ones in ids and file names, as other accented letters do: `Phở` gives `pho`, where it was `ph`. If your app's name has such letters, its program, `.dmg`, `.zip` and Homebrew cask get new names with the next build. Update a download link or a cask that has the old one.
- `bloodseal build` takes less than half as long when your code hasn't changed: 0.6 seconds instead of 1.4 for the example app. It keeps the last program in `.blood/bloodseal`, where the compiler sees that nothing has to be linked again. Icon sizes that are the same picture are drawn once.

## 0.30.0

- The GitHub Action looks at the finished `.dmg` or `.tar.gz` with `bloodseal inspect` and stops before the release when people on other Macs would have a problem with it. Workflows that `bloodseal github` wrote get this with the new version of the action. `inspect: false` switches it off. [docs/github.md](docs/github.md) says more.
- `bloodseal bump` also raises the version in your `README.md` and `docs` where they name your own GitHub repository with it, such as `you/lamp@v1.2.0`. Other lines there that name your repository and the old version get a note.
- `bloodseal uninstall` takes away what `bloodseal install` put on this Mac. It moves the app to the Trash and deletes the links to its command, or moves the tool to the Trash. It leaves an app that is still open, another app with the same name and one that bloodseal didn't build. Data the app may have saved stays, and it says where that is.
- `bloodseal dmg` tries again when `hdiutil` says that a file is missing although it is there, which happens now and then on a very busy Mac.

## 0.29.0

There are no releases 0.15.0 to 0.28.0. What was meant for them is in this one, and the [changelog](https://github.com/HarjjotSinghh/bloodseal/blob/main/CHANGELOG.md) has a part for each. Since 0.14.0, bloodseal also:

- packs command-line tools, as a `.tar.gz` with a Homebrew formula
- opens your app again each time you save a file, with `bloodseal run --watch`
- looks inside a finished `.dmg` or archive for what people on other Macs will meet, with `bloodseal inspect`
- raises the version for a release with `bloodseal bump`, and can update your Homebrew tap from GitHub
- copies frameworks, and the libraries that programs in your resources need
- takes translations of the app's name, pictures for its own files, and the licenses of the packages in it
- comes with two small packages for your apps: one tells people about a newer release, the other opens the app at login

New in 0.29.0 itself:

- `bloodseal github` refuses a made-up id, one that starts with `com.example.`, because the first release with it would fail. `dmg`, `zip`, `tar` and `cask` print a note about it. If you have no domain, `io.github.yourname.app` works too.
- `bloodseal init` and `bloodseal github` tell you when git doesn't ignore `dist` yet. `init` names only the lines it wrote as the ones to check.
- `--no-build` prints a note when your code changed after the build it uses.
- A build names an app in `dist` that was left there under an earlier name.
- On a busy Mac `bloodseal run` could take an app that quit at once with an error for one that ended well, and `run --watch` stopped without a word. macOS sometimes notes the error in its log a moment late, and bloodseal now waits for it. This doesn't cover every case: on GitHub's macOS 15 it still misses the error code of such an app now and then.
- `bloodseal run` reports the error code of an app that quits at once and leaves a copy of itself running. It used to take that for a good end.
- `bloodseal run` stops the app when only bloodseal is asked to end, as another program or `kill` does it. Before, only Ctrl-C and a closed terminal did. Ctrl-C no longer leaves a small folder behind in the temporary files. `nohup bloodseal run --watch` goes on after the terminal has closed.
- `bloodseal help`, `bloodseal help build` and `bloodseal -v` work, and `bloodseal` alone lists the commands. `--release` gets the answer that every build is already optimized.
- Mistakes come with a way out: a misspelled setting with the one you may have meant, a missing closing quote, a missing version, a `--binary` that doesn't exist, a subfolder of the app, and `init --tool` when there are already settings for an app.
- Accented letters become plain ones in ids and file names: `Süper Äpp` gives `super-app`, where it was `s-per-pp`. If your app's name has such letters, its program, `.dmg`, `.zip` and Homebrew cask get new names with the next build. Update a download link or a cask that has the old one.

## 0.28.0

- `bloodseal inspect FILE` looks inside a finished `.dmg`, `.zip`, `.tar.gz`, `.app` or program and says what people on other Macs will meet: the macOS and processors it needs, whose signature it has, what happens at the first open, libraries that only your Mac has, and a checksum that doesn't fit. It needs no project, runs nothing in the file and doesn't change it.

## 0.27.0

- `bloodseal bump minor` raises your app's version for the next release in every file that has it, and gives an "Unreleased" heading in your changelog the new number. It then shows the git commands for the release. `major`, `patch` and an exact version work too. [docs/github.md](https://github.com/HarjjotSinghh/bloodseal/blob/246ddc0c4a2ac1132cabb9704f3c12cae5d8a576/docs/github.md#making-a-release) says what it changes.

## 0.26.0

- This repository now also holds `login`, a small Blood package for an "Open at login" switch. It reads what macOS says, switches it on and off, and opens the Login Items page of System Settings. It needs macOS 13. [docs/login.md](https://github.com/HarjjotSinghh/bloodseal/blob/246ddc0c4a2ac1132cabb9704f3c12cae5d8a576/docs/login.md) has a full example.

## 0.25.0

- Files that your app makes can have a type and a picture of their own. In a `[[documents]]` block, `own_type` names the type, `based_on` says what else the files are, and `icon` is the picture Finder shows. `bloodseal doctor` tells you when macOS already has a type for an extension. [docs/config.md](docs/config.md#files-the-app-opens) has the details.

## 0.24.0

- `bloodseal run --watch` builds your app again each time you save a file, and opens the new copy in place of the old one. The window you are typing in stays in front. When a build fails, the last copy that did build stays open.

## 0.23.0

- Releases can update your Homebrew tap by themselves. `bloodseal github --tap you/homebrew-tap` adds a last step to the workflow that puts the new cask or formula there. It uses a key that opens only the tap. [docs/homebrew.md](docs/homebrew.md#from-a-workflow) has the four commands that set it up, and the step for a workflow you already have.

## 0.22.0

- Apps and tool archives now come with `THIRD-PARTY-LICENSES.txt`, which has the licenses of the packages in your program, of Blood's own library and of copied Homebrew libraries. Most licenses ask for that. bloodseal finds the texts by itself and names the ones it can't find. `licenses = false` leaves the file out; [docs/config.md](https://github.com/HarjjotSinghh/bloodseal/blob/246ddc0c4a2ac1132cabb9704f3c12cae5d8a576/docs/config.md#licenses-of-others) has the details.
- bloodseal's own download is now packed with bloodseal, so it has the licenses and a signature under its own name.
- On a busy Mac `bloodseal dmg` could stop with "detach failed - No such file or directory" after macOS had already closed the disk. It now carries on.

## 0.21.0

- macOS can show your app's name, its copyright line and the reasons for its permissions in people's own language. Add a table such as `[translations.de]` to `bloodseal.toml`; [docs/config.md](https://github.com/HarjjotSinghh/bloodseal/blob/246ddc0c4a2ac1132cabb9704f3c12cae5d8a576/docs/config.md#other-languages) shows how.

## 0.20.0

- Releases made by the workflow from `bloodseal github` start with what your `CHANGELOG.md` says about the version. It may be in the app's folder, or at the top of the workspace or repository. A workflow file you already have stays as it is; [docs/github.md](https://github.com/HarjjotSinghh/bloodseal/blob/246ddc0c4a2ac1132cabb9704f3c12cae5d8a576/docs/github.md#release-notes) shows the two lines to add.
- `bloodseal notes` prints that part of the changelog, and `bloodseal doctor` tells you when the changelog lists other versions but not this one.
- The GitHub Action hands back `changes`, the path of a file with the same text.

## 0.19.0

- This repository now also holds `updates`, a small Blood package for the apps and tools you make. With it, an app can ask GitHub whether there is a newer release and show people a link to its page. It asks once a day at most, sends nothing about the person, and never downloads or installs anything. [docs/updates.md](https://github.com/HarjjotSinghh/bloodseal/blob/246ddc0c4a2ac1132cabb9704f3c12cae5d8a576/docs/updates.md) shows how to add it to an app with a window and to a command-line tool.

## 0.18.0

- bloodseal now packs command-line tools too. With `kind = "tool"` in the settings, `build` makes one signed program with no app around it, `run` runs it in your terminal, and `install` puts it in a folder on your PATH. `bloodseal init --tool` writes the settings for one.
- `bloodseal tar` packs a tool as a `.tar.gz` with your license and a checksum. When the settings have a `homepage` and an `about`, it also writes a formula, so that people can install the tool with `brew install you/tap/count`.
- The GitHub Action and the workflow from `bloodseal github` do the same for tools. The Action has two new outputs, `archive` and `formula`.
- The files bloodseal writes for you to share can now be read by every account on the Mac. The cask, the workflow, `bloodseal.toml` and "How to open.txt" could only be opened by the account that made them. `brew style` complained about such a cask.

## 0.17.0

- The `.dmg` now has a file called "How to open.txt" under the two icons. It takes people through the first open of an app that Apple hasn't checked, which macOS blocks without saying what to do. `open_help = false` leaves it out, and an app signed with a Developer ID never gets it.
- `bloodseal dmg` waits and tries again when macOS says that a disk is busy. This happens now and then, mostly on GitHub's Macs, and the build used to stop with `hdiutil: create failed - Resource busy`.
- `bloodseal run` keeps looking for your app's own process on a busy Mac, where an app can take seconds to start. Before, it gave up early, and could then mix up copies of the app that quit at the same moment.

## 0.16.0

- `bundle_libraries = true` also covers the programs and libraries in your `resources`, such as an `ffmpeg` that your app starts. Their libraries go into the app, and the copies in the app load them from there.
- Without that setting, every build and `bloodseal doctor` say when a program in the resources needs libraries that other Macs won't have. They also say when one needs a newer macOS than your app promises. Before, you only found out on another Mac.
- The workflow from `bloodseal github` puts instructions at the top of each release: which Macs the app runs on, and how to open an app that Apple hasn't checked. To get this in a workflow you already have, move the file away and run `bloodseal github` again.
- A helper app among your resources that has no Info.plist stops the build, with the reason. Before, the build passed and the helper had a broken signature. Folders that only look like bundles, such as a SwiftPM `x.bundle`, are no longer in the way.

## 0.15.0

- `bundle_libraries = true` copies frameworks too, such as SDL3's. Before, the build stopped at a program that links to one. Only the version your program uses goes into the app, without the headers. See [docs/config.md](docs/config.md#libraries).

## 0.14.0

- `bloodseal icon` draws an icon for an app that has none: the first letter of its name on a color, or your own `--letters` and `--color`. It saves the picture as `icon.png` and names it in `bloodseal.toml`. It never replaces a picture you have.

## 0.13.0

There are no releases 0.11.0 and 0.12.0. What was meant for them is in this one.

- When your app crashes, `bloodseal run` says why and exits with 1. It reads the report macOS writes. Examples are a library that could not be loaded, a bad memory access, or an exception nobody caught. When macOS closed the app for a missing permission text, bloodseal gives you the line to add to `bloodseal.toml`.
- It also exits with 1 when your app quits with an error code, and says which. Before, a Blood program that stopped at an error in its own code still looked like a success. It also says when something else ended the app, such as `killall`. This needs an administrator account, because only those may read the macOS log. On another one, `bloodseal run` says that it can't tell.
- macOS stops writing crash reports about an app after too many in a day. `bloodseal run` then says within a few seconds that the app crashed, with the signal, and that there is no report.
- Every build, and `bloodseal doctor`, say when the program can ask for the microphone, the camera, your contacts and the like, but the settings have no text that says why. macOS closes such an app when it asks, or refuses without asking anyone.

## 0.10.0

- `bloodseal init` reads which files your code looks for in the app's `Resources` folder, such as `"../Resources/fonts"`, finds them in your project and writes the `resources` line. Without that line, such an app is built but can't find its fonts, and may close as soon as it opens.
- `bloodseal doctor` and every build say when the code names a file that won't be in the app's `Resources` folder.
- `bloodseal install` no longer takes a dead link, or a file that can't be run, for another command of the same name.
- A program that lists one of your Mac's library folders twice no longer keeps the second one.
- A build stops when a resource is the folder apps are built in, also when its name has other capitals.

## 0.9.0

- `command = "lamp"` lets people start your app from the terminal. `bloodseal install` and the Homebrew cask link the command for them. It starts the program in a way that keeps its id and resources, which a plain link to the program loses. See [docs/config.md](docs/config.md#terminal-command).

## 0.8.0

- `bundle_libraries = true` copies the libraries your program loads into the app, along with the ones they load, and points the program at the copies. An app that uses a library from Homebrew then opens on Macs without it. See [docs/config.md](docs/config.md#libraries).
- The warnings about a library or a newer macOS now name the library that causes them.

## 0.7.0

- An app that names no Blood release but has packages is built with the release those packages are for. bloodseal reads it from `package.lock`, and Blood downloads it when it isn't on your Mac.
- `bloodseal init` makes the app's id from your GitHub name, such as `io.github.ann.lamp`, when the app was cloned from GitHub. You no longer have to replace a made-up one.

## 0.6.0

- `bloodseal certificate` makes a certificate of your own and adds it to your keychain. With `sign_with`, macOS on your Mac then keeps the app's permissions from build to build. See [docs/signing.md](docs/signing.md#making-your-own-certificate).
- `bloodseal doctor` says when an app asks for permissions that macOS will forget with every new build.
- `bloodseal install` builds the app and puts it in your Applications folder, or in another folder with `--to`. It replaces an earlier version of the same app, once that is closed.
- `bloodseal zip` packs the app in a `.zip`, with a checksum. It makes the same checks as `bloodseal dmg`.
- `build = "git"` numbers each build after the commits in your repository.
- `before_build = ["../scripts/deps.sh"]` runs a script before each build, for apps that get packages or build a C library first. See [docs/config.md](docs/config.md#before-each-build).
- `icon` and `resources` can lead to anywhere in the app's workspace, such as `icon = "../../assets/icon.png"`.
- `bloodseal init` finds an icon in more places, up to the workspace's folder, and passes over anything that can't be an app icon.
- On APFS disks, which Macs use, a new build now takes the old one's place in a single step. Stopping bloodseal at any moment leaves a whole app behind.

Fixed:

- An app with packages builds on a machine that doesn't have them yet, such as GitHub's or a fresh clone. bloodseal runs `blood pkg fetch` first.
- When `package.blood` names no Blood release, the GitHub Action, `bloodseal github` and `bloodseal doctor` read it from `package.lock`.
- An old app with locked files in it is replaced with nothing left behind. When the app itself is locked in Finder, bloodseal says so before it builds.
- When only the capitals in `name` change, the app on disk gets the new spelling too.
- `bloodseal github` leaves the Homebrew cask out when the settings aren't enough for one, and says what is missing. So does `bloodseal doctor`.
- `--binary` refuses libraries and object files, which nobody could open.
- `bloodseal init --icon` looks for the picture in the folder you are in, then in the app's, and refuses one that can't be the app's icon.
- A resource called `AppIcon.icns`, in any capitals, gets a clear message.
- `bloodseal doctor --sign` gives advice for the signer you named.
- `bloodseal doctor` no longer calls it a problem when the app names another Blood release than yours. Blood switches to that release by itself, and doctor now says whether it is on this Mac already.
- When the build fails because the app's packages belong to another Blood release, bloodseal says which `toolchain` line to add.
- A `.dmg` is made even when something in macOS keeps its disk busy for a few seconds.

## 0.5.0

- `bloodseal github` writes the workflow that makes a GitHub release from each tag. It fits the app: its folder, its signing and its Homebrew settings.
- The GitHub Action also hands back the app's `version`.
- `mac_icon_shape = true` gives a full square PNG the shape of other Mac icons: rounded corners and a clear margin. A PNG with clear corners is left as it is. `bloodseal init` turns it on when the PNG it finds has no transparency.
- The disk that opens from the `.dmg` shows your app's icon.
- A file with an accented name, such as `Ünï.txt`, no longer breaks the app's signature inside the `.dmg`. The disk is now APFS, which keeps names as they were signed.

Fixed:

- The GitHub Action no longer fails a good build when its `sign` input differs from `sign_with`. `bloodseal doctor` has `--sign` for this too.
- The GitHub Action finds the Blood version in a `package.blood` on one line or indented with tabs, and in the `workspace.blood` around it.
- `bloodseal run` returns when the app quits, even if something the app started is still running. After Ctrl-C it no longer keeps looking for an app it can't tell from other copies.
- Resources, icons and programs that are locked in Finder no longer break the build.
- The next build removes what a stopped one left in `dist`. It keeps a folder that holds your last good app.
- A cask works when `homepage` ends in `.git`.
- bloodseal won't build into the Applications folder of another disk.
- Clearer messages when Blood is missing, when Apple's command line tools don't work, and when a `.dmg` can't be made. `doctor` says when this Mac is too old for the app.

## 0.4.0

- `bloodseal run` builds the app and opens it the way Finder does, with its output in your terminal. Ctrl-C stops it.
- `bloodseal cask` writes the file that lets people install the app with Homebrew. The GitHub Action does it too, with `cask: true`. See [docs/homebrew.md](docs/homebrew.md).
- The `.dmg` opens as a small window with large icons: your app on the left, the Applications folder on the right.

## 0.3.0

- A GitHub Action that installs Blood and bloodseal, builds the `.dmg` and checks it. It can sign with a certificate from your repository's secrets. See [docs/github.md](docs/github.md).

## 0.2.0

Signing with a certificate, and more of what an app can say about itself.

- `sign_with` and `--sign` sign the app and the `.dmg` with a certificate from your keychain. Certificates from Apple turn the hardened runtime on. Tested with self-made certificates, not yet with a Developer ID.
- Programs, libraries and nested apps among the resources are signed too.
- `[entitlements]`, and the entitlements that go with the app's permissions.
- `url_schemes` for links and `[[documents]]` for the files an app opens.
- `[info]` for any other `Info.plist` key.
- `build_flags` for the Blood compiler, such as `--opt=z`.
- `dmg --no-build` and `doctor` notice when the settings, the icon or the resources changed since the app was built.
- Resources can't be links that lead out of the app or nowhere.
- `BLOOD_CPU` in your shell no longer reaches the compiler. With `native`, the app would have crashed on older Macs.
- Built with Blood 0.0.22.

## 0.1.0

First release.

- `init` writes a first `bloodseal.toml`.
- `build` makes a signed `.app` with an icon and `Info.plist`. The signature is ad hoc.
- `dmg` packs the app with an Applications shortcut and writes a SHA-256 file.
- `doctor` checks the project and the built app.
