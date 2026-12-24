# A first app, from an empty folder

This makes Lamp, a small window with a switch, and packs it as a `.dmg`. You need [Blood 0.0.22](https://github.com/anomalyco/blood) and bloodseal. Blood changes between releases, so with another one the code below may need changes.

## 1. Write the program

Make a project, and add the two packages that Blood's windows come from. The extra options allow those packages to call C code.

```sh
blood new lamp
cd lamp
blood pkg add ui --allow-ffi --allow-callback blood_ui_live_relayout_cb
blood pkg add ui.app --allow-ffi
```

Replace what is in `main.blood` with this:

```blood
/// A lamp you can switch on and off.
namespace lamp

@derive(Copy, Eq) pub enum Msg { Flip }
@derive(Copy) pub struct Lamp { on: bool = true }

fn draw(s: Lamp, mut v: ui.View<Msg>) {
    let room = v.style(ui.Style { bg: .Some(ui.Color.srgb(28, 28, 32, 1.0)) })
    let glow = if s.on { ui.Color.srgb(255, 208, 84, 1.0) } else { ui.Color.srgb(66, 66, 74, 1.0) }
    let bulb = v.style(ui.Style { corners: .Capsule, bg: .Some(glow) })
    v.col("room", ui.Box { style: room, w: .Fill, h: .Fill, gap: 16.0, align: .Center, justify: .Center }) { mut v =>
        v.rect("bulb", ui.Box { style: bulb, w: .Fixed { pt: 72.0 }, h: .Fixed { pt: 72.0 } })
        ui.kit.switch(mut v, "switch", "Lamp", s.on, Msg.Flip, .Dark)
    }
}

fn on(mut s: Lamp, move msg: Msg, mut _cmds: ui.Cmds<Msg>) { match move msg { Msg.Flip => s.on = !s.on } }

pub fn main() -> u8 { provide { ui.WindowHost } { ui.app.run("Lamp", 320.0, 200.0, Lamp {}, draw, on) } }
```

`blood check` should answer `ok: check`.

## 2. Make it an app

```sh
bloodseal icon      # draws an L on a color and saves it as icon.png
bloodseal init      # writes bloodseal.toml
bloodseal run       # builds dist/Lamp.app and opens it
```

You have your own picture? Save it as `icon.png` and leave out the first line. A square PNG of 1024 pixels works best.

Open `bloodseal.toml` and change the `id`. It is how macOS tells apps apart, and it can't change once people have the app. Use a domain you own, backwards: `com.yourname.lamp`. Without a domain, `io.github.yourname.lamp` is fine.

After a change, run `bloodseal run` again. [Running your app](run.md) has more about it.

## 3. Send it to someone

```sh
bloodseal doctor    # looks for problems
bloodseal dmg       # packs dist/lamp-0.1.0-arm64.dmg
```

Macs block the first open of an app that Apple hasn't checked. Tell people [how to open it](../README.md#what-people-see-when-they-open-it) when you send the `.dmg`.

## 4. Keep it in git

Everything in `dist` can be made again, so leave it out:

```sh
echo "dist/" >> .gitignore
git init
git add .
git commit -m "A lamp"
```

Once the project is on GitHub, [`bloodseal github`](github.md) has each new version packed there.
