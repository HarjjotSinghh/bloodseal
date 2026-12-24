#!/usr/bin/env python3
"""Runs bloodseal the way people do, on real files, with the Mac's own tools.

usage: tests/e2e.py path/to/bloodseal [case ...]

Each case gets its own folder and they run side by side. Set BLOOD to the compiler.
"""
import base64, hashlib, io, json, os, plistlib, re, shutil, signal, socket, ssl, stat, struct, subprocess, sys, tarfile, tempfile, threading, time, traceback, unicodedata, zipfile, zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

SEAL = str(Path(sys.argv[1]).resolve())
BLOOD = os.environ.get("BLOOD") or shutil.which("blood") or ""
if "/" in BLOOD:
    BLOOD = str(Path(BLOOD).resolve())
ENV = {**os.environ, "BLOOD": BLOOD}
# The file in a .dmg that says how to open the app.
HELP = "How to open.txt"
LSREGISTER = "/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"
CERTIFICATE = Path(__file__).resolve().parent.parent / "scripts/test-certificate.sh"


def png(path, width, height, damaged=False, clear=0):
    """A plain picture. The outer `clear` pixels on each side are see-through."""
    edge = b"\0" + bytes(4 * width)
    row = b"\0" + bytes(4 * clear) + b"\x40\x20\x80\xff" * (width - 2 * clear) + bytes(4 * clear)
    rows = edge * clear + row * (height - 2 * clear) + edge * clear
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    pixels = b"not a picture" if damaged else zlib.compress(rows)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)) + chunk(b"IDAT", pixels) + chunk(b"IEND", b""))


def run(*args, code=0, env=ENV, cwd=None):
    done = subprocess.run([str(a) for a in args], capture_output=True, text=True, env=env, cwd=cwd, timeout=240)
    said = done.stdout + done.stderr
    assert done.returncode == code, f"{args[0]} {args[1:]} exited {done.returncode}, not {code}:\n{said}"
    return said


def close_disk(at):
    # Something in macOS may still be looking at the disk, and then even -force says it is busy.
    for _ in range(10):
        if subprocess.run(["/usr/bin/hdiutil", "detach", "-force", str(at)], capture_output=True).returncode == 0:
            return
        time.sleep(1)
    run("/usr/bin/hdiutil", "detach", "-force", at)


# Cases run side by side, so those that open their app give it its own id.
def project(root, extra="", icon=(1024, 1024), name="Tiny Tool", app_id="com.test.tiny"):
    folder = root / "tiny app"
    (folder / "src").mkdir(parents=True)
    (folder / "package.blood").write_text('Package {\n    name: "tiny"\n    src: "src"\n    entry: "tiny.main"\n    version: "1.2.0"\n    toolchain: "0.0.22"\n}\n')
    (folder / "src/main.blood").write_text('namespace tiny\n\npub fn main() -> u8 {\n    provide { std.sys.Host } { std.sys.Stdio.eprintln("tiny runs") }\n    0\n}\n')
    if icon:
        png(folder / "icon.png", *icon)
    (folder / "bloodseal.toml").write_text(f'name = "{name}"\nid = "{app_id}"\n' + ('icon = "icon.png"\n' if icon else "") + extra)
    return folder


def c_program(to, minimum="14.0", *more):
    source = to.with_suffix(".c")
    source.write_text("int main(void) { return 0; }\n")
    run("/usr/bin/clang", f"-mmacosx-version-min={minimum}", source, *more, "-o", to)
    return to


READY = []


def ready_program():
    """A Mac program to package, so that most cases don't wait for the Blood compiler."""
    return READY[0]


@contextmanager
def hidden(path):
    """Moves `path` away for a moment, as if this were another Mac."""
    aside = path.with_name(path.name + ".away")
    path.rename(aside)
    try:
        yield
    finally:
        aside.rename(path)


def leftovers(folder):
    return [p.name for p in folder.glob(".bloodseal*")]


def signers(home, *names):
    """The environment in which certificates called `names` can sign."""
    for name in names:
        run(CERTIFICATE, home, name)
    return {**ENV, "HOME": str(home)}


def signature(path):
    return run("/usr/bin/codesign", "-d", "--verbose=4", path)


def entitlements(app):
    done = subprocess.run(["/usr/bin/codesign", "-d", "--entitlements", "-", "--xml", str(app)], capture_output=True, check=True)
    return plistlib.loads(done.stdout) if done.stdout else {}


def compiles_and_runs(root):
    folder = project(root, 'min_macos = "14.0"\n')
    run(SEAL, "build", folder)
    app = folder / "dist/Tiny Tool.app"
    assert "tiny runs" in run(app / "Contents/MacOS/tiny-tool")
    said = run("/usr/bin/vtool", "-show-build", app / "Contents/MacOS/tiny-tool")
    assert "minos 14.0" in said, said
    assert "No problems found" in run(SEAL, "doctor", folder)
    assert not leftovers(folder / "dist")

    # The same program runs with a certificate's signature and the hardened runtime.
    home = signers(root / "home", "Apple Development: bloodseal test")
    (root / "made").mkdir()
    shutil.copy(app / "Contents/MacOS/tiny-tool", root / "made/tiny")
    run(SEAL, "build", "--binary", root / "made/tiny", "--sign", "bloodseal test", "--out", root / "signed", folder, env=home)
    signed = root / "signed/Tiny Tool.app"
    assert "flags=0x10000(runtime)" in signature(signed)
    assert "tiny runs" in run(signed / "Contents/MacOS/tiny-tool")


def compiles_again(root):
    """The program of the last build is used again only while it is the right one."""
    folder = project(root, 'min_macos = "14.0"\n')
    program = folder / "dist/Tiny Tool.app/Contents/MacOS/tiny-tool"
    run(SEAL, "build", folder)
    first = program.read_bytes()
    run(SEAL, "build", folder)
    assert program.read_bytes() == first

    kept = [f for f in (folder / ".blood/bloodseal").rglob("tiny-tool") if f.is_file()]
    assert len(kept) == 1, kept
    kept[0].write_bytes(Path("/usr/bin/true").read_bytes())
    run(SEAL, "build", folder)
    assert "tiny runs" in run(program)

    source = folder / "src/main.blood"
    source.write_text(source.read_text().replace("tiny runs", "tiny walks"))
    (folder / "bloodseal.toml").write_text((folder / "bloodseal.toml").read_text().replace("14.0", "15.0"))
    run(SEAL, "build", folder)
    assert "tiny walks" in run(program)
    said = run("/usr/bin/vtool", "-show-build", program)
    assert "minos 15.0" in said, said

    # Two at once don't get in each other's way, and a file in the place of the folder is no problem.
    both = [subprocess.Popen([SEAL, "build", "--out", root / name, folder], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for name in ("one", "two")]
    for at, name in zip(both, ("one", "two")):
        said = at.communicate(timeout=300)[0]
        assert at.returncode == 0, said
        assert "tiny walks" in run(root / name / "Tiny Tool.app/Contents/MacOS/tiny-tool")
    shutil.rmtree(folder / ".blood/bloodseal")
    (folder / ".blood/bloodseal").write_text("in the way")
    run(SEAL, "build", folder)
    assert "tiny walks" in run(program)


def compile_error_keeps_last_app(root):
    folder = project(root)
    run(SEAL, "build", "--binary", ready_program(), folder)
    before = plistlib.loads((folder / "dist/Tiny Tool.app/Contents/Info.plist").read_bytes())
    (folder / "src/main.blood").write_text("namespace tiny\npub fn main() -> u8 { nonsense }\n")
    assert "did not build" in run(SEAL, "build", folder, code=1)
    assert plistlib.loads((folder / "dist/Tiny Tool.app/Contents/Info.plist").read_bytes()) == before
    assert not leftovers(folder / "dist")


def bundle_contents(root):
    folder = project(root, 'menu_bar_only = true\ncategory = "public.app-category.utilities"\nresources = ["data", "note.txt"]\n[permissions]\ncamera = "To <see> & be seen"\n')
    (folder / "data").mkdir()
    (folder / "data/one.txt").write_text("1")
    (folder / "note.txt").write_text("n")
    run(SEAL, "build", "--binary", ready_program(), folder)
    app = folder / "dist/Tiny Tool.app"
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    assert info["CFBundleName"] == "Tiny Tool" and info["CFBundleExecutable"] == "tiny-tool"
    assert info["CFBundleShortVersionString"] == "1.2.0" and info["LSUIElement"] is True
    assert info["NSCameraUsageDescription"] == "To <see> & be seen"
    assert (app / "Contents/Resources/data/one.txt").read_text() == "1"
    assert (app / "Contents/Resources/note.txt").exists()
    assert (app / "Contents/Resources/AppIcon.icns").read_bytes()[:4] == b"icns"
    assert (app / "Contents/Info.plist").stat().st_mode & 0o777 == 0o644
    assert (app / "Contents/MacOS/tiny-tool").stat().st_mode & 0o777 == 0o755
    run("/usr/bin/codesign", "--verify", "--deep", "--strict", app)


def links_documents_and_extras(root):
    folder = project(root, """url_schemes = ["tiny", "tiny-dev"]
[[documents]]
name = "Tiny note"
extensions = ["tiny"]
edits = true
default = true
[[documents]]
name = "Text"
types = ["public.plain-text"]
[info]
LSAppNapIsDisabled = true
CFBundleLocalizations = ["en", "de"]
Ratio = 1.5
[info.LSEnvironment]
MODE = "a <b> & c"
[entitlements]
"com.apple.security.network.client" = true
""")
    run(SEAL, "build", "--binary", ready_program(), folder)
    app = folder / "dist/Tiny Tool.app"
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    assert info["CFBundleURLTypes"] == [{"CFBundleURLName": "com.test.tiny", "CFBundleURLSchemes": ["tiny", "tiny-dev"]}]
    note, text = info["CFBundleDocumentTypes"]
    assert note == {"CFBundleTypeName": "Tiny note", "CFBundleTypeRole": "Editor", "LSHandlerRank": "Owner", "CFBundleTypeExtensions": ["tiny"]}
    assert text == {"CFBundleTypeName": "Text", "CFBundleTypeRole": "Viewer", "LSHandlerRank": "Alternate", "LSItemContentTypes": ["public.plain-text"]}
    assert info["LSAppNapIsDisabled"] is True and info["CFBundleLocalizations"] == ["en", "de"] and info["Ratio"] == 1.5
    assert info["LSEnvironment"] == {"MODE": "a <b> & c"}
    assert entitlements(app) == {"com.apple.security.network.client": True}
    run(app / "Contents/MacOS/tiny-tool")

    # Any setting that ends up in the app makes the built one out of date.
    settings = folder / "bloodseal.toml"
    settings.write_text(settings.read_text().replace("1.5", "2.5"))
    assert "settings, the icon" in run(SEAL, "dmg", "--no-build", folder, code=1)


def own_file_types(root):
    """The app's own kind of file has its name, its picture and its type, and macOS agrees."""
    folder = project(root, """[[documents]]
name = "Tiny sealed note"
extensions = ["tinysealednote"]
own_type = "com.test.tiny.sealed-note"
based_on = ["public.json"]
icon = "pictures/note.png"
default = true
[[documents]]
name = "Tiny list"
extensions = ["-tiny", "json", "pdf"]
own_type = "com.test.tiny.list"
icon = "pictures/note.png"
[[documents]]
name = "Tiny page"
extensions = ["tinypage"]
own_type = "com.test.tiny.page"
based_on = ["public.content", "com.test.tiny.List", "public.jsno"]
""")
    (folder / "pictures").mkdir()
    picture = folder / "pictures/note.png"
    assert "the icon pictures/note.png does not exist" in run(SEAL, "build", "--binary", ready_program(), folder, code=1)
    png(picture, 512, 512)
    said = run(SEAL, "doctor", folder)
    assert "the icon pictures/note.png is 512 pixels wide" in said, said
    assert 'use types = ["public.json"]' in said and "tinysealednote" not in said, said
    assert 'use types = ["com.adobe.pdf"]' in said and ".-tiny" not in said, said
    assert said.count("macOS doesn't know") == 1 and "macOS doesn't know public.jsno, which com.test.tiny.page" in said, said

    run(SEAL, "build", "--binary", ready_program(), folder)
    app = folder / "dist/Tiny Tool.app"
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    assert info["CFBundleDocumentTypes"][0]["LSItemContentTypes"] == ["com.test.tiny.sealed-note"]
    assert info["UTExportedTypeDeclarations"][0] == {
        "UTTypeIdentifier": "com.test.tiny.sealed-note", "UTTypeDescription": "Tiny sealed note", "UTTypeConformsTo": ["public.json", "public.data"],
        "UTTypeIconFile": "document-1.icns", "UTTypeTagSpecification": {"public.filename-extension": ["tinysealednote"]}}
    assert {p.name for p in (app / "Contents/Resources").glob("*.icns")} == {"AppIcon.icns", "document-1.icns"}

    note, page = root / "a.tinysealednote", root / "a.tinypage"
    note.write_text("{}")
    page.write_text("")
    ask = "ObjC.import('AppKit'); function run([f]) { return $.NSWorkspace.sharedWorkspace.typeOfFileError(f, null).js }"
    run(LSREGISTER, "-f", app)
    try:
        assert run("/usr/bin/osascript", "-l", "JavaScript", "-e", ask, note).strip() == "com.test.tiny.sealed-note"
        # macOS drops a type that is only public.content.
        assert run("/usr/bin/osascript", "-l", "JavaScript", "-e", ask, page).strip() == "com.test.tiny.page"
    finally:
        run(LSREGISTER, "-u", app)

    # A new picture makes the app out of date, and a resource can't take its place.
    png(picture, 1024, 1024)
    assert "settings, the icon" in run(SEAL, "dmg", "--no-build", folder, code=1)
    (folder / "Document-1.icns").write_bytes(b"icns")
    settings = folder / "bloodseal.toml"
    settings.write_text(settings.read_text().replace("[[documents]]", 'resources = ["Document-1.icns"]\n[[documents]]', 1))
    assert "has the name bloodseal gives the icon" in run(SEAL, "build", "--binary", ready_program(), folder, code=1)


def licenses(root):
    """What others wrote and the app contains comes with its licenses, from wherever they are kept."""
    folder = project(root)
    # A package from the middle of a repository, in the copy that Blood keeps.
    repo, line = root / "repo", "=" * 80
    (repo / "pkg/csv").mkdir(parents=True)
    (repo / "editors").mkdir()
    (repo / "LICENSE").write_bytes(b"Copyright 2026 Ren\xe9\r\nDo as you like.\r\n")
    (repo / "pkg/csv/NOTICE").write_text("Counts commas.\n")
    (repo / "pkg/csv/license.blood").write_text("not a license")
    (repo / "editors/LICENSE").write_text("Not in the program.\n")
    (repo / "COPYING").symlink_to("LICENSE")
    git = ["/usr/bin/git", "-c", "user.name=Test", "-c", "user.email=test@example.test", "-c", "commit.gpgsign=false"]
    run(*git, "init", "-q", repo)
    run(*git, "-C", repo, "add", "-A")
    run(*git, "-C", repo, "commit", "-qm", "First")
    commit = run(*git, "-C", repo, "rev-parse", "HEAD").strip()
    cache = root / "cache"
    kept = cache / "git/abc.git"
    run(*git, "clone", "-q", "--bare", repo, kept)
    address = "https://example.test/csv.git"
    run(*git, "--git-dir", kept, "config", "remote.origin.url", address)

    def locked(name, url, more=""):
        return f'    LockedDep {{\n      name: "{name}"\n      url: "{url}"\n      commit: "{commit}"\n{more}    }}\n'
    lock = folder / "package.lock"
    good = locked("csv", address, '      path: "pkg/csv"\n') + locked("only-tests", "https://example.test/t.git", "      test_only: true\n")
    lock.write_text("Lock {\n  deps: [\n" + good + "  ]\n}\n")
    # The compiler with the license from its archive, and a library from Homebrew.
    blood = root / "toolchains/v0.0.22/blood"
    blood.parent.mkdir(parents=True)
    blood.write_text("#!/bin/sh\necho blood 0.0.22\n")
    blood.chmod(0o755)
    (blood.parent / "LICENSE").write_text("The license of Blood.\n")
    keg = root / "Cellar/zip/1.2_1"
    (keg / "lib").mkdir(parents=True)
    (keg / "COPYING").write_text("The license of zip.\n")
    old = "-mmacosx-version-min=14.0"
    (root / "f.c").write_text("int f(void) { return 0; }\n")
    (root / "main.c").write_text("int f(void); int main(void) { return f(); }\n")
    run("clang", old, "-dynamiclib", root / "f.c", "-install_name", keg / "lib/libf.dylib", "-o", keg / "lib/libf.dylib")
    run("clang", old, root / "main.c", keg / "lib/libf.dylib", "-o", root / "linked")
    settings = folder / "bloodseal.toml"
    plain = settings.read_text()
    settings.write_text(plain + "bundle_libraries = true\n")
    env = {**ENV, "BLOOD": str(blood), "BLOOD_PKG_CACHE": str(cache)}
    build = [SEAL, "build", "--binary", root / "linked", folder]
    written = folder / "dist/Tiny Tool.app/Contents/Resources/THIRD-PARTY-LICENSES.txt"

    said = run(*build, env=env)
    assert "note" not in said, said
    assert written.read_text() == f"""Tiny Tool contains work by others. These are their licenses and notices.

{line}
csv
{address}, commit {commit}
{line}

--- LICENSE ---

Copyright 2026 Ren\ufffd
Do as you like.

--- pkg/csv/NOTICE ---

Counts commas.

{line}
Blood's own library
https://github.com/anomalyco/blood.git
{line}

--- LICENSE ---

The license of Blood.

{line}
zip/1.2_1
Installed with Homebrew
{line}

--- COPYING ---

The license of zip.
""", written.read_text()
    assert stat.S_IMODE(written.stat().st_mode) == 0o644
    run("/usr/bin/codesign", "--verify", "--strict", folder / "dist/Tiny Tool.app")

    # What has no license, or one that can't be found, is told and stops nothing.
    lock.write_text("Lock {\n  deps: [\n" + good + locked("lost", "https://example.test/lost.git") + "  ]\n}\n")
    (blood.parent / "LICENSE").unlink()
    (keg / "COPYING").unlink()
    said = run(*build, env=env)
    assert "can't read the license of lost" in said and "blood pkg fetch" in said, said
    assert "no license beside the Blood compiler" in said and "found no license for libf.dylib" in said, said
    assert "Counts commas." in written.read_text() and "lost" not in written.read_text()

    # The app's own file counts, and so does a no.
    (folder / written.name).write_text("My own list.\n")
    settings.write_text(plain + f'bundle_libraries = true\nresources = ["{written.name}"]\n')
    said = run(*build, env=env)
    assert "note" not in said and written.read_text() == "My own list.\n", said
    settings.write_text(plain + "bundle_libraries = true\nlicenses = false\n")
    assert "note" not in run(*build, env=env) and not written.exists()


def odd_licenses(root):
    """Licenses in unusual places are found, and no odd or missing one stops or stalls a build."""
    folder = project(root)
    repo, kept = root / "repo", root / "cache/git/abc.git"
    files = {
        "pkg/a/LICENSE": "Only for a.\n",
        "pkg/b/tests/fix/LICENSE": "Only for the test files of b.\n",
        "pkg/c/LICENSES/MIT.txt": "The usual place of REUSE.\n",
        "pkg/c/LICENSES/list.json": "{}",
        "pkg/d/docs/legal.txt": "Behind a link.\n",
        "pkg/e/LICENSE.md": "Fine.\n",
        "pkg/e/COPYING": "\0" * 9,
    }
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    (repo / "pkg/d/LICENSE").symlink_to("docs/legal.txt")
    (repo / "pkg/d/COPYING").symlink_to("../../../../outside")
    git = ["/usr/bin/git", "-c", "user.name=Test", "-c", "user.email=test@example.test", "-c", "commit.gpgsign=false"]
    run(*git, "init", "-q", repo)
    run(*git, "-C", repo, "config", "uploadpack.allowFilter", "true")
    run(*git, "-C", repo, "add", "-A")
    run(*git, "-C", repo, "commit", "-qm", "First")
    commit = run(*git, "-C", repo, "rev-parse", "HEAD").strip()
    address = "https://example.test/all.git"
    run(*git, "clone", "-q", "--bare", repo, kept)
    run(*git, "--git-dir", kept, "config", "remote.origin.url", address)

    def lock(names, url=address, at=commit):
        packages = "".join(f'    LockedDep {{\n      name: "{n}"\n      url: "{url}"\n      commit: "{at}"\n      path: "pkg/{n[0]}"\n    }}\n' for n in names)
        (folder / "package.lock").write_text("Lock {\n  deps: [\n" + packages + "  ]\n}\n")
    # A Homebrew folder with a folder of licenses, a link to nothing and a file nobody may read.
    keg = root / "Cellar/zip/1.2"
    (keg / "lib").mkdir(parents=True)
    (keg / "LICENSES").mkdir()
    (keg / "LICENSES/Zlib.txt").write_text("The license of zip.\n")
    (keg / "LICENSE").symlink_to("nowhere")
    (keg / "COPYING").write_text("secret")
    (keg / "COPYING").chmod(0)
    old = "-mmacosx-version-min=14.0"
    (root / "f.c").write_text("int f(void) { return 0; }\n")
    (root / "main.c").write_text("int f(void); int main(void) { return f(); }\n")
    run("clang", old, "-dynamiclib", root / "f.c", "-install_name", keg / "lib/libf.dylib", "-o", keg / "lib/libf.dylib")
    run("clang", old, root / "main.c", keg / "lib/libf.dylib", "-o", root / "linked")
    with (folder / "bloodseal.toml").open("a") as settings:
        settings.write("bundle_libraries = true\n")
    env = {**ENV, "BLOOD_PKG_CACHE": str(root / "cache")}
    build = [SEAL, "build", "--binary", root / "linked", folder]
    written = folder / "dist/Tiny Tool.app/Contents/Resources/THIRD-PARTY-LICENSES.txt"

    lock(["a", "b", "c", "d", "e"])
    said = run(*build, env=env)
    text = written.read_text()
    assert f"note: found no license for b in {address}\n" in said, said
    assert f"a, b, c, d, e\n{address}, commit {commit}\nNo license was found for b.\n" in text, text
    for part in ["Only for a.", "Only for the test files of b.", "The usual place of REUSE.", "--- pkg/d/LICENSE ---\n\nBehind a link.", "Fine.", "The license of zip."]:
        assert text.count(part) == 1, (part, text)
    assert "left out pkg/e/COPYING of a, b, c, d, e" in said and "{}" not in text and "\0" not in text, said
    assert "could not read COPYING of zip/1.2" in said and "could not read LICENSE of zip/1.2" in said, said

    # What a lock file says steers neither Git nor the terminal.
    lock(["a\x1b[31m"], at="HEAD")
    said = run(*build, env=env)
    assert "can't read the license of a[31m: package.lock names no commit" in said and "\x1b" not in said, said

    # A copy that lacks the texts gets them, and a server that never answers isn't waited for.
    shutil.rmtree(kept)
    run(*git, "clone", "-q", "--bare", "--filter=blob:none", f"file://{repo}", kept)
    lock(["a", "c"], url=f"file://{repo}")
    assert "Downloading the licenses of a, c\n" in run(*build, env=env) and "Only for a." in written.read_text()
    assert "Downloading" not in run(*build, env=env)
    with socket.create_server(("127.0.0.1", 0)) as silent:
        url = f"http://127.0.0.1:{silent.getsockname()[1]}/all.git"
        run(*git, "--git-dir", kept, "config", "remote.origin.url", url)
        lock(["d", "e"], url=url)
        start = time.monotonic()
        said = run(*build, env={**env, "GIT_HTTP_LOW_SPEED_TIME": "1"})
        assert time.monotonic() - start < 20
    assert "could not download pkg/e/COPYING, pkg/e/LICENSE.md, pkg/d/COPYING, pkg/d/LICENSE of d, e" in said and "too slow" in said, said
    assert "found no license" not in said, said
    assert "build again with an internet connection" in said and "The license of zip." in written.read_text(), said


def translated_texts(root):
    """macOS itself picks the texts, for people with different languages."""
    source = root / "speaks.m"
    source.write_text("""#import <Foundation/Foundation.h>
int main(void) {
    NSBundle *b = NSBundle.mainBundle;
    for (NSString *key in @[@"CFBundleDisplayName", @"NSHumanReadableCopyright", @"NSMicrophoneUsageDescription"]) puts([[b objectForInfoDictionaryKey:key] UTF8String]);
    puts([[NSFileManager.defaultManager displayNameAtPath:b.bundlePath] UTF8String]);
}
""")
    program = root / "speaks"
    run("/usr/bin/clang", "-mmacosx-version-min=14.0", "-framework", "Foundation", source, "-o", program)
    folder = project(root, '''copyright = "Me"
[permissions]
microphone = "To hear"
[translations.de]
name = "Lämpchen"
copyright = "Ich"
microphone = "Hört \\"zu\\" & <mehr>;\\nimmer"
[translations.zh-Hans]
microphone = "听"
''', name="Lamp")
    app = folder / "dist/Lamp.app"

    def seen(language):
        return run(app / "Contents/MacOS/lamp", "-AppleLanguages", f"({language})").splitlines()

    run(SEAL, "build", "--binary", program, folder)
    # Finder leaves .app out of a name when people hide extensions, so only the start counts.
    *texts, shown = seen("de-AT")
    assert texts == ["Lämpchen", "Ich", 'Hört "zu" & <mehr>;', "immer"] and shown.startswith("Lämpchen"), (texts, shown)
    for language in ["en-IN", "fr-FR"]:
        *texts, shown = seen(language)
        assert texts == ["Lamp", "Me", "To hear"] and shown.startswith("Lamp"), (texts, shown)
    # A language without a text of its own for something gets the original.
    assert seen("zh-Hans-CN")[:3] == ["Lamp", "Me", "听"]
    for file in (app / "Contents/Resources").glob("*.lproj/InfoPlist.strings"):
        run("/usr/bin/plutil", "-lint", file)
        assert file.stat().st_mode & 0o777 == 0o644
    run("/usr/bin/codesign", "--verify", "--deep", "--strict", app)
    assert "changed since" not in run(SEAL, "doctor", folder)

    settings = folder / "bloodseal.toml"
    kept = settings.read_text()
    settings.write_text(kept.replace("听", "听见"))
    assert "changed since" in run(SEAL, "doctor", folder)
    assert "changed since" in run(SEAL, "dmg", "--no-build", folder, code=1)

    # Files of the project's own for a language stay, as long as they aren't the same file.
    # The folder may be one that nobody can write to.
    (folder / "de.lproj").mkdir()
    (folder / "de.lproj/Localizable.strings").write_text('"a" = "b";')
    (folder / "de.lproj").chmod(0o555)
    settings.write_text('resources = ["de.lproj"]\n' + kept)
    run(SEAL, "build", "--binary", program, folder)
    assert (app / "Contents/Resources/de.lproj/Localizable.strings").exists() and seen("de")[0] == "Lämpchen"
    (folder / "de.lproj").chmod(0o755)
    (folder / "de.lproj/InfoPlist.strings").write_text('"CFBundleName" = "x";')
    assert "already have a de.lproj/InfoPlist.strings" in run(SEAL, "build", "--binary", program, folder, code=1)
    assert seen("de")[0] == "Lämpchen" and not leftovers(folder)

    # The same for a folder in capitals, which is the same one on most Macs.
    (folder / "de.lproj/InfoPlist.strings").unlink()
    (folder / "de.lproj").rename(folder / "DE.lproj")
    settings.write_text('resources = ["DE.lproj"]\n' + kept)
    run(SEAL, "build", "--binary", program, folder)
    assert seen("de")[0] == "Lämpchen"

    # An app whose own language is another one, and a code that is probably a slip.
    settings.write_text(kept.replace("[translations.de]", "[translations.kr]") + '[info]\nCFBundleDevelopmentRegion = "de"\n[translations.en]\nname = "Little Lamp"\n')
    assert "[translations.ko]" in run(SEAL, "build", "--binary", program, folder)
    assert "[translations.ko]" in run(SEAL, "doctor", folder)
    assert [seen(each)[0] for each in ["de", "en-GB", "fr"]] == ["Lamp", "Little Lamp", "Lamp"]


def changes_are_noticed(root):
    """Whatever goes into the app makes the built one out of date when it changes."""
    folder = project(root, 'resources = ["data"]\n')
    (folder / "data").mkdir()
    (folder / "data/one.txt").write_text("1")
    settings = folder / "bloodseal.toml"
    kept = settings.read_text()

    def notices(change):
        run(SEAL, "build", "--binary", ready_program(), folder)
        assert "changed since" not in run(SEAL, "doctor", folder)
        change()
        assert "changed since" in run(SEAL, "doctor", folder)
        assert "changed since" in run(SEAL, "dmg", "--no-build", folder, code=1)
        settings.write_text(kept)

    notices(lambda: settings.write_text(kept + '[entitlements]\n"com.apple.security.cs.allow-jit" = true\n'))
    notices(lambda: settings.write_text('build_flags = ["--opt=z"]\n' + kept))
    notices(lambda: settings.write_text('entry = "tiny.other"\n' + kept))
    notices(lambda: settings.write_text(kept.replace('["data"]', "[]")))
    notices(lambda: (folder / "data/one.txt").write_text("2"))
    notices(lambda: (folder / "data/two.txt").write_text("2"))
    notices(lambda: (folder / "data/one.txt").unlink())
    notices(lambda: png(folder / "icon.png", 512, 512))

    # What Finder leaves behind is no change, and neither is moving the project.
    run(SEAL, "build", "--binary", ready_program(), folder)
    (folder / "data/.DS_Store").write_text("x")
    folder.rename(root / "moved")
    run(SEAL, "dmg", "--no-build", root / "moved")


def new_capitals(root):
    """An app whose name changes only in its capitals is renamed on disk as well."""
    folder, apps = project(root, name="lámp"), root / "Apps"
    run(SEAL, "install", "--binary", ready_program(), "--to", apps, folder)
    settings = folder / "bloodseal.toml"
    settings.write_text(settings.read_text().replace("lámp", "Lámp"))
    run(SEAL, "install", "--binary", ready_program(), "--to", apps, folder)
    for place in (folder / "dist", apps):
        assert [p.name for p in place.glob("*.app")] == ["Lámp.app"], list(place.iterdir())
        run("/usr/bin/codesign", "--verify", "--deep", "--strict", place / "Lámp.app")


def reserved_icon_name(root):
    """The app's own icon has the only name a resource can't have."""
    folder = project(root, 'resources = ["appicon.icns"]\n', icon=None)
    (folder / "appicon.icns").write_bytes(b"icns" + struct.pack(">I", 8))
    assert 'add icon = "appicon.icns"' in run(SEAL, "build", "--binary", ready_program(), folder, code=1)
    png(folder / "icon.png", 1024, 1024)
    settings = folder / "bloodseal.toml"
    settings.write_text('icon = "icon.png"\n' + settings.read_text())
    assert "rename it" in run(SEAL, "build", "--binary", ready_program(), folder, code=1)


def odd_resources(root):
    folder = project(root, 'resources = ["data"]\n')
    data = folder / "data"
    data.mkdir()

    def refused(expect):
        said = run(SEAL, "build", "--binary", ready_program(), folder, code=1)
        assert expect in said, said
        assert not leftovers(folder / "dist")
    (data / "link").symlink_to("nowhere")
    refused("leads nowhere")
    (data / "link").unlink()
    (data / "link").symlink_to("/etc/hosts")
    refused("leads out of the app")
    (data / "link").unlink()
    os.mkfifo(data / "pipe")
    refused("is not a file")
    (data / "pipe").unlink()
    data.rmdir()
    data.symlink_to("/private/etc/ssl")
    refused("leads out of the app's folder")
    data.unlink()
    data.symlink_to("dist")
    refused("holds the folder the app is built in")


def workspace_files(root):
    """An app in a workspace can use what lies next to it, and nothing further out."""
    folder = project(root / "work/apps", 'resources = ["../../shared"]\n', icon=None)
    work = root / "work"
    (work / "workspace.blood").write_text('Workspace {\n    members: ["apps/*"]\n}\n')
    (work / "shared").mkdir()
    (work / "shared/words.txt").write_text("hello")
    run(SEAL, "build", "--binary", ready_program(), folder)
    app = folder / "dist/Tiny Tool.app"
    assert (app / "Contents/Resources/shared/words.txt").read_text() == "hello"
    run(SEAL, "dmg", "--no-build", folder)
    (work / "shared/words.txt").write_text("changed")
    assert "bloodseal build" in run(SEAL, "dmg", "--no-build", folder, code=1)

    # init takes the first picture that can be an icon, here or further up.
    settings = folder / "bloodseal.toml"
    settings.unlink()
    (work / "assets").mkdir()
    png(work / "icon.png", 640, 200)
    png(work / "assets/icon.png", 1024, 1024)
    png(root / "icon.png", 1024, 1024)
    run(SEAL, "init", folder)
    assert 'icon = "../../assets/icon.png"' in settings.read_text(), settings.read_text()
    run(SEAL, "build", "--binary", ready_program(), folder)
    assert (folder / "dist/Tiny.app/Contents/Resources/AppIcon.icns").exists()

    text = settings.read_text()
    settings.write_text(text.replace("../../assets/icon.png", "../../../icon.png"))
    for command in (["build", "--binary", ready_program()], ["doctor"]):
        said = run(SEAL, *command, folder, code=1)
        assert "leads out of the workspace" in said, said
    settings.write_text(text)
    (work / "workspace.blood").unlink()
    said = run(SEAL, "build", "--binary", ready_program(), folder, code=1)
    assert "leads out of the app's folder" in said, said


def locked_files(root):
    """Files locked in Finder stay locked; their copies in the app don't."""
    folder = project(root, 'resources = ["data", "note.txt"]\n')
    (folder / "data").mkdir()
    (folder / "data/one.txt").write_text("1")
    (folder / "note.txt").write_text("n")
    locked = [folder / "data/one.txt", folder / "data", folder / "note.txt"]
    run("/usr/bin/chflags", "uchg", *locked)
    try:
        for _ in range(2):
            run(SEAL, "build", "--binary", ready_program(), folder)
            assert not leftovers(folder / "dist")
        assert all(path.stat().st_flags & stat.UF_IMMUTABLE for path in locked)
        copies = folder / "dist/Tiny Tool.app/Contents/Resources"
        assert (copies / "data/one.txt").read_text() == "1"
        assert not any(path.stat().st_flags & stat.UF_IMMUTABLE for path in copies.rglob("*"))

        # So do a locked program and a locked .icns.
        shutil.copy(ready_program(), root / "locked")
        shutil.copy(copies / "AppIcon.icns", folder / "ready.icns")
        settings = folder / "bloodseal.toml"
        settings.write_text(settings.read_text().replace("icon.png", "ready.icns"))
        run("/usr/bin/chflags", "uchg", root / "locked", folder / "ready.icns")
        for _ in range(2):
            run(SEAL, "build", "--binary", root / "locked", folder)
            assert not leftovers(folder / "dist")

        # A locked app is not bloodseal's to unlock, but it says how. Locked files inside don't matter.
        app, apps = folder / "dist/Tiny Tool.app", root / "Apps"
        run(SEAL, "install", "--no-build", "--to", apps, folder)
        run("/usr/bin/chflags", "uchg", apps / "Tiny Tool.app")
        assert "Tiny Tool.app is locked" in run(SEAL, "install", "--no-build", "--to", apps, folder, code=1)
        run("/usr/bin/chflags", "uchg", app)
        for command in ("build", "dmg"):
            assert "untick Locked" in run(SEAL, command, folder, code=1)
        run("/usr/bin/chflags", "nouchg", app)
        app.chmod(0o555)
        assert "you can't change" in run(SEAL, "build", folder, code=1)
        app.chmod(0o755)
        run("/usr/bin/chflags", "uchg", app / "Contents/Info.plist")
        run(SEAL, "build", "--binary", root / "locked", folder)
        assert not leftovers(folder / "dist") and not leftovers(apps)
    finally:
        run("/usr/bin/chflags", "-R", "nouchg", root)


def stopped_builds(root):
    """The next build clears up after one that was stopped, and leaves everything it can't be sure of."""
    folder = project(root)
    dist = folder / "dist"
    gone = subprocess.Popen(["/usr/bin/true"])
    gone.wait()
    here = os.getpid()
    for name in (f"{gone.pid}-0/Tiny Tool.app", f"{gone.pid}-1/last.app", f"{here}-0/Tiny Tool.app", f"{gone.pid}/x", "mine-0/x"):
        (dist / f".bloodseal-{name}").mkdir(parents=True)
    # One stopped with the draft of its .dmg open.
    work = dist / f".bloodseal-{gone.pid}-2"
    (work / "mounted").mkdir(parents=True)
    run("/usr/bin/hdiutil", "create", "-quiet", "-size", "2m", "-fs", "HFS+", "-volname", "draft", work / "draft.dmg")
    run("/usr/bin/hdiutil", "attach", "-nobrowse", "-mountpoint", work / "mounted", work / "draft.dmg")
    # And one that is a link to somewhere else.
    (root / "elsewhere").mkdir()
    (root / "elsewhere/kept.txt").write_text("kept")
    (dist / f".bloodseal-{gone.pid}-3").symlink_to(root / "elsewhere")
    run(SEAL, "build", "--binary", ready_program(), folder)
    assert sorted(leftovers(dist)) == sorted(f".bloodseal-{n}" for n in (f"{gone.pid}-1", f"{here}-0", f"{gone.pid}", "mine-0", f"{gone.pid}-3"))
    assert str(root) not in run("/usr/bin/hdiutil", "info") and (root / "elsewhere/kept.txt").exists()

    # A last good app goes once there is a whole one again, even when it is locked in Finder.
    aside = dist / f".bloodseal-{gone.pid}-4"
    aside.mkdir()
    (dist / "Tiny Tool.app").rename(aside / "last.app")
    run("/usr/bin/chflags", "-R", "uchg", aside / "last.app/Contents")
    assert "a stopped build left your last app" in run(SEAL, "doctor", folder)
    run(SEAL, "build", "--binary", ready_program(), folder)
    assert aside.exists()
    run(SEAL, "build", "--binary", ready_program(), folder)
    assert not aside.exists()


def programs_in_resources(root):
    """Programs and libraries that come along run as well, whoever signs."""
    home = signers(root / "home", "Self made", "Apple Development: tiny")
    folder = project(root, 'resources = ["data"]\n')
    data = folder / "data"
    helper = data / "Helper.app/Contents"
    for place in ("MacOS", "Frameworks"):
        (helper / place).mkdir(parents=True)
    (helper / "Info.plist").write_bytes(plistlib.dumps({"CFBundleExecutable": "helper", "CFBundleIdentifier": "com.test.helper"}))
    # Only the name says that this is a bundle.
    (data / "Loose.bundle").mkdir()
    shutil.copy(ready_program(), data / "Loose.bundle/inner")
    run("/usr/bin/codesign", "--remove-signature", data / "Loose.bundle/inner")
    (root / "lib.c").write_text("int f(void) { return 0; }\n")
    (root / "load.c").write_text("#include <dlfcn.h>\nint main(int n, char **a) { return dlopen(a[1], RTLD_NOW) ? 0 : 3; }\n")
    old = "-mmacosx-version-min=14.0"
    run("clang", old, "-dynamiclib", root / "lib.c", "-o", data / "l i b.dylib")
    run("clang", old, root / "load.c", "-o", root / "load")
    for copy in (data / "tool", helper / "MacOS/helper"):
        shutil.copy(ready_program(), copy)
        run("/usr/bin/codesign", "--remove-signature", copy)
    shutil.copy(data / "l i b.dylib", helper / "Frameworks/inner.dylib")
    # Signed by its maker, and after others that are not signed at all.
    shutil.copy(ready_program(), data / "z made")
    run("/usr/bin/codesign", "--force", "--sign", "Self made", data / "z made", env=home)
    app = folder / "dist/Tiny Tool.app"
    inside = app / "Contents/Resources/data"
    for signer in ("-", "Self made", "Apple Development: tiny"):
        run(SEAL, "build", "--binary", root / "load", "--sign", signer, folder, env=home)
        run("/usr/bin/codesign", "--verify", "--deep", "--strict", app)
        run("/usr/bin/codesign", "--verify", "--deep", "--strict", inside / "Helper.app")
        run(inside / "tool")
        run(inside / "Loose.bundle/inner")
        run(inside / "Helper.app/Contents/MacOS/helper")
        if signer == "-":
            assert (inside / "z made").read_bytes() == (data / "z made").read_bytes()
        if signer != "-":
            for part in ("tool", "Loose.bundle/inner", "l i b.dylib", "Helper.app", "Helper.app/Contents/Frameworks/inner.dylib"):
                assert f"Authority={signer}" in signature(inside / part), part
        if not signer.startswith("Apple"):  # a pretend Apple certificate has no team to share
            run(app / "Contents/MacOS/tiny-tool", inside / "l i b.dylib")


def bundles_by_name(root):
    """A folder that only looks like a bundle is looked into like any other, and a real one gets signed."""
    folder = project(root, 'resources = ["models.bundle"]\n')
    old, models, away = "-mmacosx-version-min=14.0", folder / "models.bundle", root / "brew"
    models.mkdir()
    away.mkdir()
    (root / "f.c").write_text("int f(void) { return 7; }\n")
    (root / "main.c").write_text("int f(void); int main(void) { return f() == 7 ? 0 : 1; }\n")
    run("clang", old, "-dynamiclib", root / "f.c", "-install_name", away / "libf.dylib", "-o", away / "libf.dylib")
    run("clang", old, root / "main.c", away / "libf.dylib", "-Wl,-headerpad_max_install_names", "-o", models / "tool")
    said = run(SEAL, "build", "--binary", ready_program(), folder)
    assert "note: models.bundle/tool in the resources can't run on other Macs" in said, said
    settings = folder / "bloodseal.toml"
    settings.write_text(settings.read_text() + "bundle_libraries = true\n")
    said = run(SEAL, "build", "--binary", ready_program(), folder)
    assert "Copied libf.dylib into the app" in said and "note" not in said, said
    away.rename(root / "gone")
    run(folder / "dist/Tiny Tool.app/Contents/Resources/models.bundle/tool")

    # A helper app that starts a script and holds a program.
    folder = project(root / "second", 'resources = ["Helper.app"]\n')
    helper = folder / "Helper.app/Contents"
    for place in ("MacOS", "Resources"):
        (helper / place).mkdir(parents=True)
    plist = plistlib.dumps({"CFBundleExecutable": "helper", "CFBundleIdentifier": "com.test.helper", "CFBundlePackageType": "APPL"})
    (helper / "Info.plist").write_bytes(plist)
    (helper / "MacOS/helper").write_text("#!/bin/sh\n")
    (helper / "MacOS/helper").chmod(0o755)
    shutil.copy(ready_program(), helper / "Resources/tool")
    built = folder / "dist/Tiny Tool.app"
    run(SEAL, "build", "--binary", ready_program(), folder)
    run("/usr/bin/codesign", "--verify", "--strict", built / "Contents/Resources/Helper.app")
    # A plug-in of the helper is signed too, even when it holds no program.
    (helper / "PlugIns/words.bundle/Contents/Resources").mkdir(parents=True)
    (helper / "PlugIns/words.bundle/Contents/Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": "com.test.words", "CFBundlePackageType": "BNDL"}))
    (helper / "PlugIns/words.bundle/Contents/Resources/words.txt").write_text("words")
    (helper / "Resources/tool").unlink()
    run(SEAL, "build", "--binary", ready_program(), folder)
    run("/usr/bin/codesign", "--verify", "--strict", built / "Contents/Resources/Helper.app")
    # macOS wants all of its plug-ins to be bundles, so this one can't be signed.
    (helper / "PlugIns/x.bundle").mkdir(parents=True)
    (helper / "PlugIns/x.bundle/words.txt").write_text("words")
    said = run(SEAL, "build", "--binary", ready_program(), folder, code=1)
    assert "signing Helper.app failed" in said and "x.bundle" in said and "add the Info.plist that a bundle has" in said, said
    shutil.rmtree(helper / "PlugIns")
    (helper / "Info.plist").unlink()
    for program in ("script", "program"):
        said = run(SEAL, "build", "--binary", ready_program(), folder, code=1)
        assert "Helper.app has no Info.plist" in said and "add the Info.plist" in said, said
        # On a disk where capitals don't count, codesign finds this one by the app's name.
        shutil.copy(ready_program(), helper / "MacOS/helper")

    # A template of an app has nothing to sign, wherever its files are.
    for name, files in (("T.app", ["Contents/Info.plist", "README"]), ("U.app", ["Contents/Resources/words"]), ("V.app", ["Contents/MacOS/.keep"])):
        for file in files:
            (folder / name / file).parent.mkdir(parents=True, exist_ok=True)
            (folder / name / file).write_bytes(plist if file.endswith(".plist") else b"")
    (folder / "V.app/Contents/MacOS/.keep").unlink()
    text = (folder / "bloodseal.toml").read_text().replace('["Helper.app"]', '["T.app", "U.app", "V.app"]')
    (folder / "bloodseal.toml").write_text(text)
    run(SEAL, "build", "--binary", ready_program(), folder)
    run("/usr/bin/codesign", "--verify", "--deep", "--strict", built)
    assert not list((built / "Contents/Resources").rglob("_CodeSignature"))

    # A framework that codesign can't read is a folder like any other, and so is a data file's name.
    folder = project(root / "third", 'resources = ["fw", "Data.bundle"]\n')
    (folder / "fw/Foo.framework/Versions/A/Resources").mkdir(parents=True)
    (folder / "fw/Foo.framework/Versions/A/Resources/Info.plist").write_bytes(plist)
    (folder / "fw/plain.framework").mkdir()
    (folder / "Data.bundle/Resources").mkdir(parents=True)
    (folder / "Data.bundle/Resources/Info.plist").write_bytes(plist)
    shutil.copy(ready_program(), folder / "fw/Foo.framework/Versions/A/Foo")
    shutil.copy(ready_program(), folder / "fw/plain.framework/tool")
    run("clang", old, root / "main.c", root / "gone/libf.dylib", "-o", folder / "Data.bundle/tool")
    said = run(SEAL, "build", "--binary", ready_program(), folder)
    assert "note: Data.bundle/tool in the resources can't run on other Macs" in said, said
    run("/usr/bin/codesign", "--verify", "--deep", "--strict", folder / "dist/Tiny Tool.app")


def action_finds_the_blood_version(root):
    """The action downloads the release the app asks for, however the manifest is laid out."""
    folder = project(root)
    package, workspace = folder / "package.blood", root / "workspace.blood"
    (root / "bin").mkdir()
    (root / "bin/curl").write_text('#!/bin/sh\necho "asked for $*" >&2\nexit 22\n')
    (root / "bin/curl").chmod(0o755)
    script = Path(SEAL).parent.parent / "scripts/action.sh"
    env = {"PATH": f"{root / 'bin'}:/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(root), "RUNNER_TEMP": str(root), "APP_FOLDER": str(folder),
           "CERTIFICATE": "", "CERTIFICATE_PASSWORD": "", "SIGN": "", "BLOOD_VERSION": ""}
    fields = 'name: "tiny", src: "src", entry: "tiny.main", version: "1.2.0"'
    plain = package.read_text()
    for text in [plain, plain.replace("    ", "\t"), "Package { " + fields + ', toolchain: "0.0.22" }\n', plain.replace("toolchain: ", "toolchain:"),
                 plain.replace("Package {\n", 'Package {\n    // toolchain: "0.0.1"\n')]:
        package.write_text(text)
        said = run(script, env=env, code=1)
        assert "/v0.0.22/" in said, text + said
    package.write_text("Package { " + fields + " }\n")
    assert "names one Blood release" in run(script, env=env, code=1)
    # Then the packages say it. In a workspace the lock file is at the top.
    (folder / "package.lock").write_text(LOCK)
    assert "/v0.0.20/" in run(script, env=env, code=1)
    (folder / "package.lock").write_text(LOCK.replace("v9.9.9", "v0.0.21").replace("someone/else", "anomalyco/blood"))
    assert "names one Blood release" in run(script, env=env, code=1)
    (folder / "package.lock").unlink()
    workspace.write_text('Workspace {\n    members: ["tiny app"]\n}\n')
    (root / "package.lock").write_text(LOCK)
    assert "/v0.0.20/" in run(script, env=env, code=1)
    workspace.write_text('Workspace {\n    members: ["tiny app"]\n    toolchain: "0.0.21"\n}\n')
    assert "/v0.0.21/" in run(script, env=env, code=1)


LOCK = """Lock {
  deps: [
    LockedDep {
      name: "abi"
      url: "https://github.com/anomalyco/blood.git"
    }
    LockedDep {
      name: "other"
      url: "https://github.com/someone/else.git"
      ref: "refs/tags/v9.9.9"
    }
    LockedDep {
      name: "toml"
      url: "https://github.com/anomalyco/blood.git"
      ref: "refs/tags/v0.0.20"
    }
  ]
}
"""


def packages(root):
    """An app that was just cloned has no packages yet, and `blood build` doesn't get them."""
    folder = project(root)
    fake = root / "blood"
    fake.write_text(f"""#!/bin/sh
echo "$PWD: $*" >>"{root}/asked"
echo "$1 ${{BLOOD_TOOLCHAIN:-own}} ${{BLOOD_TOOLCHAIN_AUTO:-auto}}" >>"{root}/releases"
case "$1 $2" in
    "pkg fetch") [ ! -e "{root}/offline" ] || {{ echo "pkg: no network" >&2; exit 1; }}; touch "{root}/fetched" ;;
    build*) [ -e "{root}/fetched" ] || {{ echo "error: run blood pkg fetch" >&2; exit 1; }}
        while [ "$1" != -o ]; do shift; done; cp "{ready_program()}" "$2" ;;
    --version*) echo "blood 0.0.22" ;;
    help*) [ -e "{root}/installed" ] ;;
esac
""")
    fake.chmod(0o755)
    env = {**ENV, "BLOOD": str(fake)}
    (folder / "package.lock").write_text(LOCK)

    (root / "offline").touch()
    said = run(SEAL, "build", folder, code=1, env=env)
    assert "blood pkg fetch could not get its packages: pkg: no network" in said and "try again if the download failed" in said, said
    (root / "offline").unlink()
    assert "Built " in run(SEAL, "build", folder, env=env)
    # Packages that are here already are enough, network or not.
    (root / "offline").touch()
    said = run(SEAL, "build", folder, env=env)
    assert "Built " in said and "no network" not in said, said
    assert all(line.startswith(f"{folder}: ") for line in (root / "asked").read_text().splitlines() if "pkg" in line or ": build" in line)

    # Without a toolchain line, Blood is told to run as the release the packages are for.
    asked = root / "releases"
    assert "0.0.20" not in asked.read_text()
    package = folder / "package.blood"
    package.write_text(package.read_text().replace('    toolchain: "0.0.22"\n', ""))
    settings = folder / "bloodseal.toml"
    before = settings.read_text()
    settings.write_text(f'before_build = ["{fake}", "script"]\n' + before)
    (root / "offline").unlink()
    asked.unlink()
    assert "with Blood 0.0.20, which its packages are for" in run(SEAL, "build", folder, env=env)
    assert {"script 0.0.20 auto", "pkg 0.0.20 auto", "build 0.0.20 auto"} == {line for line in asked.read_text().splitlines() if "--version" not in line}
    settings.write_text(before)
    # Unless you said which one to run.
    asked.unlink()
    (root / "fetched").unlink()
    (root / "offline").touch()
    said = run(SEAL, "build", folder, code=1, env={**env, "BLOOD_TOOLCHAIN": "local"})
    assert "its packages are for Blood 0.0.20 and this is Blood 0.0.22" in said and "unset BLOOD_TOOLCHAIN" in said, said
    assert "0.0.20" not in asked.read_text()

    # doctor and github read the lock too, and doctor downloads nothing.
    asked.unlink()
    assert "the app's packages are for Blood 0.0.20, which is not here yet" in run(SEAL, "doctor", folder, env=env)
    assert "help 0.0.20 0" in asked.read_text()
    (root / "installed").touch()
    assert "ok       Blood 0.0.20, the version the app's packages are for" in run(SEAL, "doctor", folder, env=env)
    said = run(SEAL, "doctor", folder, env={**env, "BLOOD_TOOLCHAIN": "local"}, code=1)
    assert "the app's packages are for Blood 0.0.20 and this is Blood 0.0.22" in said, said
    run("/usr/bin/git", "init", "-q", folder)
    run(SEAL, "github", folder, env=env)
    assert "blood: '0.0.20'" in (folder / ".github/workflows/release.yml").read_text()


def blood_versions(root):
    """Blood runs as the release that the package.blood around it names, so the folder counts."""
    folder = project(root)
    package = folder / "package.blood"
    other = root / "other"
    other.mkdir()
    old = "0.0.1"  # on its own, or scripts/use-blood.sh would change it
    (other / "package.blood").write_text(package.read_text().split("    toolchain")[0] + f'    toolchain: "{old}"\n}}\n')
    offline = {**ENV, "BLOOD_TOOLCHAIN_AUTO": "0"}
    said = run(SEAL, "doctor", folder, env=offline, cwd=other)
    assert "the version the app asks for" in said, said

    # A release that isn't here is only looked for at the next build.
    shutil.copy(other / "package.blood", package)
    assert "the app needs Blood 0.0.1, which is not here yet" in run(SEAL, "doctor", folder)
    assert "run blood toolchain install 0.0.1" in run(SEAL, "doctor", folder, code=1, env=offline)
    assert "can't run the Blood compiler" in run(SEAL, "doctor", folder, code=1, env={**ENV, "BLOOD": str(root / "gone")})
    # Unless Blood was told to stay as it is.
    assert "the app needs Blood 0.0.1 and this is Blood" in run(SEAL, "doctor", folder, code=1, env={**ENV, "BLOOD_TOOLCHAIN": "local"})


def signing(root):
    home = signers(root / "home", "First signer", "Second signer")
    folder = project(root, 'sign_with = "First signer"\n[permissions]\nmicrophone = "To hear you"\n')
    app = folder / "dist/Tiny Tool.app"

    assert "no certificate for signing matches" in run(SEAL, "build", "--sign", "Nobody", "--binary", ready_program(), folder, code=1, env=home)
    assert "more than one certificate" in run(SEAL, "build", "--sign", "signer", "--binary", ready_program(), folder, code=1, env=home)
    assert not app.exists()

    said = run(SEAL, "dmg", "--binary", ready_program(), folder, env=home)
    assert "Signed by First signer" in said, said
    assert "Authority=First signer" in signature(app) and "(runtime)" not in signature(app)
    assert entitlements(app) == {"com.apple.security.device.audio-input": True}
    assert "Authority=First signer" in signature(next((folder / "dist").glob("*.dmg")))
    assert "certificate First signer" in run(SEAL, "doctor", folder, env=home)

    # The rule macOS remembers permissions by stays the same from build to build.
    def rule():
        return [line for line in run("/usr/bin/codesign", "-d", "-r-", app).splitlines() if "designated" in line]
    first = rule()
    package = folder / "package.blood"
    package.write_text(package.read_text().replace("1.2.0", "1.3.0"))
    run(SEAL, "build", "--binary", ready_program(), folder, env=home)
    assert rule() == first and "certificate" in first[0], first

    said = run(SEAL, "dmg", "--no-build", "--sign", "Second signer", folder, code=1, env=home)
    assert "is signed by First signer, and you asked for Second signer" in said, said
    assert "has no certificate after it" in run(SEAL, "dmg", "--no-build", "--sign", "", folder, code=1, env=home)
    run(SEAL, "build", "--sign", "-", "--binary", ready_program(), folder)
    assert "adhoc" in signature(app)
    assert "has no signer" in run(SEAL, "doctor", folder, env=home)
    assert "no certificate for signing" in run(SEAL, "doctor", folder, code=1)


def own_certificate(root):
    """`bloodseal certificate` makes one that signs, in a pretend home with a keychain of its own."""
    home = signers(root / "home", "Someone else")
    keychain = root / "home/test.keychain-db"
    run("/usr/bin/security", "default-keychain", "-s", keychain, env=home)
    assert str(keychain) in run("/usr/bin/security", "default-keychain", env=home)
    folder = project(root, '[permissions]\nmicrophone = "To hear you"\n')
    assert "bloodseal certificate" in run(SEAL, "doctor", folder, env=home)
    temp = root / "temp"
    temp.mkdir()
    env = {**home, "TMPDIR": str(temp)}
    for name, called in (("", "My Mac apps"), ("Größe & co; 1", "Größe & co; 1"), ("Sam's `Mac` %x, @y=z", "Sam's `Mac` %x, @y=z")):
        said = run(SEAL, "certificate", *([name] if name else []), env=env)
        assert f'Added the certificate "{called}"' in said and f'sign_with = "{called}"' in said, said
        assert "already in your keychain" in run(SEAL, "certificate", called, env=env)
        # macOS would ask on the screen before the first use. This is the answer.
        run("/usr/bin/security", "set-key-partition-list", "-S", "apple-tool:,apple:", "-s", "-k", "test", keychain, env=home)
        assert f"Signed by {called}" in run(SEAL, "dmg", "--sign", called, "--binary", ready_program(), folder, env=home)
        assert f"Authority={called}" in signature(folder / "dist/Tiny Tool.app")
    # With a certificate in the settings, asking for none is no reason to make another.
    settings = folder / "bloodseal.toml"
    text = settings.read_text()
    settings.write_text('sign_with = "My Mac apps"\n' + text)
    run(SEAL, "build", "--binary", ready_program(), folder, env=home)
    said = run(SEAL, "doctor", "--sign", "-", folder, env=home)
    assert "bloodseal certificate" not in said and 'run bloodseal build --sign "-"' in said, said
    settings.write_text(text)
    # Stopped at any moment, it leaves nothing on disk. The key is only ever in memory.
    for wait in (0.02, 0.05, 0.1, 0.2, 0.4):
        for how in (signal.SIGINT, signal.SIGTERM, signal.SIGKILL):
            started = subprocess.Popen([SEAL, "certificate", f"Stopped {wait} {how}"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            time.sleep(wait)
            try:
                os.killpg(started.pid, how)
            except (ProcessLookupError, PermissionError):
                pass
            started.wait()
            assert not list(temp.iterdir())
    ends = run("/bin/sh", "-c", "security find-certificate -c 'My Mac apps' -p | openssl x509 -noout -enddate", env=home)
    assert int(ends.split()[-2]) >= time.gmtime().tm_year + 9, ends
    assert not list(temp.iterdir())
    for name in ("Developer ID Application: Me", "a$b", "-- x "):
        run(SEAL, "certificate", "--", name, code=1, env=env)
    (root / "nowhere").mkdir()
    assert "keychain" in run(SEAL, "certificate", "Lost", code=1, env={**env, "HOME": str(root / "nowhere")})
    assert not list(temp.iterdir())


def certificate_names(root):
    """Two certificates with one name, and a name that `security` can't show."""
    home = signers(root / "home", "Twin", "Twin", "山田太郎")
    folder = project(root)
    listed = run("/usr/bin/security", "find-identity", "-p", "codesigning", env=home)
    twins = [line.split()[1] for line in listed.splitlines() if '"Twin"' in line]
    assert len(twins) == 2, listed
    assert "more than one certificate" in run(SEAL, "build", "--sign", "Twin", "--binary", ready_program(), folder, code=1, env=home)
    run(SEAL, "build", "--sign", twins[0], "--binary", ready_program(), folder, env=home)
    assert "another certificate called Twin" in run(SEAL, "dmg", "--no-build", "--sign", twins[1], folder, code=1, env=home)
    run(SEAL, "dmg", "--no-build", "--sign", twins[0], folder, env=home)
    assert "Signed by 山田太郎" in run(SEAL, "dmg", "--sign", "山田", "--binary", ready_program(), folder, env=home)
    assert "Authority=山田太郎" in signature(folder / "dist/Tiny Tool.app")


def build_settings(root):
    """What the compiler is asked to do."""
    folder = project(root, 'build_flags = ["--opt=z", "--lto=full"]\n')
    fake = root / "blood"
    fake.write_text(f"""#!/bin/sh
[ "$1" = build ] || exit 0
echo "$@ cpu=$BLOOD_CPU for=$MACOSX_DEPLOYMENT_TARGET" > "{root}/asked"
while [ "$1" != "-o" ]; do shift; done
/bin/cp "{ready_program()}" "$2"
""")
    fake.chmod(0o755)
    run(SEAL, "build", folder, env={**ENV, "BLOOD": str(fake), "BLOOD_CPU": "native"})
    asked = (root / "asked").read_text()
    assert "--release" in asked and "--opt=z --lto=full cpu= for=15.0" in asked, asked


def before_build(root):
    """A script that must run before the app can be compiled."""
    folder = project(root, 'before_build = ["../get it.sh", "two words", "*"]\nresources = ["made"]\n')
    fake = root / "blood"
    fake.write_text(f"""#!/bin/sh
[ "$1" = build ] || exit 0
[ -e made/note ] || {{ echo "error: pkg/abi: is not a directory inside the checkout" >&2; exit 1; }}
while [ "$1" != "-o" ]; do shift; done
/bin/cp "{ready_program()}" "$2"
""")
    fake.chmod(0o755)
    env = {**ENV, "BLOOD": str(fake)}
    script = root / "get it.sh"
    app = folder / "dist/Tiny Tool.app"

    assert "get it.sh, which does not exist" in run(SEAL, "build", folder, code=1, env=env)
    assert "get it.sh, which does not exist" in run(SEAL, "doctor", folder, code=1, env=env)

    script.write_text("#!/bin/sh\necho it broke >&2\nexit 3\n")
    said = run(SEAL, "build", folder, code=1, env=env)
    assert "Permission denied" in said and "did not work" in said, said
    script.chmod(0o755)
    said = run(SEAL, "build", folder, code=1, env=env)
    assert "it broke" in said and "../get it.sh two words *, which before_build runs, did not work" in said, said
    assert not app.exists() and not leftovers(folder / "dist")

    script.write_text('#!/bin/sh\nmkdir -p made; echo "$PWD|$#|$1|$2|$BLOOD|$MACOSX_DEPLOYMENT_TARGET" >>made/note\n')
    run(SEAL, "dmg", folder, env=env)
    note = f"{folder}|2|two words|*|{fake}|15.0\n"
    assert (app / "Contents/Resources/made/note").read_text() == note, (app / "Contents/Resources/made/note").read_text()
    # A finished program needs nothing built.
    run(SEAL, "build", "--binary", ready_program(), folder, env=env)
    run(SEAL, "dmg", "--no-build", folder, env=env)
    assert (folder / "made/note").read_text() == note

    settings = folder / "bloodseal.toml"
    settings.write_text(settings.read_text().replace('"../get it.sh"', '"/usr/bin/true"'))
    assert "changed since" in run(SEAL, "dmg", "--no-build", folder, code=1, env=env)
    run(SEAL, "build", folder, env=env)

    shutil.rmtree(folder / "made")
    settings.write_text(settings.read_text().split("before_build")[0])
    said = run(SEAL, "build", folder, code=1, env=env)
    assert 'before_build = ["./setup.sh"]' in said, said


def icons(root):
    for label, icon, expect in [("wide", (512, 256), "make it square"), ("small", (64, 64), "at least 128")]:
        folder = project(root / label, icon=icon)
        assert expect in run(SEAL, "build", "--binary", ready_program(), folder, code=1)
        assert expect in run(SEAL, "doctor", folder, code=1)
    folder = project(root / "damaged")
    png(folder / "icon.png", 1024, 1024, damaged=True)
    assert "damaged" in run(SEAL, "build", "--binary", ready_program(), folder, code=1)
    folder = project(root / "jpeg")
    (folder / "icon.png").write_bytes(b"\xff\xd8\xff\xe0 not a png at all, really")
    assert "is not a PNG" in run(SEAL, "build", "--binary", ready_program(), folder, code=1)
    folder = project(root / "medium", icon=(256, 256))
    run(SEAL, "build", "--binary", ready_program(), folder)
    folder = project(root / "none", icon=None)
    run(SEAL, "build", "--binary", ready_program(), folder)


def drawn_icon(root):
    """bloodseal icon draws a picture, names it in the settings and never replaces anything."""
    folder = project(root / "plain", '[permissions]\ncamera = "To see you"\n', icon=None)
    settings, picture = folder / "bloodseal.toml", folder / "icon.png"
    before = settings.read_text()
    assert "run bloodseal icon" in run(SEAL, "doctor", folder)
    assert "with T on it" in run(SEAL, "icon", "--color", "#2f6fed", folder)
    rows = pixels(picture)
    assert (len(rows), len(rows[0])) == (1024, 1024)
    assert all(alpha == 255 for row in rows for *_, alpha in row)
    # Lighter above, darker below, near the asked color, with the white letter in the middle.
    top, bottom = rows[10][512], rows[1013][512]
    assert sum(top[:3]) > sum((0x2f, 0x6f, 0xed)) > sum(bottom[:3]), (top, bottom)
    white = [(x, y) for y, row in enumerate(rows) for x, p in enumerate(row) if min(p[:3]) > 250]
    for places in zip(*white):
        assert abs(min(places) + max(places) - 1023) <= 6, (min(places), max(places))
    changed = settings.read_text()
    assert changed.replace('icon = "icon.png"\nmac_icon_shape = true\n', "") == before, changed
    run(SEAL, "build", "--binary", ready_program(), folder)
    built = drawn(folder / "dist/Tiny Tool.app")
    assert built[0][0][3] == 0 and built[60][256][3] == 255

    # What is there stays, until its owner deletes it.
    kept = picture.read_bytes()
    assert "already there" in run(SEAL, "icon", folder, code=1)
    assert picture.read_bytes() == kept and settings.read_text() == changed
    picture.unlink()
    assert "with Qj on it" in run(SEAL, "icon", "--letters", "Qj", "--color", "f5c518", folder)
    assert settings.read_text() == changed and picture.read_bytes() != kept
    picture.unlink()
    for words, expect in [(("--letters", "\N{PARTY POPPER}"), "one to three letters"), (("--letters", "ABCD"), "one to three letters"),
                          (("--letters", "a b"), "one to three letters"), (("--color", "blue"), "six digits")]:
        assert expect in run(SEAL, "icon", *words, folder, code=1)
        assert not picture.exists() and settings.read_text() == changed

    # A dead link is somebody's too.
    picture.symlink_to(root / "elsewhere.png")
    run(SEAL, "icon", folder, code=1)
    assert picture.is_symlink() and not (root / "elsewhere.png").exists()

    other = project(root / "own icon", icon=None)
    (other / "bloodseal.toml").write_text('icon = "art/lamp.png"\n' + (other / "bloodseal.toml").read_text())
    assert "already names the icon art/lamp.png" in run(SEAL, "icon", other, code=1)
    assert not (other / "icon.png").exists()

    # Without settings it only draws, and init picks the picture up.
    fresh = project(root / "fresh", icon=None)
    (fresh / "bloodseal.toml").unlink()
    assert "run bloodseal init" in run(SEAL, "icon", fresh)
    run(SEAL, "init", fresh)
    text = (fresh / "bloodseal.toml").read_text()
    assert 'icon = "icon.png"' in text and "mac_icon_shape = true" in text, text

    # A picture that init would find comes first.
    found = project(root / "found", icon=None)
    (found / "bloodseal.toml").unlink()
    (found / "assets").mkdir()
    png(found / "assets/icon.png", 1024, 1024)
    assert "already has a picture, assets/icon.png" in run(SEAL, "icon", found, code=1)
    assert not (found / "icon.png").exists()

    # A name is never code, whatever it starts with.
    dash = project(root / "dash", icon=None)
    (dash / "bloodseal.toml").write_text('name = "-e Lamp"\nid = "com.test.dash"\n')
    assert "with E on it" in run(SEAL, "icon", dash)

    # Settings that are a link stay one. Closed ones stay as they are, with no picture beside them.
    linked = project(root / "linked", icon=None)
    settings, target = linked / "bloodseal.toml", root / "shared.toml"
    settings.rename(target)
    settings.symlink_to(target)
    target.chmod(0o444)
    before = target.read_text()
    assert "may not write bloodseal.toml" in run(SEAL, "icon", linked, code=1)
    assert target.read_text() == before and not (linked / "icon.png").exists()
    target.chmod(0o640)
    run(SEAL, "icon", linked)
    assert settings.is_symlink() and 'icon = "icon.png"\nmac_icon_shape = true\n' in target.read_text()
    assert target.stat().st_mode & 0o777 == 0o640

    # Settings that name the picture before it exists get the shape it needs.
    named = project(root / "named", 'icon = "icon.png"\n', icon=None)
    run(SEAL, "icon", named)
    assert 'icon = "icon.png"\nmac_icon_shape = true\n' in (named / "bloodseal.toml").read_text()

    # init's own hint makes room for the icon.
    late = project(root / "late", icon=None)
    (late / "bloodseal.toml").unlink()
    run(SEAL, "init", late)
    run(SEAL, "icon", late)
    text = (late / "bloodseal.toml").read_text()
    assert "# icon" not in text and '\nicon = "icon.png"\nmac_icon_shape = true\n' in text, text


def pixels(path):
    """A PNG's size and its pixels as rows of (red, green, blue, alpha)."""
    data, at, packed = path.read_bytes(), 8, b""
    while at < len(data):
        size, kind = struct.unpack_from(">I4s", data, at)
        if kind == b"IHDR":
            width, height, depth, colour, _, _, woven = struct.unpack_from(">IIBBBBB", data, at + 8)
            assert (depth, colour, woven) == (8, 6, 0), f"{path.name} is not a plain RGBA picture"
        if kind == b"IDAT":
            packed += data[at + 8:at + 8 + size]
        at += 12 + size
    flat, rows, above = zlib.decompress(packed), [], bytes(4 * width)
    for y in range(height):
        start = y * (4 * width + 1)
        way, row = flat[start], bytearray(flat[start + 1:start + 1 + 4 * width])
        for i in range(len(row) if way else 0):
            a, b, c = row[i - 4] if i > 3 else 0, above[i], above[i - 4] if i > 3 else 0
            near = min((abs(b - c), 0, a), (abs(a - c), 1, b), (abs(a + b - 2 * c), 2, c))[2]
            row[i] = (row[i] + [0, a, b, (a + b) // 2, near][way]) & 255
        rows.append([tuple(row[i:i + 4]) for i in range(0, len(row), 4)])
        above = row
    return rows


def drawn(app, size="512x512"):
    """One size of the app's icon, as pixels."""
    with tempfile.TemporaryDirectory() as top:
        folder = Path(top) / "icon.iconset"
        run("/usr/bin/iconutil", "-c", "iconset", "-o", folder, app / "Contents/Resources/AppIcon.icns")
        return pixels(folder / f"icon_{size}.png")


def icon_shape(root):
    """mac_icon_shape gives a full square Apple's shape, and changes nothing else."""
    def built(label, extra, **picture):
        folder = project(root / label, extra)
        png(folder / "icon.png", 1024, 1024, **picture)
        said = run(SEAL, "build", "--binary", ready_program(), folder)
        assert not leftovers(folder / "dist")
        return drawn(folder / "dist/Tiny Tool.app"), said

    on = "mac_icon_shape = true\n"
    plain, _ = built("off", "")
    assert all(alpha == 255 for row in plain for *_, alpha in row), "a project that didn't ask got a shape"
    shaped, said = built("on", on)
    assert "note" not in said, said
    end = 511
    for x, y in [(0, 0), (end, 0), (0, end), (end, end), (0, 256), (256, 0), (end, 256), (256, end), (54, 54), (end - 54, 54), (54, end - 54), (end - 54, end - 54)]:
        assert shaped[y][x][3] == 0, f"{x}, {y} is {shaped[y][x]}"
    colour = plain[256][256]
    for x, y in [(256, 256), (52, 256), (256, 52), (end - 52, 256), (256, end - 52), (90, 90), (end - 90, end - 90)]:
        assert all(abs(a - b) <= 2 for a, b in zip(shaped[y][x], colour)), f"{x}, {y} is {shaped[y][x]}, not {colour}"
    # 824 of 1024 wide, in the middle, and the same from every side.
    for line in (shaped[256], [row[256] for row in shaped]):
        solid = [i for i, p in enumerate(line) if p[3] > 127]
        assert (solid[0], solid[-1]) == (50, 461), (solid[0], solid[-1])
    for y in range(0, 512, 7):
        for x in range(0, 512, 7):
            alphas = [shaped[b][a][3] for a, b in [(x, y), (end - x, y), (x, end - y), (y, x)]]
            assert max(alphas) - min(alphas) <= 8, f"{x}, {y} has {alphas}"

    # A picture with clear corners has a shape of its own.
    before, _ = built("own shape", "", clear=100)
    after, said = built("own shape, on", on, clear=100)
    assert "shape of its own" in said and before == after

    folder = project(root / "small", on, icon=(256, 256))
    run(SEAL, "build", "--binary", ready_program(), folder)
    small = drawn(folder / "dist/Tiny Tool.app", "256x256")
    assert small[2][2][3] == 0 and small[128][128][3] == 255
    folder = project(root / "damaged", on)
    png(folder / "icon.png", 1024, 1024, damaged=True)
    assert "damaged" in run(SEAL, "build", "--binary", ready_program(), folder, code=1)
    assert not leftovers(folder / "dist")

    # The setting is part of what an app was built from.
    folder = root / "off/tiny app"
    settings = folder / "bloodseal.toml"
    settings.write_text(settings.read_text() + on)
    assert "settings, the icon" in run(SEAL, "dmg", "--no-build", folder, code=1)


def broken_signature(root):
    folder = project(root)
    run(SEAL, "build", "--binary", ready_program(), folder)
    app = folder / "dist/Tiny Tool.app"
    (app / "Contents/Resources/extra.txt").write_text("added later")
    assert "signature" in run(SEAL, "doctor", folder, code=1)
    assert "signature" in run(SEAL, "dmg", "--no-build", folder, code=1)
    assert not list((folder / "dist").glob("*.dmg"))


def other_apps_are_safe(root):
    folder = project(root)
    other = folder / "dist/Tiny Tool.app/Contents"
    other.mkdir(parents=True)
    (other / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": "com.someone.else"}))
    assert "com.someone.else" in run(SEAL, "build", "--binary", ready_program(), folder, code=1)
    assert (other / "Info.plist").exists()
    (other / "Info.plist").write_text("not a plist")
    assert "in the way" in run(SEAL, "build", "--binary", ready_program(), folder, code=1)
    assert (other / "Info.plist").exists()
    said = run(SEAL, "build", "--binary", ready_program(), "--out", "/Applications", folder, code=1)
    assert "not building into /Applications" in said, said


def has_own_icon(mount):
    done = subprocess.run(["/usr/bin/xattr", "-px", "com.apple.FinderInfo", str(mount)], capture_output=True, text=True)
    return done.returncode == 0 and bool(bytes.fromhex(done.stdout)[8] & 4)


def disk_image(root):
    # Accented names have two spellings, and the signature holds for the one that was signed.
    accented = 'resources = ["\u00dcn\u00ef.txt"]\n'
    folder = project(root, accented)
    (folder / "\u00dcn\u00ef.txt").write_text("hi")
    said = run(SEAL, "dmg", "--binary", ready_program(), folder)
    assert "Open Anyway" in said
    dmg = next((folder / "dist").glob("tiny-tool-1.2.0-*.dmg"))
    run("/usr/bin/shasum", "-a", "256", "-c", f"{dmg.name}.sha256", cwd=dmg.parent)
    mount = root / "mount"
    mount.mkdir()
    run("/usr/bin/hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", mount, dmg)
    try:
        run("/usr/bin/codesign", "--verify", "--deep", "--strict", mount / "Tiny Tool.app")
        assert os.readlink(mount / "Applications") == "/Applications"
        # The disk has the app's icon: a hidden file, and Finder's mark that says to use it.
        assert sorted(os.listdir(mount)) == [".DS_Store", ".VolumeIcon.icns", "Applications", HELP, "Tiny Tool.app"]
        assert (mount / ".VolumeIcon.icns").read_bytes() == (mount / "Tiny Tool.app/Contents/Resources/AppIcon.icns").read_bytes()
        assert has_own_icon(mount)
    finally:
        close_disk(mount)
    assert not leftovers(folder / "dist")
    assert str(root) not in run("/usr/bin/hdiutil", "info"), "a disk is still open"
    run(SEAL, "dmg", "--no-build", folder)  # packing twice replaces the first

    # Without an icon, the disk keeps the plain one.
    folder = project(root / "plain", accented, icon=None)
    (folder / "\u00dcn\u00ef.txt").write_text("hi")
    run(SEAL, "dmg", "--binary", ready_program(), folder)
    run("/usr/bin/hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", mount, next((folder / "dist").glob("*.dmg")))
    try:
        assert not (mount / ".VolumeIcon.icns").exists() and not has_own_icon(mount)
        run("/usr/bin/codesign", "--verify", "--deep", "--strict", mount / "Tiny Tool.app")
    finally:
        close_disk(mount)
    folder = root / "tiny app"

    # Only the .dmg goes to --out. The app stays where doctor and --no-build look for it.
    run(SEAL, "dmg", "--no-build", "--out", root / "elsewhere", folder)
    assert sorted(p.suffix for p in (root / "elsewhere").iterdir()) == [".dmg", ".sha256"]
    run(SEAL, "dmg", "--binary", ready_program(), "--out", root / "third", folder)
    assert sorted(p.suffix for p in (root / "third").iterdir()) == [".dmg", ".sha256"]


def zip_file(root):
    """The .zip holds the app and nothing else, and the signature holds however it is unpacked."""
    folder = project(root, 'resources = ["\u00dcn\u00ef.txt"]\n')
    (folder / "\u00dcn\u00ef.txt").write_text("hi")
    run("/usr/bin/xattr", "-w", "com.test.note", "mine", folder / "\u00dcn\u00ef.txt")
    run(SEAL, "zip", "--binary", ready_program(), folder)
    packed = next((folder / "dist").glob("tiny-tool-1.2.0-*.zip"))
    run("/usr/bin/shasum", "-a", "256", "-c", f"{packed.name}.sha256", cwd=packed.parent)
    for name, unpack in {"finder": ["/usr/bin/ditto", "-x", "-k", packed, root / "finder"], "unzip": ["/usr/bin/unzip", "-q", packed, "-d", root / "unzip"]}.items():
        run(*unpack)
        assert os.listdir(root / name) == ["Tiny Tool.app"], os.listdir(root / name)
        run("/usr/bin/codesign", "--verify", "--deep", "--strict", root / name / "Tiny Tool.app")
        run(root / name / "Tiny Tool.app/Contents/MacOS/tiny-tool")
    assert not leftovers(folder / "dist")
    run(SEAL, "zip", "--no-build", "--out", root / "elsewhere", folder)
    assert sorted(p.suffix for p in (root / "elsewhere").iterdir()) == [".sha256", ".zip"]
    run(SEAL, "zip", "--no-build", folder)  # packing twice replaces the first
    # An app that is a link is packed under its own name.
    (folder / "dist/Tiny Tool.app").rename(root / "moved.app")
    (folder / "dist/Tiny Tool.app").symlink_to(root / "moved.app")
    run(SEAL, "zip", "--no-build", folder)
    run("/usr/bin/ditto", "-x", "-k", packed, root / "linked")
    assert os.listdir(root / "linked") == ["Tiny Tool.app"]
    packed.unlink()
    packed.write_text("someone's own file")
    assert "in the way" in run(SEAL, "zip", "--no-build", folder, code=1)
    assert packed.read_text() == "someone's own file"


def install(root):
    """`bloodseal install` puts the app in a folder, and only ever replaces the same app when it is closed."""
    folder, apps = project(root), root / "My Apps"
    waits = root / "waits"
    (root / "waits.c").write_text("#include <unistd.h>\nint main(void) { pause(); return 0; }\n")
    run("/usr/bin/clang", "-mmacosx-version-min=14.0", root / "waits.c", "-o", waits)
    said = run(SEAL, "install", "--binary", waits, "--to", apps, folder)
    app = apps / "Tiny Tool.app"
    assert f"Installed {app}\n" in said, said
    run("/usr/bin/codesign", "--verify", "--deep", "--strict", app)

    package = folder / "package.blood"
    package.write_text(package.read_text().replace("1.2.0", "1.3.0"))
    assert "is version 1.2.0" in run(SEAL, "install", "--no-build", "--to", apps, folder, code=1)
    opened = subprocess.Popen([app / "Contents/MacOS/tiny-tool"])
    try:
        time.sleep(0.5)
        assert f"Tiny Tool is still running (process {opened.pid})" in run(SEAL, "install", "--binary", waits, "--to", apps, folder, code=1)
        assert "1.2.0" in run("/usr/bin/plutil", "-extract", "CFBundleShortVersionString", "raw", app / "Contents/Info.plist")
    finally:
        opened.kill()
        opened.wait()
    assert "in place of version 1.2.0" in run(SEAL, "install", "--binary", waits, "--to", apps, folder)
    assert os.listdir(apps) == ["Tiny Tool.app"]

    # A helper that outlives the app counts as the app.
    helper = app / "Contents/Resources/helper"
    shutil.copy(app / "Contents/MacOS/tiny-tool", helper)
    opened = subprocess.Popen([helper])
    try:
        time.sleep(0.5)
        assert f"(process {opened.pid})" in run(SEAL, "install", "--no-build", "--to", apps, folder, code=1)
    finally:
        opened.kill()
        opened.wait()
    run("/usr/bin/chflags", "uchg", app / "Contents/Info.plist")
    run(SEAL, "install", "--no-build", "--to", apps, folder)
    assert not helper.exists() and os.listdir(apps) == ["Tiny Tool.app"]

    # A ~ that the shell left alone. And a folder that can't be used is refused before the build.
    run(SEAL, "install", "--no-build", "--to", "~/Mine/Apps", folder, env={**ENV, "HOME": str(root)})
    assert (root / "Mine/Apps/Tiny Tool.app").is_dir()
    for place, expect in (("", "--to is empty"), (root / "waits.c", "is not a folder")):
        said = run(SEAL, "install", "--binary", waits, "--to", place, folder, code=1)
        assert expect in said and "Built" not in said, said

    # A link to the built app is replaced. The app it led to stays.
    shutil.rmtree(app)
    app.symlink_to(folder / "dist/Tiny Tool.app")
    run(SEAL, "install", "--no-build", "--to", apps, folder)
    assert app.is_dir() and not app.is_symlink()
    run("/usr/bin/codesign", "--verify", "--deep", "--strict", folder / "dist/Tiny Tool.app")
    assert "is where the app was built" in run(SEAL, "install", "--no-build", "--to", folder / "dist", folder, code=1)

    apps.chmod(0o555)
    try:
        said = run(SEAL, "install", "--binary", waits, "--to", apps, folder, code=1)
        assert "--to ~/Applications" in said and "Built" not in said, said
    finally:
        apps.chmod(0o755)
    (app / "Contents/Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": "com.someone.else"}))
    assert "com.someone.else" in run(SEAL, "install", "--no-build", "--to", apps, folder, code=1)
    assert os.listdir(app / "Contents") and os.listdir(apps) == ["Tiny Tool.app"]


@contextmanager
def own_trash(root):
    """A disk of the test's own. What is thrown away there never gets into the Trash of whoever runs this."""
    disk = root / "disk"
    run("/usr/bin/hdiutil", "create", "-quiet", "-size", "60m", "-fs", "APFS", "-volname", "bloodseal test", root / "disk.dmg")
    run("/usr/bin/hdiutil", "attach", "-nobrowse", "-mountpoint", disk, root / "disk.dmg")
    try:
        yield disk.resolve()
    finally:
        close_disk(disk)


def uninstall(root):
    """`bloodseal uninstall` moves the app that `install` put there to the Trash, with its links and nothing else."""
    folder = project(root, 'command = "tiny"\n')
    waits = root / "waits"
    (root / "waits.c").write_text("#include <unistd.h>\nint main(void) { pause(); return 0; }\n")
    run("/usr/bin/clang", "-mmacosx-version-min=14.0", root / "waits.c", "-o", waits)
    with own_trash(root) as disk:
        home, apps = disk / "home", disk / "My [Apps]"
        own, trash = home / ".local/bin", disk / f".Trashes/{os.getuid()}"
        own.mkdir(parents=True)
        env = {**ENV, "HOME": str(home), "PATH": f"/usr/bin:/bin:{own}"}

        def seal(command, *more, code=0):
            return run(SEAL, command, *more, "--to", apps, folder, code=code, env=env)
        app, gone = apps / "Tiny Tool.app", trash / "Tiny Tool.app"
        assert f"there is no Tiny Tool.app in {apps}" in seal("uninstall", code=1)
        assert not (folder / "dist").exists()
        seal("install", "--binary", waits)
        (own / "again").symlink_to(app / "Contents/Resources/bin/tiny")
        (own / "other").symlink_to("/nowhere/at/all")
        # A name can have a line break in it, and what comes before it is another file here.
        (own / "mine").write_text("x")
        (own / "mine\nbin").symlink_to(app / "Contents/Resources/bin/tiny")
        shutil.copytree(app, apps / "Other.app")
        library = home / "Library"
        saved = [library / "Preferences/com.test.tiny.plist", library / "Application Support/Tiny Tool", library / "Containers/com.test.tiny"]
        saved[0].parent.mkdir(parents=True)
        saved[0].write_text("x")
        for place in saved[1:]:
            place.mkdir(parents=True)

        # An app that is open stays, and so does all that belongs to it. A helper counts too.
        helper = app / "Contents/Resources/helper"
        shutil.copy(app / "Contents/MacOS/tiny-tool", helper)
        for program in (app / "Contents/MacOS/tiny-tool", helper):
            opened = subprocess.Popen([program])
            try:
                time.sleep(0.5)
                said = seal("uninstall", code=1)
                assert f"Tiny Tool is still running (process {opened.pid})" in said and "bloodseal uninstall again" in said, said
            finally:
                opened.kill()
                opened.wait()
        # So does an app that isn't this one, or that something else made.
        info = app / "Contents/Info.plist"
        plain = info.read_bytes()
        for change, why in (({"CFBundleIdentifier": "com.someone.else"}, "is a different app (com.someone.else)"), ({"BloodsealMadeFrom": None}, "was not built by bloodseal")):
            info.write_bytes(plistlib.dumps({k: v for k, v in {**plistlib.loads(plain), **change}.items() if v is not None}))
            assert why in seal("uninstall", code=1)
        info.write_bytes(plain)
        apps.chmod(0o555)
        try:
            assert f"you can't change {apps}" in seal("uninstall", code=1)
        finally:
            apps.chmod(0o755)
        assert "--to is empty" in run(SEAL, "uninstall", "--to", "", folder, code=1, env=env)
        assert "is where the app was built" in run(SEAL, "uninstall", "--to", folder / "dist", folder, code=1, env=env)
        (disk / "built").symlink_to(folder / "dist")
        assert "is where the app was built" in run(SEAL, "uninstall", "--to", disk / "built", folder, code=1, env=env)
        # Most Mac disks don't tell capitals apart.
        if (folder / "DIST").exists():
            assert "is where the app was built" in run(SEAL, "uninstall", "--to", folder / "DIST", folder, code=1, env=env)
        assert app.is_dir() and sorted(os.listdir(own)) == ["again", "mine", "mine\nbin", "other", "tiny"]

        said = seal("uninstall")
        assert f"Moved {app} to the Trash\n" in said and f"Took away {own}/tiny," in said and f"Took away {own}/again," in said, said
        assert [l.strip() for l in said.splitlines()[-3:]] == [str(s) for s in saved] and all(s.exists() for s in saved), said
        assert os.listdir(apps) == ["Other.app"] and sorted(os.listdir(own)) == ["mine", "other"]
        assert (gone / "Contents/MacOS/tiny-tool").is_file() and (folder / "dist/Tiny Tool.app").is_dir()

        # Links that stayed behind when someone dragged the app away.
        seal("install", "--no-build")
        shutil.rmtree(app)
        own.chmod(0o555)
        assert f"run: sudo rm '{own}/tiny'" in seal("uninstall")
        own.chmod(0o755)
        assert seal("uninstall") == f"Took away {own}/tiny, the link to its command\n"
        app.symlink_to(folder / "dist/Tiny Tool.app")
        assert "is a link" in seal("uninstall", code=1) and app.is_symlink()


def tool_uninstalled(root):
    """`uninstall` takes away the tool that `install` put there, and never another program."""
    folder, program = tool_project(root)
    with own_trash(root) as disk:
        home, other, more = disk / "home", disk / "other", disk / "more"
        own, trash = home / ".local/bin", disk / f".Trashes/{os.getuid()}"
        for place in (own, other, more):
            place.mkdir(parents=True)

        def seal(command, *path, to=None, code=0):
            words = (["--binary", program] if command == "install" else []) + ([] if to is None else ["--to", to])
            return run(SEAL, command, *words, folder, code=code, env={**ENV, "HOME": str(home), "PATH": ":".join(map(str, path))})
        assert "can't find count" in seal("uninstall", "/usr/bin", own, code=1)
        seal("install", "/usr/bin", own)
        seal("install", own, to=more)
        # Neither another program nor someone's own link to the tool is what `install` put there.
        (other / "count").write_text("mine")
        (other / "count").chmod(0o755)
        (home / "bin").mkdir()
        (home / "bin/count").symlink_to(folder / "dist/count")
        (home / "Library/Caches/com.test.tiny").mkdir(parents=True)
        (own / "neighbor").write_text("x")
        (disk / "built").symlink_to(folder / "dist")
        said = seal("uninstall", folder / "dist", disk / "built", other, home / "bin", own)
        assert f"Moved {own}/count to the Trash\n" in said and said.endswith(f"  {home}/Library/Caches/com.test.tiny\n"), said
        assert os.listdir(own) == ["neighbor"] and (trash / "count").is_file() and (folder / "dist/count").is_file()
        assert "can't find count" in seal("uninstall", folder / "dist", other, home / "bin", own, code=1)
        # The folder it is in counts even when the terminal doesn't look there.
        seal("install", "/usr/bin")
        assert f"Moved {own}/count to the Trash" in seal("uninstall", "/usr/bin")

        assert "is another program" in seal("uninstall", own, to=other, code=1) and (other / "count").read_text() == "mine"
        assert "is a link" in seal("uninstall", own, to=home / "bin", code=1)
        assert "is where the tool was built" in seal("uninstall", own, to=folder / "dist", code=1)
        if (folder / "DIST").exists():
            assert "is where the tool was built" in seal("uninstall", own, to=folder / "DIST", code=1)
            assert "can't find count" in seal("uninstall", folder / "DIST", code=1) and (folder / "dist/count").is_file()
        assert "there is no count in" in seal("uninstall", own, to=own, code=1)
        assert f"Moved {more}/count to the Trash" in seal("uninstall", own, to=more) and os.listdir(more) == []


def counted_builds(root):
    """build = "git" numbers the build after the commits, and never guesses."""
    folder = project(root, 'build = "git"\n')
    git = ["/usr/bin/git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
    said = run(SEAL, "build", "--binary", ready_program(), folder, code=1)
    assert "can't count the commits" in said and "commit something" not in said, said
    run(*git, "init", "-q", cwd=root)
    assert "commit something first" in run(SEAL, "build", "--binary", ready_program(), folder, code=1)
    for n in range(3):
        run(*git, "commit", "-q", "--allow-empty", "-m", f"change {n}", cwd=root)
    # As from a git hook of another repository.
    run(*git, "init", "-q", root / "other", cwd=root)
    run(SEAL, "build", "--binary", ready_program(), folder, env={**ENV, "GIT_DIR": str(root / "other/.git"), "GIT_WORK_TREE": str(root / "other")})
    info = plistlib.loads((folder / "dist/Tiny Tool.app/Contents/Info.plist").read_bytes())
    assert info["CFBundleVersion"] == "3" and info["CFBundleShortVersionString"] == "1.2.0"
    run(*git, "commit", "-q", "--allow-empty", "-m", "one more", cwd=root)
    assert "is build 3, and the settings say 4" in run(SEAL, "dmg", "--no-build", folder, code=1)

    # The release workflow asks for every commit, since GitHub leaves the older ones out.
    run(SEAL, "github", folder)
    assert "fetch-depth: 0" in (root / ".github/workflows/release.yml").read_text()
    run("/usr/bin/ruby", "-ryaml", "-e", "exit YAML.load(File.read(ARGV[0]))['jobs']['mac']['steps'][0]['with'] == {'fetch-depth' => 0}", root / ".github/workflows/release.yml")
    run(*git, "clone", "-q", "--depth", "1", f"file://{root}", root / "short", cwd=root)
    shutil.copytree(folder, root / "short/app")
    assert "fetch-depth: 0" in run(SEAL, "build", "--binary", ready_program(), root / "short/app", code=1)


def full_disk(root):
    """When the .dmg doesn't fit, the message says so."""
    folder = project(root, 'resources = ["big"]\n')
    (folder / "big").write_bytes(os.urandom(2_000_000))
    small, mount = root / "small.dmg", root / "small"
    run("/usr/bin/hdiutil", "create", "-quiet", "-size", "3m", "-fs", "HFS+", "-volname", "small", small)
    mount.mkdir()
    run("/usr/bin/hdiutil", "attach", "-nobrowse", "-mountpoint", mount, small)
    try:
        said = run(SEAL, "dmg", "--binary", ready_program(), "--out", mount, folder, code=1)
        assert "making the .dmg failed" in said and "No space left on device" in said, said
        assert not leftovers(mount) and not list(mount.glob("*.dmg*"))
    finally:
        close_disk(mount)


def finder_records(data):
    """What a .DS_Store says, as (name, code, value), read the way Finder walks it."""
    def numbers(at, count=1):
        return struct.unpack_from(f">{count}I", data, at)

    def block(number):
        place = places[number]
        start, size = place & ~31, 1 << (place & 31)
        assert start % size == 0 and 4 + start + size <= len(data), f"block {number} is at {start} with {size} bytes"
        return 4 + start

    assert data[:8] == b"\0\0\0\1Bud1"
    at, size, again = numbers(8, 3)
    assert at == again and 4 + at + size <= len(data)
    count = numbers(4 + at)[0]
    places = numbers(4 + at + 8, count)
    after = 4 + at + 8 + 4 * 256  # the list of blocks always has room for 256
    assert numbers(after)[0] == 1 and data[after + 4:after + 9] == b"\4DSDB"
    top, levels, total, nodes, page = numbers(block(numbers(after + 9)[0]), 5)
    assert (levels, nodes, page) == (0, 1, 4096)
    spot = block(top)
    below, here = numbers(spot, 2)
    assert below == 0 and here == total
    spot += 8
    records = []
    for _ in range(total):
        letters = 2 * numbers(spot)[0]
        name = data[spot + 4:spot + 4 + letters].decode("utf-16-be")
        spot += 4 + letters
        code, kind = data[spot:spot + 4].decode(), data[spot + 4:spot + 8].decode()
        spot += 8
        size = 4
        if kind == "blob":
            size = numbers(spot)[0]
            spot += 4
        records.append((name, code, data[spot:spot + size]))
        spot += size
    return records


def open_help(root):
    """The .dmg says how to open an app Apple hasn't checked, unless the settings leave that out."""
    folder = project(root, 'homepage = "https://example.com/tiny"\n', name="Löwe 가")
    mount = root / "mount"
    mount.mkdir()

    def packed():
        run(SEAL, "dmg", "--binary", ready_program(), folder)
        run("/usr/bin/hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", mount, next((folder / "dist").glob("*.dmg")))
        try:
            shown = sorted(n for n in os.listdir(mount) if not n.startswith("."))
            places = {n for n, code, _ in finder_records((mount / ".DS_Store").read_bytes()) if code == "Iloc"}
            assert places == set(shown)
            if HELP not in shown:
                return None
            # TextEdit goes by this mark, and shows the wrong letters without it.
            assert run("/usr/bin/xattr", "-p", "com.apple.TextEncoding", mount / HELP).strip() == "UTF-8;134217984"
            return (mount / HELP).read_text(encoding="utf-8")
        finally:
            close_disk(mount)

    said = packed()
    assert said.startswith("How to open Löwe 가\n") and "Open Anyway" in said and "https://example.com/tiny" in said
    settings = folder / "bloodseal.toml"
    settings.write_text("open_help = false\n" + settings.read_text())
    assert packed() is None


def dmg_window(root):
    """The .dmg opens as a small window with the app on the left and Applications on the right."""
    for number, name in enumerate(["Tiny Tool", "😀 Löwe & Söhne 가", "A Remarkably Long Application Name For Checking Finder Labels"]):
        folder = project(root / str(number), name=name)
        run(SEAL, "dmg", "--binary", ready_program(), folder)
        mount = root / f"mount {number}"
        mount.mkdir()
        run("/usr/bin/hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", mount, next((folder / "dist").glob("*.dmg")))
        try:
            # Finder needs the app's name letter for letter as the disk spells it, accents after letters.
            shown = [n for n in os.listdir(mount) if not n.startswith(".")]
            records = finder_records((mount / ".DS_Store").read_bytes())
        finally:
            close_disk(mount)
        app = next(n for n in shown if n.endswith(".app"))
        assert sorted(shown) == sorted([app, "Applications", HELP])
        assert app == unicodedata.normalize("NFD", f"{name}.app")
        order = [(n.lower().encode("utf-16-be"), code) for n, code, _ in records]
        assert order == sorted(order)
        said = {(n, code): value for n, code, value in records}
        assert {n for n, code in said if code == "Iloc"} == set(shown)
        window, icons = plistlib.loads(said[".", "bwsp"]), plistlib.loads(said[".", "icvp"])
        assert not window["ShowToolbar"] and not window["ShowSidebar"] and not window["ShowStatusBar"]
        assert said[".", "icvl"] == b"icnv" and icons["arrangeBy"] == "none"
        width, height = [float(n) for n in window["WindowBounds"].strip("{}").split("{")[-1].split(",")]
        half = icons["iconSize"] / 2
        (left, top), (right, level) = [struct.unpack(">2I", said[n, "Iloc"][:8]) for n in (app, "Applications")]
        assert top == level and half < left and left + half < right - half and right + half < width and half < top
        (middle, low) = struct.unpack(">2I", said[HELP, "Iloc"][:8])
        assert middle * 2 == width and top + half + 40 <= low - half
        assert low + half + 40 < height - 32, "no room for the names under the icons"
        assert icons["iconSize"] == (192 if number == 2 else 128)


def other_files_are_safe(root):
    """A .dmg or checksum bloodseal didn't make for this app is never replaced."""
    folder = project(root)
    run(SEAL, "dmg", "--binary", ready_program(), folder)
    dmg = next((folder / "dist").glob("*.dmg"))
    sums = Path(f"{dmg}.sha256")
    for mine in (dmg, sums):
        kept = mine.read_bytes()
        mine.unlink()
        mine.write_text("someone's own file")
        assert "in the way" in run(SEAL, "dmg", "--no-build", folder, code=1)
        assert mine.read_text() == "someone's own file"
        mine.write_bytes(kept)
        run("/usr/bin/xattr", "-w", "bloodseal.app-id", "com.someone.else", mine)
        assert "in the way" in run(SEAL, "dmg", "--no-build", folder, code=1)
        run("/usr/bin/xattr", "-w", "bloodseal.app-id", "com.test.tiny", mine)
    run(SEAL, "dmg", "--no-build", folder)

    # Two names without Latin letters must not end up as one file.
    shared = root / "shared"
    for name, last in [("ランプ", "lamp"), ("時計", "clock")]:
        folder = project(root / last, name=name)
        settings = folder / "bloodseal.toml"
        settings.write_text(settings.read_text().replace("com.test.tiny", f"com.test.{last}"))
        run(SEAL, "dmg", "--binary", ready_program(), "--out", shared, folder)
        app = folder / f"dist/{name}.app/Contents"
        assert plistlib.loads((app / "Info.plist").read_bytes())["CFBundleExecutable"] == f"com-test-{last}"
        run(app / f"MacOS/com-test-{last}")
    assert len(list(shared.glob("*.dmg"))) == 2


def old_builds_are_refused(root):
    folder = project(root)
    run(SEAL, "build", "--binary", ready_program(), folder)
    package = folder / "package.blood"
    package.write_text(package.read_text().replace("1.2.0", "1.3.0"))
    assert "is version 1.2.0" in run(SEAL, "dmg", "--no-build", folder, code=1)
    assert "is version 1.2.0" in run(SEAL, "doctor", folder)
    assert not list((folder / "dist").glob("*.dmg"))
    run(SEAL, "dmg", "--binary", ready_program(), folder)
    settings = folder / "bloodseal.toml"
    settings.write_text('min_macos = "14.0"\n' + settings.read_text())
    assert "is for macOS 15.0" in run(SEAL, "dmg", "--no-build", folder, code=1)


def too_new_program(root):
    folder = project(root, 'min_macos = "14.0"\n')
    program = c_program(root / "newer", "15.0")
    assert "warning: the program needs macOS 15.0" in run(SEAL, "build", "--binary", program, folder)
    assert "needs macOS 15.0" in run(SEAL, "dmg", "--no-build", folder, code=1)
    assert "needs macOS 15.0" in run(SEAL, "doctor", folder, code=1)


def for_a_newer_mac(root):
    """`run` can't open such an app and points to doctor, which has to know why."""
    folder = project(root, 'min_macos = "99.0"\nmenu_bar_only = true\n')
    assert "run bloodseal doctor" in run(SEAL, "run", "--binary", ready_program(), folder, code=1)
    said = run(SEAL, "doctor", folder)
    assert "the app won't open on it" in said, said


def last_build_survives(root):
    """When the disk refuses the new app, the last one stays where it is."""
    folder = project(root)
    dist = folder / "dist"
    run(SEAL, "build", "--binary", ready_program(), folder)
    before = (dist / "Tiny Tool.app").stat().st_ino
    fake = root / "blood"
    fake.write_text(f"""#!/bin/sh
[ "$1" = build ] || exit 0
while [ "$1" != "-o" ]; do shift; done
/bin/cp "{ready_program()}" "$2"
/bin/chmod +a "everyone deny add_subdirectory,delete_child" "{dist}"
""")
    fake.chmod(0o755)
    try:
        said = run(SEAL, "build", folder, code=1, env={**ENV, "BLOOD": str(fake)})
    finally:
        run("/bin/chmod", "-N", dist)
    assert "could not replace the last build" in said, said
    run("/usr/bin/codesign", "--verify", "--deep", "--strict", dist / "Tiny Tool.app")
    assert (dist / "Tiny Tool.app").stat().st_ino == before
    run(SEAL, "build", "--binary", ready_program(), folder)
    assert os.listdir(dist) == ["Tiny Tool.app"]


def other_disks(root):
    """A disk in the older Mac format: apps get replaced there too, and one it would break is refused."""
    folder = project(root)
    disk = root / "disk"
    run("/usr/bin/hdiutil", "create", "-quiet", "-size", "20m", "-fs", "HFS+", "-volname", "older", root / "older.dmg")
    run("/usr/bin/hdiutil", "attach", "-nobrowse", "-mountpoint", disk, root / "older.dmg")
    try:
        for _ in range(2):
            run(SEAL, "install", "--binary", ready_program(), "--to", disk / "Apps", folder)
            assert os.listdir(disk / "Apps") == ["Tiny Tool.app"]
        run("/usr/bin/codesign", "--verify", "--deep", "--strict", disk / "Apps/Tiny Tool.app")
        (folder / "\u00dcn\u00ef.txt").write_text("hi")
        with open(folder / "bloodseal.toml", "a") as settings:
            settings.write('resources = ["\u00dcn\u00ef.txt"]\n')
        said = run(SEAL, "install", "--binary", ready_program(), "--to", disk / "Apps", folder, code=1)
        assert "APFS" in said, said
        assert os.listdir(disk / "Apps") == ["Tiny Tool.app"]
        run("/usr/bin/codesign", "--verify", "--deep", "--strict", disk / "Apps/Tiny Tool.app")
    finally:
        close_disk(disk)


def installed_places(root):
    folder = project(root)
    name = f"bloodseal-test-{os.getpid()}"
    (root / "link").symlink_to("/Applications")
    (root / "inner").symlink_to("/Applications/Utilities")
    for place in (f"/Applications/{name}/deep", f"/applications/{name}", root / "link" / name, f"{root}/inner/../{name}", f"/tmp/../Applications/{name}"):
        assert "not building into" in run(SEAL, "build", "--binary", ready_program(), "--out", place, folder, code=1)
        assert not Path("/Applications", name).exists()
    run(SEAL, "build", "--binary", ready_program(), "--out", "Größe/new", folder, cwd=root)
    assert (root / "Größe/new/Tiny Tool.app").exists()


def outside_library(root):
    folder = project(root)
    (root / "lib.c").write_text("int f(void) { return 0; }\n")
    (root / "main.c").write_text("int f(void); int main(void) { return f(); }\n")
    lib = root / "libf.dylib"
    old = "-mmacosx-version-min=14.0"
    run("clang", old, "-dynamiclib", root / "lib.c", "-install_name", lib, "-o", lib)
    run("clang", old, root / "main.c", lib, "-o", root / "linked")
    assert "warning" in run(SEAL, "build", "--binary", root / "linked", folder)
    assert "other Macs won't have" in run(SEAL, "dmg", "--no-build", folder, code=1)
    assert "other Macs won't have" in run(SEAL, "doctor", folder, code=1)


def bundled_libraries(root):
    """Libraries that macOS doesn't have, copied into the app with the ones they load."""
    folder = project(root, "bundle_libraries = true\n")
    old, away = "-mmacosx-version-min=14.0", root / "li bs"
    (away / "deep").mkdir(parents=True)
    (away / "real").mkdir()
    (root / "deep.c").write_text("int deep(void) { return 7; }\n")
    (root / "f.c").write_text("int deep(void); int f(void) { return deep(); }\n")
    (root / "g.c").write_text("int deep(void); int g(void) { return deep(); }\n")
    (root / "main.c").write_text("int f(void); int g(void); int main(void) { return f() + g() == 14 ? 0 : 1; }\n")
    run("clang", old, "-dynamiclib", root / "deep.c", "-install_name", "@loader_path/deep/libdeep.dylib", "-o", away / "deep/libdeep.dylib")
    run("clang", old, "-dynamiclib", root / "f.c", away / "deep/libdeep.dylib", "-install_name", away / "libf.1.dylib", "-o", away / "real/libf.1.2.dylib")
    # As Homebrew has them: a link to a file nobody may write to. What it loads is next to that file.
    (away / "libf.1.dylib").symlink_to("real/libf.1.2.dylib")
    (away / "real/deep").symlink_to("../deep")
    (away / "real/libf.1.2.dylib").chmod(0o444)
    run("clang", old, "-dynamiclib", root / "g.c", away / "deep/libdeep.dylib", "-install_name", "@rpath/libg.dylib", "-o", away / "libg.dylib")
    linked = root / "linked"
    run("clang", old, root / "main.c", away / "libf.1.dylib", away / "libg.dylib", "-Wl,-rpath,@executable_path/li bs", "-o", linked)
    kept = linked.read_bytes()
    said = run(SEAL, "build", "--binary", linked, folder)
    assert "libdeep.dylib" in said and "warning" not in said, said
    app = folder / "dist/Tiny Tool.app"
    assert sorted(p.name for p in (app / "Contents/Frameworks").iterdir()) == ["libdeep.dylib", "libf.1.dylib", "libg.dylib"]
    assert linked.read_bytes() == kept
    assert "every library it needs is in the app" in run(SEAL, "doctor", folder)
    # Without the originals, as on another Mac.
    away.rename(root / "gone")
    run(app / "Contents/MacOS/tiny-tool")
    run(SEAL, "dmg", "--no-build", folder)
    assert "li bs/libf.1.dylib, which is not on this Mac" in run(SEAL, "build", "--binary", linked, folder, code=1)
    (root / "gone").rename(away)
    # The settings are part of what the app is made from.
    settings = folder / "bloodseal.toml"
    with_libraries = settings.read_text()
    settings.write_text(with_libraries.replace("bundle_libraries = true\n", ""))
    assert "changed since" in run(SEAL, "dmg", "--no-build", folder, code=1)
    assert "bundle_libraries = true" in run(SEAL, "dmg", "--binary", linked, folder, code=1)
    settings.write_text(with_libraries)
    # A library for a newer macOS than the app promises.
    run("clang", "-mmacosx-version-min=15.4", "-dynamiclib", root / "deep.c", "-install_name", "@loader_path/deep/libdeep.dylib", "-o", away / "deep/libdeep.dylib")
    assert "the library libdeep.dylib needs macOS 15.4" in run(SEAL, "build", "--binary", linked, folder)
    assert "the library libdeep.dylib needs macOS 15.4" in run(SEAL, "dmg", "--no-build", folder, code=1)
    # A certificate signs them too.
    home = signers(root / "home", "Tester")
    run(SEAL, "build", "--sign", "Tester", "--binary", linked, folder, env=home)
    for name in ("libdeep.dylib", "libf.1.dylib", "libg.dylib"):
        assert "Authority=Tester" in signature(app / "Contents/Frameworks" / name)
    run(app / "Contents/MacOS/tiny-tool")
    # A program that needs none.
    assert "Copied" not in run(SEAL, "build", "--binary", ready_program(), folder)
    assert not (app / "Contents/Frameworks").exists()


def many_libraries(root):
    """More libraries than go to a tool at once, among them some that are not signed right."""
    folder = project(root, "bundle_libraries = true\n")
    old, away = "-mmacosx-version-min=14.0", root / "libs"
    away.mkdir()
    (root / "one.c").write_text("int one(void) { return 1; }\n")
    run("clang", old, "-dynamiclib", root / "one.c", "-install_name", away / "lib0.dylib", "-Wl,-headerpad,0x1000", "-o", root / "one.dylib")
    names = [f"lib{i}.dylib" for i in range(205)]

    def named(name):
        shutil.copy(root / "one.dylib", away / name)
        run("install_name_tool", "-id", away / name, away / name)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(named, names))
    run("codesign", "--remove-signature", away / "lib7.dylib")
    (root / "main.c").write_text("int one(void); int main(void) { return one() - 1; }\n")
    linked = root / "linked"
    run("clang", old, root / "main.c", *[away / n for n in names], "-o", linked)
    run(SEAL, "build", "--binary", linked, folder)
    app = folder / "dist/Tiny Tool.app"
    copies = sorted((app / "Contents/Frameworks").iterdir())
    assert [p.name for p in copies] == sorted(names)
    said = run("otool", "-m", "-L", app / "Contents/MacOS/tiny-tool", *copies)
    assert str(away) not in said, said
    run("codesign", "--verify", "--strict", *copies)
    run("codesign", "--verify", "--deep", "--strict", app)
    away.rename(root / "gone")
    run(app / "Contents/MacOS/tiny-tool")


def bundled_frameworks(root):
    """Frameworks are copied whole, with only the version in use and nothing that is for compiling."""
    folder = project(root, "bundle_libraries = true\n")
    app, old, away = folder / "dist/Tiny Tool.app", "-mmacosx-version-min=14.0", root / "frame works"
    copies = app / "Contents/Frameworks"
    (root / "part.c").write_text("int part(void) { return 3; }\n")
    (root / "one.c").write_text("int part(void); int one(void) { return part(); }\n")
    (root / "flat.c").write_text("int flat(void) { return 4; }\n")
    (root / "main.c").write_text("int one(void); int flat(void); int main(void) { return one() + flat() == 7 ? 0 : 1; }\n")

    def framework(name, version, *code):
        home = away / f"{name}.framework"
        inside = home / "Versions" / version if version else home
        for part in ("Headers", "Modules", "Resources", "Helpers") if version else ("Headers",):
            (inside / part).mkdir(parents=True)
        (inside / "Headers/x.h").write_text("int x;\n")
        run("clang", old, "-dynamiclib", *code, "-install_name", f"@rpath/{(inside / name).relative_to(away)}", "-o", inside / name)
        details = {"CFBundleIdentifier": f"org.example.{name}", "CFBundleExecutable": name, "CFBundlePackageType": "FMWK", "CFBundleVersion": "1"}
        ((inside / "Resources" if version else inside) / "Info.plist").write_bytes(plistlib.dumps(details))
        if version:
            shutil.copy(ready_program(), inside / "Helpers/helper")
            current = home / "Versions/Current"
            current.unlink(missing_ok=True)
            current.symlink_to(version)
            for part in (name, "Headers", "Modules", "Resources"):
                if not (home / part).is_symlink():
                    (home / part).symlink_to(f"Versions/Current/{part}")
        return inside

    def build(code=0):
        return run(SEAL, "build", "--binary", linked, folder, code=code)

    # A part of the framework that its main library loads.
    sub = away / "One.framework/Versions/B/libpart.dylib"
    sub.parent.mkdir(parents=True)
    run("clang", old, "-dynamiclib", root / "part.c", "-install_name", "@loader_path/libpart.dylib", "-o", sub)
    one = framework("One", "B", root / "one.c", sub)
    flat = framework("Flat", "", root / "flat.c")
    # Another version, which is the current one here but not the one the program was linked to.
    framework("One", "C", root / "flat.c")
    linked = root / "linked"
    run("clang", old, root / "main.c", one / "One", flat / "Flat", f"-Wl,-rpath,{away}", "-o", linked)
    assert "other Macs won't have" in run(SEAL, "dmg", "--binary", linked, project(root / "without"), code=1)
    said = build()
    assert "One.framework" in said and "Flat.framework" in said and "warning" not in said, said
    assert sorted(p.name for p in copies.iterdir()) == ["Flat.framework", "One.framework"]
    assert sorted(p.name for p in (copies / "One.framework/Versions").iterdir()) == ["B", "Current"]
    assert sorted(p.name for p in (copies / "One.framework").iterdir()) == ["One", "Resources", "Versions"]
    assert not list(copies.rglob("Headers")) and not list(copies.rglob("Modules"))
    assert "every library it needs is in the app" in run(SEAL, "doctor", folder)
    # Without the originals, as on another Mac.
    away.rename(root / "gone")
    run(app / "Contents/MacOS/tiny-tool")
    run(SEAL, "dmg", "--no-build", folder)
    assert "which is not on this Mac" in build(code=1)
    (root / "gone").rename(away)
    # A certificate signs the framework and the programs in it.
    home = signers(root / "home", "Tester")
    run(SEAL, "build", "--sign", "Tester", "--binary", linked, folder, env=home)
    for part in ("One.framework", "One.framework/Versions/B/Helpers/helper", "One.framework/Versions/B/libpart.dylib", "Flat.framework"):
        assert "Authority=Tester" in signature(copies / part), part
    run(app / "Contents/MacOS/tiny-tool")
    # A framework for a newer macOS than the app promises.
    run("clang", "-mmacosx-version-min=15.4", "-dynamiclib", root / "flat.c", "-install_name", "@rpath/Flat.framework/Flat", "-o", flat / "Flat")
    assert "the library Flat needs macOS 15.4" in build()
    # A link to something other Macs won't have.
    (one / "Resources/data").symlink_to(root / "main.c")
    assert "the link Versions/B/Resources/data in One.framework leads out of the app" in build(code=1)


def helpers_libraries(root):
    """Programs and libraries among the resources get the libraries they load as well."""
    folder = project(root, 'resources = ["tools", "plug.dylib"]\n')
    old, away = "-mmacosx-version-min=14.0", root / "brew"
    tools = folder / "tools/deep er"
    tools.mkdir(parents=True)
    away.mkdir()
    (root / "deep.c").write_text("int deep(void) { return 7; }\n")
    (root / "f.c").write_text("int deep(void); int f(void) { return deep(); }\n")
    (root / "main.c").write_text("int f(void); int main(void) { return f() == 7 ? 0 : 1; }\n")
    (root / "load.c").write_text("#include <dlfcn.h>\nint main(int n, char **a) { return n < 2 || dlopen(a[1], RTLD_NOW) ? 0 : 3; }\n")
    run("clang", old, "-dynamiclib", root / "deep.c", "-install_name", "@rpath/libdeep.dylib", "-o", away / "libdeep.dylib")
    run("clang", old, "-dynamiclib", root / "f.c", away / "libdeep.dylib", "-install_name", away / "libf.dylib", "-Wl,-rpath,@loader_path", "-o", away / "libf.dylib")
    run("clang", old, root / "main.c", away / "libf.dylib", "-Wl,-headerpad_max_install_names", "-o", tools / "convert")
    # A library names itself first in its list, by a path that isn't there.
    run("clang", old, "-dynamiclib", root / "f.c", away / "libdeep.dylib", "-install_name", "/no/plug.dylib", f"-Wl,-rpath,{away}", "-Wl,-headerpad_max_install_names", "-o", folder / "plug.dylib")
    run("clang", old, root / "load.c", "-o", root / "load")
    originals = [(p, p.read_bytes()) for p in (tools / "convert", folder / "plug.dylib", away / "libf.dylib", away / "libdeep.dylib")]
    app = folder / "dist/Tiny Tool.app"
    inside = app / "Contents/Resources"

    said = run(SEAL, "build", "--binary", root / "load", folder)
    assert "note: plug.dylib, tools/deep er/convert in the resources can't run on other Macs, which don't have @rpath/libdeep.dylib" in said, said
    assert "add bundle_libraries = true" in said and "warning" not in said
    assert "in the resources can't run on other Macs" in run(SEAL, "doctor", folder)
    run(SEAL, "dmg", "--no-build", folder)

    settings = folder / "bloodseal.toml"
    settings.write_text(settings.read_text() + "bundle_libraries = true\n")
    home = signers(root / "home", "Tester")
    for signer in ("Tester", "-"):
        said = run(SEAL, "build", "--sign", signer, "--binary", root / "load", folder, env=home)
        assert "Copied libdeep.dylib, libf.dylib into the app" in said and "note" not in said, said
    assert sorted(p.name for p in (app / "Contents/Frameworks").iterdir()) == ["libdeep.dylib", "libf.dylib"]
    assert not list(inside.rglob("*.before"))
    assert [p.read_bytes() for p, _ in originals] == [b for _, b in originals]
    said = run(SEAL, "doctor", folder)
    assert "in the resources" not in said, said
    # Without the originals, as on another Mac.
    away.rename(root / "gone")
    run(inside / "tools/deep er/convert")
    run(app / "Contents/MacOS/tiny-tool", inside / "plug.dylib")
    run(SEAL, "dmg", "--no-build", folder)
    # What can't be copied stays as it was, and the app is still built.
    said = run(SEAL, "build", "--binary", root / "load", folder)
    assert "note: tools/deep er/convert stays as it was" in said and "which is not on this Mac" in said, said
    assert (inside / "tools/deep er/convert").read_bytes() == originals[0][1]
    assert not (app / "Contents/Frameworks").exists()
    assert "says why it could not copy" in run(SEAL, "doctor", folder)
    run(SEAL, "dmg", "--no-build", folder)


def helpers_same_name(root):
    """A copied library is the one that gets loaded, even when the app has another with its name."""
    folder = project(root, 'resources = ["tools", "bin", "lib"]\nbundle_libraries = true\n')
    old, away = "-mmacosx-version-min=14.0", root / "brew"
    for place in (away, folder / "tools", folder / "bin", folder / "lib"):
        place.mkdir()
    for number, to in ((1, away / "libz9.dylib"), (2, folder / "tools/libother.dylib"), (2, folder / "lib/libz9.dylib")):
        (root / "z.c").write_text(f"int {'z' if number == 1 else 'other'}(void) {{ return {number}; }}\n" + ("int z(void) { return 9; }\n" if number == 2 else ""))
        run("clang", old, "-dynamiclib", root / "z.c", "-install_name", to if number == 1 else "@rpath/libz9.dylib", "-o", to)
    # A link has the name here.
    (folder / "tools/libz9.dylib").symlink_to("libother.dylib")
    (root / "deep.c").write_text("int z(void); int deep(void) { return z(); }\n")
    run("clang", old, "-dynamiclib", root / "deep.c", away / "libz9.dylib", "-install_name", away / "libdeep.dylib", "-Wl,-headerpad_max_install_names", "-o", away / "libdeep.dylib")
    (root / "main.c").write_text("int z(void); int main(void) { return z() == 1 ? 0 : z(); }\n")
    (root / "far.c").write_text("int deep(void); int main(void) { return deep() == 1 ? 0 : deep(); }\n")
    (root / "both.c").write_text("int z(void); int other(void); int main(void) { return z() == 1 && other() == 2 ? 0 : 1; }\n")
    room = "-Wl,-headerpad_max_install_names"
    run("clang", old, root / "main.c", away / "libz9.dylib", room, "-Wl,-rpath,@loader_path", "-o", folder / "tools/near")
    run("clang", old, root / "far.c", away / "libdeep.dylib", room, "-Wl,-rpath,@loader_path", "-o", folder / "tools/far")
    run("clang", old, root / "both.c", away / "libz9.dylib", folder / "tools/libother.dylib", room, "-Wl,-rpath,@loader_path", "-o", folder / "tools/both")
    run("clang", old, root / "main.c", away / "libz9.dylib", room, "-Wl,-rpath,@loader_path/../lib", "-o", folder / "bin/ff")
    run("clang", old, "-arch", "arm64", "-arch", "x86_64", "-dynamiclib", root / "z.c", "-install_name", "@rpath/x.dylib", "-o", folder / "lib/both.dylib")
    run("clang", old, root / "main.c", away / "libz9.dylib", room, "-Wl,-rpath,@executable_path/../Resources/lib", "-o", root / "ready")
    for tool in ("near", "far", "both"):
        run(folder / "tools" / tool)
    app = folder / "dist/Tiny Tool.app"
    said = run(SEAL, "build", "--binary", root / "ready", folder)
    assert "Copied libdeep.dylib, libz9.dylib into the app" in said.replace("libz9.dylib, libdeep.dylib", "libdeep.dylib, libz9.dylib") and "note" not in said, said
    away.rename(root / "gone")
    for tool in ("tools/near", "tools/far", "tools/both", "bin/ff"):
        run(app / "Contents/Resources" / tool)
        # Its signature still has its own name.
        assert f"Identifier={Path(tool).name}\n" in signature(app / "Contents/Resources" / tool), signature(app / "Contents/Resources" / tool)
    run(app / "Contents/MacOS/tiny-tool")
    assert "No problems found" in run(SEAL, "doctor", folder)


def names_twice(root):
    """A library gets its own name in the app when something else there has the same one."""
    folder = project(root, 'resources = ["libs"]\nbundle_libraries = true\n')
    old, room, away = "-mmacosx-version-min=14.0", "-Wl,-headerpad_max_install_names", root / "brew"
    libs, app = folder / "libs", folder / "dist/Tiny Tool.app"
    libs.mkdir()
    away.mkdir()
    for number in (1, 9):
        (root / f"{number}.c").write_text(f"int x(void) {{ return {number}; }}\n")
    (root / "foo.c").write_text("int x(void); int foo(void) { return x(); }\n")
    (root / "main.c").write_text("int x(void); int main(void) { return x(); }\n")
    (root / "calls.c").write_text("int foo(void); int main(void) { return foo(); }\n")

    def library(source, to, name="", *more):
        to.parent.mkdir(parents=True, exist_ok=True)
        run("clang", old, room, "-dynamiclib", root / source, *more, "-install_name", name or to, "-o", to)

    def packed(program):
        said = run(SEAL, "build", "--binary", program, folder)
        assert "warning" not in said and "note" not in said, said
        away.rename(root / "gone")
        run(app / "Contents/MacOS/tiny-tool", code=1)
        assert "No problems found" in run(SEAL, "doctor", folder)
        (root / "gone").rename(away)

    # A framework, a program in the resources that is called the same, and the framework's own library
    # with the name of another one that it loads.
    library("1.c", away / "libz9.dylib")
    inside = away / "Foo.framework/Versions/A"
    library("foo.c", inside / "Foo", "", away / "libz9.dylib", "-Wl,-rpath,@loader_path/Libraries")
    library("9.c", inside / "Libraries/libz9.dylib", "@rpath/libz9.dylib")
    (inside / "Resources").mkdir()
    (inside / "Resources/Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": "com.test.foo", "CFBundleExecutable": "Foo", "CFBundlePackageType": "FMWK"}))
    (away / "Foo.framework/Versions/Current").symlink_to("A")
    for name in ("Foo", "Resources"):
        (away / "Foo.framework" / name).symlink_to(f"Versions/Current/{name}")
    shutil.copy(ready_program(), libs / "foo")
    run("clang", old, room, root / "calls.c", inside / "Foo", "-o", root / "calls")
    packed(root / "calls")
    run(SEAL, "dmg", "--no-build", folder)
    (libs / "foo").unlink()

    # Nothing leads the program to the other one, so it needs no room for a longer name.
    library("9.c", libs / "libz9.dylib", "@rpath/libz9.dylib")
    run("clang", old, root / "main.c", away / "libz9.dylib", "-o", root / "tight")
    packed(root / "tight")

    # An accent is one letter, or a letter and a mark. The disk takes the two for the same.
    (libs / "libz9.dylib").unlink()
    one, two = unicodedata.normalize("NFC", "libé.dylib"), unicodedata.normalize("NFD", "libé.dylib")
    library("1.c", away / one)
    library("9.c", libs / two, f"@rpath/{two}")
    run("clang", old, room, root / "main.c", away / one, "-o", libs / "tool", "-Wl,-rpath,@loader_path")
    shutil.copy(ready_program(), root / "ready")
    assert "note" not in run(SEAL, "build", "--binary", root / "ready", folder)
    away.rename(root / "gone")
    run(app / "Contents/Resources/libs/tool", code=1)


def helpers_signed_by_others(root):
    """A helper that comes with a good signature keeps it, whatever is in the helper."""
    folder = project(root, 'resources = ["Helper.app", "Other.app"]\n')
    data = plistlib.dumps({"CFBundleIdentifier": "com.test.words", "CFBundlePackageType": "BNDL"})
    for name in ("Helper", "Other"):
        helper = folder / f"{name}.app/Contents"
        framework = helper / "Frameworks/Foo.framework"
        (helper / "MacOS").mkdir(parents=True)
        (helper / "Resources/Template.app/Contents").mkdir(parents=True)
        (framework / "Versions/A/Resources/Kit_Kit.bundle/Contents").mkdir(parents=True)
        (helper / "Info.plist").write_bytes(plistlib.dumps({"CFBundleExecutable": "helper", "CFBundleIdentifier": "com.test.helper", "CFBundlePackageType": "APPL"}))
        (helper / "Resources/Template.app/Contents/Info.plist").write_bytes(data)
        (framework / "Versions/A/Resources/Kit_Kit.bundle/Contents/Info.plist").write_bytes(data)
        (framework / "Versions/A/Resources/Info.plist").write_bytes(plistlib.dumps({"CFBundleExecutable": "Foo", "CFBundleIdentifier": "com.test.foo", "CFBundlePackageType": "FMWK"}))
        (framework / "Versions/Current").symlink_to("A")
        for part in ("Foo", "Resources"):
            (framework / part).symlink_to(f"Versions/Current/{part}")
        shutil.copy(ready_program(), helper / "MacOS/helper")
        shutil.copy(ready_program(), framework / "Versions/A/Foo")
    for path in ("Helper.app/Contents/Frameworks/Foo.framework", "Helper.app", "Other.app/Contents/Frameworks/Foo.framework"):
        run("codesign", "--force", "--sign", "-", "--options", "runtime", folder / path)
    run(SEAL, "build", "--binary", ready_program(), folder)
    built = folder / "dist/Tiny Tool.app"
    run("codesign", "--verify", "--deep", "--strict", built)

    def mark(path):
        return [line for line in signature(path).splitlines() if line.startswith(("CDHash=", "CodeDirectory"))]
    for path in ("Helper.app", "Helper.app/Contents/Frameworks/Foo.framework", "Other.app/Contents/Frameworks/Foo.framework"):
        assert len(mark(folder / path)) == 2 and mark(folder / path) == mark(built / "Contents/Resources" / path), path
    run("codesign", "--verify", "--strict", built / "Contents/Resources/Other.app")
    # One that was changed since gets a new signature.
    (folder / "Helper.app/Contents/Resources/more").write_text("more")
    run(SEAL, "build", "--binary", ready_program(), folder)
    run("codesign", "--verify", "--deep", "--strict", built / "Contents/Resources/Helper.app")


def helpers_left_alone(root):
    """Programs among the resources that need nothing from outside the app stay as they are."""
    folder = project(root, 'resources = ["bin", "lib"]\nbundle_libraries = true\n')
    old = "-mmacosx-version-min=14.0"
    (folder / "bin").mkdir()
    (folder / "lib").mkdir()
    (root / "deep.c").write_text("int deep(void) { return 7; }\n")
    (root / "main.c").write_text("int deep(void); int main(void) { return deep() == 7 ? 0 : 1; }\n")
    run("clang", old, "-dynamiclib", root / "deep.c", "-install_name", "@rpath/libdeep.dylib", "-o", folder / "lib/libdeep.dylib")
    run("clang", old, root / "main.c", folder / "lib/libdeep.dylib", "-Wl,-rpath,@executable_path/../lib", "-o", folder / "bin/tool")
    # Its loader is the one that knows where this is.
    run("clang", old, "-dynamiclib", "-undefined", "dynamic_lookup", root / "main.c", folder / "lib/libdeep.dylib", "-o", folder / "lib/module.so")
    app = folder / "dist/Tiny Tool.app"
    said = run(SEAL, "build", "--binary", ready_program(), folder)
    assert "note" not in said and "Copied" not in said, said
    for name in ("bin/tool", "lib/libdeep.dylib", "lib/module.so"):
        assert (app / "Contents/Resources" / name).read_bytes() == (folder / name).read_bytes(), name
    run(app / "Contents/Resources/bin/tool")
    assert "in the resources" not in run(SEAL, "doctor", folder)
    # One for a newer macOS than the app promises.
    c_program(folder / "bin/new", "15.4")
    (folder / "bin/new.c").unlink()
    said = run(SEAL, "build", "--binary", ready_program(), folder)
    assert 'note: bin/new in the resources can need macOS 15.4, but the app says 15.0' in said and 'min_macos = "15.4"' in said, said
    assert "can need macOS 15.4" in run(SEAL, "doctor", folder)
    run(SEAL, "dmg", "--no-build", folder)


def helpers_all_or_nothing(root):
    """A program among the resources gets all it needs, or stays as it was, and never harms anything else."""
    old = "-mmacosx-version-min=14.0"
    both = ("-arch", "arm64", "-arch", "x86_64")
    folder = project(root, 'resources = ["tools"]\nbundle_libraries = true\n')
    tools, app = folder / "tools", folder / "dist/Tiny Tool.app"
    tools.mkdir()

    def library(to, code, *more, name=None):
        to.parent.mkdir(exist_ok=True)
        (root / "code.c").write_text(code)
        run("clang", old, "-dynamiclib", root / "code.c", *more, "-install_name", name or to, "-o", to)
        return to

    def program(to, code, *more):
        (root / "code.c").write_text(code)
        run("clang", old, root / "code.c", *more, "-o", to)
        # The linker signs only the part for Apple's processors. With a whole signature, bloodseal has
        # no reason to change the file.
        run("codesign", "--force", "--sign", "-", to)
        return to

    def build(binary):
        shutil.rmtree(tools)
        shutil.copytree(root / "tools", tools)
        said = run(SEAL, "build", "--binary", binary, folder)
        run("codesign", "--verify", "--deep", "--strict", app)
        run(SEAL, "dmg", "--no-build", folder)
        return said

    def same(name):
        return (app / "Contents/Resources/tools" / name).read_bytes() == (root / "tools" / name).read_bytes()
    (root / "tools").mkdir()
    kept = root / "tools"

    # Files next to a program that have the names bloodseal could have used for its own.
    one = library(root / "a/libone.dylib", "int one(void) { return 1; }", *both)
    program(kept / "conv", "int one(void); int main(void) { return one(); }", one, *both)
    for name in ("conv.arm64", "conv.x86_64", "conv.before"):
        (kept / name).write_text(name)
    said = build(ready_program())
    assert "Copied libone.dylib" in said and "stays" not in said, said
    assert sorted(os.listdir(app / "Contents/Resources/tools")) == ["conv", "conv.arm64", "conv.before", "conv.x86_64"]
    assert same("conv.arm64") and same("conv.x86_64") and same("conv.before") and not same("conv")
    with hidden(one):
        run(app / "Contents/Resources/tools/conv", code=1)

    # Two libraries of one name, the second a step further on.
    z1 = library(root / "a/libz9.dylib", "int z(void) { return 1; }")
    z2 = library(root / "b/libz9.dylib", "int z(void) { return 2; }")
    x = library(root / "b/libx9.dylib", "int z(void); int x(void) { return z(); }", z2)
    main = program(root / "main", "int z(void); int main(void) { return z() == 1 ? 0 : 9; }", z1)
    program(kept / "clash", "int x(void); int main(void) { return x(); }", x)
    said = build(main)
    assert "note: tools/clash stays as it was: the app needs two libraries called libz9.dylib" in said, said
    assert same("clash") and sorted(os.listdir(app / "Contents/Frameworks")) == ["libone.dylib", "libz9.dylib"]
    run(app / "Contents/Resources/tools/clash", code=2)
    run(app / "Contents/MacOS/tiny-tool")
    (kept / "clash").unlink()

    # A library whose own library is gone, first of two that a universal program needs.
    gone = library(root / "b/libgone.dylib", "int gone(void) { return 1; }", *both)
    half = library(root / "b/libhalf.dylib", "int gone(void); int half(void) { return gone(); }", gone, *both)
    program(kept / "broken", "int one(void); int half(void); int main(void) { return one() + half(); }", one, half, *both)
    gone.unlink()
    said = build(main)
    assert "note: tools/broken stays as it was: the app needs " in said and "libgone.dylib, which is not on this Mac" in said, said
    assert same("broken") and sorted(os.listdir(app / "Contents/Frameworks")) == ["libone.dylib", "libz9.dylib"]
    assert sorted(os.listdir(app / "Contents/Resources/tools")) == ["broken", "conv", "conv.arm64", "conv.before", "conv.x86_64"]
    for path in kept.iterdir():
        path.unlink()

    # Only a program that failed needed anything: no empty folder stays.
    program(kept / "tool (1)", "int half(void); int main(void) { return half(); }", half)
    said = build(ready_program())
    assert "note: tools/tool (1) stays as it was" in said and not (app / "Contents/Frameworks").exists(), said
    (kept / "tool (1)").unlink()

    # Names that end like the part of an archive, in a folder nobody may write to.
    odd = library(root / "a/libodd (2)", "int odd(void) { return 5; }")
    program(kept / "tool (1)", "int odd(void); int main(void) { return odd(); }", odd)
    kept.chmod(0o555)
    try:
        said = build(ready_program())
    finally:
        kept.chmod(0o755)
        tools.chmod(0o755)
    assert "Copied libodd (2) into the app" in said and "note: " not in said, said
    with hidden(odd):
        run(app / "Contents/Resources/tools/tool (1)", code=5)
    assert "in the resources" not in run(SEAL, "doctor", folder)
    (kept / "tool (1)").unlink()

    # A library for a newer macOS, which only a resource needs, doesn't hold the .dmg back.
    new = root / "a/libnew.dylib"
    (root / "code.c").write_text("int new(void) { return 3; }")
    run("clang", "-mmacosx-version-min=15.4", "-dynamiclib", root / "code.c", "-install_name", new, "-o", new)
    (root / "code.c").write_text("int new(void); int main(void) { return new(); }")
    run("clang", old, "-Wno-everything", root / "code.c", new, "-o", kept / "modern")
    said = build(ready_program())
    assert "note: libnew.dylib, copied into the app for the resources, can need macOS 15.4, but the app says 15.0" in said and "warning" not in said, said
    assert "can need macOS 15.4" in run(SEAL, "doctor", folder)


def helpers_notes(root):
    """Notes about the resources name what is really missing, and only that."""
    old = "-mmacosx-version-min=14.0"
    folder = project(root, 'resources = ["tools", "other"]\n')
    tools, other, app = folder / "tools", folder / "other", folder / "dist/Tiny Tool.app"
    tools.mkdir()
    other.mkdir()
    (root / "q.c").write_text("int q(void) { return 1; }\n")
    (root / "main.c").write_text("int q(void); int main(void) { return q(); }\n")
    (root / "plug.c").write_text("int q(void); int plug(void) { return q(); }\n")

    # An unrelated library of the same name doesn't help a program.
    run("clang", old, "-dynamiclib", root / "q.c", "-install_name", "@rpath/libq.dylib", "-o", other / "libq.dylib")
    run("clang", old, root / "main.c", other / "libq.dylib", "-Wl,-rpath,@executable_path/lib", "-o", tools / "lost")
    said = run(SEAL, "build", "--binary", ready_program(), folder)
    assert "note: tools/lost in the resources can't run on other Macs, which don't have @rpath/libq.dylib" in said, said
    config = folder / "bloodseal.toml"
    config.write_text(config.read_text() + "bundle_libraries = true\n")
    said = run(SEAL, "build", "--binary", ready_program(), folder)
    assert "note: tools/lost stays as it was: the app needs @rpath/libq.dylib, which is not on this Mac" in said, said
    config.write_text(config.read_text().replace("bundle_libraries = true\n", ""))
    (tools / "lost").unlink()

    # The way out of the app, to something that is there on this Mac.
    vendor = folder / "vendor"
    vendor.mkdir()
    run("clang", old, "-dynamiclib", root / "q.c", "-install_name", "@loader_path/../../../../../vendor/libv.dylib", "-o", vendor / "libv.dylib")
    run("clang", old, root / "main.c", vendor / "libv.dylib", "-o", tools / "leaves")
    said = run(SEAL, "build", "--binary", ready_program(), folder)
    run(app / "Contents/Resources/tools/leaves", code=1)
    assert "note: tools/leaves in the resources can't run on other Macs, which don't have @loader_path/../../../../../vendor/libv.dylib" in said, said
    (tools / "leaves").unlink()

    # What a debugger or a linker wants, for a newer macOS than the app promises.
    new = "-mmacosx-version-min=15.4"
    run("clang", new, "-g", "-dynamiclib", root / "q.c", "-o", root / "libd.dylib")
    shutil.copytree(root / "libd.dylib.dSYM", tools / "libd.dylib.dSYM")
    run("clang", new, "-c", root / "q.c", "-o", tools / "object")
    said = run(SEAL, "build", "--binary", ready_program(), folder)
    assert "note: " not in said, said

    # A plugin finds its library the way the app's program does, and one in a framework next to it.
    shared = root / "shared"
    shared.mkdir()
    run("clang", old, "-dynamiclib", root / "q.c", "-install_name", "@rpath/libs.dylib", "-o", shared / "libs.dylib")
    run("clang", old, root / "main.c", shared / "libs.dylib", f"-Wl,-rpath,{shared}", "-o", root / "main")
    run("clang", old, "-dynamiclib", root / "plug.c", shared / "libs.dylib", "-install_name", "plug.dylib", "-o", tools / "plug.dylib")
    config.write_text(config.read_text() + "bundle_libraries = true\n")
    said = run(SEAL, "build", "--binary", root / "main", folder)
    assert "Copied libs.dylib into the app" in said and "note: " not in said, said
    assert "@rpath/libs.dylib" in run("otool", "-L", app / "Contents/Resources/tools/plug.dylib")
    assert "in the resources" not in run(SEAL, "doctor", folder)
    run(SEAL, "dmg", "--no-build", folder)


def terminal_command(root):
    """`command` starts the app's program from the terminal, and the program still knows which app it is in."""
    name = "Ann's $HOME Tool"
    folder = project(root, 'command = "tiny"\n', name=name)
    (root / "who.m").write_text("""#import <Foundation/Foundation.h>
int main(int count, char **words) {
    printf("%s", (NSBundle.mainBundle.bundleIdentifier ?: @"no app").UTF8String);
    for (int i = 1; i < count; i++) printf("|%s", words[i]);
    return 3;
}
""")
    who = root / "who"
    run("/usr/bin/clang", "-mmacosx-version-min=14.0", root / "who.m", "-framework", "Foundation", "-o", who)
    home, apps, other = root / "home", root / "apps", root / "other"
    own = home / ".local/bin"
    other.mkdir()

    def install(*path, code=0):
        return run(SEAL, "install", "--binary", who, "--to", apps, folder, code=code, env={**ENV, "HOME": str(home), "PATH": ":".join(map(str, path))})
    app = apps / f"{name}.app"
    script = app / "Contents/Resources/bin/tiny"

    # Nowhere to put a link: the line it prints makes one.
    said = install("/usr/bin", "/bin", own)
    line = said.split("run: ")[1].strip()
    assert line.startswith("sudo mkdir -p /usr/local/bin && sudo ln -s ") and "add /usr/local/bin to your PATH and run: " in said, said
    by_hand = root / "by hand"
    run("/bin/sh", "-c", line.split("&& sudo ")[1].replace("/usr/local/bin/tiny", f"'{by_hand}'"))
    assert run(by_hand, "a b", "$x", "", code=3) == "com.test.tiny|a b|$x|"

    # In a folder of your own on the PATH, and again for the next version.
    own.mkdir(parents=True)
    for _ in range(2):
        said = install("/usr/bin", "/bin", other, own)
        assert f"Type tiny in the terminal to start it (linked in {own})" in said, said
        assert os.readlink(own / "tiny") == str(script) and os.listdir(other) == []
    assert run("/bin/sh", "-c", "tiny 'a  b'", env={**ENV, "PATH": f"/bin:{own}"}, code=3) == "com.test.tiny|a  b"
    (other / "again").symlink_to("../home/.local/bin/tiny")
    assert run("/bin/sh", "-c", "./again", cwd=other, code=3) == "com.test.tiny"
    assert run("./tiny", cwd=script.parent, code=3) == "com.test.tiny"
    assert run("/bin/sh", "tiny", cwd=script.parent, code=3) == "com.test.tiny"
    # Through a folder that is a link itself, and with a setting that makes `cd` look elsewhere.
    (root / "deep/er").mkdir(parents=True)
    (root / "deep/er/tiny").symlink_to(f"../../apps/{name}.app/Contents/Resources/bin/tiny")
    (root / "short").symlink_to("deep/er")
    assert run("short/tiny", cwd=root, env={**ENV, "CDPATH": f"{root}:/"}, code=3) == "com.test.tiny"
    assert run(f"apps/{name}.app/Contents/Resources/bin/tiny", cwd=root, env={**ENV, "CDPATH": f"{root}:/"}, code=3) == "com.test.tiny"
    run("/usr/bin/codesign", "--verify", "--deep", "--strict", app)

    # A shell passes over a folder of that name, and one it can't open. A link to the link is fine too.
    (other / "tiny").mkdir()
    shut = root / "shut"
    shut.mkdir(mode=0)
    assert f"Type tiny in the terminal to start it (linked in {own})" in install(shut, other, own)
    (other / "tiny").rmdir()
    (other / "tiny").symlink_to("again")
    assert f"Type tiny in the terminal to start it (linked in {other})" in install(other, own)
    (other / "tiny").unlink()

    # Someone else's command stays, wherever on the PATH it is. A shell passes over what it can't run.
    (other / "tiny").write_text("mine")
    (own / "tiny").unlink()
    assert f"Type tiny in the terminal to start it (linked in {own})" in install(other, own)
    (other / "tiny").chmod(0o755)
    assert f"note: {other}/tiny is another command" in install(other, own)
    assert f"Type tiny in the terminal to start it (linked in {own})" in install(own, other)
    (own / "tiny").unlink()
    assert f"note: {other}/tiny is another command" in install(own, other)
    assert not os.path.lexists(own / "tiny")
    (own / "tiny").symlink_to("/nowhere/at/all")
    assert "add /usr/local/bin to your PATH and run: " in install("/usr/bin", own)
    assert os.readlink(own / "tiny") == "/nowhere/at/all" and (other / "tiny").read_text() == "mine"

    # So does the command of another app with the same name. An older copy of this one gives way.
    twin = root / f"twin/{name}.app"
    shutil.copytree(app, twin)
    (own / "tiny").unlink()
    (own / "tiny").symlink_to(twin / "Contents/Resources/bin/tiny")
    info = plistlib.loads((twin / "Contents/Info.plist").read_bytes())
    (twin / "Contents/Info.plist").write_bytes(plistlib.dumps({**info, "CFBundleIdentifier": "com.other.tool"}))
    assert f"note: {own}/tiny is another command" in install("/usr/bin", own)
    assert os.readlink(own / "tiny") == str(twin / "Contents/Resources/bin/tiny")
    (twin / "Contents/Info.plist").write_bytes(plistlib.dumps(info))
    own.chmod(0o555)
    said = install("/usr/bin", own)
    assert f"run: sudo ln -sfh '" in said and said.rstrip().endswith(f" '{own}/tiny'"), said
    own.chmod(0o755)
    assert f"linked in {own}" in install("/usr/bin", own)
    assert os.readlink(own / "tiny") == str(script)
    # A link that is right already needs no password.
    own.chmod(0o555)
    assert f"Type tiny in the terminal to start it (linked in {own})" in install("/usr/bin", own)
    own.chmod(0o755)
    # Homebrew's own folder is Homebrew's to change.
    (other / "tiny").unlink()
    (other / "tiny").symlink_to(twin / "Contents/Resources/bin/tiny")
    assert f"note: typing tiny starts {twin}" in install(other, own)
    # What is in /usr/local/bin counts, on the PATH or not.
    settings = folder / "bloodseal.toml"
    plain = settings.read_text()
    for there in sorted(os.listdir("/usr/local/bin") if os.path.isdir("/usr/local/bin") else []):
        if there.isalnum() and there.isascii():
            settings.write_text(plain.replace('"tiny"', f'"{there}"'))
            assert f"note: /usr/local/bin/{there} is another command" in install("/usr/bin")
            break

    # The link goes when the command gets another name.
    settings.write_text(plain)
    install("/usr/bin", own)
    settings.write_text(plain.replace('"tiny"', '"tiny2"'))
    said = install("/usr/bin", own)
    assert f"Took away {own}/tiny:" in said and f"Type tiny2 in the terminal to start it (linked in {own})" in said, said
    assert os.listdir(own) == ["tiny2"]
    # Even when the folder is a link itself.
    own.rename(root / "my commands")
    own.symlink_to(root / "my commands")
    settings.write_text(plain)
    assert f"Took away {own}/tiny2:" in install("/usr/bin", own)
    assert os.listdir(own) == ["tiny"]

    # A `bin` among the resources shares its folder, unless a file has the command's name.
    (folder / "bin").mkdir()
    (folder / "bin/helper.txt").write_text("x")
    settings.write_text('resources = ["bin"]\n' + settings.read_text())
    install("/usr/bin")
    assert sorted(os.listdir(script.parent)) == ["helper.txt", "tiny"]
    (folder / "bin/Tiny").write_text("x")
    assert "already has a file called tiny" in install("/usr/bin", code=1)
    shutil.rmtree(folder / "bin")
    (folder / "bin").write_text("x")
    assert 'the resource "bin" is a file' in install("/usr/bin", code=1)
    settings.write_text(settings.read_text().replace('"tiny"', '"ti ny"'))
    assert "can't be a command" in install("/usr/bin", code=1)


def library_search(root):
    """Libraries are found the way macOS finds them, and only for the processors the program runs on."""
    folder = project(root, "bundle_libraries = true\n")
    app = folder / "dist/Tiny Tool.app"
    (root / "one.c").write_text("int one(void) { return 1; }\n")
    (root / "main.c").write_text("int one(void); int main(void) { return one() == 1 ? 0 : 1; }\n")
    old, arm, intel = "-mmacosx-version-min=14.0", ("-arch", "arm64"), ("-arch", "x86_64")

    def library(archs, path, *more, name="@rpath/libone.dylib"):
        path.parent.mkdir(parents=True, exist_ok=True)
        run("clang", old, *archs, "-dynamiclib", root / "one.c", "-install_name", name, *more, "-o", path)
        return path

    def program(name, archs, *more, main="main.c"):
        run("clang", old, *archs, root / main, *more, "-o", root / name)
        return root / name

    def build(binary, code=0):
        return run(SEAL, "build", "--binary", binary, folder, code=code)

    # The first folder has one for another processor, which macOS passes over.
    library(intel, root / "intel/libone.dylib")
    right = library(arm, root / "arm (new)/libone.dylib")
    two = program("two", arm, right, f"-Wl,-rpath,{root}/intel", f"-Wl,-rpath,{root}/arm (new)")
    assert "warning" not in build(two)
    run(app / "Contents/MacOS/tiny-tool")
    assert run("/usr/bin/lipo", "-archs", app / "Contents/Frameworks/libone.dylib").strip() == "arm64"
    # The app no longer looks in this Mac's folders, where it would find the original.
    assert f"path {root}" not in run("/usr/bin/otool", "-l", app / "Contents/MacOS/tiny-tool")

    # Not even when the program lists such a folder twice, which only some linkers allow.
    twice = program("twice", arm, right, f"-Wl,-rpath,{root}/arm (new)", f"-Wl,-rpath,{root}/arm (neu)")
    twice.write_bytes(twice.read_bytes().replace(b"arm (neu)", b"arm (new)"))
    run("/usr/bin/codesign", "--force", "--sign", "-", twice)
    assert run("/usr/bin/otool", "-l", twice).count(f"path {root}/arm (new)") == 2
    build(twice)
    assert f"path {root}" not in run("/usr/bin/otool", "-l", app / "Contents/MacOS/tiny-tool")

    # A program for two processors needs both, in a build and in an app that was changed later.
    both = library((*arm, *intel), root / "both/libone.dylib")
    wide = program("wide", (*arm, *intel), both, f"-Wl,-rpath,{root}/both")
    build(wide)
    shutil.copy(right, app / "Contents/Frameworks/libone.dylib")
    run("/usr/bin/codesign", "--force", "--sign", "-", app / "Contents/Frameworks/libone.dylib", app)
    assert "is not for x86_64" in run(SEAL, "doctor", folder, code=1)
    assert "is not for x86_64" in run(SEAL, "zip", "--no-build", folder, code=1)
    shutil.copy(right, both)
    assert "libone.dylib is not for x86_64" in build(wide, code=1)

    # What a library needs on a processor that the program isn't for is no matter.
    (root / "part.c").write_text("""#ifdef __x86_64__
int nowhere(void); int one(void) { return nowhere(); }
#else
int one(void) { return 1; }
#endif
""")
    library(intel, root / "nowhere.dylib", "-Done=nowhere", name="/nowhere/lib.dylib")
    parts = root / "parts/libone.dylib"
    parts.parent.mkdir()
    run("clang", old, *arm, "-dynamiclib", root / "part.c", "-install_name", parts, "-o", root / "a.dylib")
    run("clang", old, *intel, "-dynamiclib", root / "part.c", root / "nowhere.dylib", "-install_name", parts, "-o", root / "x.dylib")
    run("/usr/bin/lipo", "-create", root / "a.dylib", root / "x.dylib", "-output", parts)
    assert "warning" not in build(program("half", arm, parts))
    run(app / "Contents/MacOS/tiny-tool")

    # macOS's own libraries have no files. The one that may be missing is missing.
    library(arm, root / "gone/libgone.dylib", "-Done=gone", name="@rpath/libgone.dylib")
    (root / "z.c").write_text("""const char *zlibVersion(void); int one(void); extern int gone(void) __attribute__((weak_import));
int main(void) { return zlibVersion() && one() && !gone ? 0 : 1; }
""")
    system = program("system", arm, "-lz", right, "-Wl,-weak_library," + str(root / "gone/libgone.dylib"),
                     f"-Wl,-rpath,{root}/arm (new)", "-Wl,-rpath,/usr/lib", main="z.c")
    run("/usr/bin/install_name_tool", "-change", "/usr/lib/libz.1.dylib", "@rpath/libz.1.dylib", system)
    run("/usr/bin/codesign", "--force", "--sign", "-", system)
    run(system)
    said = build(system)
    assert "Copied libone.dylib into" in said and "warning" not in said, said
    run(app / "Contents/MacOS/tiny-tool")
    assert "every library it needs is in the app" in run(SEAL, "doctor", folder)

    # A folder that only the first library in a chain names counts for the last one.
    (root / "b.c").write_text("int one(void); int b(void) { return one(); }\n")
    (root / "a.c").write_text("int b(void); int a(void) { return b(); }\n")
    (root / "chain.c").write_text("int a(void); int main(void) { return a() == 1 ? 0 : 1; }\n")
    run("clang", old, *arm, "-dynamiclib", root / "b.c", right, "-install_name", root / "libb.dylib", "-o", root / "libb.dylib")
    run("clang", old, *arm, "-dynamiclib", root / "a.c", root / "libb.dylib", "-install_name", root / "liba.dylib", f"-Wl,-rpath,{root}/arm (new)", "-o", root / "liba.dylib")
    chain = program("chain", arm, root / "liba.dylib", main="chain.c")
    run(chain)
    build(chain)
    run(app / "Contents/MacOS/tiny-tool")

    # A program with little room for longer names, as Blood's are.
    many = []
    for i in range(8):
        many.append(library(arm, root / f"many/liblamp{i}.dylib", f"-Done=lamp{i}", name=f"@rpath/liblamp{i}.dylib"))
    (root / "many.c").write_text("".join(f"int lamp{i}(void); " for i in range(8)) + "int main(void) { return " + " + ".join(f"lamp{i}()" for i in range(8)) + " == 8 ? 0 : 1; }\n")
    tight = program("tight", arm, *many, f"-Wl,-rpath,{root}/many", "-Wl,-headerpad,0", main="many.c")
    build(tight)
    (root / "many").rename(root / "away")
    run(app / "Contents/MacOS/tiny-tool")


def unusual_libraries(root):
    """One library under two names, one per processor, and folders of this Mac in every place they can be."""
    folder = project(root, "bundle_libraries = true\n")
    app = folder / "dist/Tiny Tool.app"
    program, copies = app / "Contents/MacOS/tiny-tool", app / "Contents/Frameworks"
    old, libs = "-mmacosx-version-min=14.0", root / "libs"
    (libs / "opt").mkdir(parents=True)

    def library(name, arch="arm64", *more, code=None, at=None):
        source = root / f"{name}.c"
        source.write_text(code or f"int {name}(void) {{ return 1; }}\n")
        run("clang", old, "-arch", arch, "-dynamiclib", source, "-install_name", at or f"@rpath/lib{name}.dylib", *more, "-o", libs / f"lib{name}.dylib")
        return libs / f"lib{name}.dylib"

    def linked(name, arch, code, *more):
        (root / f"{name}.c").write_text(code)
        run("clang", old, "-arch", arch, root / f"{name}.c", *more, "-o", root / name)
        return root / name

    def ready(binary):
        said = run(SEAL, "build", "--binary", binary, folder)
        assert "warning" not in said, said
        run("/usr/bin/codesign", "--verify", "--deep", "--strict", app)
        run(SEAL, "doctor", folder)
        libs.rename(root / "away")
        run(program)
        (root / "away").rename(libs)
        for file in [program, *(copies.iterdir() if copies.exists() else [])]:
            assert str(root) not in run("/usr/bin/otool", "-m", "-arch", "all", "-l", file).replace(f"{file}", ""), file

    # Two names for one file. macOS refuses a program that names the same library twice.
    one = library("one", at=libs / "libone.dylib")
    (root / "opt.c").write_text("int opt(void) { return 1; }\n")
    run("clang", old, "-dynamiclib", root / "opt.c", "-install_name", libs / "opt/libone.dylib", "-o", root / "stub.dylib")
    main = "int one(void); int opt(void) __attribute__((weak_import)); int main(void) { return one() == 1 && !opt ? 0 : 1; }\n"
    twice = linked("twice", "arm64", main, one, root / "stub.dylib")
    (libs / "opt/libone.dylib").symlink_to("../libone.dylib")
    run(twice)
    ready(twice)
    assert [p.name for p in copies.iterdir()] == ["libone.dylib"]

    # Each processor's part with its own library, which loads another one, and its own folder.
    parts = []
    for arch, name in (("arm64", "arm"), ("x86_64", "intel")):
        deep = library(f"deep{name}", arch)
        more = library(name, arch, deep, f"-Wl,-rpath,{libs}", code=f"int deep{name}(void); int {name}(void) {{ return deep{name}(); }}\n")
        (root / f"only {name}").mkdir()
        parts.append(linked(f"part{name}", arch, f"int {name}(void); int main(void) {{ return {name}() == 1 ? 0 : 1; }}\n", more, f"-Wl,-rpath,{libs}", f"-Wl,-rpath,{root}/only {name}"))
    run("/usr/bin/lipo", "-create", *parts, "-output", root / "parts")
    ready(root / "parts")
    assert run("/usr/bin/lipo", "-archs", program).split() == ["x86_64", "arm64"] and len(list(copies.iterdir())) == 4
    assert [p.name for p in program.parent.iterdir()] == ["tiny-tool"]

    # A library put together from two builds, each with its own name for itself. One is for other Macs.
    halves = [library(f"half{arch}", arch, "-Wl,-headerpad_max_install_names", code="int half(void) { return 1; }\n", at=at) for arch, at in (("arm64", libs / "libhalf.dylib"), ("x86_64", "/usr/local/nowhere/libhalf.dylib"))]
    run("/usr/bin/lipo", "-create", *halves, "-output", libs / "libhalf.dylib")
    both = [linked(f"half{arch}", arch, "int half(void); int main(void) { return half() == 1 ? 0 : 1; }\n", libs / "libhalf.dylib", "-Wl,-headerpad_max_install_names") for arch in ("arm64", "x86_64")]
    run("/usr/bin/install_name_tool", "-change", "/usr/local/nowhere/libhalf.dylib", libs / "libhalf.dylib", both[1])
    run("/usr/bin/lipo", "-create", *both, "-output", root / "halves")
    ready(root / "halves")
    assert [p.name for p in copies.iterdir()] == ["libhalf.dylib"]
    assert "nowhere" not in run("/usr/bin/otool", "-arch", "all", "-l", copies / "libhalf.dylib")

    # One with the name that otool gives to a part of the one before it.
    inner = library("inner", at=libs / "libinner.dylib")
    fat = [library(f"fat{arch}", arch, *more, code=code, at=libs / "fat") for arch, code, more in (
        ("arm64", "int inner(void); int fat(void) { return inner(); }\n", [inner, "-Wl,-headerpad_max_install_names"]), ("x86_64", "int fat(void) { return 1; }\n", []))]
    run("/usr/bin/lipo", "-create", *fat, "-output", libs / "fat")
    odd = library("odd", at=libs / "fat (architecture arm64)")
    odd.rename(libs / "fat (architecture arm64)")
    ready(linked("names", "arm64", "int fat(void); int odd(void); int main(void) { return fat() + odd() == 2 ? 0 : 1; }\n", libs / "fat", libs / "fat (architecture arm64)", "-Wl,-headerpad_max_install_names"))
    assert sorted(p.name for p in copies.iterdir()) == ["fat", "fat (architecture arm64)", "libinner.dylib"]

    # A library that is missing, and may be, leaves nothing to copy.
    gone = library("gone")
    maybe = linked("maybe", "arm64", "extern int gone(void) __attribute__((weak_import)); int main(void) { return gone ? 1 : 0; }\n", f"-Wl,-weak_library,{gone}", f"-Wl,-rpath,{libs}")
    gone.unlink()
    ready(maybe)
    assert not copies.exists()

    # No room in the program for even one longer name.
    short = library("s", at="s")
    (folder / "s").write_bytes(short.read_bytes())
    tight = linked("tight", "arm64", "int s(void); int main(void) { return s() == 1 ? 0 : 1; }\n", short, "-Wl,-headerpad,0")
    assert "-headerpad_max_install_names" in run(SEAL, "build", "--binary", tight, folder, code=1)


def first_run(root):
    folder = project(root)
    (folder / "bloodseal.toml").unlink()
    assert "run bloodseal init" in run(SEAL, "build", folder, code=1)
    run(SEAL, "init", folder)
    text = first = (folder / "bloodseal.toml").read_text()
    assert 'name = "Tiny"' in text and 'icon = "icon.png"' in text
    assert "mac_icon_shape = true" in text
    assert "already there" in run(SEAL, "init", folder, code=1)
    # Things that only look like an icon.
    (folder / "bloodseal.toml").unlink()
    (folder / "AppIcon.icns").mkdir()
    (folder / "icon.icns").symlink_to(root / "nowhere.icns")
    png(root / "outside.png", 1024, 1024)
    (folder / "icon.png").rename(folder / "assets.png")
    (folder / "icon.png").symlink_to(root / "outside.png")
    (folder / "assets").mkdir()
    (folder / "assets.png").rename(folder / "assets/icon.png")
    run(SEAL, "init", folder)
    assert 'icon = "assets/icon.png"' in (folder / "bloodseal.toml").read_text()
    (folder / "AppIcon.icns").rmdir()
    png(folder / "clear.png", 1024, 1024, clear=100)
    (folder / "bloodseal.toml").unlink()
    # --icon is a file in the folder one is in, or in the app's.
    (folder / "notes.png").write_text("not a picture")
    for icon, why in (("missing.png", "does not exist"), ("notes.png", "notes.png"), (root / "outside.png", "leads out of the app's folder")):
        assert why in run(SEAL, "init", "--icon", icon, folder, code=1)
        assert not (folder / "bloodseal.toml").exists()
    for icon in ("clear.png", f"{folder.name}/clear.png", folder / "clear.png"):
        run(SEAL, "init", "--icon", icon, folder, cwd=root)
        text = (folder / "bloodseal.toml").read_text()
        assert 'icon = "clear.png"' in text and "mac_icon_shape" not in text
        (folder / "bloodseal.toml").unlink()
    run(SEAL, "init", "--name", "ランプ", folder)
    assert 'id = "com.example.app"' in (folder / "bloodseal.toml").read_text()
    # A clone from GitHub gives an id that is already the author's.
    run("/usr/bin/git", "init", "-q", folder)
    for remote, expected in (("https://github.com/Ann-Lee/lamp.git", "io.github.ann-lee.tiny"), ("https://example.org/ann/lamp.git", "com.example.tiny")):
        run("/usr/bin/git", "-C", folder, "remote", "add", "origin", remote)
        (folder / "bloodseal.toml").unlink()
        run(SEAL, "init", folder)
        assert f'id = "{expected}"' in (folder / "bloodseal.toml").read_text()
        run("/usr/bin/git", "-C", folder, "remote", "remove", "origin")
    (folder / "bloodseal.toml").write_text(first)
    assert "placeholder" in run(SEAL, "doctor", folder, code=1)
    assert "no package.blood" in run(SEAL, "build", root, code=1)


def wanted_resources(root):
    """What the code looks for in Resources gets into the settings, or is asked for."""
    folder = project(root / "work")
    settings = folder / "bloodseal.toml"
    (folder.parent / "workspace.blood").write_text("Workspace {}\n")
    (folder / "look.blood").write_text('// "../Resources/old"\nlet a = "$here/../Resources/fonts/a.ttf"\nlet b = "$here/../Resources/hello.txt"\nlet c = "$here/../Resources/Fonts/b.ttf" // was "../Resources/old"\nlet d = "$here/../Resources/./dist/x"\n')
    (folder.parent / "assets/dist").mkdir(parents=True)
    (folder / "look_tests.blood").write_text('let a = "/Resources/sounds"\n')
    (folder / "inner").mkdir()
    (folder / "inner/package.blood").write_text("")
    (folder / "inner/look.blood").write_text('let a = "/Resources/sounds"\n')
    for name in ("old", "sounds"):
        (folder / name).mkdir()
    (folder.parent / "assets/fonts").mkdir()
    (folder.parent / "assets/fonts/a.ttf").write_text("letters")
    (folder / "hello.txt").write_text("hello")
    settings.unlink()
    run(SEAL, "init", "--id", "org.example.tiny", folder)
    line = 'resources = ["../assets/fonts", "hello.txt", "../assets/dist"]\n'
    assert line in settings.read_text(), settings.read_text()
    said = run(SEAL, "build", "--binary", ready_program(), folder)
    assert "Resources" not in said, said
    kept = next((folder / "dist").glob("*.app")) / "Contents/Resources"
    assert (kept / "fonts/a.ttf").read_text() == "letters" and (kept / "hello.txt").exists()
    # Half of it listed: the note gives the whole line to use.
    settings.write_text(settings.read_text().replace(line, 'resources = ["hello.txt", "../assets/dist"]\n'))
    for args in (("build", "--binary", ready_program()), ("doctor",)):
        said = run(SEAL, *args, folder)
        assert "looks for ../assets/fonts" in said and 'set resources = ["hello.txt", "../assets/dist", "../assets/fonts"]' in said, said
    # Something the project doesn't have, and a folder that can't be opened: only a note either way.
    settings.write_text(settings.read_text().replace('"../assets/dist"]', '"../assets/dist", "../assets/fonts"]'))
    (folder / "look.blood").write_text(f'let a = "$here/../Resources/gone.txt"\nlet b = "$here/../Resources/{"n" * 300}/a"\n')
    (folder / "assets").mkdir()
    (folder / "assets").chmod(0)
    try:
        for args in (("build", "--binary", ready_program()), ("doctor",)):
            assert "looks for gone.txt, nnn" in run(SEAL, *args, folder)
    finally:
        (folder / "assets").chmod(0o755)
    # The folder apps are built in never goes into one, whatever its capitals. The command's folder is there anyway.
    (folder / "look.blood").write_text('let a = "$here/../Resources/Dist/x"\nlet b = "$here/../Resources/bin/tiny"\nlet c = "$here/../Resources/-data/x"\n')
    (folder / "-data").mkdir()
    (folder / "bin").mkdir()
    (folder / "assets").rmdir()
    (folder / "dist").rename(folder / "Dist")
    keep = settings.read_text()
    settings.write_text(keep + 'command = "tiny"\n')
    said = run(SEAL, "doctor", folder)
    assert "looks for ./-data in" in said, said
    shutil.rmtree(folder.parent / "assets/dist")
    settings.unlink()
    run(SEAL, "init", "--id", "org.example.tiny", folder)
    assert 'resources = ["bin", "./-data"]\n' in settings.read_text(), settings.read_text()
    run(SEAL, "build", "--binary", ready_program(), folder)
    settings.write_text(settings.read_text().replace('["bin", "./-data"]', '["Dist"]'))
    assert "holds the folder the app is built in" in run(SEAL, "build", "--binary", ready_program(), folder, code=1)
    settings.write_text(keep)
    (folder.parent / "assets/dist").mkdir()
    # A name made while the app runs.
    (folder / "look.blood").write_text('let a = "$here/../Resources/$what"\n')
    assert "looks in the app's Resources" not in run(SEAL, "doctor", folder)
    settings.write_text(settings.read_text().replace('resources = ["hello.txt", "../assets/dist", "../assets/fonts"]\n', ""))
    assert "looks in the app's Resources" in run(SEAL, "doctor", folder)


def no_compiler(root):
    folder = project(root)
    env = {k: v for k, v in ENV.items() if k != "BLOOD"} | {"PATH": "/usr/bin:/bin"}
    said = run(SEAL, "build", folder, code=1, env=env)
    assert "can't run the Blood compiler" in said and "install it from" in said and "blood check" not in said, said
    assert not leftovers(folder / "dist")


def broken_tools(root):
    """Developer tools that are gone are the thing to fix, not the program."""
    folder = project(root)
    env = {**ENV, "DEVELOPER_DIR": str(root / "gone")}
    for args, code in [(("build", "--binary", ready_program()), 1), (("doctor",), 1)]:
        said = run(SEAL, *args, folder, code=code, env=env)
        assert "command line tools don't work" in said and "is not a Mac program" not in said, said


def not_a_program(root):
    folder = project(root)
    (root / "script").write_text("#!/bin/sh\necho hi\n")
    # Mac code that nothing can start is no program either.
    c_program(root / "code.o", "14.0", "-c")
    c_program(root / "code.dylib", "14.0", "-dynamiclib")
    for name in ("script", "code.o", "code.dylib"):
        assert f"{name} is not a Mac program" in run(SEAL, "build", "--binary", root / name, folder, code=1)
    assert not (folder / "dist/Tiny Tool.app").exists()


def odd_names(root):
    folder = project(root, name="Löwe & Söhne $HOME")
    run(SEAL, "dmg", "--binary", ready_program(), folder)
    assert (folder / "dist/Löwe & Söhne $HOME.app/Contents/Info.plist").exists()


def running(program):
    listed = subprocess.run(["/bin/ps", "-axwwo", "pid=,comm="], capture_output=True, text=True, env={**os.environ, "LC_ALL": "en_US.UTF-8"}).stdout
    listed = unicodedata.normalize("NFD", listed)
    return [line.split(None, 1)[0] for line in listed.splitlines() if line.split(None, 1)[1:] == [unicodedata.normalize("NFD", str(program))]]


def opens_the_app(root):
    """`bloodseal run` opens the app like Finder does, brings its output back and can stop it."""
    folder = project(root, "menu_bar_only = true\n", name="Tiny $HOME [a+b] ü", app_id="com.test.talks")
    (root / "talks.c").write_text("""#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static void last_words(int got) { usleep(200000); printf("last words\\n"); fflush(stdout); _exit(0); }
int main(int n, char **said) {
    printf("parent %d word [%s] mode [%s]\\n", getppid(), n > 1 ? said[1] : "", getenv("TINY_MODE"));
    fflush(stdout);
    fprintf(stderr, "a complaint\\n");
    if (n > 1 && !strcmp(said[1], "deaf")) signal(SIGTERM, SIG_IGN);
    if (n > 1 && !strcmp(said[1], "polite")) signal(SIGTERM, last_words);
    if (n > 1 && strcmp(said[1], "--on now")) sleep(60);
    return 0;
}
""")
    run("/usr/bin/clang", "-mmacosx-version-min=14.0", root / "talks.c", "-o", root / "talks")
    env = {**ENV, "TINY_MODE": "a b"}
    program = folder / "dist/Tiny $HOME [a+b] ü.app/Contents/MacOS/tiny-home-a-b-u"
    assert "does not exist" in run(SEAL, "run", "--no-build", folder, code=1)
    done = subprocess.run([SEAL, "run", "--binary", root / "talks", folder, "--", "--on now"], capture_output=True, text=True, env=env, timeout=60)
    assert done.returncode == 0, done
    # Parent 1 is macOS itself, so the permissions it asks for are the app's own.
    assert "parent 1 word [--on now] mode [a b]\n" in done.stdout and "a complaint\n" in done.stderr, done
    assert "word []" in run(SEAL, "run", "--no-build", env=env, cwd=folder)

    def start(word, *before):
        there = set(running(program))
        child = subprocess.Popen([*before, SEAL, "run", "--no-build", folder, "--", word], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, start_new_session=True)
        # The app's two outputs come through two pipes, so either line can be first.
        said = child.stdout.readline() + child.stdout.readline()
        assert f"word [{word}]" in said and "a complaint" in said, said
        return child, (set(running(program)) - there).pop()

    def stop(child, pid):
        os.killpg(child.pid, signal.SIGINT)
        child.wait(10)
        for _ in range(100):
            if pid not in running(program):
                return
            time.sleep(0.1)
        raise AssertionError("the app is still running")
    # Ctrl-C stops the app it started, and no copy opened before or after it.
    before, this, after = start("wait"), start("wait"), start("wait")
    stop(*this)
    assert sorted(running(program)) == sorted([before[1], after[1]])
    stop(*before)
    stop(*after)
    stop(*start("deaf"))
    # A request to end that reaches only bloodseal, as from a script or another program.
    child, pid = start("wait")
    os.kill(child.pid, signal.SIGTERM)
    assert child.wait(20) == 143 and pid not in running(program)
    # One that reaches every process, and twice, takes neither the app's last words nor the tidying up along.
    child, pid = start("polite")
    os.killpg(child.pid, signal.SIGTERM)
    time.sleep(0.1)
    os.killpg(child.pid, signal.SIGTERM)
    said = child.communicate(timeout=20)[0]
    assert child.returncode == 143 and "last words\n" in said and "did not quit" not in said and pid not in running(program), said
    # nohup is for going on after the terminal has closed.
    child, pid = start("wait", "/usr/bin/nohup")
    os.killpg(child.pid, signal.SIGHUP)
    time.sleep(1)
    assert child.poll() is None and pid in running(program)
    os.kill(child.pid, signal.SIGTERM)
    assert child.wait(20) == 143 and pid not in running(program)

    # Nothing left waiting when macOS can't open it.
    program.unlink()
    assert "macOS did not open" in run(SEAL, "run", "--no-build", folder, code=1)
    # Versions before 0.29 named the program differently.
    run("/usr/bin/plutil", "-replace", "CFBundleExecutable", "-string", "tiny-home-a-b", program.parent.parent / "Info.plist")
    assert "has another name" in run(SEAL, "run", "--no-build", folder, code=1)
    assert "put -- before" in run(SEAL, "run", folder, "on", code=1)


def no_program_here(root):
    """In a project of several packages, bloodseal says which ones it can pack."""
    def package(name, entry="", code="pub fn double(n: u32) -> u32 { n * 2 }\n"):
        folder = root / "lamp" / name
        folder.mkdir(parents=True)
        (folder / "package.blood").write_text(f'Package {{ name: "lamp.{name}", src: ".", toolchain: "0.0.22"{entry} }}\n')
        (folder / f"{name}.blood").write_text(f"namespace lamp.{name}\n\n{code}")
        return folder

    core = package("core")
    settings = core / "bloodseal.toml"
    said = run(SEAL, "init", core, code=1)
    assert "a library or code for a web page" in said and "with the namespace of its main function" in said and not settings.exists(), said
    command = package("cli", ', entry: "lamp.cli.main"', "pub fn main() -> u8 { 0 }\n")
    (root / "lamp/workspace.blood").write_text('Workspace { members: ["core", "cli", "bench"] }\n')
    assert f"run bloodseal in {command.resolve()}, which has a program" in run(SEAL, "init", core, code=1)
    # The top folder has no package of its own. What only measures the program comes last.
    bench = package("bench", ', entry: "lamp.bench.main"')
    assert f"{command.resolve()}, {bench.resolve()}\n" in run(SEAL, "init", root / "lamp", code=1)
    settings.write_text('name = "Lamp"\nid = "com.test.lamp"\nversion = "1.0"\n')
    for word in ["doctor", "build"]:
        assert "not a program that can run on a Mac" in run(SEAL, word, core, code=1)
    # A program whose entry was forgotten.
    (core / "core.blood").write_text("namespace lamp.core\n\npub fn main() -> u8 { 0 }\n")
    assert 'add entry: "lamp.core.main" to package.blood; if not, run bloodseal in a folder' in run(SEAL, "doctor", core, code=1)
    (core / "more.blood").write_text("namespace lamp.more\n\npub fn main() -> u8 { 0 }\n")
    assert "2 source files have a main function" in run(SEAL, "doctor", core, code=1)

    said = run(SEAL, "init", "--tool", command)
    text = (command / "bloodseal.toml").read_text()
    assert 'name = "Lamp"' in text and "command =" not in text, text


def first_settings(root):
    """What init takes from the project: its repository, and a picture in one of the usual places."""
    top = root / "work"
    folder = top / "app"
    (folder / "logo").mkdir(parents=True)
    (folder / "package.blood").write_text('Package { name: "app", src: ".", entry: "app.main" }\n')
    (folder / "main.blood").write_text("namespace app\n\npub fn main() -> u8 { 0 }\n")
    png(folder / "logo/icon.png", 1024, 1024)
    run("/usr/bin/git", "init", "-q", top)
    run("/usr/bin/git", "-C", top, "remote", "add", "origin", "git@github.com:ann/night-light.git")
    settings = folder / "bloodseal.toml"
    run(SEAL, "init", folder)
    text = settings.read_text()
    assert 'name = "Night Light"' in text and 'id = "io.github.ann.night-light"' in text and 'icon = "logo/icon.png"' in text, text
    assert "# package.blood has no version to follow" in text, text
    settings.unlink()
    run(SEAL, "init", "--tool", folder)
    text = settings.read_text()
    assert '# homepage = "https://github.com/ann/night-light"' in text and "command =" not in text, text


def first_steps(root):
    """What newcomers run into says what to do next."""
    guide = (Path(__file__).resolve().parent.parent / "docs/first-app.md").read_text()
    code = (Path(__file__).resolve().parent.parent / "example/src/main.blood").read_text()
    assert f"```blood\n{code}```\n" in guide, "the program in docs/first-app.md is not the example app, which CI builds"

    page = run(SEAL)
    assert "doctor" in page and run(SEAL, "help") == page and run(SEAL, "-v") == run(SEAL, "--version")
    assert "already optimized" in run(SEAL, "build", "--release", code=2)

    folder = project(root, app_id="com.example.tiny")
    assert str(folder) in run(SEAL, "build", cwd=folder / "src", code=1)
    assert "which does not exist" in run(SEAL, "build", "--binary", root / "gone", folder, code=1)
    assert "which is a folder" in run(SEAL, "build", "--binary", root, folder, code=1)
    said = run(SEAL, "zip", "--binary", ready_program(), folder)
    assert "note: the id com.example.tiny is a placeholder" in said and "io.github.yourname.tiny" in said, said

    # Code that changed after the build.
    assert "newer than this build" not in run(SEAL, "zip", "--no-build", folder)
    later = time.time() + 5
    os.utime(folder / "src/main.blood", (later, later))
    assert "note: src/main.blood is newer than this build" in run(SEAL, "zip", "--no-build", folder)

    # The app under its old name stays, and someone else's app is none of bloodseal's business.
    shutil.copytree(folder / "dist/Tiny Tool.app", folder / "dist/Other.app")
    plist = folder / "dist/Other.app/Contents/Info.plist"
    plist.write_bytes(plistlib.dumps({"CFBundleIdentifier": "com.example.tiny"}))
    settings = folder / "bloodseal.toml"
    settings.write_text(settings.read_text().replace("Tiny Tool", "Süper Äpp"))
    said = run(SEAL, "build", "--binary", ready_program(), folder)
    assert "note: Tiny Tool.app from before" in said and "Other.app" not in said, said
    assert (folder / "dist/Süper Äpp.app/Contents/MacOS/super-app").exists()

    # Builds in a git repository.
    settings.unlink()
    assert "git doesn't ignore" not in run(SEAL, "init", "--id", "com.test.tiny", folder)
    settings.unlink()
    run("/usr/bin/git", "init", "-q", folder)
    assert "Add the line dist/ to .gitignore" in run(SEAL, "init", "--id", "com.example.tiny", folder)
    # A release with a made-up id would fail, so there is no workflow for one.
    assert "is a placeholder" in run(SEAL, "github", folder, code=1) and not (folder / ".github").exists()
    settings.unlink()
    run(SEAL, "init", "--id", "com.test.tiny", folder)
    assert "Add the line dist/ to .gitignore" in run(SEAL, "github", folder)
    settings.unlink()
    (folder / ".gitignore").write_text("dist/\n")
    assert "gitignore" not in run(SEAL, "init", "--id", "com.test.tiny", folder)
    assert 'kind = "tool"' in run(SEAL, "init", "--tool", folder, code=1)


def watches_the_files(root):
    """`run --watch` builds and opens the app again after a change."""
    # A new name each time: macOS writes only so many reports a day about one program.
    folder = project(root, 'menu_bar_only = true\nresources = ["out/words.txt"]\nbefore_build = ["./before.sh"]\n', name=f"Tiny Watch {os.getpid()}", app_id="com.test.watch")
    (folder / "out").mkdir()
    (folder / "out/words.txt").write_text("one")
    # It makes a new file each time, which must not count as a change.
    (folder / "before.sh").write_text("#!/bin/sh\ndate +%s%N >made.txt\n")
    (folder / "before.sh").chmod(0o755)
    fake = root / "blood"
    fake.write_text("""#!/bin/sh
[ "$1" = build ] || exit 0
echo built >>"$ROOT/builds"
while [ "$1" != "-o" ]; do shift; done
/usr/bin/clang -mmacosx-version-min=14.0 src/app.c -o "$2" || exit 1
if [ -e "$ROOT/slow" ]; then rm "$ROOT/slow"; touch "$ROOT/compiled"; sleep 2; fi
""")
    fake.chmod(0o755)
    env = {**ENV, "BLOOD": str(fake), "ROOT": str(root)}
    program = folder / f"dist/Tiny Watch {os.getpid()}.app/Contents/MacOS/tiny-watch-{os.getpid()}"

    def write(says, then):
        (folder / "src/app.c").write_text(f"""#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
int main(int n, char **said) {{ printf("{says} [%s]\\n", n > 1 ? said[1] : ""); fflush(stdout); {then} }}
""")

    for words in (["--no-build"], ["--binary", ready_program()]):
        assert "can't be used with " + words[0] in run(SEAL, "run", "--watch", *words, folder, code=1)
    write("first", "sleep(100); return 0;")
    said = root / "said"
    with open(said, "w") as to:
        child = subprocess.Popen([SEAL, "run", "--watch", folder, "--", "a word"], stdout=to, stderr=to, env=env, start_new_session=True)

    def until(text, times=1):
        for _ in range(300):
            if said.read_text().count(text) >= times:
                return
            assert child.poll() is None, said.read_text()
            time.sleep(0.1)
        raise AssertionError(f"no {text!r} in: {said.read_text()}")

    try:
        until("first [a word]")
        until("Watching for changes")
        time.sleep(1.5)
        assert (root / "builds").read_text() == "built\n"
        old = running(program)
        assert len(old) == 1

        # A build that fails leaves the open copy alone.
        write("second", "oops")
        until("src/app.c changed, building again")
        until("The last copy that did build stays open")
        assert running(program) == old
        write("second", "sleep(100); return 0;")
        until("second [a word]")
        assert len(running(program)) == 1 and running(program) != old

        # So do wrong settings.
        settings = (folder / "bloodseal.toml").read_text()
        (folder / "bloodseal.toml").write_text(settings + "nonsense = 1\n")
        until("stays open", 2)
        (folder / "bloodseal.toml").write_text(settings)
        until("second [a word]", 2)

        # A resource counts wherever it is. What is saved during a build counts too.
        (root / "slow").touch()
        (folder / "out/words.txt").write_text("another")
        until("out/words.txt changed")
        while not (root / "compiled").exists():
            time.sleep(0.05)
        write("third", "return 3;")
        until("third [a word]")
        # An app that ends with an error waits for the next change.
        until("quit with exit code 3")
        until("Waiting for changes.", 1)
        assert not running(program)
        write("fourth", "sleep(100); return 0;")
        until("fourth [a word]")
        time.sleep(1.5)
        assert (root / "builds").read_text().count("built") == 7, said.read_text()
        os.killpg(child.pid, signal.SIGINT)
        assert child.wait(15) == 0, said.read_text()
        assert not running(program)

        # When the app quits by itself, there is nothing left to watch.
        write("fifth", "sleep(1); return 0;")
        assert "fifth []" in run(SEAL, "run", "--watch", folder, env=env)
    finally:
        if child.poll() is None:
            os.killpg(child.pid, signal.SIGINT)
            child.wait(15)


def watches_awkward_apps(root):
    """`run --watch` copes with apps and builds that don't make it easy."""
    folder = project(root, 'menu_bar_only = true\nbefore_build = ["./before.sh"]\n', name=f"Tiny Awkward {os.getpid()}", app_id="com.test.awkward")
    before = folder / "before.sh"
    before.write_text("#!/bin/sh\necho x >>made.txt\nexit 1\n")
    before.chmod(0o755)
    # It writes a file of the project, and nothing to its output.
    (folder / "src/app.c").write_text("""#include <stdio.h>
#include <unistd.h>
int main(int n, char **said) {
    freopen("/dev/null", "w", stdout);
    freopen("/dev/null", "w", stderr);
    FILE *log = fopen(said[1], "a"); fputs("opened\\n", log); fclose(log);
    sleep(100);
}
""")
    outside = root / "outside.txt"
    outside.write_text("one")
    (folder / "linked.txt").symlink_to(outside)
    (root / "elsewhere").mkdir()
    (folder / "linked").symlink_to(root / "elsewhere")
    fake = root / "blood"
    fake.write_text("""#!/bin/sh
[ "$1" = build ] || exit 0
while [ "$1" != "-o" ]; do shift; done
/usr/bin/clang -mmacosx-version-min=14.0 src/app.c -o "$2"
""")
    fake.chmod(0o755)
    (root / "tmp").mkdir()
    env = {**ENV, "BLOOD": str(fake), "TMPDIR": str(root / "tmp")}
    program = folder / f"dist/Tiny Awkward {os.getpid()}.app/Contents/MacOS/tiny-awkward-{os.getpid()}"
    said = root / "said"
    log = folder / "log.txt"
    with open(said, "w") as to:
        child = subprocess.Popen([SEAL, "run", "--watch", folder, "--", log], stdout=to, stderr=to, env=env, start_new_session=True)

    def until(true):
        for _ in range(300):
            if true():
                return
            assert child.poll() is None, said.read_text()
            time.sleep(0.1)
        raise AssertionError(said.read_text())

    def built():
        return said.read_text().count("changed, building again")

    try:
        # What a script writes before it fails is no change.
        until(lambda: "before_build runs, did not work" in said.read_text())
        time.sleep(1.5)
        assert not built(), said.read_text()
        before.write_text("#!/bin/sh\n")

        # The app's own file opens it again only a few times. No old copy stays. That takes three
        # builds, or more on a Mac so busy that a new app needs seconds to get to its first line.
        until(lambda: "log.txt changes after each build" in said.read_text())
        time.sleep(1.5)
        builds = built()
        assert builds >= 3 and log.read_text() == "opened\n" * builds, said.read_text()
        time.sleep(3)
        assert built() == builds and log.read_text() == "opened\n" * builds, said.read_text()
        assert len(running(program)) == 1

        # An editor's copies and what is in a linked folder don't count. A linked file does.
        (folder / "src/app.c~").write_text("old")
        (folder / "src/#app.c#").write_text("old")
        (root / "elsewhere/new.txt").write_text("new")
        time.sleep(1.5)
        assert built() == builds, said.read_text()
        outside.write_text("two")
        until(lambda: "linked.txt changed" in said.read_text())
        until(lambda: log.read_text() == "opened\n" * (builds + 1))

        # A request to end that reaches every process at once.
        os.killpg(child.pid, signal.SIGTERM)
        started = time.time()
        assert child.wait(15) == 0 and time.time() - started < 8, said.read_text()
        assert not running(program)
        assert "did not quit" not in said.read_text() and "Terminated" not in said.read_text(), said.read_text()
        assert not leftovers(root / "tmp")
    finally:
        if child.poll() is None:
            os.killpg(child.pid, signal.SIGINT)
            child.wait(20)


def crashed_app(root):
    """`run` says how the app ended, and why it crashed."""
    # A new name each time: macOS writes only so many reports a day about one program. Its log cuts names
    # after 16 characters, so the number comes early, or a second run of the tests would look like this one.
    name = f"Tiny Crash {os.getpid()} With Many Words"
    folder = project(root, "menu_bar_only = true\n", name=name, app_id=f"com.test.crash{os.getpid()}")
    (root / "crash.c").write_text("""#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
int main(int n, char **said) {
    const char *how = n > 1 ? said[1] : "";
    puts("it opened");
    fflush(stdout);
    if (!strcmp(how, "abort")) abort();
    if (!strcmp(how, "null")) *(volatile int *)0 = 1;
    if (!strcmp(how, "status")) return 3;
    if (!strcmp(how, "late")) { sleep(2); return 4; }
    if (!strcmp(how, "killed")) { char ask[60]; snprintf(ask, sizeof ask, "/bin/kill -KILL %d", getpid()); system(ask); }
    if (!strcmp(how, "helper")) { if (fork() == 0) abort(); sleep(2); }
    return 0;
}
""")
    run("/usr/bin/clang", "-mmacosx-version-min=14.0", root / "crash.c", "-o", root / "crash")
    run(SEAL, "build", "--binary", root / "crash", folder)
    reports = Path.home() / "Library/Logs/DiagnosticReports"
    there = set(reports.glob(f"tiny-crash-{os.getpid()}-*.ips"))
    try:
        for how, why in [("abort", f"{name} crashed: Abort trap: 6"), ("null", "Segmentation fault: 11, KERN_INVALID_ADDRESS at 0x0")]:
            said = run(SEAL, "run", "--no-build", folder, "--", how, code=1)
            assert "it opened" in said and why in said and "the whole report is" in said, said
        # The exit code of one that quits at once and a signal from elsewhere come from the log. Neither is a crash.
        for how, why in [("status", f"{name} quit with exit code 3"), ("killed", f"{name} did not quit by itself: SIGKILL, sent by kill[")]:
            said = run(SEAL, "run", "--no-build", folder, "--", how, code=1)
            assert "it opened" in said and why in said and "crash" not in said, said
        # After a moment, bloodseal follows the process itself.
        said = run(SEAL, "run", "--no-build", folder, "--", "late", code=1)
        assert f"{name} quit with exit code 4" in said and "crash" not in said, said
        # The same with nowhere to say it.
        quiet = subprocess.Popen(["/bin/sh", "-c", 'exec "$@" 2>&-', "sh", SEAL, "run", "--no-build", folder, "--", "late"], stdout=subprocess.PIPE, start_new_session=True)
        try:
            assert (quiet.communicate(timeout=30)[0], quiet.returncode) == (b"it opened\n", 1)
        finally:
            if quiet.returncode is None:
                os.killpg(quiet.pid, signal.SIGKILL)
        # One that just quits is fine, whatever its helper does, and the endings from before say nothing.
        for how in ["", "helper"]:
            said = run(SEAL, "run", "--no-build", folder, "--", how)
            assert "bloodseal:" not in said, (how, said)
    finally:
        for report in set(reports.glob(f"tiny-crash-{os.getpid()}-*.ips")) - there:
            report.unlink()


def copies_ending_together(root):
    """`run` tells its own copy's ending from another copy's, and from an app with a longer id."""
    folder = project(root, "menu_bar_only = true\n", name="Tiny Pair", app_id="com.test.pair")
    (root / "pair.c").write_text("""#include <stdlib.h>
#include <unistd.h>
int main(int n, char **said) {
    while (n > 2 && access(said[2], F_OK)) usleep(1000);
    return n > 1 ? atoi(said[1]) : 0;
}
""")
    run("/usr/bin/clang", "-mmacosx-version-min=14.0", root / "pair.c", "-o", root / "pair")
    run(SEAL, "build", "--binary", root / "pair", folder)

    def opened(*words, within=()):
        return subprocess.Popen([*within, SEAL, "run", "--no-build", folder, "--", *map(str, words)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=ENV)

    def ended(child):
        said = child.communicate(timeout=60)[0]
        return child.returncode, said
    go = root / "go"
    good, bad, worse = opened(0, go), opened(3, go), opened(4, go)
    # A busy Mac takes a while to open three apps, and bloodseal then has to look up its own.
    deadline = time.monotonic() + 40
    while run("/bin/ps", "-axo", "command").count("/Contents/MacOS/tiny-pair ") < 3 and time.monotonic() < deadline:
        time.sleep(0.5)
    time.sleep(5)
    go.touch()
    status, said = ended(good)
    assert (status, said) == (0, ""), said
    for child, code in ((bad, 3), (worse, 4)):
        status, said = ended(child)
        assert status == 1 and f"exit code {code}" in said, said
    # Gone before anyone could look up its number: it may be unclear then, but never the other's.
    long_id = root / "long"
    long_id.mkdir()
    other = project(long_id, "menu_bar_only = true\n", name="Tiny Pair Two", app_id="com.test.pair.2")
    run(SEAL, "build", "--binary", root / "pair", other)
    good, bad = opened(0), opened(3)
    longer = subprocess.Popen([SEAL, "run", "--no-build", other, "--", "5"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=ENV)
    status, said = ended(good)
    assert status == 0 and (not said or "several copies of Tiny Pair ended at once" in said), said
    status, said = ended(bad)
    assert "exit code 3" in said if status else "several copies" in said, said
    status, said = ended(longer)
    assert status == 1 and "Tiny Pair Two quit with exit code 5" in said, said
    # An account that may not read the log gets told so. macOS doesn't connect the output of an app
    # opened from a sandbox, and nothing keeps waiting for it.
    closed = ("/usr/bin/sandbox-exec", "-p", '(version 1)(allow default)(deny process-exec (literal "/usr/bin/log"))')
    status, said = ended(opened(3, within=closed))
    assert status == 0 and said.startswith("bloodseal: only an administrator may read the macOS log"), said


def missing_permissions(root):
    """A program that can ask for a permission needs a text for it."""
    folder = project(root)
    (root / "listens.c").write_text('''#include <AudioToolbox/AudioToolbox.h>
#include <objc/runtime.h>
#include <stdio.h>
int main(int n, char **said) {
    if (n > 5) { AudioQueueRef q; AudioQueueNewInput(0, 0, 0, 0, 0, 0, &q); return objc_getClass("CNContactStore") != objc_getClass("AVCaptureDevice"); }
    if (n > 6) { puts("we provide"); puts("a sound"); puts("MyNSAppleScript"); }
    return 0;
}
''')
    run("/usr/bin/clang", "-mmacosx-version-min=14.0", root / "listens.c", "-framework", "AudioToolbox", "-lobjc", "-o", root / "listens")
    build = ("build", "--binary", root / "listens")
    said = run(SEAL, *build, folder)
    assert "can ask for the permissions contacts, microphone (it has CNContactStore, AudioQueueNewInput in it)" in said, said
    assert 'put contacts = "..." and microphone = "..." under [permissions]' in said
    assert "permissions contacts, microphone" in run(SEAL, "doctor", folder)
    settings = folder / "bloodseal.toml"
    settings.write_text(settings.read_text() + '\n[permissions]\nNSContactsUsageDescription = "To greet"\n')
    said = run(SEAL, *build, folder)
    assert "can ask for the permission microphone (it has AudioQueueNewInput in it)" in said, said
    settings.write_text(settings.read_text() + 'microphone = "To hear"\n')
    assert "can ask" not in run(SEAL, *build, folder) and "can ask" not in run(SEAL, "doctor", folder)


def app_with_a_helper(root):
    """`run` is done when the app is, though a helper it started still holds its output."""
    folder = project(root, "menu_bar_only = true\n", name="Tiny Parent", app_id="com.test.parent")
    (root / "parent.c").write_text("""#include <stdio.h>
#include <unistd.h>
int main(void) {
    if (fork() == 0) { sleep(20); puts("the helper is done"); return 0; }
    puts("the app is done");
    return 0;
}
""")
    run("/usr/bin/clang", "-mmacosx-version-min=14.0", root / "parent.c", "-o", root / "parent")
    run(SEAL, "build", "--binary", root / "parent", folder)
    with open(root / "said", "w") as said:
        start = time.monotonic()
        subprocess.run([SEAL, "run", "--no-build", folder], stdout=said, stderr=said, check=True, timeout=30)
        took = time.monotonic() - start
    text = (root / "said").read_text()
    assert "the app is done" in text and "still running" in text and "helper" not in text and took < 15, (took, text)
    for _ in range(250):
        if "the helper is done" in (root / "said").read_text():
            return
        time.sleep(0.1)
    raise AssertionError("the helper's output got lost")


def reader_leaves(root):
    """`bloodseal run | head -1` ends, and stops the app, once the app prints more than anyone reads."""
    folder = project(root, "menu_bar_only = true\n", name="Tiny Flood", app_id="com.test.flood")
    (root / "flood.c").write_text("""#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
static void asked(int got) { close(open(ROOT "/asked", O_CREAT | O_WRONLY, 0644)); _exit(0); }
int main(int n, char **said) {
    signal(SIGTERM, asked);
    printf("first\\n"); fflush(stdout);
    if (!strcmp(said[1], "once")) { sleep(3); return 0; }
    // Far more than fits in a pipe, so an app that nobody reads would wait there forever.
    for (;;) { fprintf(strcmp(said[1], "out") ? stderr : stdout, "and more\\n"); }
}
""")
    run("/usr/bin/clang", "-mmacosx-version-min=14.0", f'-DROOT="{root}"', root / "flood.c", "-o", root / "flood")
    run(SEAL, "build", "--binary", root / "flood", folder)
    program = folder / "dist/Tiny Flood.app/Contents/MacOS/tiny-flood"

    def first_line(word, *more):
        child = subprocess.Popen([SEAL, "run", "--no-build", *more, folder, "--", word], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            assert child.stdout.readline()
            child.stdout.close()
            return child.wait(60)
        finally:
            # Nothing may go on printing after a failed test.
            for pid in running(program):
                os.kill(int(pid), signal.SIGKILL)
                raise AssertionError("the app is still running")
    # What a shell says of `yes` in `yes | head -1`.
    assert first_line("out") == 141
    assert (root / "asked").exists(), "the app was not asked to quit first"
    assert first_line("err") == 141
    # An app with nothing more to say is left alone.
    (root / "asked").unlink()
    assert first_line("once") == 0
    assert not (root / "asked").exists()


def quiet_copies(root):
    """Two copies that send their output elsewhere can't be told apart: neither is stopped, and nothing keeps looking."""
    folder = project(root, "menu_bar_only = true\n", name="Tiny Quiet", app_id="com.test.quiet")
    (root / "quiet.c").write_text("""#include <stdio.h>
#include <unistd.h>
int main(void) {
    freopen("/dev/null", "w", stdout); freopen("/dev/null", "w", stderr);
    char path[2000]; snprintf(path, sizeof path, "%s/quiet-%d", ROOT, getpid()); fclose(fopen(path, "w"));
    sleep(200); return 0;
}
""")
    run("/usr/bin/clang", "-mmacosx-version-min=14.0", f'-DROOT="{root}"', root / "quiet.c", "-o", root / "quiet")
    run(SEAL, "build", "--binary", root / "quiet", folder)
    app = folder / "dist/Tiny Quiet.app"
    program = app / "Contents/MacOS/tiny-quiet"

    def until(what, seconds):
        for _ in range(seconds * 10):
            if what():
                return True
            time.sleep(0.1)
        return False

    def scripts():
        listed = subprocess.run(["/bin/ps", "-axwwo", "command="], capture_output=True, text=True).stdout
        return f"bloodseal {app} {program}" in listed
    with open(root / "said", "w") as said:
        child = subprocess.Popen([SEAL, "run", "--no-build", folder], stdout=said, stderr=said, start_new_session=True)
    try:
        assert until(lambda: len(running(program)) == 1, 60)
        run("/usr/bin/open", "-n", app)
        assert until(lambda: len(running(program)) == 2, 60)
        assert scripts()
        # Before both have sent their output away, run can tell which is its own.
        assert until(lambda: len(list(root.glob("quiet-*"))) == 2, 60)
        os.killpg(child.pid, signal.SIGINT)
        child.wait(30)
        assert until(lambda: not scripts(), 15), "still looking for the app"
        assert len(running(program)) == 2
        assert "quit it yourself" in (root / "said").read_text()
    finally:
        for pid in running(program):
            os.kill(int(pid), signal.SIGKILL)


def homebrew(root):
    folder = project(root, 'min_macos = "14.0"\n', name=r'Tiny \"Tool\" #{x}')
    settings = folder / "bloodseal.toml"
    def add(line):
        settings.write_text(settings.read_text() + line + "\n")
    assert "has no homepage" in run(SEAL, "cask", folder, code=1)
    add('homepage = "https://github.com/someone/tiny"')
    assert "has no about" in run(SEAL, "cask", folder, code=1)
    add('about = "Says \\"hi\\" and quits"')
    assert "run bloodseal dmg first" in run(SEAL, "cask", folder, code=1)
    run(SEAL, "dmg", "--binary", ready_program(), folder)
    dmg = next((folder / "dist").glob("*.dmg"))
    run(SEAL, "cask", folder)
    cask = folder / "dist/tiny-tool-x.rb"
    text = cask.read_text()
    assert stat.S_IMODE(cask.stat().st_mode) == 0o644
    run("/usr/bin/ruby", "-c", cask)
    (root / "read.rb").write_text("""require "json"
SEEN = {}
def cask(token) SEEN["token"] = token; yield end
def version(v = nil) v ? SEEN["version"] = v : SEEN["version"] end
%w[sha256 url name desc homepage app binary caveats].each { |k| define_singleton_method(k) { |v| SEEN[k] = v } }
%w[depends_on uninstall zap].each { |k| define_singleton_method(k) { |v| (SEEN[k] ||= {}).merge!(v) } }
def appdir() "/Applications" end
load ARGV[0]
puts JSON.generate(SEEN)
""")
    seen = json.loads(run("/usr/bin/ruby", "-Ku", root / "read.rb", cask))
    assert seen["url"] == f"https://github.com/someone/tiny/releases/download/v1.2.0/{dmg.name}", seen
    assert seen["sha256"] == Path(f"{dmg}.sha256").read_text().split()[0]
    assert seen["name"] == 'Tiny "Tool" #{x}' and seen["app"] == seen["name"] + ".app" and seen["desc"] == 'Says "hi" and quits'
    assert seen["depends_on"] == {"macos": "sonoma", "arch": "arm64"}, seen
    assert "Open Anyway" in seen["caveats"]

    # The address git clones from is not the one GitHub serves downloads at.
    plain = settings.read_text()
    settings.write_text(plain + 'command = "tiny"\n')
    run(SEAL, "cask", folder)
    assert json.loads(run("/usr/bin/ruby", "-Ku", root / "read.rb", cask))["binary"] == f"/Applications/{seen['app']}/Contents/Resources/bin/tiny"
    settings.write_text(plain.replace("someone/tiny", "someone/tiny.git"))
    run(SEAL, "cask", folder)
    assert f'url "https://github.com/someone/tiny/releases/download/' in cask.read_text(), cask.read_text()
    settings.write_text(plain)

    # Again is fine; a file bloodseal didn't write is left alone.
    run(SEAL, "cask", folder)
    assert cask.read_text() == text and not leftovers(folder / "dist")
    cask.unlink()
    cask.write_text("mine")
    assert "is in the way" in run(SEAL, "cask", folder, code=1)
    assert cask.read_text() == "mine"


def spoiling_action(root):
    """A copy of the action whose bloodseal finds each packed file changed since its checksum was made."""
    here = Path(SEAL).parent.parent
    copy = root / "action"
    (copy / "out").mkdir(parents=True)
    shutil.copytree(here / "scripts", copy / "scripts")
    (copy / "out/bloodseal").write_text(f"""#!/bin/sh
if [ "$1" = inspect ]; then echo "$(printf '%064d' 0)  $(basename "$2")" >"$2.sha256"; fi
exec '{here}/out/bloodseal' "$@"
""")
    (copy / "out/bloodseal").chmod(0o755)
    return copy / "scripts/action.sh"


def github_action(root):
    """Runs the action's script as GitHub would, in a pretend home folder."""
    signers(root / "maker", "Apple Development: tiny")
    folder = project(root, 'before_build = ["./setup.sh"]\n')
    # It prints lines like bloodseal's own, which must not end up in the outputs.
    (folder / "setup.sh").write_text("#!/bin/sh\nprintf '%s\\n' 'Built pkg' 'Packed pkg' 'Checksum in pkg' 'Wrote pkg/.stamp'\n")
    (folder / "setup.sh").chmod(0o755)
    home, temp, outputs = root / "home", root / "temp", root / "outputs"
    (home / "Library/Preferences").mkdir(parents=True)
    temp.mkdir()
    env = {**ENV, "HOME": str(home), "RUNNER_TEMP": str(temp), "GITHUB_OUTPUT": str(outputs), "APP_FOLDER": str(folder),
           "CERTIFICATE": "", "CERTIFICATE_PASSWORD": "", "SIGN": "", "BLOOD_VERSION": ""}
    script = Path(SEAL).parent.parent / "scripts/action.sh"
    app, dmg = folder / "dist/Tiny Tool.app", folder / "dist/tiny-tool-1.2.0-arm64.dmg"

    def works(cask="", changes="", **more):
        outputs.write_text("")
        said = run(script, env={**env, **more})
        # Once from doctor, once from inspect.
        assert said.count("No problems found") == 2, said
        if changes:
            made, = temp.glob("changes.*")
            assert made.read_text() == changes, made.read_text()
            changes = made
        assert outputs.read_text() == f"app={app}\ndmg={dmg}\nchecksum={dmg}.sha256\nchanges={changes}\ncask={cask}\nversion=1.2.0\n", outputs.read_text()
        assert dmg.exists() and Path(f"{dmg}.sha256").exists()
        return said

    def stops(expect, **more):
        said = run(script, env={**env, **more}, code=1)
        assert "::error" in said and expect in said, said
        assert not list(temp.iterdir()), "it left something behind"
    works()
    assert "adhoc" in signature(app)
    settings = folder / "bloodseal.toml"
    settings.write_text(settings.read_text() + 'homepage = "https://github.com/a/tiny"\nabout = "Says hi"\n')
    works(cask=folder / "dist/tiny-tool.rb", CASK="true")
    certificate = subprocess.run(["/usr/bin/base64", "-i", root / "maker/certificate.p12"], capture_output=True, text=True, check=True).stdout
    keychains = run("/usr/bin/security", "list-keychains", "-d", "user", env=env)
    said = works(CERTIFICATE=certificate, CERTIFICATE_PASSWORD="test")
    assert "Authority=Apple Development: tiny" in signature(app)
    assert certificate.strip() not in said
    assert run("/usr/bin/security", "list-keychains", "-d", "user", env=env) == keychains
    assert not list(temp.iterdir()), "it left something behind"
    works(CERTIFICATE=certificate, CERTIFICATE_PASSWORD="test", SIGN="-")
    assert "adhoc" in signature(app)
    # What docs/github.md says to do for pull requests from forks, which get no certificate.
    plain = settings.read_text()
    settings.write_text('sign_with = "Apple Development"\n' + plain)
    works(SIGN="-")
    assert "adhoc" in signature(app)
    stops_at = run(script, env=env, code=1)
    assert "no certificate for signing" in stops_at, stops_at
    settings.write_text(plain)
    stops("certificate-password", CERTIFICATE=certificate, CERTIFICATE_PASSWORD="wrong")
    stops("not base64", CERTIFICATE="!")
    stops("no package.blood", APP_FOLDER=str(root))
    assert run("/usr/bin/security", "list-keychains", "-d", "user", env=env) == keychains
    # GitHub refuses a text this long.
    (folder / "CHANGELOG.md").write_text("## 1.2.0\n\n" + "é" * 100001 + "\n")
    assert "::warning" in works()
    (folder / "CHANGELOG.md").write_text("# Changelog\n\n## 1.2.0\n\n- Costs $HOME and `nothing`.\n\n## 1.1.0\n\n- Old.\n")
    works(changes="- Costs $HOME and `nothing`.\n")
    for made in temp.iterdir():
        made.unlink()

    # A problem in the finished file stops the job before a later step hears of the file.
    script = spoiling_action(root)
    outputs.write_text("")
    stops(f"problem with {dmg.name}; the lines above say which. To publish it anyway, set inspect: false")
    stops("problem  tiny-tool-1.2.0-arm64.dmg.sha256 doesn't fit", INSPECT="true")
    # A slip in the setting doesn't switch it off.
    stops("set inspect: false", INSPECT="no")
    assert outputs.read_text() == ""
    for off in ("false", "False", "FALSE"):
        outputs.write_text("")
        said = run(script, env={**env, "INSPECT": off})
        assert "doesn't fit" not in said and f"dmg={dmg}\n" in outputs.read_text(), said
    # The text of the changelog stays for a later step.
    for made in temp.iterdir():
        made.unlink()
    # The only line about a packed file is the one of the app's own script.
    outputs.write_text("")
    seal = script.parent.parent / "out/bloodseal"
    seal.write_text(f"#!/bin/bash\nset -o pipefail\n'{SEAL}' \"$@\" | sed '/^Packed \\//d'\n")
    stops("did not say which file it packed")
    assert outputs.read_text() == ""


def release_workflow(root):
    """`bloodseal github` writes a workflow GitHub can read, whose release step does what it says."""
    top = root / "it's a repo"
    to_json = ["/usr/bin/ruby", "-ryaml", "-rjson", "-e", "puts YAML.load(File.read(ARGV[0])).to_json"]
    folder = project(top / "apps")
    path = top / ".github/workflows/release.yml"
    assert "not in a git repository" in run(SEAL, "github", folder, code=1)
    (top / ".git").mkdir()

    def written(folder):
        path.unlink(missing_ok=True)
        said = run(SEAL, "github", folder)
        assert "git tag v1.2.0" in said
        read = json.loads(run("/usr/bin/ruby", "-ryaml", "-rjson", "-e", "puts YAML.load(File.read(ARGV[0])).to_json", path))
        assert read["permissions"] == {"contents": "write"}
        return said, read["jobs"]["mac"]
    said, job = written(folder)
    checkout, seal, release = job["steps"]
    version = run(SEAL, "--version").split()[-1]
    assert job["runs-on"] == "macos-15" and seal["uses"] == f"HarjjotSinghh/bloodseal@v{version}"
    assert seal["with"] == {"folder": "apps/tiny app"} and "secrets" not in said
    assert "already there" in run(SEAL, "github", folder, code=1)

    # Every name the workflow uses is one the action has.
    action = json.loads(run("/usr/bin/ruby", "-ryaml", "-rjson", "-e", "puts YAML.load(File.read(ARGV[0])).to_json", Path(SEAL).parent.parent / "action.yml"))
    settings = folder / "bloodseal.toml"
    settings.write_text(settings.read_text() + 'homepage = "https://github.com/a/tiny"\nabout = "Says hi"\nsign_with = "Developer ID"\nmin_macos = "26.1"\n')
    package = folder / "package.blood"
    package.write_text(package.read_text().replace('    toolchain: "0.0.22"\n', ""))
    # A homepage that isn't on GitHub doesn't say where the .dmg is, so there can't be a cask.
    enough = settings.read_text()
    settings.write_text(enough.replace("https://github.com/a/tiny", "https://tiny.example.com"))
    path.unlink()
    (folder / "package.blood").write_text(package.read_text().replace('src: "src"\n', 'src: "src"\n    toolchain: "0.0.22"\n'))
    said, job = written(folder)
    assert "makes no Homebrew cask" in said and "downloads = " in said and "cask" not in job["steps"][1]["with"]
    assert "not enough for a Homebrew cask" in run(SEAL, "doctor", "--sign", "-", folder)
    package.write_text(package.read_text().replace('    toolchain: "0.0.22"\n', ""))
    settings.write_text(enough)
    path.write_text("name: Release\n")
    said = run(SEAL, "github", folder, code=1)
    assert "bloodseal didn't write it" in said and "docs/github.md#a-workflow-of-your-own" in said and path.read_text() == "name: Release\n", said
    path.unlink()
    assert "package.blood doesn't say which Blood release" in run(SEAL, "github", folder, code=1)
    (top / "workspace.blood").write_text("Workspace {}\n")
    assert "workspace.blood doesn't say which Blood release" in run(SEAL, "github", folder, code=1)
    (top / "workspace.blood").write_text('Workspace {\n    toolchain: "0.0.21"\n}\n')
    said, job = written(folder)
    checkout, seal, release = job["steps"]
    assert "MAC_CERTIFICATE_PASSWORD" in said and job["runs-on"] == "macos-26"
    assert seal["with"] == {"folder": "apps/tiny app", "blood": "0.0.21", "cask": True, "certificate": "${{ secrets.MAC_CERTIFICATE }}", "certificate-password": "${{ secrets.MAC_CERTIFICATE_PASSWORD }}"}
    assert set(seal["with"]) <= set(action["inputs"])
    used = {k: v for k, v in release["env"].items() if "steps.seal" in v}
    notes = release["env"]["NOTES"]
    assert "macOS 26.1 or later. Open the `.dmg`" in notes and notes.count("\n\n") == 1 and notes.endswith("Open Anyway.\n"), notes
    assert {v.split(".outputs.")[1].split(" ")[0] for v in used.values()} <= set(action["outputs"])

    # A tap gets the cask in a last step of its own.
    path.unlink()
    said = run(SEAL, "github", "--tap", "you/tap", folder)
    assert "you/homebrew-tap" in said and "HOMEBREW_TAP_KEY" in said
    steps = json.loads(run(*to_json, path))["jobs"]["mac"]["steps"]
    # A missing key shows before anything is released.
    early = steps.pop(1)
    assert early["env"] == {"KEY_IS_SET": "${{ secrets.HOMEBREW_TAP_KEY != '' }}"}
    run("/bin/bash", "-e", "-c", early["run"], env={"KEY_IS_SET": "true"})
    assert "nothing is released yet" in run("/bin/bash", "-e", "-c", early["run"], env={"KEY_IS_SET": "false"}, code=1)
    assert steps[:3] == job["steps"] and steps[3] == {"uses": f"HarjjotSinghh/bloodseal/tap@v{version}", "with": {
        "tap": "you/homebrew-tap", "file": "${{ steps.seal.outputs.cask }}", "key": "${{ secrets.HOMEBREW_TAP_KEY }}"}}
    assert set(steps[3]["with"]) == set(json.loads(run(*to_json, Path(SEAL).parent.parent / "tap/action.yml"))["inputs"])
    path.unlink()
    assert "a tap can't be called" in run(SEAL, "github", "--tap", "tap", folder, code=1)
    settings.write_text(enough.replace('about = "Says hi"\n', ""))
    assert "has no about" in run(SEAL, "github", "--tap", "you/tap", folder, code=1) and not path.exists()
    settings.write_text(enough)

    # The release step, with a gh that says what it was asked.
    tools = root / "tools"
    tools.mkdir()
    (tools / "gh").write_text('#!/bin/sh\nprintf "[%s]" "$@"\n')
    (tools / "gh").chmod(0o755)
    env = {**ENV, "PATH": f"{tools}:/usr/bin:/bin", "VERSION": "1.2.0", "DMG": "/a b/x.dmg", "CHECKSUM": "/a b/x.dmg.sha256", "CASK": "/a b/x.rb", "NOTES": "the notes", "CHANGES": ""}
    said = run("/bin/bash", "-e", "-c", release["run"], env={**env, "TAG": "v1.2.0"})
    assert "[release][create][v1.2.0][--verify-tag][--notes][the notes][--generate-notes][/a b/x.dmg][/a b/x.dmg.sha256][/a b/x.rb]" in said
    changes = root / "the changes"
    changes.write_text("- Costs $HOME and `nothing`.\n")
    said = run("/bin/bash", "-e", "-c", release["run"], env={**env, "TAG": "v1.2.0", "CHANGES": str(changes)})
    assert "[--notes][- Costs $HOME and `nothing`.\n\nthe notes][--generate-notes]" in said, said
    said = run("/bin/bash", "-e", "-c", release["run"], env={**env, "TAG": "v1.3.0"}, code=1)
    assert "the tag is v1.3.0, but the app is version 1.2.0" in said and "[release]" not in said


def homebrew_tap(root):
    """The tap action puts a cask or formula into a tap, with a git here that takes a folder for GitHub."""
    script = Path(SEAL).parent.parent / "tap/update.sh"
    (root / "config").write_text(f'[url "file://{root}/github/"]\n\tinsteadOf = git@github.com:\n')
    run("/usr/bin/ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", root / "key")
    key = (root / "key").read_text()
    git_env = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(root), "GIT_CONFIG_GLOBAL": str(root / "config"), "RUNNER_TEMP": str(root / "temp")}
    (root / "temp").mkdir()

    def made(name, *files):
        """A tap that has these files already."""
        bare = root / f"github/you/homebrew-{name}.git"
        run("/usr/bin/git", "init", "-q", "--bare", "-b", "main", bare, env=git_env)
        if files:
            work = root / f"work-{name}"
            for at, text in files:
                (work / at).parent.mkdir(parents=True, exist_ok=True)
                (work / at).write_text(text)
            for words in [["init", "-q", "-b", "main"], ["add", "."], ["-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-qm", "first"], ["push", "-q", bare, "main"]]:
                run("/usr/bin/git", "-C", work, *words, env=git_env)
        return bare

    def update(tap, file, code=0, key=key):
        said = run(script, env={**git_env, "TAP": tap, "FILE": str(file), "TAP_KEY": key}, code=code)
        assert not list((root / "temp").iterdir()), "something is left"
        assert "PRIVATE KEY" not in said
        return said

    def git(bare, *words):
        return run("/usr/bin/git", "-C", bare, *words, env=git_env)

    def cask(version, more=""):
        return f'cask "lamp" do\n  version "{version}"\n{more}end\n'

    def formula(version):
        return f'class Count < Formula\n  desc "Counts"\n  version "{version}"\nend\n'
    lamp, count = root / "lamp.rb", root / "count.rb"

    # An empty tap, a key that lost its last line break, and one that came through Windows.
    tap = made("tap")
    lamp.write_text(cask("1.9.0"))
    assert "Updated lamp.rb in you/homebrew-tap" in update("you/homebrew-tap", lamp, key=key.strip())
    assert git(tap, "show", "main:Casks/lamp.rb") == cask("1.9.0")
    assert git(tap, "log", "--format=%an %s", "main").strip() == "github-actions[bot] lamp 1.9.0"
    lamp.write_text(cask("1.10.0"))
    update("you/tap", lamp, key=key.replace("\n", "\r\n"))
    assert "already has this lamp.rb" in update("you/tap", lamp)
    # A release that someone runs again later doesn't take people back.
    lamp.write_text(cask("1.9.0"))
    assert "for version 1.10.0, so it stays" in update("you/tap", lamp)
    # The same version, packed again, has another checksum.
    lamp.write_text(cask("1.10.0", '  sha256 "0"\n'))
    update("you/tap", lamp)
    assert git(tap, "show", "main:Casks/lamp.rb") == lamp.read_text()
    assert git(tap, "rev-list", "--count", "main").strip() == "3"
    count.write_text(formula("1.0"))
    update("you/tap", count)
    assert git(tap, "ls-tree", "-r", "--name-only", "main").split() == ["Casks/lamp.rb", "Formula/count.rb"]

    # Homebrew only looks in one folder for formulas, so the file goes where the others are.
    for name, there, place in [("top", "other.rb", "count.rb"), ("old", "HomebrewFormula/other.rb", "HomebrewFormula/count.rb"),
                               ("letters", "Formula/c/count.rb", "Formula/c/count.rb"), ("casks", "Casks/count.rb", "Formula/count.rb")]:
        tap = made(name, (there, "# something else\n"), ("README.md", "hello\n"))
        update(f"you/{name}", count)
        assert git(tap, "show", f"main:{place}") == formula("1.0"), name
        assert set(git(tap, "ls-tree", "-r", "--name-only", "main").split()) == {"README.md", there, place}

    # Another file with that name stays, and `.git` and capitals change nothing about the tap.
    tap = made("clash", ("cmd/count.rb", "# a command\n"))
    update("you/homebrew-clash.git", count)
    assert git(tap, "show", "main:cmd/count.rb") == "# a command\n" and git(tap, "show", "main:Formula/count.rb") == formula("1.0")
    # macOS finds you/Homebrew-clash in the same folder, as GitHub does.
    assert "already has this count.rb" in update("you/Homebrew-clash", count)

    # A Mac finds Casks in casks, and the file goes where the others are.
    tap = made("small", ("casks/other.rb", "# something else\n"))
    assert "Updated lamp.rb" in update("you/small", lamp) and "already has" in update("you/small", lamp)
    assert git(tap, "ls-tree", "-r", "--name-only", "main").split() == ["casks/lamp.rb", "casks/other.rb"]

    # Nothing is written through a link.
    tap = made("links", ("other/count.rb", formula("0.9")), ("Formula/README.md", "hello\n"))
    (root / "work-links/Formula/count.rb").symlink_to("../other/count.rb")
    commit = ["-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-qm", "links"]
    for words in [["add", "."], commit, ["push", "-q", tap, "main"]]:
        run("/usr/bin/git", "-C", root / "work-links", *words, env=git_env)
    said = update("you/links", count, code=1)
    assert "Formula/count.rb in you/homebrew-links is a link" in said and "by hand" in said, said
    assert git(tap, "show", "main:other/count.rb") == formula("0.9")

    # A finished version takes the place of a trial one. A newer one is noticed however it is written.
    tap = made("trial", ("Formula/count.rb", formula("1.0-beta.2")))
    assert "Updated count.rb" in update("you/trial", count)
    newer = "class Count < Formula\n\tversion '1.0.1'\nend\n"
    tap = made("newer", ("Formula/count.rb", newer))
    assert "for version 1.0.1, so it stays" in update("you/newer", count)
    assert git(tap, "show", "main:Formula/count.rb") == newer

    # Someone else pushes at the same moment: once is fine, always is not.
    tap = made("busy")
    hook = tap / "hooks/pre-receive"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(f'#!/bin/sh\n[ -e "{root}/once" ] || {{ touch "{root}/once"; echo busy >&2; exit 1; }}\n')
    hook.chmod(0o755)
    assert "Updated count.rb" in update("you/busy", count)
    hook.write_text("#!/bin/sh\nexit 1\n")
    count.write_text(formula("1.1"))
    said = update("you/busy", count, code=1)
    assert "could not write to you/homebrew-busy" in said and "by hand" in said

    # What people get wrong.
    assert "check that it exists" in update("you/nothing", count, code=1)
    assert "has to look like you/homebrew-tap" in update("https://github.com/you/homebrew-tap", count, code=1)
    assert "HOMEBREW_TAP_KEY" in update("you/tap", count, code=1, key="")
    assert "not a private key" in update("you/tap", count, code=1, key=(root / "key.pub").read_text())
    run("/usr/bin/ssh-keygen", "-q", "-p", "-P", "", "-N", "secret", "-f", root / "key")
    assert "without a password" in update("you/tap", count, code=1, key=(root / "key").read_text())
    assert "no cask or formula" in update("you/tap", "", code=1)
    assert "there is no file" in update("you/tap", root / "nothing.rb", code=1)
    assert "neither a cask nor a formula" in update("you/tap", root / "config", code=1)


def changelog(root):
    """`bloodseal notes` finds the changelog and prints this version's part; doctor says when there is none."""
    top = root / "repo"
    folder = project(top / "apps")
    (top / ".git").mkdir()
    own, shared = folder / "CHANGELOG.md", top / "CHANGELOG.md"
    note = "CHANGELOG.md says nothing about"
    run(SEAL, "build", folder)

    assert "CHANGELOG.md" in run(SEAL, "notes", folder, code=1)
    assert "CHANGELOG" not in run(SEAL, "doctor", folder), "no changelog is no fault"
    shared.write_text("# Changes\n\n## [Unreleased]\n\n- Later.\n\n## [1.2.0] - 2026-12-24\n\n### Added\n\n- More.\n\n## [1.1.0]\n\n- Old.\n")
    assert run(SEAL, "notes", folder) == "### Added\n\n- More.\n"
    assert note not in run(SEAL, "doctor", folder)
    own.write_text("## 1.1.0\n\n- Old.\n")
    assert "1.2.0" in run(SEAL, "notes", folder, code=1), "the app's own file comes first"
    assert note in run(SEAL, "doctor", folder)
    own.write_text("# News\n\nWe fixed things.\n")
    run(SEAL, "notes", folder, code=1)
    assert note not in run(SEAL, "doctor", folder), "a file without versions is no fault"
    own.unlink()
    own.symlink_to("nowhere.md")
    assert run(SEAL, "notes", folder) == "### Added\n\n- More.\n", "a link to nowhere doesn't hide the shared file"
    own.unlink()
    own.symlink_to("/dev/zero")
    assert "could not read" in run(SEAL, "notes", folder, code=1)
    assert "could not read" in run(SEAL, "doctor", folder)
    own.unlink()
    os.mkfifo(own)
    assert "could not read" in run(SEAL, "notes", folder, code=1)
    own.unlink()
    # The top of a workspace counts as well.
    (top / ".git").rmdir()
    (top / "workspace.blood").write_text('Workspace {\n    members: ["apps/*"]\n}\n')
    assert run(SEAL, "notes", folder) == "### Added\n\n- More.\n"
    own.write_bytes(b"## 1.2.0\n\n- Caf\xe9.\n")
    assert "not UTF-8" in run(SEAL, "notes", folder, code=1)
    assert "not UTF-8" in run(SEAL, "doctor", folder), "an unreadable changelog doesn't stop a release"


def raises_the_version(root):
    """`bloodseal bump` changes the version wherever the app has it, all of it or nothing."""
    top = root / "repo"
    folder = project(top / "apps", 'version = "1.2.0" # people see this\nbuild = "12"\n', icon=None)
    settings, package, code, log = folder / "bloodseal.toml", folder / "package.blood", folder / "src/main.blood", top / "CHANGELOG.md"
    package.write_text(package.read_text().replace("}\n", '    deps: [Dep { name: "toml", version: "1.2.0" }]\n}\n'))
    code.write_text(code.read_text() + 'const VERSION: str = "1.2.0"\nconst OLDEST: str = "1.2.0"\n')
    log.write_text("# Changes\n\n## [Unreleased]\n\n- A bell.\n\n## [1.2.0] - 2026-11-02\n\n- First.\n")
    (folder / "dist").mkdir()
    (folder / ".old/deep").mkdir(parents=True)
    (folder / ".old/deep/copy.blood").write_text('const VERSION: str = "1.2.0"\n')
    (folder / "dist/copy.blood").write_text('const VERSION: str = "1.2.0"\n')
    # A folder in src may have any name. Other packages and scripts have versions of their own.
    constant = 'const VERSION: str = "1.2.0"\n'
    for name in ("src/out/more.blood", "helper/src/lib.blood", "tools/count.blood"):
        (folder / name).parent.mkdir(parents=True)
        (folder / name).write_text(constant)
    (folder / "helper/package.blood").write_text('Package { name: "helper", version: "1.2.0" }\n')
    files = [settings, package, code, log]
    before = [f.read_text() for f in files]
    settings.chmod(0o600)

    def git(*words):
        return run("/usr/bin/git", "-C", top, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "tag.gpgSign=false", "-c", "commit.gpgSign=false", *words)

    # What the pages certainly say about the repository on GitHub goes along. The rest is for a person.
    page = "uses: Ann/lamp@v1.2.0, ann/lamp/tap@v1.2.0\nhttps://github.com/Ann/lamp/releases/tag/v1.2.0\nSince 1.2.0, like Bo/lamp@v1.2.0\n"
    raised = page.replace("nn/lamp@v1.2.0", "nn/lamp@v1.3.0").replace("lamp/tap@v1.2.0", "lamp/tap@v1.3.0")
    pages = [folder / "README.md", folder / "docs/deep/use.md", folder / "docs/CHANGELOG.md", folder / "NOTES.md", top / "README.md"]
    pages[1].parent.mkdir(parents=True)
    for one in pages:
        one.write_text(page)
    git("init", "-q")
    git("remote", "add", "origin", "git@github.com:Ann/Lamp.git")
    git("add", "-A")
    git("commit", "-q", "-m", "First")
    git("tag", "v2.0.0")
    for step, why in [("1.2.0", "does not come after 1.2.0"), ("1.1.9", "does not come after"), ("sideways", "neither a step nor a version"), ("major", "v2.0.0 is there already")]:
        assert why in run(SEAL, "bump", step, folder, code=1)
        assert [f.read_text() for f in files] == before

    said = run(SEAL, "bump", "minor", folder)
    line = next(l for l in said.splitlines() if l.startswith("Version 1.2.0 is now 1.3.0 in bloodseal.toml, package.blood, "))
    assert sorted(line.split(", ")[2:]) == ["README.md", "docs/deep/use.md", "src/main.blood", "src/out/more.blood"], said
    assert [one.read_text() for one in pages] == [raised, raised, page, page, page]
    noted = [l for l in said.splitlines() if l.endswith(" still has 1.2.0")]
    assert noted == [f"note: {where} still has 1.2.0" for where in ("README.md:2", "docs/deep/use.md:2", f"{top.resolve()}/README.md:1", f"{top.resolve()}/README.md:2")], said
    assert (folder / "src/out/more.blood").read_text() == constant.replace("1.2.0", "1.3.0")
    assert (folder / "helper/src/lib.blood").read_text() == (folder / "tools/count.blood").read_text() == constant
    assert 'note: tools/count.blood:1 still has "1.2.0"' in said and "helper" not in said, said
    assert "The build number is now 13\n" in said
    today = subprocess.run(["/bin/date", "+%Y-%m-%d"], capture_output=True, text=True).stdout.strip()
    assert f'"Unreleased" in CHANGELOG.md is now "[1.3.0] - {today}"' in said, said
    assert 'note: src/main.blood:8 still has "1.2.0"' in said and "copy.blood" not in said, said
    assert 'git tag -m "Version 1.3.0" v1.3.0' in said
    assert settings.read_text() == before[0].replace('"1.2.0"', '"1.3.0"').replace('"12"', '"13"')
    assert settings.stat().st_mode & 0o777 == 0o600
    assert package.read_text() == before[1].replace('    version: "1.2.0"', '    version: "1.3.0"')
    assert code.read_text() == before[2].replace('VERSION: str = "1.2.0"', 'VERSION: str = "1.3.0"')
    assert run(SEAL, "notes", folder) == "- A bell.\n"
    # What it tells people to type works.
    git("commit", "-qam", "Version 1.3.0")
    git("tag", "-m", "Version 1.3.0", "v1.3.0")

    # Nothing to name this time, and a version that only the package has.
    settings.write_text(before[0].replace('version = "1.2.0" # people see this\nbuild = "12"', 'build = "git"'))
    said = run(SEAL, "bump", "v1.3.1", folder)
    assert "is now 1.3.1 in package.blood, src/" in said and "build number" not in said, said
    assert "says nothing about 1.3.1 yet" in said
    # Two versions that never went together.
    settings.write_text(before[0].replace('"12"', '"2026.12"'))
    said = run(SEAL, "bump", "patch", folder)
    assert "Version 1.2.0 is now 1.2.1 in bloodseal.toml" in said and "package.blood still says 1.3.1" in said, said
    assert 'build = "2026.12"' in said and "note" in said


def raises_bloodseal(root):
    """After a bump of bloodseal itself, its own check finds the new version everywhere."""
    here = Path(__file__).resolve().parent.parent
    for name in ("src", "docs", "scripts"):
        shutil.copytree(here / name, root / name)
    for name in ("package.blood", "bloodseal.toml", "README.md", "CHANGELOG.md"):
        shutil.copy(here / name, root / name)
    run("/usr/bin/git", "init", "-q", root)
    run("/usr/bin/git", "-C", root, "remote", "add", "origin", "https://github.com/HarjjotSinghh/bloodseal.git")
    assert run("/bin/sh", root / "scripts/check-version.sh") == ""
    said = run(SEAL, "bump", "minor", root)
    assert run("/bin/sh", root / "scripts/check-version.sh") == "", said
    assert "README.md" in said and "docs/github.md" in said and "still has" not in said, said


def raises_all_or_nothing(root):
    """A file that can't be saved leaves the others as they were, and a link stays a link."""
    folder = project(root / "apps", 'version = "1.2.0"\nbuild = """\n12"""\n', icon=None)
    code, log, shared = folder / "src/main.blood", folder / "CHANGELOG.md", root / "CHANGELOG.md"
    code.write_text(code.read_text() + 'const VERSION: str = "1.2.0"\n// Used to be const VERSION: str = "1.2.0"\n')
    shared.write_text("## [Unreleased]\n\n- A bell.\n\n[Unreleased]: https://example.com/compare/v1.2.0...main\n")
    log.symlink_to("../../CHANGELOG.md")
    files = [folder / "bloodseal.toml", folder / "package.blood", code, shared]
    before = [f.read_text() for f in files]

    # None of this needs git, which doesn't work without Apple's tools.
    env = {**ENV, "DEVELOPER_DIR": str(root / "gone")}
    code.parent.chmod(0o555)
    try:
        said = run(SEAL, "bump", "minor", folder, code=1, env=env)
    finally:
        code.parent.chmod(0o755)
    assert "could not save the new version" in said and "src/main.blood" in said and "No file has changed" in said, said
    assert [f.read_text() for f in files] == before
    code.chmod(0o444)
    said = run(SEAL, "bump", "minor", folder, code=1, env=env)
    assert "src/main.blood is read-only" in said, said
    assert [f.read_text() for f in files] == before
    code.chmod(0o644)

    said = run(SEAL, "bump", "minor", folder, env=env)
    assert "The build number is now" not in said and "in bloodseal.toml is as it was" in said, said
    assert "CHANGELOG.md:5 still says where [Unreleased] leads" in said and "git diff" not in said, said
    assert code.read_text() == before[2].replace('\nconst VERSION: str = "1.2.0"', '\nconst VERSION: str = "1.3.0"')
    assert log.is_symlink() and shared.read_text().startswith("## [1.3.0]\n")


def tool_project(root, extra="", command="count"):
    """A command-line tool that says what it was given, and a program for it that needs no Blood compiler."""
    folder = project(root, f'kind = "tool"\ncommand = "{command}"\nmin_macos = "14.0"\n' + extra, icon=None)
    (folder / "LICENSE").write_text("Do as you like.\n")
    (folder / "LICENSE").chmod(0o600)
    source = root / "count.c"
    source.write_text(r"""#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
int main(int n, char **said) {
    if (n > 1 && !strcmp(said[1], "wait")) { puts("ready"); fflush(stdout); sleep(60); return 9; }
    if (n > 1 && !strcmp(said[1], "flood")) { for (;;) puts("more"); }
    if (n > 1 && !strcmp(said[1], "exit")) return atoi(said[2]);
    int c, lines = 0;
    while ((c = getchar()) != EOF) lines += c == '\n';
    printf("%d", lines);
    for (int i = 1; i < n; i++) printf("|%s", said[i]);
    printf("|%d\n", isatty(0));
    return 0;
}
""")
    run("/usr/bin/clang", "-mmacosx-version-min=14.0", source, "-o", root / "count")
    return folder, root / "count"


def tool_runs(root):
    """`run` hands the terminal over: input, pipes, signals and exit codes are the tool's own."""
    folder, program = tool_project(root)
    said = run(SEAL, "build", "--binary", program, folder)
    tool = folder / "dist/count"
    assert f"Built {tool}" in said and [p.name for p in (folder / "dist").iterdir()] == ["count"], said
    assert "Identifier=com.test.tiny" in signature(tool) and tool.stat().st_mode & 0o777 == 0o755
    run("/usr/bin/codesign", "--verify", "--strict", tool)
    assert "the built tool is signed and whole" in run(SEAL, "doctor", folder)

    def tried(*words, text=""):
        return subprocess.run([SEAL, "run", "--no-build", folder, "--", *words], input=text, capture_output=True, text=True, env=ENV, timeout=60)
    done = tried("a  b", "", "*", "--no-build", text="1\n2\n")
    assert (done.returncode, done.stdout, done.stderr) == (0, "2|a  b||*|--no-build|0\n", ""), done
    assert tried("exit", "3").returncode == 3
    # The tool is stopped the way a shell sees any other program stopped.
    for number in (signal.SIGINT, signal.SIGTERM):
        child = subprocess.Popen([SEAL, "run", "--no-build", folder, "--", "wait"], stdout=subprocess.PIPE, text=True, env=ENV)
        assert child.stdout.readline() == "ready\n"
        child.send_signal(number)
        assert child.wait(20) == -number
        child.stdout.close()
    # One whose reader went away ends quietly, as it does without bloodseal.
    child = subprocess.Popen([SEAL, "run", "--no-build", folder, "--", "flood"], stdout=subprocess.PIPE, text=True, env=ENV)
    assert child.stdout.readline() == "more\n"
    child.stdout.close()
    assert child.wait(20) == -signal.SIGPIPE
    # A build first, and its own lines come before the tool's.
    said = run(SEAL, "run", "--binary", program, folder, "--", "exit", "0")
    assert "Built" in said and not leftovers(folder / "dist")
    tool.unlink()
    assert "does not exist" in run(SEAL, "run", "--no-build", folder, code=1)


def tool_from_blood(root):
    """The whole way with the Blood compiler, from `init --tool` to the archive."""
    folder = project(root, icon=None)
    settings = folder / "bloodseal.toml"
    settings.unlink()
    assert "can't be used together" in run(SEAL, "init", "--tool", "--icon", "a.png", folder, code=1)
    package = folder / "package.blood"
    plain = package.read_text()
    package.write_text(plain.replace('name: "tiny"', 'name: "test"'))
    assert "choose another name with --name" in run(SEAL, "init", "--tool", folder, code=1) and not settings.exists()
    package.write_text(plain)
    said = run(SEAL, "init", folder)
    assert "run bloodseal init --tool" in said, said
    settings.unlink()
    said = run(SEAL, "init", "--tool", "--name", "Tiny Counter", "--id", "com.test.counter", folder)
    assert "init --tool" not in said and stat.S_IMODE(settings.stat().st_mode) == 0o644, said
    text = settings.read_text()
    assert 'kind = "tool"' in text and 'command = "tiny"' in text, text
    said = run(SEAL, "tar", folder)
    assert "tiny runs" in run(folder / "dist/tiny")
    assert (folder / "dist/tiny-macos-arm64.tar.gz").exists() and "formula" not in said, said
    assert "No problems found" in run(SEAL, "doctor", folder)


def tool_archive(root):
    """What `tar` makes: a clean archive, its checksum, and a formula Homebrew can read."""
    folder, program = tool_project(root)
    settings = folder / "bloodseal.toml"
    said = run(SEAL, "tar", "--binary", program, folder)
    packed = folder / "dist/count-macos-arm64.tar.gz"
    assert f"Packed {packed}" in said and "formula" not in said, said
    assert run("/usr/bin/shasum", "-a", "256", "-c", packed.name + ".sha256", cwd=packed.parent) == packed.name + ": OK\n"
    with tarfile.open(packed) as inside:
        members = inside.getmembers()
    assert [(m.name, m.mode & 0o777, m.uid, m.gid, m.uname, m.gname, m.pax_headers) for m in members] == [
        (name, mode, 0, 0, "", "", {}) for name, mode in [("count", 0o755), ("LICENSE", 0o644), ("THIRD-PARTY-LICENSES.txt", 0o644)]], members
    out = root / "elsewhere"
    out.mkdir()
    run("/usr/bin/tar", "-xzf", packed, "-C", out)
    run("/usr/bin/codesign", "--verify", "--strict", out / "count")
    # macOS itself notes which app made a file, on every file.
    assert set(run("/usr/bin/xattr", out / "count").split()) <= {"com.apple.provenance"}
    run(out / "count", "exit", "0")

    # The formula, once the settings are enough for one.
    settings.write_text(settings.read_text() + 'homepage = "https://github.com/someone/count"\n')
    said = run(SEAL, "tar", "--binary", program, folder)
    assert "no Homebrew formula" in said and "has no about" in said, said
    settings.write_text(settings.read_text() + 'about = "Counts \\"lines\\" #{fast}"\n')
    said = run(SEAL, "tar", "--binary", program, folder)
    formula = folder / "dist/count.rb"
    assert f"Wrote {formula}" in said and stat.S_IMODE(formula.stat().st_mode) == 0o644, said
    run("/usr/bin/ruby", "-c", formula)
    (root / "read.rb").write_text("""require "json"
SEEN = {}
class Formula
  %w[desc homepage url version sha256].each { |k| define_singleton_method(k) { |v| SEEN[k] = v } }
  def self.depends_on(what) (SEEN["depends_on"] ||= []) << what end
  def self.test() end
  def bin() Class.new { def install(file) SEEN["installs"] = file end }.new end
  def prefix() Class.new { def install(file) SEEN["keeps"] = file end }.new end
end
load ARGV[0]
made = Object.const_get(ARGV[1])
SEEN["parent"] = made.superclass.name
made.new.install
puts JSON.generate(SEEN)
""")
    seen = json.loads(run("/usr/bin/ruby", "-Ku", root / "read.rb", formula, "Count"))
    assert seen == {"desc": 'Counts "lines" #{fast}', "homepage": "https://github.com/someone/count", "version": "1.2.0",
                    "url": "https://github.com/someone/count/releases/download/v1.2.0/count-macos-arm64.tar.gz",
                    "sha256": Path(f"{packed}.sha256").read_text().split()[0],
                    "depends_on": [{"arch": "arm64"}, {"macos": "sonoma"}], "parent": "Formula", "installs": "count", "keeps": "THIRD-PARTY-LICENSES.txt"}, seen
    assert not leftovers(folder / "dist")
    # Without a new formula, the one for the last archive goes.
    enough = settings.read_text()
    settings.write_text(enough.replace("homepage", "# homepage"))
    said = run(SEAL, "tar", "--binary", program, folder)
    assert f"Removed {formula}" in said and not formula.exists(), said
    # New capitals reach the file names, which GitHub and Homebrew tell apart.
    settings.write_text(enough.replace('"count"', '"Count"'))
    run(SEAL, "tar", "--binary", program, folder)
    assert {"Count", "Count-macos-arm64.tar.gz", "Count-macos-arm64.tar.gz.sha256", "count.rb"} == {p.name for p in (folder / "dist").iterdir()}
    # A tool named like its license, on a Mac where new files are private.
    settings.write_text(enough.replace('"count"', '"license"'))
    run("/bin/sh", "-c", 'umask 077; "$@"', "sh", SEAL, "tar", "--binary", program, folder)
    with tarfile.open(folder / "dist/license-macos-arm64.tar.gz") as inside:
        assert [(m.name, m.mode & 0o777) for m in inside.getmembers()] == [("license", 0o755), ("LICENSE.txt", 0o644), ("THIRD-PARTY-LICENSES.txt", 0o644)]
        assert inside.extractfile("license").read()[:4] == b"\xcf\xfa\xed\xfe"
    settings.write_text(enough)
    run(SEAL, "tar", "--binary", program, folder)

    # Files bloodseal didn't make are left alone.
    formula.unlink()
    formula.write_text("mine")
    assert "is in the way" in run(SEAL, "tar", "--binary", program, folder, code=1) and formula.read_text() == "mine"
    formula.unlink()
    # A tool brings nothing along, so what it loads has to be on the other Mac.
    (root / "f.c").write_text("int f(void) { return 0; }\n")
    (root / "g.c").write_text("int f(void); int main(void) { return f(); }\n")
    run("/usr/bin/clang", "-mmacosx-version-min=14.0", "-dynamiclib", root / "f.c", "-install_name", root / "libf.dylib", "-o", root / "libf.dylib")
    run("/usr/bin/clang", "-mmacosx-version-min=14.0", root / "g.c", root / "libf.dylib", "-o", root / "linked")
    kept = packed.read_bytes()
    said = run(SEAL, "tar", "--binary", root / "linked", folder, code=1)
    assert "other Macs won't have" in said and "bundle_libraries" not in said, said
    assert "needs macOS 15.0, but the tool says 14.0" in run(SEAL, "tar", "--binary", c_program(root / "late", "15.0"), folder, code=1)
    assert packed.read_bytes() == kept and not leftovers(folder / "dist")


def tool_installed(root):
    """`install` puts a tool where the terminal finds it, and never in place of another program."""
    folder, program = tool_project(root)
    settings = folder / "bloodseal.toml"
    home, other = root / "home", root / "other"
    own = home / ".local/bin"
    other.mkdir()

    def install(*path, to=None, code=0):
        return run(SEAL, "install", "--binary", program, *([] if to is None else ["--to", to]), folder, code=code, env={**ENV, "HOME": str(home), "PATH": ":".join(map(str, path))})
    # Nothing suits, so it makes the usual folder, and the line it prints puts that on the PATH.
    said = install("/usr/bin", "/bin")
    assert f"Installed {own}/count\n" in said, said
    line = said.split("new terminal: ")[1].strip()
    run("/bin/sh", "-c", line, env={**ENV, "HOME": str(home)})
    assert (home / ".zprofile").read_text() == 'export PATH="$HOME/.local/bin:$PATH"\n'
    assert run("/bin/zsh", "-lc", "command -v count", env={"HOME": str(home), "PATH": "/usr/bin:/bin"}).strip() == str(own / "count")
    run("/usr/bin/codesign", "--verify", "--strict", own / "count")
    said = install("/usr/bin", own)
    assert "in place of the earlier one" in said and "terminal" not in said, said
    assert not leftovers(own) and not (own / "count").is_symlink()

    # Another program of that name stays, and one that would hide the tool stops it.
    (other / "count").write_text("mine")
    (other / "count").chmod(0o755)
    assert "is another program" in install(other, own, code=1)
    assert "is in the way" in install(own, to=other, code=1) and (other / "count").read_text() == "mine"
    assert "--to is empty" in install(own, to="", code=1)
    # A link to a disk that was taken out is no free place.
    (root / "links").mkdir()
    (root / "links/count").symlink_to("/nowhere/count")
    assert "isn't there" in install(own, to=root / "links", code=1) and (root / "links/count").is_symlink()
    assert "Installed" in install(own, other)
    assert f"Installed {root}/new/count" in install(own, to=root / "new")
    settings.write_text(settings.read_text().replace("com.test.tiny", "com.test.another"))
    assert "is another program" in install(own, code=1)
    assert "leave out --no-build" in run(SEAL, "install", "--no-build", folder, code=1)


def tool_or_app(root):
    """Commands and settings for the other kind of program say what to do instead."""
    folder, program = tool_project(root)
    for command in ("dmg", "zip", "cask"):
        assert "run bloodseal tar" in run(SEAL, command, folder, code=1)
    assert "tools have no icon" in run(SEAL, "icon", folder, code=1)
    settings = folder / "bloodseal.toml"
    plain = settings.read_text()
    settings.write_text(plain + 'icon = "icon.png"\n')
    assert "icon is for apps" in run(SEAL, "build", folder, code=1)
    settings.write_text(plain.replace('kind = "tool"', 'kind = "app"'))
    assert "run bloodseal dmg" in run(SEAL, "tar", folder, code=1)
    settings.write_text(plain)
    # Something else with the tool's name in the output folder is not replaced.
    (folder / "dist").mkdir()
    (folder / "dist/count").write_text("mine")
    assert "is in the way" in run(SEAL, "build", "--binary", program, folder, code=1)
    assert (folder / "dist/count").read_text() == "mine"


def tool_on_github(root):
    """The Action and the workflow for a tool."""
    top = root / "repo"
    folder, _ = tool_project(top, 'homepage = "https://github.com/a/count"\nabout = "Counts lines"\n')
    (top / ".git").mkdir()
    temp, outputs = root / "temp", root / "outputs"
    temp.mkdir()
    env = {**ENV, "RUNNER_TEMP": str(temp), "GITHUB_OUTPUT": str(outputs), "APP_FOLDER": str(folder),
           "CERTIFICATE": "", "CERTIFICATE_PASSWORD": "", "SIGN": "", "BLOOD_VERSION": "", "CASK": "true"}
    here = Path(SEAL).parent.parent
    said = run(here / "scripts/action.sh", env=env)
    assert "count, a program for the terminal" in said, said
    dist = folder / "dist"
    packed = dist / "count-macos-arm64.tar.gz"
    assert outputs.read_text() == f"app={dist}/count\narchive={packed}\nformula={dist}/count.rb\nchecksum={packed}.sha256\nchanges=\nversion=1.2.0\n", outputs.read_text()
    # A line that a script of the project prints is no formula.
    settings = folder / "bloodseal.toml"
    enough = settings.read_text()
    settings.write_text(enough.replace("homepage", "# homepage") + 'before_build = ["/bin/echo", "Wrote", "src/version.blood"]\n')
    outputs.unlink()
    run(here / "scripts/action.sh", env=env)
    assert "\nformula=\n" in outputs.read_text(), outputs.read_text()
    settings.write_text(enough)
    outputs.unlink()
    said = run(spoiling_action(root), env=env, code=1)
    assert f"::error title=bloodseal::people on other Macs would have a problem with {packed.name}" in said and not outputs.exists(), said
    said = run(SEAL, "github", folder)
    path = top / ".github/workflows/release.yml"
    assert "git tag v1.2.0" in said and stat.S_IMODE(path.stat().st_mode) == 0o644
    to_json = ("/usr/bin/ruby", "-ryaml", "-rjson", "-e", "puts YAML.load(File.read(ARGV[0])).to_json")
    seal, release = json.loads(run(*to_json, path))["jobs"]["mac"]["steps"][1:]
    assert seal["with"] == {"folder": "tiny app"}
    used = {k: v.split(".outputs.")[1].split(" ")[0] for k, v in release["env"].items() if "steps.seal" in v}
    assert used == {"VERSION": "version", "ARCHIVE": "archive", "CHECKSUM": "checksum", "FORMULA": "formula", "CHANGES": "changes"}
    assert set(used.values()) <= set(json.loads(run(*to_json, here / "action.yml"))["outputs"])
    (root / "gh").write_text('#!/bin/sh\nprintf "[%s]" "$@"\n')
    (root / "gh").chmod(0o755)
    said = run("/bin/bash", "-e", "-c", release["run"], env={"PATH": f"{root}:/usr/bin:/bin", "TAG": "v1.2.0", "VERSION": "1.2.0", "ARCHIVE": "/a b/x", "CHECKSUM": "/c", "FORMULA": "/f", "NOTES": "n"})
    assert said.endswith("[--generate-notes][/a b/x][/c][/f]"), said


@contextmanager
def fake_github(root):
    """Answers for GitHub on this Mac. curl gets here because the program's surroundings name it as
    the proxy and trust its certificate, so the program itself has nothing in it for tests. `files`
    has what a release offers by name: bytes, or a function that answers by itself."""
    pem = root / "github.pem"
    run("/usr/bin/openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=api.github.com",
        "-addext", "subjectAltName=DNS:api.github.com,DNS:github.com,DNS:release-assets.githubusercontent.com", "-keyout", root / "github.key", "-out", pem)
    secure = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    secure.load_cert_chain(pem, root / "github.key")
    door = socket.create_server(("127.0.0.1", 0))
    github = {"status": 200, "body": "", "wait": 0, "asked": [], "to": "", "files": {}}

    def send_file(inside, host, asked):
        """Like GitHub, github.com only says where the file is, and another server has it."""
        name = asked.split(" ")[1].split("/")[-1]
        if name not in github["files"]:
            return inside.sendall(b"HTTP/1.1 404 x\r\nConnection: close\r\n\r\nnone")
        if host == "github.com":
            return inside.sendall(f"HTTP/1.1 302 x\r\nLocation: https://release-assets.githubusercontent.com/{name}\r\nConnection: close\r\n\r\n".encode())
        answer = github["files"][name]
        if callable(answer):
            answer = answer(inside)
        if answer is not None:
            inside.sendall(f"HTTP/1.1 200 x\r\nContent-Length: {len(answer)}\r\nConnection: close\r\n\r\n".encode() + answer)

    def words(line):
        text = b""
        while b"\r\n\r\n" not in text:
            more = line.recv(4096)
            if not more:
                break
            text += more
        return text.decode()

    def serve(line):
        try:
            with line:
                asked = words(line)
                if asked.startswith("GET "):  # Someone followed a link without encryption.
                    return line.sendall(f"HTTP/1.1 200 x\r\nConnection: close\r\n\r\n{github['body']}".encode())
                host = asked.split(" ")[1].removesuffix(":443")
                assert asked.startswith("CONNECT ") and host in ("api.github.com", "github.com", "release-assets.githubusercontent.com"), asked
                line.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
                with secure.wrap_socket(line, server_side=True) as inside:
                    wanted = words(inside)
                    if host != "api.github.com":
                        return send_file(inside, host, wanted)
                    github["asked"].append(wanted)
                    time.sleep(github["wait"])
                    inside.sendall(f"HTTP/1.1 {github['status']} x\r\nLocation: {github['to']}\r\nConnection: close\r\n\r\n{github['body']}".encode())
        except OSError:
            pass  # curl hung up, as it should when an answer is slow or too long.

    def listen():
        while True:
            try:
                line, _ = door.accept()
            except OSError:
                return
            threading.Thread(target=serve, args=(line,), daemon=True).start()

    threading.Thread(target=listen, daemon=True).start()
    github["plain"] = f"http://127.0.0.1:{door.getsockname()[1]}"
    github["env"] = {"HTTPS_PROXY": github["plain"], "CURL_CA_BUNDLE": str(pem)}
    try:
        yield github
    finally:
        door.close()


def add_updates(root, folder):
    """Adds the updates package from a git address to the project. Gives what `blood` needs around it."""
    shared = root / "shared"
    shutil.copytree(Path(__file__).resolve().parent.parent / "updates", shared / "updates", ignore=shutil.ignore_patterns(".blood"))
    git = ["git", "-C", shared, "-c", "user.name=a", "-c", "user.email=a@example.com", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"]
    run("git", "init", "-q", shared)
    run(*git, "add", ".")
    run(*git, "commit", "-qm", "x")
    run(*git, "tag", "v1.0.0")
    blood = {**ENV, "BLOOD_PKG_CACHE": str(root / "cache")}
    run(BLOOD, "pkg", "add", f"file://{shared}", "--tag", "v1.0.0", "--path", "updates", "--caps", "Clock,Env,Fs,Process", cwd=folder, env=blood)
    return blood


def newer_release(root):
    """An app that adds the updates package from a git address hears about a newer release, once a day."""
    folder = project(root, icon=None)
    (folder / "src/main.blood").write_text("""namespace tiny

pub fn main() -> u8 {
    provide { std.sys.Host } {
        let have = updates.own_version() ?? "1.0"
        let now = std.sys.Env.arg(0) is .Some(_)
        let found = (if now { updates.newer("you/tiny", have)? } else { updates.newer_daily("you/tiny", have, "com.test.tiny")? }) catch { e => {
            std.sys.Stdio.eprintln("no answer: ${e.message}")
            return 1
        } }
        if found is .Some(r) { std.sys.Stdio.eprintln("$have to ${r.version}: ${r.page} ${r.notes}") } else { std.sys.Stdio.eprintln("$have is the newest") }
        0
    }
}
""")
    blood = add_updates(root, folder)
    run(BLOOD, "check", cwd=folder, env=blood)
    tool = root / "tiny"
    run(BLOOD, "build", "--frozen", "tiny.main", "-o", tool, cwd=folder, env=blood)
    run(SEAL, "build", "--binary", tool, folder)
    app = folder / "dist/Tiny Tool.app/Contents/MacOS/tiny-tool"

    def release(tag, **more):
        return json.dumps({"tag_name": tag, "draft": False, "prerelease": False, "body": "Brighter.", **more})

    with fake_github(root) as github:
        env = {**os.environ, "HOME": str(root / "home"), **github["env"]}
        for name in ("https_proxy", "NO_PROXY", "no_proxy", "ALL_PROXY", "all_proxy"):
            env.pop(name, None)
        (root / "home").mkdir()
        # This would send the request elsewhere if curl read it.
        (root / "home/.curlrc").write_text('user-agent = "me"\nproxy = "http://127.0.0.1:1"\n')

        github["body"] = release("v1.10.0")
        page = "https://github.com/you/tiny/releases/tag/v1.10.0"
        assert run(app, "now", env=env) == f"1.2.0 to 1.10.0: {page} Brighter.\n"
        assert run(tool, "now", env=env) == f"1.0 to 1.10.0: {page} Brighter.\n"
        # Through a link in another folder the program still knows its app.
        (root / "linked").symlink_to(app)
        assert run(root / "linked", "now", env=env) == f"1.2.0 to 1.10.0: {page} Brighter.\n"
        asked = github["asked"][0].split("\r\n")
        assert asked[0] == "GET /repos/you/tiny/releases/latest HTTP/1.1", asked
        assert sorted(asked[1:]) == ["", "", "Accept: application/vnd.github+json", "Host: api.github.com", "User-Agent: updates"], asked
        for body in (release("v1.2.0"), release("v1.1.9"), release("nightly"), release("v2.0", draft=True), release("v2.0", prerelease=True)):
            github["body"] = body
            said = run(app, "now", env=env)
            assert said == "1.2.0 is the newest\n", (body, said)

        # Everything that can go wrong is a plain failure, soon.
        for status, body, words in [(404, "{}", "has no releases on GitHub"), (403, "{}", "too many requests"), (429, "{}", "too many requests"), (500, "", "error 500"),
                                    (200, "<html>", "not about a release"), (200, "", "not about a release"), (200, " " * 3_000_000, "too long")]:
            github.update(status=status, body=body)
            said = run(app, "now", env=env, code=1)
            assert words in said, said
        github.update(status=404, body="{}")
        # macOS writes lines of its own to the error output of a program started like this.
        assert "has no releases on GitHub" in run(app, "now", env={**env, "MallocStackLogging": "1"}, code=1)
        # GitHub sends you on when a repository was renamed, but never to a page without encryption.
        github.update(status=302, body=release("v9.0"), to=github["plain"] + "/moved")
        assert "could not reach GitHub" in run(app, "now", env=env, code=1)
        github.update(status=200, body=release("v3.0"), wait=9, to="")
        started = time.monotonic()
        said = run(app, "now", env=env, code=1)
        assert "took too long" in said and time.monotonic() - started < 8, said
        github["wait"] = 0
        assert "could not reach GitHub" in run(app, "now", env={**env, "HTTPS_PROXY": "http://127.0.0.1:1"}, code=1)
        # A certificate the Mac doesn't trust.
        assert "could not reach GitHub" in run(app, "now", env={k: v for k, v in env.items() if k != "CURL_CA_BUNDLE"}, code=1)

        # One request a day, whether it went well or not.
        memory = root / "home/Library/Caches/com.test.tiny/updates.json"
        asked = len(github["asked"])
        for _ in range(2):
            assert "1.2.0 to 3.0: " in run(app, env=env)
        assert len(github["asked"]) == asked + 1 and memory.exists()
        def a_day_later():
            look = json.loads(memory.read_text())
            memory.write_text(json.dumps({**look, "at": look["at"] - 86_400}))
        a_day_later()
        assert "could not reach GitHub" in run(app, env={**env, "HTTPS_PROXY": "http://127.0.0.1:1"}, code=1)
        # The release it heard about before still holds.
        assert "1.2.0 to 3.0: " in run(app, env=env) and len(github["asked"]) == asked + 1
        a_day_later()
        github["body"] = release("v3.1")
        assert "1.2.0 to 3.1: " in run(app, env=env) and len(github["asked"]) == asked + 2


UPDATING = """namespace tiny

const SAYS: str = "SPOKEN"

pub fn main() -> u8 {
    provide { std.sys.Host } {
        let have = updates.own_version() ?? "?"
        let to = std.sys.Env.arg(0) ?? ""
        if to.is_empty() {
            // macOS opened the app. It leaves a note beside itself.
            let app = std.text.split_once(std.sys.Process.self_path() ?? "", "/Contents/") ?? return 1
            std.sys.write_text("${app.before}.ran", "$SAYS $have") catch { _ => return 1 }
            return 0
        }
        if to == "version" {
            std.sys.Stdio.eprintln("$SAYS $have")
            return 0
        }
        let release = updates.Release { version: to.clone(), page: "https://github.com/you/tiny/releases/tag/v$to", notes: "" }
        if to == "newest" {
            let known = updates.newer("you/tiny", have) catch { _ => return 3 }
            if known is .Some(k) { release = k.clone() } else { return 2 }
        }
        let new = updates.install(release) catch { e => {
            std.sys.Stdio.eprintln("no: ${e.message}")
            return 1
        } }
        std.sys.Stdio.eprintln("now ${new.version} at ${new.app}")
        if std.sys.Env.arg(1) is .Some(_) { updates.reopen(new) catch { e => std.sys.Stdio.eprintln("no: ${e.message}") } }
        0
    }
}
"""


class Updating:
    """An app that installs its own updates: version 1.2.0 in place, 1.10.0 on offer, and its key.
    The key is made here, in a pretend home, and goes away with the test."""

    def __init__(self, root, app_id="com.test.updating", extra="", env=ENV, sign=()):
        self.root, self.id = root, app_id
        self.folder = project(root, "menu_bar_only = true\n" + extra, icon=None, app_id=app_id)
        self.home = root / "home"
        self.home.mkdir(exist_ok=True)
        self.seal = {**env, "HOME": str(self.home)}
        source = self.folder / "src/main.blood"
        blood = add_updates(root, self.folder)
        for says in ("first", "second"):
            source.write_text(UPDATING.replace("SPOKEN", says))
            run(BLOOD, "check", cwd=self.folder, env=blood)
            run(BLOOD, "build", "--frozen", "tiny.main", "-o", root / says, cwd=self.folder, env=blood)
        self.said = run(SEAL, "update-key", self.folder, env=self.seal)
        self.key = self.home / f"Library/Application Support/bloodseal/{app_id}.update-key"
        run(SEAL, "build", "--binary", root / "first", *sign, self.folder, env=self.seal)
        self.first = root / "kept/Tiny Tool.app"
        self.first.parent.mkdir()
        (self.folder / "dist/Tiny Tool.app").rename(self.first)
        self.app = root / "Applications/Tiny Tool.app"
        self.app.parent.mkdir()
        self.arch = os.uname().machine
        self.files = self.release("1.10.0", *sign)
        self.put_back()

    def release(self, version, *more, name="second"):
        """The files of a release, as bloodseal makes them."""
        package = self.folder / "package.blood"
        package.write_text(re.sub(r'(?m)^    version: ".*"$', f'    version: "{version}"', package.read_text()))
        out = self.root / f"release {version}"
        shutil.rmtree(out, ignore_errors=True)
        said = run(SEAL, "zip", "--binary", self.root / name, "--out", out, *more, self.folder, env=self.seal)
        assert f"Signed update in " in said, said
        return {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()}

    def put_back(self):
        shutil.rmtree(self.app.parent)
        self.app.parent.mkdir()
        run("/usr/bin/ditto", self.first, self.app)

    def program(self, app=None):
        return (app or self.app) / "Contents/MacOS/tiny-tool"

    def around(self, github):
        env = {**os.environ, "HOME": str(self.home), **github["env"]}
        for name in ("https_proxy", "NO_PROXY", "no_proxy", "ALL_PROXY", "all_proxy"):
            env.pop(name, None)
        return env

    def signed(self, archive, **other):
        """The signed file for `archive`, with anything in it that the developer's key could sign."""
        about = {"id": self.id, "version": "1.10.0", "arch": self.arch, "file": "a.zip", "size": len(archive), "sha256": hashlib.sha256(archive).hexdigest(), **other}
        text = "bloodseal update 1\n" + "".join(f"{k}: {v}\n" for k, v in about.items())
        made = subprocess.run(["/usr/bin/openssl", "dgst", "-sha256", "-sign", str(self.key)], input=text.encode(), capture_output=True, check=True).stdout
        return (text + f"signature: {base64.b64encode(made).decode()}\n").encode()

    def offer(self, archive, **other):
        return {f"{self.id}-{self.arch}.update": self.signed(archive, **other), "a.zip": archive}

    def is_whole(self, says="first 1.2.0", app=None):
        app = app or self.app
        assert not app.is_symlink()
        run("/usr/bin/codesign", "--verify", "--deep", "--strict", app)
        said = run(self.program(app), "version")
        assert said == says + "\n", said


def app_updates_itself(root):
    """An app installs a newer version of itself, and opens it again only when it wants to."""
    app = Updating(root)
    private = app.key.read_text()
    assert stat.S_IMODE(app.key.stat().st_mode) == 0o600 and "PRIVATE KEY" in private
    assert private.split("\n")[1] not in app.said, app.said
    settings = (app.folder / "bloodseal.toml").read_text()
    public = re.search(r'^update_key = "(.+)"$', settings, re.M)[1]
    assert plistlib.loads((app.app / "Contents/Info.plist").read_bytes())["BloodsealUpdateKey"] == public
    names = sorted(app.files)
    assert names == sorted([f"{app.id}-{app.arch}.update", f"tiny-tool-1.10.0-{app.arch}.zip", f"tiny-tool-1.10.0-{app.arch}.zip.sha256"]), names

    # What people made, what lies beside the app, and what an update left that was stopped long ago.
    data = app.home / "Library/Application Support/com.test.updating/notes.txt"
    data.parent.mkdir(parents=True)
    data.write_text("mine")
    beside = app.app.parent
    def lay_out():
        (beside / "Other.app").mkdir()
        (beside / f".{app.id}.update-99999").mkdir()
        (beside / f".{app.id}.update-99999/half").write_text("x")
        (beside / f".{app.id}.update-notes").mkdir()
        (beside / f".{app.id}.update-88888").symlink_to(data.parent)
    with fake_github(root) as github:
        env = app.around(github)
        github["files"] = app.files
        github["body"] = json.dumps({"tag_name": "v1.10.0", "draft": False, "prerelease": False, "body": ""})
        lay_out()
        assert run(app.program(), "version") == "first 1.2.0\n"
        said = run(app.program(), "newest", env=env)
        assert said == f"now 1.10.0 at {app.app}\n", said
        app.is_whole("second 1.10.0")
        assert data.read_text() == "mine"
        assert sorted(p.name for p in beside.iterdir()) == sorted(["Tiny Tool.app", "Other.app", f".{app.id}.update-notes", f".{app.id}.update-88888"]), os.listdir(beside)
        # curl puts no mark of the web on it, so macOS doesn't stop the first opening.
        assert "com.apple.quarantine" not in run("/usr/bin/xattr", "-r", app.app)
        time.sleep(1)
        assert not (beside / "Tiny Tool.app.ran").exists()
        # Again: nothing is newer now, by GitHub's word or anyone else's.
        assert run(app.program(), "newest", env=env, code=2) == ""
        assert "1.10.0 is not newer than 1.10.0" in run(app.program(), "1.10.0", env=env, code=1)

        # Through a link, the app is replaced and the link stays.
        app.put_back()
        (root / "linked").symlink_to(app.app)
        run(app.program(root / "linked"), "1.10.0", env=env)
        assert (root / "linked").is_symlink()
        app.is_whole("second 1.10.0")

        # Asked to, it opens the new version once the old one has ended.
        app.put_back()
        run(app.program(), "1.10.0", "reopen", env=env)
        note = beside / "Tiny Tool.app.ran"
        for _ in range(100):
            if note.exists() and note.read_text():
                break
            time.sleep(0.2)
        assert note.read_text() == "second 1.10.0"

        # An app without the setting is the same as before, and can't be made to install anything.
        text = (app.folder / "bloodseal.toml").read_text()
        (app.folder / "bloodseal.toml").write_text(re.sub("(?m)^update_key.*\n", "", text))
        run(SEAL, "zip", "--binary", root / "first", "--out", root / "plain", app.folder, env=app.seal)
        assert sorted(p.suffix for p in (root / "plain").iterdir()) == [".sha256", ".zip"]
        plain = app.folder / "dist/Tiny Tool.app"
        assert "BloodsealUpdateKey" not in plistlib.loads((plain / "Contents/Info.plist").read_bytes())
        assert "this app has no key to check updates with" in run(app.program(plain), "9.0", env=env, code=1)


def zipped(root, *more, app=None, name="made.zip"):
    """A .zip with a copy of `app`, changed by the functions in `more`."""
    work = root / "making"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    if app:
        run("/usr/bin/ditto", app, work / "Tiny Tool.app")
    for change in more:
        change(work)
    out = root / name
    out.unlink(missing_ok=True)
    run("/usr/bin/zip", "-qry", out, ".", cwd=work)
    return out.read_bytes()


def bad_updates_are_refused(root):
    """Each attack on an update, one after the other. The app that is there stays whole every time."""
    app = Updating(root)
    good_list, good_zip = f"{app.id}-{app.arch}.update", f"tiny-tool-1.10.0-{app.arch}.zip"
    outside = root / "outside.txt"
    outside.write_text("mine")
    new = root / "new"
    run("/usr/bin/ditto", "-x", "-k", root / "release 1.10.0" / good_zip, new)
    new = new / "Tiny Tool.app"

    def endless(inside):
        inside.sendall(b"HTTP/1.1 200 x\r\nConnection: close\r\n\r\n")
        while True:
            inside.sendall(b"x" * 65536)

    def huge(inside):
        inside.sendall(b"HTTP/1.1 200 x\r\nContent-Length: 99999999999\r\nConnection: close\r\n\r\n")
        endless(inside)

    def slow(inside):
        inside.sendall(b"HTTP/1.1 200 x\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(app.files[good_zip]))
        while True:
            inside.sendall(b"x")
            time.sleep(0.2)

    def cut(inside):
        inside.sendall(b"HTTP/1.1 200 x\r\nContent-Length: %d\r\nConnection: close\r\n\r\nxxxx" % len(app.files[good_zip]))

    with fake_github(root) as github:
        env = app.around(github)

        def refused(files, words, to="1.10.0"):
            github["files"] = files
            started = time.monotonic()
            said = run(app.program(), to, env=env, code=1)
            assert said.startswith("no: ") and words in said, (words, said)
            assert time.monotonic() - started < 60
            app.is_whole()
            assert os.listdir(app.app.parent) == ["Tiny Tool.app"], os.listdir(app.app.parent)
            assert outside.read_text() == "mine" and not (root / "escaped").exists()

        unsigned, changed = "not signed by this app's developer", "not the one its developer signed"
        # The archive was changed, or both files were, by someone who has GitHub but not the key.
        zip_bytes = bytearray(app.files[good_zip])
        zip_bytes[len(zip_bytes) // 2] ^= 1
        refused({**app.files, good_zip: bytes(zip_bytes)}, changed)
        refused({**app.files, good_zip: app.files[good_zip][:-1]}, changed)
        text = app.files[good_list].decode()
        for other in (text.replace("1.10.0", "1.11.0", 1), text.replace("sha256: ", "sha256: 0", 1), text.split("signature")[0], text + "x", "", "\0" * 100, "signature: \nsignature: \n"):
            refused({**app.files, good_list: other.encode()}, unsigned, to="1.11.0" if "1.11.0" in other else "1.10.0")
        theirs = root / "theirs"
        run("/usr/bin/openssl", "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", theirs)
        own, app.key = app.key, theirs
        refused(app.offer(app.files[good_zip]), unsigned)
        app.key = own
        # Everything from here on carries the developer's own signature.
        archive = app.files[good_zip]
        # An old version again, under the name of a new release or its own.
        old = app.release("1.1.0", name="first")
        refused(old, "is version 1.1.0 and not 1.10.0")
        refused(old, "1.1.0 is not newer than 1.2.0", to="1.1.0")
        # Another app's update, and that app under this one's name.
        refused(app.offer(archive, id="com.test.other"), "is for another app, com.test.other")
        def rename(work):
            plist = work / "Tiny Tool.app/Contents/Info.plist"
            plist.write_bytes(plistlib.dumps({**plistlib.loads(plist.read_bytes()), "CFBundleIdentifier": "com.test.other"}))
        refused(app.offer(zipped(root, rename, app=new)), "has another app in it")
        refused(app.offer(archive, version="1.11.0"), "is version 1.10.0 and not 1.11.0", to="1.11.0")
        refused(app.offer(archive, arch="riscv"), "another processor")
        refused(app.offer(archive, file="../a.zip"), "newer version of this app's updater")
        refused(app.offer(archive, size=9_999_999_999), "newer version of this app's updater")
        refused(app.offer(archive, more="x"), "newer version of this app's updater")
        # A signature that is right for a program that isn't.
        def spoil(work):
            with open(work / "Tiny Tool.app/Contents/MacOS/tiny-tool", "ab") as program:
                program.write(b"x")
        refused(app.offer(zipped(root, spoil, app=new)), "code signature of the update is damaged")
        # Links and paths that lead out, and things that are no app.
        def link(to, at="Contents/Resources/link"):
            def change(work):
                place = work / "Tiny Tool.app" / at
                place.parent.mkdir(exist_ok=True)
                place.symlink_to(to)
            return change
        for to in (outside, "../../../../../outside.txt", "/", "/nothing/here"):
            refused(app.offer(zipped(root, link(to), app=new)), "a link that leads out")
        refused(app.offer(zipped(root, lambda work: (work / "Tiny Tool.app").symlink_to(app.app))), "other than one app")
        refused(app.offer(zipped(root, lambda work: (work / "More.app").mkdir(), app=new)), "other than one app")
        refused(app.offer(zipped(root, lambda work: (work / "Tiny.app").write_text("x"))), "other than one app")
        for name in ("../escaped", "../../escaped", "Tiny Tool.app/../../../../escaped", str(root / "escaped")):
            made = io.BytesIO()
            with zipfile.ZipFile(made, "w") as z:
                z.writestr(name, "x")
            refused(app.offer(made.getvalue()), "")
        # A link first, then a file through it.
        made = io.BytesIO()
        with zipfile.ZipFile(made, "w") as z:
            way = zipfile.ZipInfo("Tiny Tool.app/way")
            way.create_system, way.external_attr = 3, (stat.S_IFLNK | 0o755) << 16
            z.writestr(way, str(root))
            z.writestr("Tiny Tool.app/way/escaped", "x")
        refused(app.offer(made.getvalue()), "")
        refused(app.offer(b"not a zip"), "could not unpack")

        # Servers that send too much, too slowly, too little or nothing.
        refused({good_list: endless}, "larger than it should be")
        refused({good_list: huge}, "larger than it should be")
        refused({**app.files, good_zip: endless}, "larger than it should be")
        refused({**app.files, good_zip: huge}, "larger than it should be")
        refused({**app.files, good_zip: slow}, "took too long")
        refused({**app.files, good_zip: cut}, "")
        refused({}, "download it by hand")
        refused({good_list: app.files[good_list]}, "missing on GitHub")

        # While the archive comes, someone puts a link or another app at the app's place.
        aside = root / "aside.app"
        for put in (lambda: app.app.symlink_to(aside), lambda: run("/usr/bin/ditto", app.first, app.app), lambda: None):
            def swap(inside):
                work, = app.app.parent.glob(f".{app.id}.update-*")
                assert stat.S_IMODE(work.stat().st_mode) == 0o700
                app.app.rename(aside)
                put()
                return app.files[good_zip]
            github["files"] = {**app.files, good_zip: swap}
            said = run(app.program(), "1.10.0", env=env, code=1)
            assert "changed" in said or "could not" in said, said
            app.is_whole(app=aside)
            left = os.listdir(app.app.parent)
            assert left in (["Tiny Tool.app"], []), left
            if app.app.is_symlink():
                app.app.unlink()
            elif app.app.exists():
                app.is_whole()
                shutil.rmtree(app.app)
            aside.rename(app.app)

        # Two at once: the second one leaves it to the first.
        waits = threading.Event()
        github["files"] = {**app.files, good_zip: lambda inside: waits.wait(30) and app.files[good_zip]}
        first = subprocess.Popen([app.program(), "1.10.0"], env=env, stderr=subprocess.PIPE, text=True)
        for _ in range(100):
            if list(app.app.parent.glob(".*/update")):
                break
            time.sleep(0.1)
        assert "is being installed already" in run(app.program(), "1.10.0", env=env, code=1)
        waits.set()
        assert "now 1.10.0" in first.communicate(timeout=60)[1]
        app.is_whole("second 1.10.0")


def updates_in_odd_places(root):
    """Where an app can't replace itself, it says so before it downloads anything."""
    app = Updating(root)
    with fake_github(root) as github:
        env = app.around(github)
        def no_file(inside):
            raise AssertionError("asked for a file")
        github["files"] = {name: no_file for name in app.files}

        def refused(at, words):
            said = run(app.program(at), "1.10.0", env=env, code=1)
            assert words in said, said
            app.is_whole(app=at)
            assert not list(at.parent.glob(".com.test*")), os.listdir(at.parent)
        for place, words in (("AppTranslocation/0-1/d", "temporary place; move it to Applications"), ("Caskroom/tiny/1.2.0", "brew upgrade")):
            at = root / place / "Tiny Tool.app"
            run("/usr/bin/ditto", app.first, at)
            refused(at, words)
        app.app.parent.chmod(0o555)
        try:
            refused(app.app, "this account may not change")
        finally:
            app.app.parent.chmod(0o755)
        app.app.chmod(0o555)
        refused(app.app, "this account may not change")
        app.app.chmod(0o755)
        for kind, more in (("HFS+", ["-readonly"]), ("APFS", [])):
            image, mount = root / f"{kind}.dmg", root / f"mounted {kind}"
            run("/usr/bin/hdiutil", "create", "-quiet", "-size", "60m", "-fs", kind, "-volname", "tiny", "-srcfolder", app.first.parent, "-format", "UDRW", image)
            run("/usr/bin/hdiutil", "attach", "-nobrowse", *more, "-mountpoint", mount, image)
            try:
                refused(mount / "Tiny Tool.app", "runs from a disk image")
            finally:
                close_disk(mount)
        # Outside an app there is nothing to replace.
        assert "not in an app" in run(root / "first", "1.10.0", env=env, code=1)


def updates_keep_the_signer(root):
    """An app with a real signer takes updates from that signer only, whatever the update's key says."""
    names = ["Apple Development: bloodseal test", "Apple Development: someone else"]
    env = signers(root / "home", *names)
    app = Updating(root, env=env, sign=["--sign", names[0]])
    same = app.files
    other = app.release("1.10.0", "--sign", names[1])
    nobody = app.release("1.10.0", "--sign", "-")
    with fake_github(root) as github:
        env = app.around(github)
        for files in (other, nobody):
            github["files"] = files
            assert "signed by someone other than this app" in run(app.program(), "1.10.0", env=env, code=1)
            app.is_whole()
        github["files"] = same
        run(app.program(), "1.10.0", env=env)
        app.is_whole("second 1.10.0")
        assert f"Authority={names[0]}" in signature(app.app)


def updates_stopped_half_way(root):
    """An update killed at any moment leaves a whole app at its place, and the next one works."""
    app = Updating(root)
    plist = app.app / "Contents/Info.plist"
    with fake_github(root) as github:
        env = app.around(github)
        github["files"] = app.files

        def once(until):
            """Kills the app when `until` says so. Meanwhile the app's place may never be empty."""
            app.put_back()
            before = app.app.stat().st_ino
            started = subprocess.Popen([app.program(), "1.10.0"], env=env, stderr=subprocess.DEVNULL, start_new_session=True)
            begun, looks = time.monotonic(), 0
            while started.poll() is None:
                looks += 1
                assert plistlib.loads(plist.read_bytes())["CFBundleShortVersionString"] in ("1.2.0", "1.10.0")
                if until(time.monotonic() - begun, app.app.stat().st_ino != before):
                    break
            try:
                os.killpg(started.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            started.wait()
            is_new = app.app.stat().st_ino != before
            app.is_whole("second 1.10.0" if is_new else "first 1.2.0")
            left = len(list(app.app.parent.glob(f".{app.id}.update-*")))
            if not is_new:
                run(app.program(), "1.10.0", env=env)
                app.is_whole("second 1.10.0")
                assert os.listdir(app.app.parent) == ["Tiny Tool.app"], os.listdir(app.app.parent)
            return time.monotonic() - begun, is_new, left, started.returncode

        whole = once(lambda after, new: False)
        assert whole[1:] == (True, 0, 0), whole
        # The moment the new app is in place, before the old one is gone.
        ends = [once(lambda after, new: new) for _ in range(12)]
        assert all(new for _, new, _, _ in ends), ends
        assert any(left and code == -signal.SIGKILL for _, _, left, code in ends), ends
        # Every other moment, more often towards the end.
        ends = [once(lambda after, new: after > at) for at in [whole[0] * part / 30 for part in range(1, 30)]]
        assert any(not new for _, new, _, _ in ends) and any(left for _, _, left, _ in ends), ends


def opens_at_login(root):
    """An app that adds the login package asks macOS to open it at login, reads the answer back, and takes it back."""
    shared = root / "shared"
    shutil.copytree(Path(__file__).resolve().parent.parent / "login", shared / "login", ignore=shutil.ignore_patterns(".blood"))
    git = ["git", "-C", shared, "-c", "user.name=a", "-c", "user.email=a@example.com", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"]
    run("git", "init", "-q", shared)
    run(*git, "add", ".")
    run(*git, "commit", "-qm", "x")
    run(*git, "tag", "v1.0.0")

    folder = project(root, icon=None, name="Bloodseal Login Test", app_id="com.test.bloodseal-login")
    (folder / "src/main.blood").write_text("""namespace tiny

pub fn main() -> u8 {
    provide { std.sys.Host, login.Mac } {
        let n: u64 = 0
        while std.sys.Env.arg(n) is .Some(word) {
            let said = match word {
                "on" => try { "${login.turn_on()?}" } catch { e => "failed: ${e.message}" }
                "off" => try { login.turn_off()?; "done" } catch { e => "failed: ${e.message}" }
                _ => "${login.state()}"
            }
            std.sys.Stdio.eprintln("$word: $said")
            n = n + 1
        }
        0
    }
}
""")
    blood = {**ENV, "BLOOD_PKG_CACHE": str(root / "cache")}
    run(BLOOD, "pkg", "add", f"file://{shared}", "--tag", "v1.0.0", "--path", "login", "--allow-ffi", cwd=folder, env=blood)
    run(BLOOD, "check", cwd=folder, env=blood)
    tool = root / "tiny"
    run(BLOOD, "build", "--frozen", "tiny.main", "-o", tool, cwd=folder, env=blood)

    # A program without an app around it, as `blood run` starts it, gets an answer and no crash.
    outside = "failed: only an app can open at login, and this program doesn't run from one"
    assert run(tool, "state", "on", "off", "state") == f"state: State.Unavailable\non: {outside}\noff: {outside}\nstate: State.Unavailable\n"

    run(SEAL, "build", "--binary", tool, folder)
    app = next((folder / "dist").glob("*.app/Contents/MacOS/*"))
    (root / "linked").symlink_to(app)
    assert run(root / "linked", "state") == "state: State.Unavailable\n"

    # Whatever happens here, this Mac must not go on opening the test app at login.
    try:
        assert run(app, "state") == "state: State.Off\n"
        said = run(app, "on")
        if os.environ.get("GITHUB_ACTIONS") and re.fullmatch(r"on: failed: macOS refused: .+ \(error -?\d+\)\n", said):
            print(f"note  opens_at_login: this hosted Mac refused, so switching on and off was not tested. {said}", end="", flush=True)
            assert run(app, "state") == "state: State.Off\n"
        else:
            assert said == "on: State.On\n", said
            assert run(app, "state", "on", "state") == "state: State.On\non: State.On\nstate: State.On\n"
            assert run(app, "off", "state", "off", "state") == "off: done\nstate: State.Off\noff: done\nstate: State.Off\n"
    finally:
        left = run(app, "off", "state")
        assert left == "off: done\nstate: State.Off\n", f"the test app may still open at login: {left}"


def inspects_downloads(root):
    """What someone on another Mac will meet, told from the finished file alone."""
    temp = Path(run("/usr/bin/getconf", "DARWIN_USER_TEMP_DIR").strip())
    def nothing_left():
        assert not list(temp.glob("bloodseal-inspect.*")), "the folder to work in is still there"
        assert "/bloodseal-inspect." not in run("/usr/bin/hdiutil", "info"), "a disk is still open"
    def look(file, code=0):
        said = run(SEAL, "inspect", file, code=code)
        nothing_left()
        return said
    def state(file):
        return file.stat().st_mtime_ns, file.read_bytes(), run("/usr/bin/xattr", "-l", file), sorted(os.listdir(file.parent))

    # A program that leaves a mark when it runs.
    ran = root / "ran"
    (root / "mark.c").write_text(f'#include <stdio.h>\nint main(void) {{ fclose(fopen("{ran}", "w")); return 0; }}\n')
    old = "-mmacosx-version-min=14.0"
    run("/usr/bin/clang", old, "-arch", "arm64", "-arch", "x86_64", root / "mark.c", "-o", root / "mark")
    folder = project(root)
    run(SEAL, "dmg", "--binary", root / "mark", folder)
    dist = folder / "dist"
    dmg = next(dist.glob("*.dmg"))
    before = state(dmg)
    said = look(dmg)
    assert state(dmg) == before, "the .dmg or its folder has changed"
    for line in ("ok       Tiny Tool 1.2.0, com.test.tiny\n", "and later\n", "ok       runs on Macs with Apple silicon and with Intel\n",
                 "ok       every library it needs", "ok       the signature is whole: ad hoc", "note     macOS blocks the first open", "Open Anyway",
                 f"ok       the checksum in {dmg.name}.sha256 fits\n", " to download, and the app takes ", "\n\nNo problems found.\n"):
        assert line in said, (line, said)
    # A locked one can be looked at too, and stays locked.
    dmg.chmod(0o444)
    run("/usr/bin/chflags", "uchg", dmg)
    assert look(dmg) == said and dmg.stat().st_flags & stat.UF_IMMUTABLE
    run("/usr/bin/chflags", "nouchg", dmg)
    dmg.chmod(0o644)
    # It needs no project, and a name without a folder will do.
    assert run(SEAL, "inspect", dmg.name, cwd=dist) == said

    # Stopped at any moment, it closes the disk.
    for wait in (0.05, 0.2, 0.4, 0.7, 1.0, 1.4):
        started = subprocess.Popen([SEAL, "inspect", dmg], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
        time.sleep(wait)
        try:
            os.killpg(started.pid, signal.SIGINT)
        except (ProcessLookupError, PermissionError):
            pass
        said = started.communicate(timeout=60)[0]
        assert started.returncode in (0, 130, -signal.SIGINT) and "failed" not in said, (wait, started.returncode, said)
        nothing_left()

    (dist / f"{dmg.name}.sha256").write_text("0" * 64 + f"  {dmg.name}\n")
    said = look(dmg, code=1)
    assert f"problem  {dmg.name}.sha256 doesn't fit" in said and "\n1 problem found.\n" in said, said

    # A .zip, and an app that someone changed after it was signed.
    run(SEAL, "zip", "--no-build", folder)
    before = state(next(dist.glob("*.zip")))
    assert "Tiny Tool 1.2.0" in look(next(dist.glob("*.zip"))) and state(next(dist.glob("*.zip"))) == before
    app = root / "Changed.app"
    shutil.copytree(next(dist.glob("*.app")), app)
    assert "ok       the app takes " in look(app)
    (app / "Contents/Resources/more.txt").write_text("hi")
    said = look(app, code=1)
    assert "problem  the signature is broken" in said and "Contents/Resources/more.txt" in said and "Open Anyway" not in said, said

    # The half for Apple silicon always asks for macOS 11, which is no news for the other half.
    (app / "Contents/Resources/more.txt").unlink()
    program = next((app / "Contents/MacOS").iterdir())
    run("/usr/bin/clang", "-mmacosx-version-min=10.15", "-arch", "arm64", "-arch", "x86_64", root / "mark.c", "-o", program)
    run("/usr/bin/plutil", "-replace", "LSMinimumSystemVersion", "-string", "10.15", app / "Contents/Info.plist")
    run("/usr/bin/codesign", "--force", "--sign", "-", app)
    assert "ok       for macOS 10.15 and later" in look(app)
    # What the half for Intel asks for still counts.
    run("/usr/bin/plutil", "-replace", "LSMinimumSystemVersion", "-string", "10.13", app / "Contents/Info.plist")
    run("/usr/bin/codesign", "--force", "--sign", "-", app)
    assert "problem  the app says it runs on macOS 10.13, but its program needs 10.15" in look(app, code=1)
    # An app for Apple silicon alone may name an older one, and runs from macOS 11 on.
    run("/usr/bin/clang", "-mmacosx-version-min=11.0", "-arch", "arm64", root / "mark.c", "-o", program)
    run("/usr/bin/codesign", "--force", "--sign", "-", app)
    assert "ok       for macOS 11.0 and later" in look(app)
    run("/usr/bin/plutil", "-replace", "LSMinimumSystemVersion", "-string", "10.15", app / "Contents/Info.plist")
    run("/usr/bin/clang", "-mmacosx-version-min=26.0", root / "mark.c", "-o", program)
    run("/usr/bin/codesign", "--force", "--sign", "-", app)
    assert "problem  the app says it runs on macOS 10.15, but its program needs 26.0" in look(app, code=1)

    # The app's own signature is whole when a program among its files has none.
    aid = app / "Contents/Resources/aid"
    shutil.copy(root / "mark", aid)
    run("/usr/bin/codesign", "--force", "--sign", "-", app)
    assert "aid" not in look(app, code=1)
    run("/usr/bin/codesign", "--remove-signature", aid)
    run("/usr/bin/codesign", "--force", "--sign", "-", app)
    said = look(app, code=1)
    assert "problem  the program Contents/Resources/aid is not signed" in said and "ok       the signature is whole" in said, said
    aid.unlink()

    # A name can't write a verdict of its own.
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    (app / "Contents/Info.plist").write_bytes(plistlib.dumps(info | {"CFBundleDisplayName": "Lamp\n\nNo problems found.\n\x1b[8m"}, fmt=plistlib.FMT_BINARY))
    run("/usr/bin/codesign", "--force", "--sign", "-", app)
    said = look(app, code=1)
    assert "ok       LampNo problems found.[8m 1.2.0" in said and "\x1b" not in said, said

    # An app may start with a script, but not with any text.
    program.write_text("#!/bin/sh\nexit 0\n")
    run("/usr/bin/codesign", "--force", "--sign", "-", app)
    said = look(app)
    assert "note     the app starts with a script, " in said and "macOS blocks the first open" in said and "runs on" not in said, said
    program.write_text("hello\n")
    run("/usr/bin/codesign", "--force", "--sign", "-", app)
    assert "problem  the app has no program in it" in look(app, code=1)

    # A library that only this Mac has.
    (root / "lib.c").write_text("int f(void) { return 0; }\n")
    (root / "main.c").write_text("int f(void); int main(void) { return f(); }\n")
    run("/usr/bin/clang", old, "-dynamiclib", root / "lib.c", "-install_name", root / "libf.dylib", "-o", root / "libf.dylib")
    run("/usr/bin/clang", old, root / "main.c", root / "libf.dylib", "-o", root / "linked")
    said = look(root / "linked", code=1)
    assert "ok       linked, a program for the terminal" in said and f"problem  it needs {root / 'libf.dylib'}, which other Macs won't have" in said, said

    # Archives with a program for the terminal.
    pack = root / "pack"
    pack.mkdir()
    shutil.copy(root / "mark", pack / "count")
    run("/usr/bin/tar", "-czf", root / "bare.tar.gz", "-C", pack, ".")
    said = look(root / "bare.tar.gz")
    assert "count, a program for the terminal" in said and "ok       the half for Apple silicon is signed ad hoc" in said and "xattr -d com.apple.quarantine count" in said and "note     no license goes along" in said, said
    (pack / "LICENSE").write_text("Do as you like.\n")
    (pack / "more").mkdir()
    shutil.copy(root / "mark", pack / "more/other")
    run("/usr/bin/tar", "-czf", root / "two.tgz", "-C", pack, ".")
    said = look(root / "two.tgz")
    assert "two.tgz holds 2 programs; this is about count" in said and "its license goes along, in LICENSE" in said, said
    run("/usr/bin/codesign", "--remove-signature", pack / "count")
    assert "problem  the tool is not signed" in look(pack / "count", code=1)

    # A library that comes along with its program.
    kit = root / "kit"
    (kit / "bin").mkdir(parents=True)
    (kit / "lib").mkdir()
    run("/usr/bin/clang", old, "-dynamiclib", root / "lib.c", "-install_name", "@rpath/libf.dylib", "-o", kit / "lib/libf.dylib")
    run("/usr/bin/clang", old, root / "main.c", kit / "lib/libf.dylib", "-Wl,-rpath,@executable_path/../lib", "-o", kit / "bin/zoom")
    (kit / "LICENSE.txt").write_text("Do as you like.\n")
    run("/usr/bin/tar", "-czf", root / "kit.tgz", "-C", kit, ".")
    said = look(root / "kit.tgz")
    assert "ok       every library it needs comes along" in said and "its license goes along, in LICENSE.txt" in said, said
    # The library is not taken for the program, though its name comes first.
    flat = root / "flat"
    flat.mkdir()
    shutil.copy(kit / "lib/libf.dylib", flat / "a.dylib")
    run("/usr/bin/tar", "-czf", root / "library.tgz", "-C", flat, ".")
    assert "there is no app or program in library.tgz" in look(root / "library.tgz", code=1)
    shutil.copy(root / "mark", flat / "count")
    run("/usr/bin/tar", "-czf", root / "flat.tgz", "-C", flat, ".")
    said = look(root / "flat.tgz")
    assert "ok       count, a program for the terminal" in said and "holds" not in said, said
    (kit / "lib/libf.dylib").unlink()
    run("/usr/bin/tar", "-czf", root / "kit.tgz", "-C", kit, ".")
    assert "problem  it needs @rpath/libf.dylib, which other Macs won't have" in look(root / "kit.tgz", code=1)

    # Rosetta runs a program for Intel without a signature.
    run("/usr/bin/clang", old, "-arch", "x86_64", root / "mark.c", "-o", root / "intel")
    assert "note     the tool is not signed" in look(root / "intel")

    # Files that nobody can open, or that nobody should.
    def refused(file, *words):
        said = look(file, code=1)
        assert all(word in said for word in words) and "fix: " in said and "ok  " not in said, said
    for whole in (dmg, next(dist.glob("*.zip")), root / "two.tgz"):
        cut = root / f"cut{whole.suffix}"
        cut.write_bytes(whole.read_bytes()[:whole.stat().st_size // 2])
        refused(cut, "damaged or cut short")
    (root / "notes.txt").write_text("hi")
    refused(root / "notes.txt", "can't look inside notes.txt")
    refused(root / "missing.dmg", "does not exist")
    refused(pack, "pack is a folder")
    subprocess.run(["/usr/bin/hdiutil", "create", "-quiet", "-srcfolder", pack, "-encryption", "-stdinpass", root / "secret.dmg"], input=b"secret", check=True, capture_output=True)
    refused(root / "secret.dmg", "has a password")
    run("/usr/bin/zip", "-qr", "-P", "secret", root / "secret.zip", "count", cwd=pack)
    refused(root / "secret.zip", "has a password")
    away = root / "away.txt"
    for number, (name, target) in enumerate([("../../../../../../../.." + str(away), None), (str(away), None), ("link", str(root)), ("a/link", "../../..")]):
        member = tarfile.TarInfo(name)
        if target:
            member.type, member.linkname = tarfile.SYMTYPE, target
        with tarfile.open(root / f"bad{number}.tar.gz", "w:gz") as bad:
            bad.addfile(member)
        refused(root / f"bad{number}.tar.gz", "out of it, to " if target else "outside the folder")
    # A few bytes that would fill any disk.
    with open(root / "zeros", "w") as zeros:
        zeros.truncate(10 ** 15)
    run("/usr/bin/tar", "-czf", root / "huge.tar.gz", "-C", root, "zeros")
    (root / "zeros").unlink()
    refused(root / "huge.tar.gz", "unpacks to 1000000.0 GB", "has room for")
    # Half of this name is the path of an app on this Mac, which must not be judged in its place.
    trick = root / "trick"
    shutil.copytree(next(dist.glob("*.app")), trick / "x\n/Applications/Safari.app")
    run("/usr/bin/tar", "-czf", root / "trick.tar.gz", "-C", trick, ".")
    refused(root / "trick.tar.gz", "line break in its name")
    # A link that only leads outside by way of another one.
    with tarfile.open(root / "round.tar.gz", "w:gz") as bad:
        for name, target in (("q/r/s", ".."), ("link", "q/r/s/../../..")):
            member = tarfile.TarInfo(name)
            member.type, member.linkname = tarfile.SYMTYPE, target
            bad.addfile(member)
    refused(root / "round.tar.gz", "the link link in", "leads out of it")
    assert not away.exists() and not ran.exists(), "it ran a program or wrote outside its folder"


CASES = [tool_from_blood, no_program_here, first_settings, newer_release, app_updates_itself, bad_updates_are_refused, updates_in_odd_places, updates_keep_the_signer, updates_stopped_half_way, opens_at_login, drawn_icon, compiles_and_runs, compiles_again, github_action, action_finds_the_blood_version, packages, blood_versions, release_workflow, homebrew_tap, changelog, raises_the_version, raises_all_or_nothing, raises_bloodseal, first_steps, opens_the_app, app_with_a_helper, watches_the_files, watches_awkward_apps, crashed_app, copies_ending_together, missing_permissions, reader_leaves, quiet_copies, homebrew, compile_error_keeps_last_app, bundle_contents, links_documents_and_extras, own_file_types, licenses, odd_licenses, translated_texts, changes_are_noticed, odd_resources, workspace_files, locked_files, new_capitals, reserved_icon_name, programs_in_resources, bundles_by_name, signing, own_certificate, certificate_names, build_settings, before_build, icons, icon_shape, broken_signature, other_apps_are_safe,
         disk_image, zip_file, install, uninstall, tool_uninstalled, counted_builds, full_disk, dmg_window, open_help, other_files_are_safe, old_builds_are_refused, too_new_program, for_a_newer_mac, last_build_survives, other_disks, stopped_builds, installed_places,
         outside_library, bundled_libraries, many_libraries, bundled_frameworks, helpers_libraries, helpers_same_name, names_twice, helpers_signed_by_others, helpers_left_alone, helpers_all_or_nothing, helpers_notes, library_search, unusual_libraries, terminal_command, wanted_resources, first_run, tool_runs, tool_archive, tool_installed, tool_or_app, tool_on_github, no_compiler, broken_tools, not_a_program, odd_names, inspects_downloads]


def main():
    # A shell that starts this in the background makes it ignore Ctrl-C, and every program below it.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    failed = 0
    unknown = set(sys.argv[2:]) - {c.__name__ for c in CASES}
    if unknown:
        print("no such case:", *sorted(unknown))
        return 2
    cases = [c for c in CASES if c.__name__ in sys.argv[2:]] or CASES
    with tempfile.TemporaryDirectory(prefix="bloodseal-test-") as top:
        READY.append(c_program(Path(top).resolve() / "ready"))

        def one(case):
            root = Path(top).resolve() / case.__name__
            root.mkdir()
            try:
                case(root)
                return case.__name__, ""
            except Exception:
                return case.__name__, traceback.format_exc()
        with ThreadPoolExecutor(max(4, (os.cpu_count() or 4) // 2)) as pool:
            for name, fault in pool.map(one, cases):
                print(f"{'FAIL' if fault else 'ok  '}  {name}", flush=True)
                if fault:
                    failed += 1
                    print(fault)
        # macOS remembers each app it has seen, even one that is long gone.
        seen = subprocess.run([LSREGISTER, "-dump"], capture_output=True, text=True, errors="replace").stdout
        apps = sorted(set(re.findall(rf"^path: +({re.escape(str(Path(top).resolve()))}/.+?)(?: \(0x\w+\))?$", seen, re.M)))
        if apps:
            subprocess.run([LSREGISTER, "-u", *apps], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"{len(cases) - failed} of {len(cases)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
