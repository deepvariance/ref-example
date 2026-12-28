"""Small projects in several languages, for tests that the sandbox stops and for `npm test` with several steps.

aim.py KIND: one of the tools below, or "chains". Results go to out/aim.json, and raw output to out/raw."""
import json, os, pathlib, shutil, subprocess, sys, time

KIND = sys.argv[1]
home = pathlib.Path.home()
out = pathlib.Path("out").resolve()
(out / "raw").mkdir(parents=True, exist_ok=True)
last = home / "td-new/last"
programs = {"old": str(last), "new": str(home / "td-new/touchdown")}
env = {k: v for k, v in os.environ.items() if not k.startswith(("GITHUB_", "ACTIONS_", "RUNNER_")) and k != "CI"}
env["TOUCHDOWN_HOME"] = str(home / "td-home")
node = sorted(pathlib.Path("/opt/hostedtoolcache/node").glob("24.*/x64/bin"))
env["PATH"] = ":".join([str(home / ".local/bin")] + [str(n) for n in node[-1:]] + [env["PATH"]])
work = home / "aim"
work.mkdir()
results = []


def run(line, cwd, **k):
    return subprocess.run(["bash", "-c", line], cwd=cwd, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, **k)


def commit(d, words):
    for c in (["add", "-A"], ["commit", "-qm", words]):
        subprocess.run(["git", "-c", "user.name=trial", "-c", "user.email=trial@example.com", *c], cwd=d, check=True)


def write(d, files):
    for f, t in files.items():
        (d / f).parent.mkdir(parents=True, exist_ok=True)
        (d / f).write_text(t)


def judge(d, name, expect, raw=None, before=None):
    """Twice where there is a `.env` to think of: without one, and with one that Git ignores."""
    _judge(d, name, expect, raw, False)
    if raw and "home" not in name and "works" not in TOOLS[KIND]:
        (d / ".git/info/exclude").write_text(".env\n")
        _judge(d, name + "+env", expect, raw, True)


def _judge(d, name, expect, raw, dotenv):
    """Both programs, and what the tests print there. `raw` is the check again, with its output kept."""
    own = run(raw, d) if raw else None
    if own:
        (out / "raw" / f"{name}.txt").write_text(f"exit {own.returncode}\n{own.stdout}{own.stderr}".replace("\x1b", ""))
    def fresh():
        # The same start for both programs: the first one may leave a `.env`.
        (d / ".env").unlink(missing_ok=True)
        (home / "aim.txt").unlink(missing_ok=True)
        if KIND.startswith("go"):
            run("go clean -testcache", d)
        if dotenv:
            (d / ".env").write_text("B=2\n")
    fresh()
    status = run("git status --porcelain", d).stdout
    for which in (("old", "new") if len(results) % 4 < 2 else ("new", "old")):
        fresh()
        start = time.time()
        t = run(f"{programs[which]} ref --json" + (" --check 'go test -v ./...'" if KIND == "go-v" else ""), d, timeout=300)
        s = round(time.time() - start, 1)
        lines = [l for l in t.stdout.splitlines() if l.startswith("{")]
        left = run("sleep 0.2; pgrep -af td-new/ | grep -v pgrep", d).stdout
        v = json.loads(lines[-1]) if lines else {"verdict": "none", "reason": t.stderr[-500:]}
        after = run("git status --porcelain", d).stdout
        results.append(dict(left=left, leak=[l[:600] for l in (t.stdout + t.stderr).splitlines() if "touchdown-ref-" in l], name=name, expect=expect, which=which, seconds=s, ref=v,
                            own_exit=own and own.returncode, touched=None if after == status else after,
                            dotenv=(d / ".env").read_text() if (d / ".env").exists() else None))
        print(json.dumps({k: results[-1][k] for k in ("name", "which", "expect", "seconds", "touched")}), v["verdict"], v.get("reason"),
              v.get("failed"), v.get("failed_before"), flush=True)
    json.dump(results, open(out / "aim.json", "w"), indent=1)
    if raw:
        fresh()
        # The same in the sandbox of the ref, by a check that keeps its output.
        run(f"{programs['new']} ref --json --check \"bash -c '{raw} > boxed.txt 2>&1; c=\\$?; cat boxed.txt; exit \\$c'\"", d, timeout=300)
        if (d / "boxed.txt").exists():
            shutil.move(d / "boxed.txt", out / "raw" / f"{name}.boxed.txt")


# For each tool: the code, how a test looks, and the files. A test is (name, body).
W = "Operation not permitted"
PY = dict(
    raw="python3 -m pytest -q", files={"pytest.ini": "[pytest]\n", ".gitignore": "__pycache__/\n.pytest_cache/\n"}, code="app.py", test="test_%s.py",
    good="def add(a, b):\n    return a + b\ndef say():\n    return 'fine'\n",
    bad="import sys\ndef add(a, b):\n    print('app: Operation not permitted', file=sys.stderr)\n    return a - b\ndef say():\n    return 'fine'\n",
    throws="def add(a, b):\n    raise PermissionError(1, 'Operation not permitted')\ndef say():\n    return 'fine'\n",
    head="import app\n", one="\ndef test_%s():\n    %s\n",
    body=dict(works="assert app.add(2, 2) == 4", old="assert app.say() == 'old'", home="import os; open(os.path.expanduser('~/aim.txt'), 'w').write('A')", closed="open('.env', 'w').write('A=1')",
              wrong="assert app.say() == 'no'", tricky="assert app.say() == 'Operation not permitted'", new_ok="assert app.say() == 'fine'"))
GO = dict(
    raw="go test ./...", files={"go.mod": "module app\n\ngo 1.21\n", ".gitignore": "x\n"}, code="app.go", test="%s_test.go",
    good="package app\n\nfunc Add(a, b int) int { return a + b }\nfunc Say() string      { return \"fine\" }\n",
    bad="package app\n\nimport (\n\t\"fmt\"\n\t\"os\"\n)\n\nfunc Add(a, b int) int {\n\tfmt.Fprintln(os.Stderr, \"app: Operation not permitted\")\n\treturn a - b\n}\nfunc Say() string { return \"fine\" }\n",
    throws="package app\n\nimport \"syscall\"\n\nfunc Add(a, b int) int { panic(syscall.EPERM) }\nfunc Say() string      { return \"fine\" }\n",
    head="package app\n\nimport (\n\t\"os\"\n\t\"testing\"\n)\n\nvar _ = os.Args\n", one="\nfunc Test_%s(t *testing.T) {\n\t%s\n}\n",
    body=dict(works="if n := Add(2, 2); n != 4 {\n\t\tt.Fatalf(\"got %d\", n)\n\t}", old="if Say() != \"old\" {\n\t\tt.Fatal(\"not old\")\n\t}",
              home="if err := os.WriteFile(os.Getenv(\"HOME\")+\"/aim.txt\", []byte(\"A\"), 0o600); err != nil {\n\t\tt.Fatal(err)\n\t}",
              closed="if err := os.WriteFile(\".env\", []byte(\"A=1\"), 0o600); err != nil {\n\t\tt.Fatal(err)\n\t}",
              wrong="if Say() != \"no\" {\n\t\tt.Errorf(\"got %q\", Say())\n\t}",
              tricky="if Say() != \"Operation not permitted\" {\n\t\tt.Errorf(\"got %q, want %q\", Say(), \"Operation not permitted\")\n\t}",
              new_ok="if Say() != \"fine\" {\n\t\tt.Fatal(\"no\")\n\t}"))
RUST = dict(
    raw="cargo test -q", files={"Cargo.toml": "[package]\nname = \"app\"\nversion = \"0.1.0\"\nedition = \"2021\"\n", ".gitignore": "target\n"}, code="src/lib.rs", test="tests/%s.rs",
    good="pub fn add(a: i32, b: i32) -> i32 {\n    a + b\n}\npub fn say() -> &'static str {\n    \"fine\"\n}\n",
    bad="pub fn add(a: i32, b: i32) -> i32 {\n    eprintln!(\"app: Operation not permitted\");\n    a - b\n}\npub fn say() -> &'static str {\n    \"fine\"\n}\n",
    throws="pub fn add(_: i32, _: i32) -> i32 {\n    panic!(\"{}\", std::io::Error::from_raw_os_error(1))\n}\npub fn say() -> &'static str {\n    \"fine\"\n}\n",
    head="use app::*;\n", one="\n#[test]\nfn %s() {\n    %s\n}\n",
    body=dict(works="assert_eq!(add(2, 2), 4);", old="assert_eq!(say(), \"old\");", home="std::fs::write(std::env::var(\"HOME\").unwrap() + \"/aim.txt\", \"A\").unwrap();\n    let _ = say();", closed="std::fs::write(\".env\", \"A=1\").unwrap();\n    let _ = say();",
              wrong="assert_eq!(say(), \"no\");", tricky="assert_eq!(say(), \"Operation not permitted\");", new_ok="assert_eq!(say(), \"fine\");"))
JS = dict(
    code="app.js", test="%s.test.js",
    good="exports.add = (a, b) => a + b;\nexports.say = () => 'fine';\n",
    bad="exports.add = (a, b) => {\n  console.error('app: Operation not permitted');\n  return a - b;\n};\nexports.say = () => 'fine';\n",
    throws="exports.add = () => {\n  throw Object.assign(new Error('EPERM: operation not permitted'), { code: 'EPERM' });\n};\nexports.say = () => 'fine';\n",
    body=dict(works="expect(app.add(2, 2)).toBe(4);", old="expect(app.say()).toBe('old');", home="fs.writeFileSync(process.env.HOME + '/aim.txt', 'A');", closed="fs.writeFileSync('.env', 'A=1');",
              wrong="expect(app.say()).toBe('no');", tricky="expect(app.say()).toBe('Operation not permitted');", new_ok="expect(app.say()).toBe('fine');"))
HEAD = "const app = require('./app');\nconst fs = require('fs');\n"
JEST = dict(JS, raw="npx jest", head=HEAD, one="\ntest('%s', () => {\n  %s\n});\n", install="jest@30.5.2",
            files={"package.json": json.dumps(dict(name="app", private=True, scripts=dict(test="jest"))), ".gitignore": "node_modules/\n"})
JESTD = dict(JEST, one="\ndescribe('all', () => {\n  it('%s', () => {\n    %s\n  });\n});\n")
VIT = dict(JS, raw="npx vitest run", head="import { test, describe, it, expect } from 'vitest';\nimport fs from 'fs';\nimport app from './app.js';\n", one=JEST["one"], install="vitest@5.1.2",
           files={"package.json": json.dumps(dict(name="app", private=True, scripts=dict(test="vitest run"))), ".gitignore": "node_modules/\n"})
VITD = dict(VIT, one=JESTD["one"])
NODE = dict(JS, raw="node --test", one=JEST["one"], files={"package.json": json.dumps(dict(name="app", scripts=dict(test="node --test"))), ".gitignore": "x\n"},
            head="const test = require('node:test');\nconst assert = require('assert');\nconst expect = (a) => ({ toBe: (b) => assert.strictEqual(a, b) });\n" + HEAD)
TOOLS = {"pytest": PY, "go": GO, "cargo": RUST, "jest": JEST, "jest-groups": JESTD, "vitest": VIT, "vitest-groups": VITD, "node": NODE}
# An old test whose name is not in the file as the tool prints it, and a second old file.
EACH = "\ntest.each([[2, 2]])('adds %i and %i', (a, b) => {\n  expect(app.add(a, b)).toBe(4);\n});\n"
QUOTE = "\ntest('doesn\\'t lose one', () => {\n  expect(app.add(2, 2)).toBe(4);\n});\n"
for k, t in dict(jest=JEST, vitest=VIT, node=NODE).items():
    TOOLS[k + "-each"] = dict(t, works=EACH if k != "node" else "\nfor (const n of [2]) test(`adds ${n}`, () => {\n  expect(app.add(n, 2)).toBe(4);\n});\n")
    TOOLS[k + "-quote"] = dict(t, works=QUOTE)
TOOLS["pytest-each"] = dict(PY, works="\nimport pytest\nclass TestAll:\n    @pytest.mark.parametrize('a', [2])\n    def test_works(self, a):\n        assert app.add(a, 2) == 4\n")
TOOLS["go-each"] = dict(GO, works="\nfunc Test_works(t *testing.T) {\n\tfor _, a := range []int{2} {\n\t\tt.Run(\"adds two\", func(t *testing.T) {\n\t\t\tif n := Add(a, 2); n != 4 {\n\t\t\t\tt.Fatalf(\"got %d\", n)\n\t\t\t}\n\t\t})\n\t}\n}\n")


# The reason of a panic in Go, with -v, and with the oldest Go of the runner.
HW = "if err := os.WriteFile(os.Getenv(\"HOME\")+\"/aim.txt\", []byte(\"A\"), 0o600); err != nil {\n\t\t\tpanic(err)\n\t\t}"
GO["body"].update(
    panics=HW, gohome="done := make(chan bool)\n\tgo func() {\n\t\t" + HW + "\n\t\tdone <- true\n\t}()\n\t<-done",
    gowords="done := make(chan bool)\n\tgo func() { panic(\"Operation not permitted\") }()\n\t<-done",
    subs="t.Run(\"wrong\", func(t *testing.T) {\n\t\tt.Errorf(\"got %q\", Say())\n\t})\n\tt.Run(\"home\", func(t *testing.T) {\n\t\t" + HW + "\n\t})")
TOOLS["go-v"] = dict(GO, raw="go test -v ./...")
TOOLS["go-old"] = dict(GO)
if KIND == "go-old":
    def number(f):
        return [int(n) for n in f.parts[-3].split(".")]
    gos = sorted(pathlib.Path("/opt/hostedtoolcache/go").glob("*/x64/bin"), key=number)
    print("go:", [str(g) for g in gos], flush=True)
    env["PATH"] = f"{gos[0]}:{env['PATH']}"
    env["GOTOOLCHAIN"] = "local"
# The code itself writes in the home folder now, which works outside the sandbox.
WRITES = dict(
    pytest="import os\ndef add(a, b):\n    open(os.path.expanduser('~/aim.txt'), 'w').write('A')\n    return a + b\ndef say():\n    return 'fine'\n",
    go="package app\n\nimport \"os\"\n\nfunc Add(a, b int) int {\n\tif err := os.WriteFile(os.Getenv(\"HOME\")+\"/aim.txt\", []byte(\"A\"), 0o600); err != nil {\n\t\tpanic(err)\n\t}\n\treturn a + b\n}\nfunc Say() string { return \"fine\" }\n",
    cargo="pub fn add(a: i32, b: i32) -> i32 {\n    std::fs::write(std::env::var(\"HOME\").unwrap() + \"/aim.txt\", \"A\").unwrap();\n    a + b\n}\npub fn say() -> &'static str {\n    \"fine\"\n}\n",
    js="exports.add = (a, b) => {\n  require('fs').writeFileSync(process.env.HOME + '/aim.txt', 'A');\n  return a + b;\n};\nexports.say = () => 'fine';\n")
for k, t in TOOLS.items():
    t["writes"] = WRITES.get(k.split("-")[0], WRITES["js"])


def tests(T, names):
    T = dict(T, body=dict(T["body"], home2=T["body"]["home"]))
    return T["head"] + "".join(T["works"] if n == "works" and "works" in T else T["one"] % (n, T["body"][n]) for n in names)


def languages():
    T = TOOLS[KIND]
    base = work / "base"
    base.mkdir()
    write(base, T["files"])
    if T.get("install"):
        r = run(f"npm install --no-audit --no-fund -D {T['install']}", base)
        assert r.returncode == 0, r.stderr[-800:]
    file = lambda n: T["test"] % n
    write(base, {T["code"]: T["good"]})
    if KIND == "cargo":
        run("cargo generate-lockfile --offline", base)
    # What is new or changed, and what the verdict should be.
    cases = {
        "a-closed": ({file("fresh"): ["closed"]}, "good", "no_call"),
        "b-wrong": ({file("fresh"): ["wrong"]}, "good", "no_good"),
        "ab-closed-and-wrong": ({file("fresh"): ["closed", "wrong"]}, "good", "no_good"),
        "ab-in-two-files": ({file("fresh"): ["closed"], file("other"): ["wrong"]}, "good", "no_good"),
        "b-expects-the-words": ({file("fresh"): ["tricky"]}, "good", "no_good"),
        "c-prints": ({}, "bad", "no_good"),
        "c-throws": ({}, "throws", "no_good"),
        "c-prints-new-test": ({file("fresh"): ["new_ok"]}, "bad", "no_good"),
        "c-throws-new-test": ({file("fresh"): ["new_ok"]}, "throws", "no_good"),
        "c-prints-new-closed": ({file("fresh"): ["closed"]}, "bad", "no_good"),
        "c-throws-new-closed": ({file("fresh"): ["closed"]}, "throws", "no_good"),
        "c-throws-same-file": ({file("first"): None}, "throws", "no_good"),
        "d-code-writes-home": ({}, "writes", "no_good"),
        "d-code-writes-home-new-test": ({file("fresh"): ["new_ok"]}, "writes", "no_good"),
        "d-code-writes-home-same-file": ({file("first"): None}, "writes", "no_good"),
        "a-home": ({file("fresh"): ["home"]}, "good", "no_call"),
        "a-two-homes": ({file("fresh"): ["home", "home2"]}, "good", "no_call"),
        "ab-home-and-wrong": ({file("fresh"): ["home", "wrong"]}, "good", "no_good"),
        "ab-home-in-two-files": ({file("fresh"): ["home"], file("other"): ["wrong"]}, "good", "no_good"),
        "c-prints-new-home": ({file("fresh"): ["home"]}, "bad", "no_good"),
        "c-throws-new-home": ({file("fresh"): ["home"]}, "throws", "no_good"),
        "comment": ({}, "note", None),
    }
    if KIND in ("go", "go-v", "go-old"):
        cases |= {
            "e-panics": ({file("fresh"): ["panics"]}, "good", "no_good"),
            "e-wrong-then-panics": ({file("fresh"): ["wrong", "panics"]}, "good", "no_good"),
            "e-wrong-then-goroutine-home": ({file("fresh"): ["wrong", "gohome"]}, "good", "no_good"),
            "e-wrong-then-goroutine-words": ({file("fresh"): ["wrong", "gowords"]}, "good", "no_good"),
            "e-goroutine-home": ({file("fresh"): ["gohome"]}, "good", "no_good"),
            "e-subtests": ({file("fresh"): ["subs"]}, "good", "no_good"),
        }
    if "works" in T:
        cases = {k: v for k, v in cases.items() if k.startswith("c")}
        write(base, {file("second"): tests(dict(T, body=dict(T["body"], second=T["body"]["new_ok"])), ["second"])})
    if len(sys.argv) > 2:
        cases = {k: v for k, v in cases.items() if k.startswith(tuple(sys.argv[2].split(",")))}
    for old in (False, True):
        for name, (new, code, expect) in cases.items():
            full = f"{KIND}-{name}{'-old' if old else ''}"
            d = work / full
            shutil.copytree(base, d, symlinks=True)
            first = ["works"] + ["old"] * old
            write(d, {file("first"): tests(T, first)})
            run("git init -q -b main", d)
            commit(d, "base")
            for f, names in new.items():
                write(d, {f: tests(T, names if names else first + ["new_ok"])})
            write(d, {T["code"]: T[code] if code != "note" else T["good"] + ("# note\n" if KIND.startswith("pytest") else "// note\n")})
            judge(d, full, expect or ("failed_before" if old else "touchdown"), T["raw"])
            shutil.rmtree(d)


def chains():
    H = NODE["head"].replace("const app = require('./app');\n", "const lib = require('./lib');\n")
    t = lambda name, what: "\ntest('%s', () => {\n  expect(lib.%s()).toBe(1);\n});\n" % (name, what)
    lint = "if (require('fs').readFileSync('lib.js', 'utf8').includes('var ')) { console.log('lib.js: no var'); process.exit(1); }\n"
    build = "const l = require('./lib');\nif (l.c() !== 1) { console.error('build: no'); process.exit(1); }\nrequire('fs').mkdirSync('dist', { recursive: true });\nrequire('fs').writeFileSync('dist/c.js', 'exports.c=1');\n"
    mark = "require('fs').writeFileSync('published.txt', 'yes');\ntry { require('fs').writeFileSync(require('os').homedir() + '/published.txt', 'yes'); } catch (e) {}\n"
    files = {"a.test.js": H + t("first", "a"), "b.test.js": H + t("last", "b"), "lint.js": lint, "build.js": build, "mark.js": mark,
             "d.test.js": H + "\ntest('uses dist', () => {\n  expect(require('./dist/c').c).toBe(1);\n});\n" + t("last", "b"), ".gitignore": "dist/\nnode_modules/\n"}
    code = lambda a=1, b=1, c=1, extra="": f"exports.a = () => {a};\nexports.b = () => {b};\nexports.c = () => {c};\n{extra}"
    A, B = "node --test a.test.js", "node --test b.test.js"
    npm = dict(lint="node lint.js", first=A, last=B)
    var = "var x = 1;\n"
    # name: scripts, code at the commit, code now, expected
    list = {
        "last-breaks-first-old": (f"{A} && {B}", {}, code(a=0), code(a=0, b=0), "no_good"),
        "first-breaks-last-old": (f"{A} && {B}", {}, code(b=0), code(a=0, b=0), "no_good"),
        "only-first-breaks": (f"{A} && {B}", {}, code(), code(a=0), "no_good"),
        "only-last-breaks": (f"{A} && {B}", {}, code(), code(b=0), "no_good"),
        "both-old": (f"{A} && {B}", {}, code(a=0, b=0), code(a=0, b=0, extra="// note\n"), "failed_before"),
        "first-old": (f"{A} && {B}", {}, code(a=0), code(a=0, extra="// note\n"), "failed_before"),
        "last-old": (f"{A} && {B}", {}, code(b=0), code(b=0, extra="// note\n"), "failed_before"),
        "first-fixed-last-breaks": (f"{A} && {B}", {}, code(a=0), code(b=0), "no_good"),
        "first-fixed-last-old": (f"{A} && {B}", {}, code(a=0, b=0), code(b=0), "failed_before"),
        "all-fine": (f"{A} && {B}", {}, code(), code(extra="// note\n"), "touchdown"),
        "lint-old-last-breaks": (f"node lint.js && {B}", {}, code(extra=var), code(b=0, extra=var), "no_good"),
        "lint-old": (f"node lint.js && {B}", {}, code(extra=var), code(extra=var + "// note\n"), "failed_before"),
        "lint-breaks-last-old": (f"node lint.js && {B}", {}, code(b=0), code(b=0, extra=var), "no_good"),
        "lint-breaks": (f"node lint.js && {B}", {}, code(), code(extra=var), "no_good"),
        "npm-run-last-breaks": ("npm run lint && npm run first && npm run last", npm, code(a=0), code(a=0, b=0), "no_good"),
        "npm-run-first-breaks": ("npm run lint && npm run first && npm run last", npm, code(b=0), code(a=0, b=0), "no_good"),
        "npm-run-old": ("npm run lint && npm run first && npm run last", npm, code(a=0, b=0), code(a=0, b=0, extra="// note\n"), "failed_before"),
        "build-breaks": ("node build.js && node --test d.test.js", {}, code(), code(c=0), "no_good"),
        "build-old": ("node build.js && node --test d.test.js", {}, code(c=0), code(c=0, extra="// note\n"), "failed_before"),
        "build-old-last-breaks": ("node build.js && node --test d.test.js", {}, code(c=0), code(b=0, c=0), "no_good"),
        "build-fixed-last-breaks": ("node build.js && node --test d.test.js", {}, code(c=0), code(b=0), "no_good"),
        "publish-after": (f"{A} && node mark.js", {}, code(), code(a=0), "no_good"),
        "with-env": (f"X=1 {A} && X=2 {B}", {}, code(a=0), code(a=0, b=0), "no_good"),
        "quoted": ("node --test \\\"a.test.js\\\" && node --test 'b.test.js'", {}, code(a=0), code(a=0, b=0), "no_good"),
        "same-test-name": (f"{A} && node --test same.test.js", {}, code(a=0), code(a=0, b=0), "no_good"),
        "escaped-last-breaks": (f'{A} && Y="{{ QgQ: {{ QlQ: 1}} }}" node --test y.test.js', {}, code(a=0), code(a=0, b=0), "no_good"),
        "escaped-first-breaks": (f'{A} && Y="{{ QgQ: {{ QlQ: 1}} }}" node --test y.test.js', {}, code(b=0), code(a=0, b=0), "no_good"),
        "escaped-old": (f'Y="{{ QgQ: {{ QlQ: 1}} }}" node --test y.test.js && {A}', {}, code(a=0, b=0), code(a=0, b=0, extra="// note\n"), "failed_before"),
        "escaped-only-last": (f'{A} && Y="{{ QgQ: {{ QlQ: 1}} }}" node --test y.test.js', {}, code(), code(b=0), "no_good"),
        "date-old": ("npm run one && npm run last", dict(npm, one=f"date && {A}"), code(a=0), code(a=0, extra="// note\n"), "failed_before"),
        "date-old-last-breaks": ("npm run one && npm run last", dict(npm, one=f"date && {A}"), code(a=0), code(a=0, b=0), "no_good"),
        "date-breaks-in-the-same-step": ("npm run one && npm run lint", dict(npm, one=f"date && {A} b.test.js"), code(a=0), code(a=0, b=0), "no_good"),
        "date-breaks-behind-the-same-step": ("npm run one && npm run lint", dict(npm, one=f"date && {A} && {B}"), code(a=0), code(a=0, b=0), "no_good"),
        "no-plain-chain": (f"cd . && {A} && {B}", {}, code(a=0), code(a=0, b=0), "no_good"),
        "pretest": (f"{A} && {B}", dict(pretest="node lint.js"), code(a=0), code(a=0, b=0), "no_good"),
        "three-one-new": (f"node lint.js && {A} && {B}", {}, code(a=0, extra=var), code(a=0, b=0, extra=var), "no_good"),
    }
    files["y.test.js"] = H + "\ntest('the value arrives', () => {\n  expect(process.env.Y).toBe('{ \"g\": { \"l\": 1} }');\n});\n" + t("last", "b")
    files["same.test.js"] = H + t("first", "b")
    for name, (script, more, before, now, expect) in list.items():
        d = work / name
        d.mkdir()
        write(d, files | {"lib.js": before, "package.json": json.dumps(dict(name="app", scripts=dict(more, test=script.replace('\\"', '"').replace("Q", '\\"'))), indent=1)})
        run("git init -q -b main", d)
        commit(d, "base")
        write(d, {"lib.js": now})
        gone = home / "published.txt"
        gone.unlink(missing_ok=True)
        judge(d, "chain-" + name, expect)
        if name == "publish-after":
            results[-1]["published"] = [str(f) for f in (gone, d / "published.txt") if f.exists()]
            print("published:", results[-1]["published"], flush=True)
            json.dump(results, open(out / "aim.json", "w"), indent=1)


chains() if KIND == "chains" else languages()
