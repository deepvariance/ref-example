"""Limits for coverage with the real tools, next to an old test that fails.

cov.py KIND. Results go to out/cov.json, and what the tools print to out/raw."""
import json, os, pathlib, shutil, subprocess, sys, time

KIND = sys.argv[1]
home = pathlib.Path.home()
out = pathlib.Path("out").resolve()
(out / "raw").mkdir(parents=True, exist_ok=True)
programs = {"new": home / "td-new/touchdown", "last": home / "td-new/last"}
env = {k: v for k, v in os.environ.items() if not k.startswith(("GITHUB_", "ACTIONS_", "RUNNER_")) and k != "CI"}
env["TOUCHDOWN_HOME"] = str(home / "td-home")
node = sorted(pathlib.Path("/opt/hostedtoolcache/node").glob("24.*/x64/bin"))
env["PATH"] = ":".join([str(home / ".local/bin")] + [str(n) for n in node[-1:]] + [env["PATH"]])
work = home / "cov"
work.mkdir()
results = []


def run(line, cwd, **k):
    return subprocess.run(["bash", "-c", line], cwd=cwd, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, **k)


PY = KIND.startswith("pytest")
GO = KIND == "go-report"
# Setups whose run writes a report next to the code. The ref runs twice there, first without a report.
REPORT = KIND.startswith(("pytest-r-", "jest-junit", "go-report"))
VIT = KIND.startswith("vitest")
LIM = {"lines": 100}
vit = lambda th, fail: "export default { test: { coverage: { enabled: true, provider: 'v8', include: ['app.js'], reportOnFailure: %s, thresholds: %s } } };\n" % (fail, json.dumps(th))
jest = lambda th: dict(jest=dict(collectCoverage=True, coverageThreshold=th))
V5 = "vitest@5 @vitest/coverage-v8@5"
# The packages, the test script, more of package.json, more files.
KINDS = {
    "jest": ("jest@30", "jest", jest({"global": LIM}), {}),
    "jest-26": ("jest@26", "jest", jest({"global": LIM}), {}),
    "jest-29": ("jest@29", "jest", jest({"global": LIM}), {}),
    "jest-count": ("jest@30", "jest", jest({"global": {"lines": -1}}), {}),
    "jest-file": ("jest@30", "jest", jest({"./app.js": LIM}), {}),
    "vitest": (V5, "vitest run", {}, {"vitest.config.mjs": vit(LIM, "true")}),
    "vitest-quiet": (V5, "vitest run", {}, {"vitest.config.mjs": vit(LIM, "false")}),
    "vitest-2": ("vitest@2 @vitest/coverage-v8@2", "vitest run", {}, {"vitest.config.mjs": vit(LIM, "true")}),
    "vitest-count": (V5, "vitest run", {}, {"vitest.config.mjs": vit({"lines": -1}, "true")}),
    "vitest-file": (V5, "vitest run", {}, {"vitest.config.mjs": vit(dict(LIM, perFile=True), "true")}),
    "nyc": ("nyc mocha", "nyc --check-coverage --lines 100 mocha '*.test.js'", {}, {}),
    "nyc-file": ("nyc mocha", "nyc --check-coverage --per-file --lines 100 mocha '*.test.js'", {}, {}),
    "nyc-summary": ("nyc mocha", "nyc --reporter=text-summary --check-coverage --lines 100 mocha '*.test.js'", {}, {}),
    "nyc-lcov": ("nyc mocha", "nyc --reporter=lcov --check-coverage --lines 100 mocha '*.test.js'", {}, {}),
    "c8": ("c8", "c8 --check-coverage --lines 100 node --test", {}, {}),
    "c8-mocha": ("c8 mocha", "c8 --check-coverage --lines 100 mocha '*.test.js'", {}, {}),
    "c8-100": ("c8 mocha", "c8 --100 mocha '*.test.js'", {}, {}),
    "pytest": ("--cov=app --cov-fail-under=100",),
    "pytest-missing": ("--cov=app --cov-report=term-missing --cov-fail-under=95.5",),
    "pytest-noreport": ("--cov=app --cov-report= --cov-fail-under=100",),
    "pytest-xml": ("--cov=app --cov-report=xml --cov-fail-under=100",),
}
COV = "--cov=app --cov-fail-under=100 --cov-report="
KINDS |= {
    "pytest-r-xml": (COV + "xml",), "pytest-r-html": (COV + "html",), "pytest-r-json": (COV + "json",), "pytest-r-lcov": (COV + "lcov",),
    "pytest-r-junit": ("--junitxml=junit.xml",), "pytest-r-all": (COV + "xml --cov-report=html --cov-report=json --cov-report=lcov --cov-report=term --junitxml=junit.xml",),
    "pytest-r-none": ("",),
    "jest-junit": ("jest@30 jest-junit", "jest", dict(jest=dict(collectCoverage=True, coverageThreshold={"global": LIM}, reporters=["default", "jest-junit"])), {}),
    "go-report": (),
}
K = KINDS[KIND]
CHECK = " --check 'go test -coverprofile=coverage.out ./...'" if GO else ""
REPORTS = "coverage.xml coverage.json coverage.lcov htmlcov junit.xml coverage.out"
LIMITS = not GO and KIND not in ("pytest-r-junit", "pytest-r-none")


def code(never=0, broken=False, note=False, syntax=False):
    if syntax:
        return code() + "\n)))\n"
    if GO:
        t = f"package app\n\nfunc Add(a, b int) int {{ return a {'-' if broken else '+'} b }}\nfunc Say() string      {{ return \"fine\" }}\nfunc More() int        {{ return 7 }}\n"
        t += "".join(f"\nfunc Never{i}(x int) int {{\n\ty := x + {i}\n\treturn y * 2\n}}\n" for i in range(never))
        return t + ("// A note.\n" if note else "")
    if PY:
        t = f"def add(a, b):\n    return a {'-' if broken else '+'} b\n\n\ndef say():\n    return 'fine'\n\n\ndef more():\n    return 7\n"
        t += "".join(f"\n\ndef never{i}(x):\n    y = x + {i}\n    z = y * 2\n    return z\n" for i in range(never))
        return t + ("# A note.\n" if note else "")
    ex = "export const " if VIT else "exports."
    t = f"{ex}add = (a, b) => a {'-' if broken else '+'} b;\n{ex}say = () => 'fine';\n{ex}more = () => {{\n  return 7;\n}};\n"
    t += "".join(f"{ex}never{i} = (x) => {{\n  const y = x + {i};\n  const z = y * 2;\n  return z;\n}};\n" for i in range(never))
    return t + ("// A note.\n" if note else "")


def test(name, call, want):
    if GO:
        call, want = call[0].upper() + call[1:], str(want).replace("'", '"')
        return f"package app\n\nimport \"testing\"\n\nfunc Test_{name}(t *testing.T) {{\n\tif got := {call}; got != {want} {{\n\t\tt.Fatalf(\"got %v\", got)\n\t}}\n}}\n"
    if PY:
        return f"import app\n\n\ndef test_{name}():\n    assert app.{call} == {want}\n"
    head = "import * as app from './app.js';\n" if VIT else "const app = require('./app');\n"
    head += "import { test } from 'vitest';\n" if VIT else "const { test } = require('node:test');\n" if KIND == "c8" else ""
    head += "import assert from 'node:assert';\n" if VIT else "const assert = require('assert');\n"
    word = "it" if KIND.startswith(("nyc", "c8-")) else "test"
    return head + f"{word}('{name}', () => {{\n  assert.strictEqual(app.{call}, {want});\n}});\n"


TEST = "%s_test.go" if GO else "test_%s.py" if PY else "%s.test.js"
CODE = "app.go" if GO else "app.py" if PY else "app.js"
WORKS, OLD, MORE = test("works", "add(2, 2)", 4), test("old", "say()", "'old'"), test("more", "more()", 7)
GOOD = test("old", "say()", "'fine'")
WRONG = test("wrong", "add(1, 1)", 3)
# Whether an old test fails, the code at the commit, the code now, other changes, and the verdict.
CASES = {
    "a-below": (1, dict(), dict(never=1), {}, "no_good"),
    "a-test-removed": (1, dict(), dict(note=True), {"more": None}, "no_good"),
    "b-missed-before": (1, dict(never=1), dict(never=1, note=True), {}, "failed_before"),
    "b-missed-before-and-lower": (1, dict(never=1), dict(never=3), {}, "failed_before"),
    "c-harmless": (1, dict(), dict(note=True), {}, "failed_before"),
    "d-break-and-below": (1, dict(), dict(never=1, broken=True), {}, "no_good"),
    "d-new-test-and-below": (1, dict(), dict(never=1), {"wrong": WRONG}, "no_good"),
    "d-break-missed-before": (1, dict(never=1), dict(never=1, broken=True), {}, "no_good"),
    "e-only-the-limit": (0, dict(), dict(never=1), {}, "no_good"),
    "e-missed-before": (0, dict(never=1), dict(never=1, note=True), {}, "failed_before"),
    "f-limit-met-again": (1, dict(never=1), dict(note=True), {}, "failed_before"),
    "n-new-test": (1, dict(), dict(note=True), {"wrong": WRONG}, "no_good"),
    "n-break": (1, dict(), dict(broken=True), {}, "no_good"),
    "s-syntax": (1, dict(), dict(syntax=True), {}, "no_good"),
    "g-all-fine": (0, dict(), dict(note=True), {}, "touchdown"),
}
if not LIMITS:
    CASES = {k: (*v[:-1], "failed_before" if v[0] else "touchdown") if k in ("a-below", "a-test-removed", "e-only-the-limit", "e-missed-before") else v
             for k, v in CASES.items()}
# A file that git ignores, that a test reads, and that no copy has. The change breaks that test and nothing else.
READS = {}
if PY and REPORT:
    READS = {"data": "data.txt", "input-named-like-a-report": "coverage.json" if KIND in ("pytest-r-none", "pytest-r-junit", "pytest-r-xml") else "junit.xml"}
    own = {"pytest-r-json": "coverage.json", "pytest-r-junit": "junit.xml", "pytest-r-xml": "coverage.xml", "pytest-r-lcov": "coverage.lcov"}.get(KIND)
    if own:
        READS["own-report-of-the-run-before"] = own
    for k in READS:
        CASES["x-reads-" + k] = (1, dict(), dict(broken=True), {}, "no_call")
        CASES["x-reads-" + k + "-harmless"] = (1, dict(), dict(note=True), {}, "failed_before")
base = work / "base"
base.mkdir()
(base / ".gitignore").write_text("node_modules/\ncoverage/\n.nyc_output/\n__pycache__/\n.pytest_cache/\n.coverage\ncoverage.xml\ncoverage.json\ncoverage.lcov\nhtmlcov/\njunit.xml\ncoverage.out\ndata.txt\n")
if PY:
    (base / "pytest.ini").write_text(f"[pytest]\naddopts = {K[0]}\n")
    raw = "python3 -m pytest -q"
    print(run("python3 -m pip list 2>/dev/null | grep -i 'pytest\\|coverage'", base).stdout, flush=True)
elif GO:
    (base / "go.mod").write_text("module app\n\ngo 1.21\n")
    raw = "go test -coverprofile=coverage.out ./..."
else:
    pack = dict(name="app", private=True, scripts=dict(test=K[1]), **K[2])
    (base / "package.json").write_text(json.dumps(pack, indent=1))
    r = run(f"npm install --no-audit --no-fund -D {K[0]}", base)
    assert r.returncode == 0, r.stderr[-800:]
    for f, t in K[3].items():
        (base / f).write_text(t)
    raw = "npm test"
    print(run("npm ls --depth=0", base).stdout, flush=True)
for n, (name, (fails, before, now, more, expect)) in enumerate(CASES.items()):
    d = work / name
    shutil.copytree(base, d, symlinks=True)
    for f, t in {CODE: code(**before), TEST % "works": WORKS, TEST % "old": OLD if fails else GOOD, TEST % "more": MORE}.items():
        (d / f).write_text(t)
    reads = next((f for k, f in READS.items() if name.startswith("x-reads-") and name[8:].removesuffix("-harmless") == k), None)
    if reads:
        (d / (TEST % "works")).write_text(f"import app\n\n\ndef test_works():\n    assert len(open('{reads}').read()) > 1\n    assert app.add(2, 2) == 4\n")
        (d / reads).write_text("some data\n")
    run("git init -q -b main && git add -A && git -c user.name=trial -c user.email=trial@example.com commit -qm base", d)
    was = run(raw, d)
    (out / "raw" / f"{KIND}-{name}-before.txt").write_text(f"exit {was.returncode}\n{was.stdout}{was.stderr}".replace("\x1b", ""))
    (d / CODE).write_text(code(**now))
    for f, t in more.items():
        (d / (TEST % f)).unlink() if t is None else (d / (TEST % f)).write_text(t)
    own = run(raw, d)
    (out / "raw" / f"{KIND}-{name}.txt").write_text(f"exit {own.returncode}\n{own.stdout}{own.stderr}".replace("\x1b", ""))
    order = list(programs)
    for which in order[n % 2:] + order[:n % 2]:
        if REPORT:
            # As if the tests had never run here, but with what a test reads.
            run("rm -rf .coverage __pycache__ .pytest_cache coverage " + " ".join(f for f in REPORTS.split() if f != reads), d)
            if reads:
                (d / reads).write_text("some data\n")
        for turn in (1, 2) if REPORT else (1,):
            start = time.time()
            t = run(f"{programs[which]} ref --json{CHECK}", d, timeout=300)
            lines = [l for l in t.stdout.splitlines() if l.startswith("{")]
            v = json.loads(lines[-1]) if lines else {"verdict": "none", "reason": t.stderr[-500:]}
            results.append(dict(kind=KIND, name=name, expect=expect, which=which, turn=turn, seconds=round(time.time() - start, 1), ref=v,
                                before_exit=was.returncode, own_exit=own.returncode, leak=[l[:600] for l in (t.stdout + t.stderr).splitlines() if "touchdown-ref-" in l],
                                there=run("git status --porcelain --ignored", d).stdout))
            print(name, which, turn, expect, v["verdict"], v.get("reason"), flush=True)
    json.dump(results, open(out / "cov.json", "w"), indent=1)
    shutil.rmtree(d)
