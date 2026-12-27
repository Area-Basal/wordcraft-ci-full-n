"""Lab only. On one machine: today's build profile against `opt-level = 0` for wordcraft-ui-egui in the test profile.
Both arms share the target folder: the profile is part of each unit's hash, so their files stay apart."""
import glob, json, os, re, subprocess, sys, time
DRY = os.environ.get("LAB_DRY") == "1"
LINUX = sys.platform.startswith("linux")
ARMS = {"today": [], "two": ["--config", "profile.test.package.wordcraft-ui-egui.opt-level=0"]}
ALL = ["--workspace", "--lib", "--bins", "--tests"]
PRINT = ["-p", "wordcraft", "-p", "wordcraft-ui-egui"]
say = lambda **k: print("LAB " + json.dumps(k), flush=True)

def run(cmd, log):
    s = time.time()
    if DRY:
        print(" ".join(cmd)); return 0, 0.0, ""
    with open(log, "w", encoding="utf-8", errors="replace") as f:
        code = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT).returncode
    return code, time.time() - s, open(log, encoding="utf-8", errors="replace").read()

def stamp(crate):
    # As in CI, the test programs of the interface and the apps are never in the cache.
    files = [f"crates/{crate}/src/lib.rs", "crates/ui-egui/src/tests.rs"]
    for p in ("crates/ui-egui/tests/*.rs", "crates/ui-egui/tests/*/main.rs", "apps/*/src/main.rs", "apps/*/tests/*.rs", "apps/*/tests/*/main.rs"):
        files += glob.glob(p)
    for f in files:
        if not DRY:
            with open(f, "a", encoding="utf-8", newline="\n") as h: h.write(f"\n// lab {time.time_ns()}\n")

def build(arm, what, label):
    code, t, out = run(["cargo", "test", "--locked", *ARMS[arm], *what, "--no-run"], f"lab/{arm}-{label}.log")
    say(step="build", arm=arm, change=label, seconds=round(t, 1), crates=len(re.findall(r"Compiling (?:wordcraft|xtask)", out)), ok=code == 0)
    if code: print(out[-6000:]); sys.exit("build failed")

def tests(arm, n):
    cmd = ["cargo", "nextest", "run", "--locked", *ARMS[arm], *ALL, "--profile", "ci"] if LINUX else ["cargo", "test", "--locked", *ARMS[arm], *PRINT, "--no-fail-fast"]
    code, t, out = run(cmd, f"lab/{arm}-tests{n}.log")
    out = re.sub(r"\x1b\[[0-9;]*m", "", out)
    passed = sum(map(int, re.findall(r"(\d+) passed", out)))
    say(step="tests", arm=arm, n=n, seconds=round(t, 1), passed=passed, ok=code == 0, inner=[float(x) for x in re.findall(r"finished in ([\d.]+)s", out)][:6])
    if code:
        print("\n".join(l for l in out.split("\n") if re.search(r"FAILED|panicked|overflow|FAIL |SIG|exit code", l))[:6000])
    return code == 0

what = ALL if LINUX else PRINT
order = ["today", "two"] if int(os.environ.get("LAB_REP", "1")) % 2 else ["two", "today"]
say(step="start", system=sys.platform, order=order, cpus=os.cpu_count())
for a in ("today", "two"): build(a, what, "cold")
if LINUX:
    for c in ("validate", "ui-egui", "engine", "layout", "doc"):
        for a in order: stamp(c); build(a, ALL, c)
    for a in order: build(a, PRINT, "printing-cold")
    for a in order: stamp("doc"); build(a, PRINT, "printing")
    build("today", ALL, "again"); build("two", ALL, "again")
else:
    for n in (1, 2):
        for a in (order if n == 1 else order[::-1]): stamp("doc"); build(a, PRINT, f"printing{n}")
good = True
for n in (1, 2):
    for a in (order if n == 1 else order[::-1]):
        ok = tests(a, n); good = good and ok
say(step="end", good=good)
sys.exit(0 if good else 1)
