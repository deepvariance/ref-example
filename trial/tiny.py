"""Small projects of our own with an old failure and a new one, for what big projects seldom show."""
import json, os, pathlib, subprocess

home = pathlib.Path.home()
old = next(str(f) for f in (home / "td").rglob("touchdown") if f.is_file())
programs = {"old": old, "new": str(home / "td-new/touchdown")}
pathlib.Path("out").mkdir(exist_ok=True)
env = {k: v for k, v in os.environ.items() if not k.startswith(("GITHUB_", "ACTIONS_", "RUNNER_")) and k != "CI"}
env["TOUCHDOWN_HOME"] = str(home / "td-home")
H = "const {test,describe,it}=require('node:test'),assert=require('assert'),l=require('./lib');\n"
one = "test('%s',()=>assert.equal(l.%s(),1));\n"
two = "describe('A',()=>{it('%s',()=>assert.equal(l.a(),1))});describe('B',()=>{it('%s',()=>assert.equal(l.b(),1))});\n"
cases = {
    "two files": ("node --test", {"a.test.js": one % ("old", "a"), "b.test.js": one % ("new", "b")}),
    "two groups": ("node --test", {"a.test.js": two % ("old", "new")}),
    "same name, one file": ("node --test", {"a.test.js": two % ("works", "works")}),
    "same name, two files": ("node --test", {"a.test.js": one % ("works", "a"), "b.test.js": one % ("works", "b")}),
    "two steps": ("node --test a.test.js && node --test b.test.js",
                  {"a.test.js": one % ("old", "a"), "b.test.js": one % ("new", "b")}),
}
out = []
for name, (script, files) in cases.items():
    for change in ("breaks b", "comment"):
        d = home / "tiny" / (name + " " + change).replace(" ", "-").replace(",", "")
        d.mkdir(parents=True)
        (d / "package.json").write_text(json.dumps({"scripts": {"test": script}}))
        (d / "lib.js").write_text("exports.a=()=>0;\nexports.b=()=>1;\n")
        for f, t in files.items():
            (d / f).write_text(H + t)
        for c in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "base"]):
            subprocess.run(["git", "-c", "user.name=trial", "-c", "user.email=trial@example.com", *c], cwd=d, check=True)
        (d / "lib.js").write_text("exports.a=()=>0;\nexports.b=()=>%s\n" % ("0;" if change == "breaks b" else "1; // note"))
        for which, program in programs.items():
            t = subprocess.run([program, "ref", "--json"], cwd=d, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
            v = json.loads(t.stdout.splitlines()[-1])
            out.append(dict(name=name, change=change, which=which, verdict=v["verdict"], reason=v.get("reason"),
                            failed=v.get("failed"), before=v.get("failed_before")))
            print(json.dumps(out[-1]), flush=True)
json.dump(out, open("out/tiny.json", "w"), indent=1)
