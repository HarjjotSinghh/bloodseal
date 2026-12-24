# Telling people about a new version

Someone who has version 1 of your app doesn't hear about version 2 unless the app says so. `updates` is a small Blood package that asks GitHub whether there is a newer release. It downloads and installs nothing: your app shows what it found, and people get the new version from its page.

Add it in the folder with your `package.blood`:

```sh
blood pkg add github:HarjjotSinghh/bloodseal@v0.25.0 --path updates --caps Clock,Env,Fs,Process
```

`--caps` lists what the package may use. Blood refuses to compile a package that uses more than you allowed.

| Function | What it gives |
| --- | --- |
| `updates.newer_daily("you/lamp", have, "com.example.lamp")` | The newer release, or `.None`. Asks GitHub at most once a day and remembers the answer until then. The last part is your app's id. |
| `updates.newer("you/lamp", have)` | The same, but asks GitHub each time. Good for a "Check for updates" button. |
| `updates.own_version()` | The version of the app that is running, from its `Info.plist`. `.None` outside an `.app`, such as in a command-line tool or under `blood run`. |

`have` is the version the person has, such as `"1.2.0"`. A release has a `version`, the address of its `page`, and `notes`, which is what you wrote about it on GitHub.

## A command-line tool

A tool has no `Info.plist`, so it passes its own version. Change it together with the one in `package.blood`.

```blood
/// A command-line tool that says when there is a newer one.
namespace hail

const VERSION: str = "1.0.0"

pub fn main() -> u8 {
    provide { std.sys.Host } {
        std.sys.Stdio.write_out("Hello!\n") catch { e => {
            std.sys.Stdio.eprintln("could not print: ${e.kind}")
            return 1
        } }
        // Offline, or GitHub said no: the tool works all the same.
        let news = updates.newer_daily("you/hail", VERSION, "com.example.hail") ?? .None
        if news is .Some(release) { std.sys.Stdio.eprintln("hail ${release.version} is out: ${release.page}") }
        0
    }
}
```

`?? .None` ignores a failure. The message goes to the error output, so it stays out of what people pipe into another program.

## An app with a window

This one shows a button while there is a newer version. The button opens the release page in the browser.

```blood
/// A lamp you can switch on and off, which says when there is a newer one.
namespace lamp

@derive(Copy, Eq) pub enum Msg { Flip, OpenPage }
pub struct Lamp { on: bool = true, news: Option<updates.Release> = .None }

fn draw(s: Lamp, mut v: ui.View<Msg>) {
    let room = v.style(ui.Style { bg: .Some(ui.Color.srgb(28, 28, 32, 1.0)) })
    v.col("room", ui.Box { style: room, w: .Fill, h: .Fill, gap: 16.0, align: .Center, justify: .Center }) { mut v =>
        ui.kit.switch(mut v, "switch", "Lamp", s.on, Msg.Flip, .Dark)
        if s.news is .Some(release) {
            ui.kit.button(mut v, "news", "Lamp ${release.version} is out", ui.kit.ButtonStyle {}, .Dark, Msg.OpenPage)
        }
    }
}

fn on(mut s: Lamp, move msg: Msg, mut _cmds: ui.Cmds<Msg>) needs { std.sys.Process } {
    match move msg {
        Msg.Flip => s.on = !s.on
        Msg.OpenPage => {
            if s.news is .Some(release) {
                let open = std.sys.command("/usr/bin/open")
                open.args = [release.page.clone()]
                let _: Option<std.sys.Output> = try std.sys.Process.run_status(open)
            }
        }
    }
}

/// The newer release, if GitHub was reached and there is one.
fn look() -> Option<updates.Release> needs { std.sys.Clock, std.sys.Env, std.sys.Fs, std.sys.Process } {
    let have = updates.own_version()?
    updates.newer_daily("you/lamp", have, "com.example.lamp") ?? .None
}

pub fn main() -> u8 {
    // The question to GitHub runs beside the window, so the window opens at once.
    // Only Env.Snapshot, which reads a copy of the environment, may be used there.
    provide { std.sys.Host, std.tasks.PoolTasks } { provide { std.sys.Env.Snapshot } {
        let news = std.sync.Channel.new<updates.Release>(1)
        scope {
            let asking = fork { if look() is .Some(release) { let _ = news.try_send(release.clone()) } }
            provide { ui.WindowHost } { show(news) }
            std.tasks.Task.join_ok(move asking)
        }
        std.sync.Channel.release(move news)
        0
    } }
}

fn show(news: std.sync.Channel<updates.Release>) needs { std.sys.Process, ui.WindowHost } {
    let window = ui.app.Runner.open<ui.app.Main, Msg>()
    defer window.close()
    // The loop below looks for news this often, in milliseconds, while nobody touches the window.
    window.set_idle_wait_ms(500)
    let lamp = Lamp {}
    while window.next(
        mut lamp
        |_s: Lamp, mut shell: ui.app.Shell<ui.app.Main, Msg>| { shell.window(ui.app.MAIN, "Lamp", 320.0, 200.0) }
        |_id: ui.app.Main, s: Lamp, mut v: ui.View<Msg>| { draw(s, mut v) }
        |mut s: Lamp, move msg: Msg, mut cmds: ui.Cmds<Msg>| { on(mut s, move msg, mut cmds) }
    ) {
        if news.try_recv() is .Ok(release) {
            lamp.news = .Some(release.clone())
            window.invalidate(ui.app.MAIN)
        }
    }
}
```

`ui.app.run` has no way to hand a running window something from outside, so this uses the loop from the same package. If someone closes the window while GitHub is still being asked, the app quits when the answer is there or the time is up.

`blood run` starts the program without an app around it, so `own_version` gives `.None` and nothing is asked. To try it, use `bloodseal run`.

## Which releases count

The package looks at the release GitHub marks as "Latest". Its tag has to be the version, with or without a `v`: `v1.2.0` or `1.2.0`. Versions are compared as numbers, so 1.10.0 is newer than 1.9.0. Drafts, pre-releases, older versions, the same version and tags of any other form count as nothing newer.

The repository has to be public. The releases that [`bloodseal github`](github.md) sets up work as they are.

## When it can't find out

Without a network, at GitHub's limit of requests, or for a repository without releases, `newer` and `newer_daily` fail with an `updates.Problem`. Its `message` says what went wrong, in words you can show. Each request ends after six seconds at most, and an answer over 1 MB is refused.

GitHub answers 60 of these requests an hour for one network address. An office full of people can reach that with `newer`, and rarely will with `newer_daily`.

## What is sent

The package runs the Mac's own `/usr/bin/curl` for one request to `https://api.github.com/repos/you/lamp/releases/latest`. The request carries the name of your repository and calls itself `updates`. It has no version, id, account or cookie in it. As with any web page, GitHub sees the network address it comes from. Tell people about this if your app promises to stay offline.

`newer_daily` keeps the time and the answer in `~/Library/Caches/<id>/updates.json`. A request that failed counts for the day too, so someone offline waits for it once. If the file can't be written, `newer_daily` fails without asking, because it would otherwise ask at every start. Deleting the file makes it ask again. Until a request succeeds, it goes on offering the last release it heard about, even one you have since deleted.
