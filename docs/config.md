# bloodseal.toml

`bloodseal.toml` sits next to `package.blood`. `bloodseal init` writes a first one, in a folder whose `package.blood` has an `entry`. In a project of several packages, it tells you which folders those are. Only `name` and `id` are required, and a setting bloodseal doesn't know is an error, so a typo can't pass unnoticed.

```toml
name = "Lamp"
id = "com.yourname.lamp"
icon = "icon.png"
mac_icon_shape = true
min_macos = "15.0"
category = "public.app-category.utilities"
resources = ["sounds", "welcome.txt"]

[permissions]
microphone = "Lamp listens for a clap to switch the light on."
```

## Settings

| Setting | Default | What it does |
| --- | --- | --- |
| `name` | required | The app's name in Finder, the Dock and the menu bar. No `/` or `:`. `bloodseal init` makes it from the package's name, without an ending such as `.cli` or `.app`. A package called only `app` or `cli` gets the name of your GitHub repository, also without such an ending, or else of the project's folder. |
| `id` | required | The app's identifier: your domain backwards, then the app's name. macOS ties saved data and permissions to it, so keep it once people have the app. `bloodseal init` uses `io.github.you.lamp` when the app was cloned from your GitHub account, and otherwise fills in `com.example.lamp` for you to replace. Without a domain, `io.github.yourname.lamp` is fine. |
| `kind` | `"app"` | `"tool"` for a program people run in the terminal. See [below](#command-line-tools). |
| `version` | from `package.blood` | The version people see. One to three numbers with dots. `bloodseal init` writes `0.1.0` here when `package.blood` has none. |
| `build` | same as `version` | The build number, for telling apart two builds of one version. `"git"` counts the commits in your repository. |
| `icon` | none | A square PNG, 1024 by 1024 pixels, or a ready `.icns` file. 128 pixels is the smallest PNG accepted. `bloodseal icon` draws a simple one, saves it as `icon.png` and fills in this setting and the next. |
| `mac_icon_shape` | `false` | `true` gives a full square PNG the shape of other Mac icons: rounded corners and a clear margin. A PNG with clear corners is left as it is. An `.icns` file with this setting is an error. `bloodseal init` turns it on when the PNG it finds has no transparency. |
| `min_macos` | `"15.0"` | The oldest macOS the app opens on. The program is compiled for it too. Blood's compiler needs macOS 15, and older versions are untested. |
| `entry` | from `package.blood` | The entry point to compile, such as `lamp.main`. |
| `category` | none | An [Apple category](https://developer.apple.com/documentation/bundleresources/information-property-list/lsapplicationcategorytype), such as `public.app-category.utilities`. |
| `copyright` | none | The line shown in Finder's Get Info. |
| `menu_bar_only` | `false` | `true` keeps the app out of the Dock. |
| `resources` | none | Files and folders to copy into the app's `Contents/Resources`. |
| `bundle_libraries` | `false` | `true` copies the libraries the program loads into the app, unless they come with macOS. See [below](#libraries). |
| `licenses` | `true` | Puts a file with the licenses of the packages and libraries in the program into the app. `false` leaves it out. See [below](#licenses-of-others). |
| `open_help` | `true` | Puts a text file in the `.dmg` that says how to open an app Apple hasn't checked. `false` leaves it out. An app signed with a Developer ID never gets it, because you can have Apple check that one: see [signing.md](signing.md). |
| `command` | none | What to type in the terminal to start the app, such as `"lamp"`. See [below](#terminal-command). |
| `url_schemes` | none | Links that open the app: `["lamp"]` for `lamp://...`. |
| `sign_with` | none | The certificate to sign with: its name, part of its name, or its fingerprint. `--sign` on the command line wins. See [signing.md](signing.md). |
| `build_flags` | none | More flags for `blood build --release`, such as `["--opt=z", "--lto=full"]` for a smaller program. Takes `--opt=`, `--lto=`, `--pgo=`, `--symbols` and `--frozen`. |
| `before_build` | none | A program to run before each build, then its words, such as `["../scripts/deps.sh"]`. See [below](#before-each-build). |
| `homepage` | none | The app's web page. Only the files for Homebrew use this and the next two. See [homebrew.md](homebrew.md). |
| `about` | none | What the app or tool does, in 80 characters or fewer. |
| `downloads` | GitHub releases of `homepage` | The address of the folder people download the `.dmg` or `.tar.gz` from. `{version}` stands for the version. |

`bloodseal init` fills in `resources` when your code names what it wants, as in `"$here/../Resources/fonts"`, and the project has a file or folder of that name, either loose or in `assets` or `resources`. When the code builds the name while it runs, or puts the path together from pieces, as in `join(up, "Resources", "fonts")`, bloodseal can't know it. `doctor` and the build tell you about files your code names that the app won't have. That is a note, and never stops a build.

Paths start from the app's folder. In a workspace they can lead to anywhere in it, so `icon = "../../assets/icon.png"` works; without a `workspace.blood` they can't leave the app's folder. Links count as what they lead to. A link inside a resource folder may only point to something else in that folder. Programs, libraries and nested apps among the resources are signed along with the app.

In TOML, a plain setting has to come before the first `[table]`. A setting that ended up under a table by mistake is an error.

## Before each build

Some apps have a script that must run before `blood build`: it gets packages, builds a C library or draws the icon. Name it, and bloodseal runs it each time it builds, on GitHub too:

```toml
before_build = ["../scripts/deps.sh"]
```

The list holds a program and the words it gets. There is no shell in between, so `&&` and `*` have no meaning; put them in a script. A path starts from the app's folder, and the program runs there. A name without a `/` is looked up on the `PATH`. `BLOOD` holds the compiler that bloodseal uses, and `MACOSX_DEPLOYMENT_TARGET` holds `min_macos`.

It runs before every build, so let it leave at once when there is nothing to do. When it fails, the build stops. `--binary` and `--no-build` skip it.

## Libraries

A program that links to a library from Homebrew, or to one you built yourself, won't open on a Mac without that library. This copies it into the app:

```toml
bundle_libraries = true
```

bloodseal looks at what the program links to and copies each library that isn't part of macOS into `Contents/Frameworks`, together with the libraries those link to. The program in the app then loads the copies, and everything gets the app's signature. The originals stay as they are.

Without this setting, builds and `bloodseal doctor` only tell you when a program in `resources` needs libraries that other Macs won't have.

Some things to know:

- Homebrew's libraries are built for the macOS you have now. If that is newer than `min_macos`, bloodseal won't pack the app. Raise `min_macos`, or build the library yourself for the older macOS.
- A library that the program opens while it runs, with `dlopen`, can't be seen from outside. Add it to `resources` and open it from there. Some of Homebrew's do this too: its SDL 2 opens SDL 3.
- Programs and libraries in `resources` are covered too, such as an `ffmpeg` that your app starts. What they link to goes into the app, and the copies in the app load it from there. When something they need can't be copied, the build says so and leaves that program as it was. A library for a newer macOS than your app promises gets a note when only the resources need it, and stops `dmg` when the app's own program does. Nested apps, frameworks and plugins among the resources bring their own libraries, so bloodseal doesn't look into those.
- A library has to be for every processor the program is for. The build stops when one isn't.
- `--no-build` packs the copies from the last build. After you change a library, build again.
- The app gets the licenses of libraries from Homebrew, [as below](#licenses-of-others). For a library from elsewhere, add the text to `resources`. Some licenses, such as the LGPL, also ask you to offer the library's source.

Frameworks, the folders whose names end in `.framework`, are copied too, such as SDL3's. The app gets the version your program links to, without the headers. bloodseal signs the programs inside a framework, but doesn't check what they need. Homebrew's Python can't be copied this way, because parts of it are links to other folders on your Mac.

## Licenses of others

Your program contains more than your own code: Blood's own library, and each package from `package.lock` that isn't only for tests. Most of their licenses ask for a copy of the text wherever the program goes. bloodseal collects them in one file, `THIRD-PARTY-LICENSES.txt`. An app has it in `Contents/Resources`, where your code can open it to show it to people. A tool's archive has it next to the program, and the Homebrew formula installs it.

- For a package, bloodseal takes the files with names such as `LICENSE`, `COPYING` and `NOTICE`, and what is in a folder named `LICENSES`, from its repository at the commit you use. It reads them from the copy that Blood keeps on your Mac. Git downloads the ones that copy doesn't have yet, and the build says so. It gives up on a server that stays silent for 20 seconds.
- For Blood's own library, it takes those that lie beside the compiler.
- For a library copied from Homebrew, it takes those in Homebrew's folder for it. It can't tell where any other library is from, so a build says nothing about those.

A build says which licenses it can't find, and goes on. A package counts as having one when the file is in the package's folder or in a folder around it. A license that is only mentioned in a README or at the top of a source file isn't found, and neither is one for things you copied into your own code. For full control, write a `THIRD-PARTY-LICENSES.txt` yourself and name it in `resources`: an app then gets yours. `licenses = false` leaves the file out.

This saves you the collecting. Whether you may use a package, and what else its license asks for, is still for you to check.

## Command-line tools

```toml
name = "Line Count"
id = "com.yourname.count"
kind = "tool"
command = "count"
```

With `kind = "tool"`, a build makes one signed program with no app around it, here `dist/count`. `command` is what people type to run it. Without that setting it's the name in lowercase with dashes, `line-count`. The `id` goes into the signature.

These settings work for tools too: `name`, `id`, `version`, `min_macos`, `entry`, `command`, `sign_with`, `build_flags`, `before_build`, `licenses`, `homepage`, `about` and `downloads`. The others describe an app, and bloodseal stops when it finds one of them.

- `bloodseal install` puts a copy of the tool in the first folder on your PATH that you can write to, out of `/usr/local/bin`, `~/.local/bin` and `~/bin`. `--to` names another folder. It replaces an earlier version of the same tool, and never another program. `bloodseal uninstall` moves that copy to the Trash.
- `bloodseal tar` packs the tool, your `LICENSE` file and the [licenses of others](#licenses-of-others) as `dist/count-macos-arm64.tar.gz`. There is no version in that name, so a link to your newest release on GitHub stays the same. It stops when the tool needs libraries that other Macs don't have, because a tool can't bring any along.
- The formula it can write for Homebrew is described in [homebrew.md](homebrew.md#command-line-tools).

macOS blocks a tool that was downloaded in a browser and that Apple hasn't checked. Homebrew and `curl` don't set the mark it goes by. Others can take the mark away with `xattr -d com.apple.quarantine count`.

## Terminal command

This part is about apps. Some are useful in the terminal too, to open a file or to print something:

```toml
command = "lamp"
```

The app then holds a small script, `Contents/Resources/bin/lamp`, that starts its program and hands it the words that came after `lamp`. A link to the script works as well. A link to the program itself is no good: macOS then takes the program for one outside any app, and it can't find its id or its resources.

How people get the command:

- `bloodseal install` makes a link in the first folder on your PATH that you can write to, out of `/usr/local/bin`, `~/.local/bin` and `~/bin`. When there is none, it prints the line that makes the link with `sudo`. It leaves another command with the same name alone. When you give the command another name, the next `bloodseal install` takes the old link away. `bloodseal uninstall` takes away every link to the app's command in those three folders.
- The cask from `bloodseal cask` has Homebrew make the link, and remove it with the app.
- From a `.dmg` there is no link. Tell people to run this once:

  ```sh
  sudo mkdir -p /usr/local/bin
  sudo ln -s /Applications/Lamp.app/Contents/Resources/bin/lamp /usr/local/bin/lamp
  ```

When the app is started this way, macOS asks its permission questions for the terminal and not for your app.

## Permissions

macOS ends an app that uses the microphone, camera and similar without saying why. Add a line for each one you use. The text appears in the box macOS shows when it asks.

After a build, bloodseal looks in the program for the parts of macOS that ask, such as `AVAudioRecorder`, and tells you which line is missing. It is a note and never stops a build, because a package can bring code your app doesn't use. It knows the usual ways to ask for the ones in the table, except the three folders and the local network, so no note doesn't prove that nothing is missing.

| Name | Info.plist key |
| --- | --- |
| `audio_capture` | `NSAudioCaptureUsageDescription` |
| `apple_events` | `NSAppleEventsUsageDescription` |
| `bluetooth` | `NSBluetoothAlwaysUsageDescription` |
| `calendars` | `NSCalendarsFullAccessUsageDescription` |
| `camera` | `NSCameraUsageDescription` |
| `contacts` | `NSContactsUsageDescription` |
| `desktop_folder` | `NSDesktopFolderUsageDescription` |
| `documents_folder` | `NSDocumentsFolderUsageDescription` |
| `downloads_folder` | `NSDownloadsFolderUsageDescription` |
| `local_network` | `NSLocalNetworkUsageDescription` |
| `location` | `NSLocationUsageDescription` |
| `microphone` | `NSMicrophoneUsageDescription` |
| `photos` | `NSPhotoLibraryUsageDescription` |
| `reminders` | `NSRemindersFullAccessUsageDescription` |
| `speech` | `NSSpeechRecognitionUsageDescription` |

For anything else, write the full key: `NSHomeKitUsageDescription = "..."`.

When the app is signed with a certificate, macOS also wants an entitlement for some of these. bloodseal adds it for the microphone, camera, location, contacts, calendars, reminders, photos and Apple events.

## Other languages

macOS shows some of an app's texts itself: its name, the copyright line, and why it needs a permission. Give each language a table with its code, and macOS picks the right one for each person:

```toml
[translations.de]
name = "Lampe"
copyright = "© 2026 Ada Muster"
microphone = "Lampe hört auf ein Klatschen, um das Licht einzuschalten."

[translations.pt-BR]
microphone = "O Lamp espera uma palma para acender a luz."
```

- `name` is what Finder, the Dock and the menu bar show. The file itself is still called `Lamp.app`.
- Permissions have the same names as in `[permissions]`. Only what the app has in its own language can be translated.
- What you leave out stays in the app's own language. People who speak none of the languages get that one too.
- A folder such as `de.lproj` among your `resources` stays. It can't hold an `InfoPlist.strings` for a language that has a table here, or for the app's own: that file is made from the settings.
- In a `.dmg`, "How to open.txt" is in English and calls the app by its own name.
- The app's own language is English. If yours is another one, say so with `CFBundleDevelopmentRegion = "de"` under `[info]`.
- macOS now counts the app as one that speaks these languages, so its own parts of your windows, such as the box for opening a file, use them too. The texts in your code stay as they are.

## Files the app opens

One `[[documents]]` block for each kind of file:

```toml
[[documents]]
name = "Lamp scene"
extensions = ["lamp"]
own_type = "com.yourname.lamp.scene"
icon = "assets/scene.png"
edits = true
default = true

[[documents]]
name = "Text"
types = ["public.plain-text"]
```

| Setting | Default | What it does |
| --- | --- | --- |
| `name` | required | What Finder calls this kind of file. |
| `extensions` | none | File extensions, without the dot. |
| `types` | none | Apple's [type identifiers](https://developer.apple.com/documentation/uniformtypeidentifiers/system-declared-uniform-type-identifiers). They cover every extension of a type. |
| `own_type` | none | A name for a type of your own. See below. |
| `based_on` | none | What files of your own type are as well, such as `public.json` or `public.plain-text`. |
| `icon` | none | A picture for these files, from the app's folder: a square PNG, best at 1024 by 1024, or an `.icns` file. Without an `own_type`, Finder shows it only while your app is the one that opens these files. |
| `edits` | `false` | `true` when the app changes these files, `false` when it only shows them. |
| `default` | `false` | `true` for files that belong to your app, so it opens them unless the person chose otherwise. |

Each needs `extensions` or `types`. When a block has both, macOS goes by `types`. Your program still has to handle the file macOS hands it.

### A kind of file that only your app makes

Give it an `own_type`: your app's id and a word for the file. Finder then calls these files by the `name` you chose, and other apps can recognise them by the type.

- With `based_on`, other apps can treat the files as something they know. A scene that is JSON inside can say `based_on = ["public.json"]`, and text editors can open it. bloodseal adds `public.data` itself, because macOS ignores a type without it. `bloodseal doctor` tells you when macOS doesn't know a name in the list.
- An extension can't have a dot in it, such as `tar.gz`: macOS looks only at what follows the last dot. It can also belong to only one of your types.
- Keep the name once people have files of that type. Other apps may refer to it.
- Leave `own_type` out for files that others make too. macOS has types for most of those, such as `public.json` and `com.adobe.pdf`, and goes by its own whatever your app says. Name them in `types`. `bloodseal doctor` tells you when an extension is one of these.
- Without an `icon`, macOS draws a sheet of paper with your app's icon and the extension on it. A picture of your own is shown exactly as it is, so leave see-through space around it.
- macOS learns all this when it first sees the app, for example when someone copies it to Applications.

## Other Info.plist keys

`[info]` takes any key that has no setting above, with text, numbers, true or false, lists and tables:

```toml
[info]
LSAppNapIsDisabled = true
CFBundleLocalizations = ["en", "de"]

[info.LSEnvironment]
LAMP_MODE = "app"
```

A key here also replaces three that bloodseal writes on its own: `CFBundleDevelopmentRegion` (`en`), `NSHighResolutionCapable` (`true`), and `LSHasLocalizedDisplayName` (`true` when `[translations]` has a name). The `BloodsealMadeFrom` key in a finished app is a fingerprint of its settings, icons and resources. `dmg --no-build` and `doctor` use it to notice changes.

## Entitlements

`[entitlements]` takes what the app's signature should allow. Put the names in quotes, because they have dots in them:

```toml
[entitlements]
"com.apple.security.cs.allow-jit" = true
```

An entry here wins over one that comes from a permission. Only names that start with `com.apple.security.` are accepted. The others need a provisioning profile, which bloodseal can't add, and macOS ends an app that claims one without it.
