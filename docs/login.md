# Opening your app at login

`login` is a small Blood package for an "Open at login" switch. It asks macOS whether your app opens when its person logs in to the Mac, and switches that on and off. It needs macOS 13 or later. On an older Mac the app still starts, and the package answers `.Unavailable`.

Add it in the folder with your `package.blood`:

```sh
blood pkg add github:HarjjotSinghh/bloodseal@v0.30.0 --path login --allow-ffi
```

`--allow-ffi` lets the package call macOS itself, because Blood has no function of its own for this. The package uses no files, no network and no other programs.

| Function | What it does |
| --- | --- |
| `login.state()` | Says what macOS has for your app right now: `.On`, `.Off`, `.NeedsApproval` or `.Unavailable`. |
| `login.turn_on()` | Has macOS open the app at login. Gives `.On`, or `.NeedsApproval` if the person has to allow it in System Settings first. |
| `login.turn_off()` | Stops that. Does nothing if it is off already. |
| `login.open_settings()` | Opens the Login Items page of System Settings. |

The last three fail with a `login.Problem` when it doesn't work. Its `message` has the reason macOS gave, in words you can show.

Provide `login.Mac` in `main`, beside `std.sys.Host`.

## Ask first

Leave it off until the person switches it on. Don't call `turn_on` when your app starts, even the first time.

macOS shows a notification when an app adds itself, and lists the app in System Settings, under General, on the page called Login Items or, on newer versions, Login Items & Extensions. People can switch it off there without your app hearing about it. So don't save the answer in your own settings. Call `login.state()` each time you show the switch.

## An app with a window

The second switch shows what macOS says. While the window is open, it asks again every second, so the switch also moves when someone changes it in System Settings.

```blood
/// A lamp you can switch on and off, with a switch that has the Mac open it at login.
namespace lamp

@derive(Copy, Eq) pub enum Msg { Flip, FlipLogin, OpenSettings }
pub struct Lamp { on: bool = true, at_login: login.State = .Off, trouble: str = "" }

fn draw(s: Lamp, mut v: ui.View<Msg>) {
    let room = v.style(ui.Style { bg: .Some(ui.Color.srgb(28, 28, 32, 1.0)) })
    let red = v.style(ui.Style { color: .Some(ui.Color.srgb(255, 120, 110, 1.0)) })
    v.col("room", ui.Box { style: room, w: .Fill, h: .Fill, gap: 16.0, align: .Center, justify: .Center }) { mut v =>
        ui.kit.switch(mut v, "switch", "Lamp", s.on, Msg.Flip, .Dark)
        if s.at_login != .Unavailable {
            ui.kit.switch(mut v, "login", "Open at login", s.at_login != .Off, Msg.FlipLogin, .Dark)
        }
        if s.at_login is .NeedsApproval {
            ui.kit.button(mut v, "allow", "Allow it in System Settings", ui.kit.ButtonStyle {}, .Dark, Msg.OpenSettings)
        }
        if s.trouble != "" { v.text("trouble", s.trouble, red) }
    }
}

fn on(mut s: Lamp, move msg: Msg, mut _cmds: ui.Cmds<Msg>) needs { login.Mac } {
    s.trouble = ""
    match move msg {
        Msg.Flip => s.on = !s.on
        Msg.FlipLogin => {
            if login.state() is .Off {
                let _ = login.turn_on() catch { e => { s.trouble = e.message; .Off } }
            } else {
                login.turn_off() catch { e => s.trouble = e.message }
            }
            s.at_login = login.state()
        }
        Msg.OpenSettings => login.open_settings() catch { e => s.trouble = e.message }
    }
}

pub fn main() -> u8 {
    provide { std.sys.Host, ui.WindowHost, login.Mac } { show() }
    0
}

fn show() needs { ui.WindowHost, login.Mac } {
    let window = ui.app.Runner.open<ui.app.Main, Msg>()
    defer window.close()
    // The loop below asks macOS this often, in milliseconds, while nobody touches the window.
    window.set_idle_wait_ms(1000)
    let lamp = Lamp { at_login: login.state() }
    while window.next(
        mut lamp
        |_s: Lamp, mut shell: ui.app.Shell<ui.app.Main, Msg>| { shell.window(ui.app.MAIN, "Lamp", 360.0, 240.0) }
        |_id: ui.app.Main, s: Lamp, mut v: ui.View<Msg>| { draw(s, mut v) }
        |mut s: Lamp, move msg: Msg, mut cmds: ui.Cmds<Msg>| { on(mut s, move msg, mut cmds) }
    ) {
        let now = login.state()
        if now != lamp.at_login {
            lamp.at_login = now
            window.invalidate(ui.app.MAIN)
        }
    }
}
```

If the person has to allow the app first, the switch is on and a button opens the right page. Where the app can't open at login, the switch isn't there.

In an app that lives in the menu bar, call `login.state()` each time the menu opens.

## Trying it

`blood run` starts the program without an app around it, so `state` gives `.Unavailable`. Use `bloodseal run`.

This changes the login items of your own Mac. Switch it off in the app before you delete a test build.

`state` also gives `.Unavailable` when the program inside the app is started through a link in another folder.

## Updates, moves and signatures

Ask people to keep the app in Applications. An app on a disk image is gone once the image is ejected, and people clean out Downloads.

macOS keeps the setting for the app's id. We tried this on macOS 26 with an app that has an ad hoc signature, which is what bloodseal makes without a certificate:

- `state` stayed `.On` after a new build replaced the app, and after the app moved to another folder.
- Two copies of the app with the same id share one setting. Switching it off in one switches it off in the other.

We did not log out to see what macOS opens after an update or a move. An ad hoc signature changes with every build and names nobody, so macOS could still drop the app from the list. If that happens, the switch shows it, and the person can switch it on again. A [certificate](../README.md#signing) gives every version the same signer.
