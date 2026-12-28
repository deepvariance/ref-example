"""One project: its own test command before and after a change, and what `touchdown ref` says."""
import glob, json, os, pathlib, re, signal, subprocess, sys, time

BEGAN = time.time()
LAST = 24 * 60  # seconds. After that no new step starts.
here = pathlib.Path(__file__).resolve().parent
p = next(x for x in json.load(open(here / "projects.json")) if x["key"] == sys.argv[1])
out = here.parent / "out"
out.mkdir(exist_ok=True)
home = pathlib.Path.home()
touchdown = next(str(f) for f in (home / "td").rglob("touchdown") if f.is_file())
ROUND = int(sys.argv[2])
# "old" is v0.7.1, or the build before this one where the workflow made both.
last = home / "td-new/last"
PROGRAMS = {"old": str(last) if last.exists() else touchdown, "new": str(home / "td-new/touchdown")}
root = home / "work-on" / p["name"].split("/")[1]

# As on a developer's computer: nothing in the environment says that this is a runner.
env = {k: v for k, v in os.environ.items() if not re.match(r"GITHUB_|ACTIONS_|RUNNER_|CI$|NAME$", k)}
node = sorted(glob.glob("/opt/hostedtoolcache/node/24.*/x64/bin"))
env["PATH"] = ":".join([str(home / ".local/bin"), str(home / "gems/bin")] + node[-1:] + [env["PATH"]])
env["GEM_HOME"] = str(home / "gems")
env["NPM_CONFIG_PREFIX"] = str(home / ".local")
env["TOUCHDOWN_HOME"] = str(home / "td-home")
done = []


def sh(line, name, limit=600, merge=True):
    """Exit code, output and seconds. The output goes to a file, never to the runner's log."""
    limit = max(30, min(limit, LAST + 60 - (time.time() - BEGAN)))
    start = time.time()
    with open(out / f"{name}.txt", "wb") as f:
        err = subprocess.STDOUT if merge else open(out / f"{name}.err.txt", "wb")
        c = subprocess.Popen(["bash", "-c", line], cwd=root, env=env, stdout=f, stderr=err,
                             stdin=subprocess.DEVNULL, start_new_session=True)
        try:
            code = c.wait(limit)
        except subprocess.TimeoutExpired:
            os.killpg(c.pid, signal.SIGKILL)
            c.wait()
            code = "time"
    return code, (out / f"{name}.txt").read_text(errors="replace"), round(time.time() - start, 1)


def note(**k):
    done.append(k)
    with open(out / "result.json", "w") as f:
        json.dump({"project": p["key"], "sha": p["sha"], "lang": p["lang"], "own": p["truth"], "round": ROUND, "steps": done},
                  f, indent=1)
    print(json.dumps(k)[:3000], flush=True)


def git(*a):
    return subprocess.run(["git", "-c", "user.name=trial", "-c", "user.email=trial@example.com", *a],
                          cwd=root, env=env, check=True, capture_output=True, text=True).stdout


def change(kind):
    f = root / (p.get("b2file") if kind == "b2" and p.get("b2file") else p["file"])
    t = f.read_bytes().decode()
    if kind == "note":
        t = t + ("" if t.endswith("\n") else "\n") + p["note"] + "\n"
    else:
        old, new = p[kind]
        if old not in t:
            raise SystemExit(f"{old!r} is not in {p['file']}")
        t = t.replace(old, new, 1)
    f.write_bytes(t.encode())


def failures(text):
    """Lines with which test tools name a failure, without numbers that change from run to run."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)
    sign = (r"^\s*(FAILED|ERROR|FAIL)[: ]|✖ |^\s*not ok|--- FAIL|\.\.\. FAILED|^\s*\d+\) |^\s*● |^rspec "
            r"|\[FAIL\]|^\S+ > .* FAILED|^\[ERROR\] +\S*Test|error: -\[|: error: |^\s*• |^\*\*\*|\*\*\*Failed|^\s*[×✕] ")
    all = text.splitlines()
    lines = [l.strip() for l in all if re.search(sign, l) or re.search(r"^\S+ test:\S+:\s+FAIL |✘ ", l)]
    # Minitest says the name in the next line.
    lines += [b.strip() for a, b in zip(all, all[1:]) if re.search(r"^ +\d+\) (Failure|Error):$", a)]
    return {re.sub(r"\d[\d.]*", "N", l)[:200] for l in lines}


BOX = ("CI=1 NO_COLOR=1 bwrap --die-with-parent --unshare-pid --unshare-net --ro-bind / / --dev /dev --proc /proc "
       f"--bind {root} {root} --bind /tmp /tmp")
seen = {}


def look(name, reason):
    """What the tests print without the network, here and in a fresh clone. Only to explain a verdict."""
    if late():
        return
    if "do not know since when" in reason:
        line = f"rm -rf /tmp/clean && git clone -q {root} /tmp/clean/{root.name} && cd /tmp/clean/{root.name}"
        for d in (".venv", "node_modules"):
            line += f" && if [ -d {root}/{d} ]; then cp -a {root}/{d} .; fi"
        code, _, _ = sh(f"({line}) && {BOX} --chdir /tmp/clean/{root.name} bash -c '{p['truth']}'", f"{name}-clone")
        note(case=name, clone_exit=code)
    else:
        code, _, _ = sh(f"{BOX} --chdir {root} bash -c '{p['truth']}'", f"{name}-boxed")
        note(case=name, boxed_exit=code)


def late():
    return time.time() - BEGAN > LAST


def case(name, expect, since=None):
    if p.get("only", name[0]) != name[0]:
        return
    if late():
        return note(case=name, skipped="no time left")
    code, text, s = sh(p["truth"], f"{name}-own")
    if p.get("full"):
        # The project's own command can stop at the first failure. This one runs everything.
        _, text, _ = sh(p["full"], f"{name}-full")
    seen[name] = failures(text)
    past = seen.get({"A": "untouched", "B": "untouched", "C": "B-broken", "D": "C-failed-before"}[name[0]], set())
    note(case=name, expect=expect, own_exit=code, own_seconds=s, own_failures=sorted(seen[name]),
         own_new=sorted(seen[name] - past))
    more = f" --since {since}" if since else ""
    # Who goes first changes from case to case and from round to round, because the second finds warm caches.
    order = ["old", "new"] if (ROUND + "ABCD".index(name[0])) % 2 else ["new", "old"]
    answer = {}
    for how, extra in (("auto", ""), ("check", f" --check '{p.get('check')}'")):
        if how == "check" and not p.get("check") or how == "auto" and p.get("skip_auto"):
            continue
        for which in [w for w in order if w == "new" or not p.get("only_new")]:
            if late():
                note(case=name, how=how, which=which, skipped="no time left for ref")
                continue
            code, text, s = sh(f"{PROGRAMS[which]} ref --json{more}{extra}", f"{name}-ref-{how}-{which}", merge=False)
            lines = [l for l in text.splitlines() if l.startswith("{")]
            left = subprocess.run("sleep 0.2; pgrep -af td-new/ | grep -v pgrep", shell=True, capture_output=True, text=True).stdout
            verdict = json.loads(lines[-1]) if lines and code != "time" else {"verdict": "none"}
            note(case=name, expect=expect, how=how, which=which, first=which == order[0], exit=code,
                 seconds_all=s, left=left, ref=verdict)
            if which == "new":
                answer = verdict
    if ROUND == 1 and answer.get("verdict") == "no_call":
        look(name, "do not know since when" if "since then" in answer["reason"] else answer["reason"])


root.mkdir(parents=True)
git("init", "-q", "-b", "main")
git("fetch", "-q", "--depth=1", f"https://github.com/{p['name']}", p["sha"])
git("reset", "-q", "--hard", p["sha"])
code, text, s = sh(p["setup"], "setup")
note(step="setup", exit=code, seconds=s, status=git("status", "--porcelain")[:500])
if code != 0:
    raise SystemExit("setup failed: " + json.dumps(text[-1500:]))
code, text, s = sh(p["truth"], "untouched-own")
seen["untouched"] = failures(sh(p["full"], "untouched-full")[1] if p.get("full") else text)
ignored = [l for l in git("status", "--porcelain", "--ignored").splitlines() if l.startswith("!!")]
note(step="untouched", ignored=ignored[:20], own_exit=code, seconds=s, status=git("status", "--porcelain")[:500], tail=text[-600:])

# A: a comment, not committed.
change("note")
case("A-harmless", "touchdown" if code == 0 else "failed_before")
git("checkout", "-q", "--", p["file"])
# B: one line broken, not committed.
change("b1")
case("B-broken", "no_good")
# C: the break is committed, then a comment. The test failed before the change.
git("commit", "-q", "--no-verify", "-m", "A line that breaks a test", "--", p["file"])
change("note")
case("C-failed-before", "failed_before")
# D: on top of it another break, committed, and compared as on a pull request.
if p["b2"]:
    git("checkout", "-q", "--", p["file"])
    change("b2")
    git("commit", "-q", "--no-verify", "-m", "Another one", "--", p.get("b2file") or p["file"])
    case("D-one-more", "no_good", since="HEAD~1")
