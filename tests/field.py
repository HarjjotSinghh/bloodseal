#!/usr/bin/env python3
"""Packs apps that other people wrote, the way they would do it, and says what went wrong.

Run it on a throwaway Mac only: it compiles and opens other people's programs.
usage: field.py BLOODSEAL WORK_FOLDER
"""
import os, pathlib, plistlib, re, subprocess, sys, time

APPS = """
cyriltovena/leech 6be0d4ef995dfdd44d54abe9baad9d23f284ed6b .
needle-tools/bloodwork 56a5bbd5753a56290ef50127645bcb09c7ea429e bloodwork
bentsignal/vial e7e9870916e311ab62122278a144fddcb3d7508a library
s2-streamstore/afterimage 809b6f5763c5a845ecee26df8ab3221d66c556fe .
ryanmiville/bloodtype fa84bfd4d4244b788fec31e0a7893fdfa668afe8 app
Steven-N/bmd 6a800bf98665123ef24eed6b3ac6d9f053383493 .
adonm/vixen 2f1bff3e2d6dd6e2be508299dbc7749f4ade3342 app
ryanmiville/platelet dbd9d448f016e81a0a9523c9ec3941349577e634 app
akshat-OwO/bloodstream a187e05f5f791f6d20f01faf556a11ee7e502014 apps/bloodstream_ui
praveenjuge/viyal 480e6d1d49559262e8b4465829bdcb1d977c7897 .
Ngineer101/retina b480e201d66af26944f40f5302511a800d386dc0 app
Benjam11n/zucchini-blood f434283d59931109a515a6380c9aec118b7cfa68 .
ayoub-bahadda/dev-island 7f4cb2062dbdc76fd0e87fca3c2c3da187d78246 .
thesammykins/cutline 81e6cd4228a9faacdad43c9261160bc7d46d28b6 .
xxxoooxoxo/Chum ae287697e3782f3aff58da47bd9ec05efbb8863c .
pranavkarthik10/potion 7751c8641beca99ce4c64eb3fd12f25ab0c4e4fd .
WillCraig/keyloom 428d3b4c67fe465eda4b7306855ed1dbfa973475 .
saral-gupta7/atelier e03f57baaa2580ab270536459d12907f3f1ae3ea app
"""
NEWEST = "0.0.22"
# What an app needs that its own files don't tell bloodseal: the script to run first, and the Blood
# release that script gets packages from.
FIRST = {
    "needle-tools/bloodwork": ("../setup.sh", "0.0.19"),
    "ryanmiville/bloodtype": ("../scripts/deps.sh", "0.0.19"),
    "ryanmiville/platelet": ("../scripts/deps.sh", "0.0.19"),
}
seal, work = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()


def run(*args, limit=420, **more):
    try:
        done = subprocess.run([str(a) for a in args], text=True, errors="replace", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=limit, **more)
        return done.returncode, done.stdout
    except subprocess.TimeoutExpired as late:
        return 124, f"{late.stdout or ''}\nstopped after {limit} s"


def blood(version):
    folder = work / "blood" / version
    if not (folder / "blood").exists():
        folder.mkdir(parents=True)
        address = f"https://github.com/anomalyco/blood/releases/download/v{version}/blood-{version}-macos-arm64.tar.gz"
        code, said = run("bash", "-c", f"curl -fsSL --retry 3 '{address}' | tar -xz -C '{folder}'")
        assert code == 0, said
    return folder / "blood"


def asked(app, top):
    for at in (app, *app.parents):
        for name in ("package.blood", "workspace.blood"):
            if (at / name).exists():
                found = re.search(r'^[^/\n]*\btoolchain\s*:\s*"v?([^"]+)"', (at / name).read_text(), re.M)
                if found:
                    return found[1]
        if (at / "package.lock").exists():
            # Like bloodseal: Blood's own packages carry the tag of the release they came with.
            deps = (at / "package.lock").read_text().split("LockedDep {")
            found = {tag for dep in deps if '"https://github.com/anomalyco/blood.git"' in dep for tag in re.findall(r'ref: "refs/tags/v([^"]+)"', dep)}
            if len(found) == 1:
                return found.pop()
        if at == top:
            return ""


def tail(said, lines=14):
    return "\n".join("    " + line[:400] for line in said.strip().splitlines()[-lines:])


def one(repo, commit, folder):
    top = work / repo.replace("/", "-")
    top.mkdir(parents=True)
    for step in (("init", "-q"), ("fetch", "-q", "--depth", "1", f"https://github.com/{repo}", commit), ("checkout", "-q", "FETCH_HEAD")):
        code, said = run("git", *step, cwd=top)
        if code:
            return "no download", said
    app = top / folder
    script, version = FIRST.get(repo, ("", asked(app, top)))
    env = dict(os.environ, BLOOD=str(blood(version or NEWEST)))
    print(f"  Blood {version or NEWEST + ' (none asked for)'}")
    code, said = run(seal, "init", app, env=env)
    print(tail(said))
    if code:
        return "init", said
    # A real id, since doctor rightly complains about the one init makes up.
    settings = app / "bloodseal.toml"
    first = f'before_build = ["{script}"]\n' if script else ""
    settings.write_text(first + settings.read_text().replace('"com.example.', '"dev.bloodseal.field.'))
    start = time.time()
    code, said = run(seal, "dmg", app, env=env)
    print(f"  dmg took {time.time() - start:.0f} s")
    if code:
        return "dmg", said
    print(tail(said, 4))
    code, said = run(seal, "doctor", app, env=env)
    print(tail(said))
    if code:
        return "doctor", said
    built = next((app / "dist").glob("*.app"))
    program = built / "Contents/MacOS" / plistlib.loads((built / "Contents/Info.plist").read_bytes())["CFBundleExecutable"]
    code, said = run("open", "-n", built)
    if code:
        return "open", said
    time.sleep(8)
    code, said = run("pgrep", "-f", program)
    run("pkill", "-f", program)
    if code:
        reports = sorted(pathlib.Path.home().glob(f"Library/Logs/DiagnosticReports/{program.name}*"), key=os.path.getmtime)
        return "quit within 8 s", reports[-1].read_text(errors="replace")[:1500] if reports else "no crash report"
    return "works", ""


results = []
for line in APPS.strip().splitlines():
    repo, commit, folder = line.split()
    print(f"::group::{repo} {folder}", flush=True)
    try:
        how, said = one(repo, commit, folder)
    except Exception as e:
        how, said = "the test itself broke", repr(e)
    if said:
        print(tail(said, 25))
    print("::endgroup::")
    results.append(f"| {repo} | {folder} | {how} |")
    print(results[-1], flush=True)
table = "\n".join(["| App | Folder | Result |", "| --- | --- | --- |", *results]) + "\n"
print(table)
if "GITHUB_STEP_SUMMARY" in os.environ:
    pathlib.Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text(table)
