#!/usr/bin/env python3
"""Runs bloodseal the way people do, on real files, with the Mac's own tools.

usage: tests/e2e.py path/to/bloodseal

Each case gets its own folder and they run side by side. Set BLOOD to the compiler.
"""
import os, plistlib, shutil, struct, subprocess, sys, tempfile, traceback, zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SEAL = str(Path(sys.argv[1]).resolve())
BLOOD = os.environ.get("BLOOD") or shutil.which("blood") or ""
if "/" in BLOOD:
    BLOOD = str(Path(BLOOD).resolve())
ENV = {**os.environ, "BLOOD": BLOOD}


def png(path, width, height, damaged=False):
    rows = b"".join(b"\0" + b"\x40\x20\x80\xff" * width for _ in range(height))
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    pixels = b"not a picture" if damaged else zlib.compress(rows)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)) + chunk(b"IDAT", pixels) + chunk(b"IEND", b""))


def run(*args, code=0, env=ENV, cwd=None):
    done = subprocess.run([str(a) for a in args], capture_output=True, text=True, env=env, cwd=cwd, timeout=240)
    said = done.stdout + done.stderr
    assert done.returncode == code, f"{args[0]} {args[1:]} exited {done.returncode}, not {code}:\n{said}"
    return said


def project(root, extra="", icon=(1024, 1024), name="Tiny Tool"):
    folder = root / "tiny app"
    (folder / "src").mkdir(parents=True)
    (folder / "package.blood").write_text('Package {\n    name: "tiny"\n    src: "src"\n    entry: "tiny.main"\n    version: "1.2.0"\n    toolchain: "0.0.21"\n}\n')
    (folder / "src/main.blood").write_text('namespace tiny\n\npub fn main() -> u8 {\n    provide { std.sys.Host } { std.sys.Stdio.eprintln("tiny runs") }\n    0\n}\n')
    if icon:
        png(folder / "icon.png", *icon)
    (folder / "bloodseal.toml").write_text(f'name = "{name}"\nid = "com.test.tiny"\n' + ('icon = "icon.png"\n' if icon else "") + extra)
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


def leftovers(folder):
    return [p.name for p in folder.glob(".bloodseal*")]


def compiles_and_runs(root):
    folder = project(root, 'min_macos = "14.0"\n')
    run(SEAL, "build", folder)
    app = folder / "dist/Tiny Tool.app"
    assert "tiny runs" in run(app / "Contents/MacOS/tiny-tool")
    said = run("/usr/bin/vtool", "-show-build", app / "Contents/MacOS/tiny-tool")
    assert "minos 14.0" in said, said
    assert "No problems found" in run(SEAL, "doctor", folder)
    assert not leftovers(folder / "dist")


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


def disk_image(root):
    folder = project(root)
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
    finally:
        run("/usr/bin/hdiutil", "detach", "-force", mount)
    assert not leftovers(folder / "dist")
    run(SEAL, "dmg", "--no-build", folder)  # packing twice replaces the first

    # Only the .dmg goes to --out. The app stays where doctor and --no-build look for it.
    run(SEAL, "dmg", "--no-build", "--out", root / "elsewhere", folder)
    assert sorted(p.suffix for p in (root / "elsewhere").iterdir()) == [".dmg", ".sha256"]
    run(SEAL, "dmg", "--binary", ready_program(), "--out", root / "third", folder)
    assert sorted(p.suffix for p in (root / "third").iterdir()) == [".dmg", ".sha256"]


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


def last_build_survives(root):
    """The disk refuses both the new app and putting the old one back."""
    folder = project(root)
    dist = folder / "dist"
    run(SEAL, "build", "--binary", ready_program(), folder)
    fake = root / "blood"
    fake.write_text(f"""#!/bin/sh
while [ "$1" != "-o" ]; do shift; done
/bin/cp "{ready_program()}" "$2"
/bin/chmod +a "everyone deny add_subdirectory" "{dist}"
""")
    fake.chmod(0o755)
    try:
        said = run(SEAL, "build", folder, code=1, env={**ENV, "BLOOD": str(fake)})
    finally:
        run("/bin/chmod", "-N", dist)
    assert "the last build is safe in" in said, said
    kept = list(dist.glob(".bloodseal-*/last.app/Contents/Info.plist"))
    assert len(kept) == 1, said
    assert "a stopped build left your last app" in run(SEAL, "doctor", folder)
    run(SEAL, "build", "--binary", ready_program(), folder)
    assert kept[0].exists()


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


def first_run(root):
    folder = project(root)
    (folder / "bloodseal.toml").unlink()
    assert "run bloodseal init" in run(SEAL, "build", folder, code=1)
    run(SEAL, "init", folder)
    text = (folder / "bloodseal.toml").read_text()
    assert 'name = "Tiny"' in text and 'icon = "icon.png"' in text
    assert "already there" in run(SEAL, "init", folder, code=1)
    (folder / "bloodseal.toml").unlink()
    run(SEAL, "init", "--name", "ランプ", folder)
    assert 'id = "com.example.app"' in (folder / "bloodseal.toml").read_text()
    (folder / "bloodseal.toml").write_text(text)
    assert (folder / "bloodseal.toml").read_text() == text
    assert "placeholder" in run(SEAL, "doctor", folder, code=1)
    assert "no package.blood" in run(SEAL, "build", root, code=1)


def not_a_program(root):
    folder = project(root)
    (root / "script").write_text("#!/bin/sh\necho hi\n")
    assert "is not a Mac program" in run(SEAL, "build", "--binary", root / "script", folder, code=1)
    assert not (folder / "dist/Tiny Tool.app").exists()


def odd_names(root):
    folder = project(root, name="Löwe & Söhne $HOME")
    run(SEAL, "dmg", "--binary", ready_program(), folder)
    assert (folder / "dist/Löwe & Söhne $HOME.app/Contents/Info.plist").exists()


CASES = [compiles_and_runs, compile_error_keeps_last_app, bundle_contents, icons, broken_signature, other_apps_are_safe,
         disk_image, other_files_are_safe, old_builds_are_refused, too_new_program, last_build_survives, installed_places,
         outside_library, first_run, not_a_program, odd_names]


def main():
    failed = 0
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
        with ThreadPoolExecutor(4) as pool:
            for name, fault in pool.map(one, CASES):
                print(f"{'FAIL' if fault else 'ok  '}  {name}", flush=True)
                if fault:
                    failed += 1
                    print(fault)
    print(f"{len(CASES) - failed} of {len(CASES)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
