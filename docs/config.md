# bloodseal.toml

`bloodseal.toml` sits next to `package.blood`. `bloodseal init` writes a first one. Only `name` and `id` are required, and a setting bloodseal doesn't know is an error, so a typo can't pass unnoticed.

```toml
name = "Lamp"
id = "com.yourname.lamp"
icon = "icon.png"
min_macos = "15.0"
category = "public.app-category.utilities"
resources = ["sounds", "welcome.txt"]

[permissions]
microphone = "Lamp listens for a clap to switch the light on."
```

## Settings

| Setting | Default | What it does |
| --- | --- | --- |
| `name` | required | The app's name in Finder, the Dock and the menu bar. No `/` or `:`. |
| `id` | required | The app's identifier: your domain backwards, then the app's name. macOS ties saved data and permissions to it, so keep it once people have the app. |
| `version` | from `package.blood` | The version people see. One to three numbers with dots. |
| `build` | same as `version` | The build number, for telling apart two builds of one version. |
| `icon` | none | A square PNG, 1024 by 1024 pixels, or a ready `.icns` file. 128 pixels is the smallest PNG accepted. |
| `min_macos` | `"15.0"` | The oldest macOS the app opens on. The program is compiled for it too. Blood's compiler needs macOS 15, and older versions are untested. |
| `entry` | from `package.blood` | The entry point to compile, such as `lamp.main`. |
| `category` | none | An [Apple category](https://developer.apple.com/documentation/bundleresources/information-property-list/lsapplicationcategorytype), such as `public.app-category.utilities`. |
| `copyright` | none | The line shown in Finder's Get Info. |
| `menu_bar_only` | `false` | `true` keeps the app out of the Dock. |
| `resources` | none | Files and folders to copy into the app's `Contents/Resources`. |

Paths are relative to the app's folder and can't leave it.

## Permissions

macOS ends an app that uses the microphone, camera and similar without saying why. Add a line for each one you use. The text appears in the box macOS shows when it asks.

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
