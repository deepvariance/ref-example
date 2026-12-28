#!/bin/bash
# What a first-time visitor sees on Linux. Every card is shown as it is, and wrong answers end the run with 1.
set -uo pipefail
T=$PWD/new/touchdown; DOC=$PWD/new/linux.md; W=$RUNNER_TEMP/first; mkdir -p "$W"
export TOUCHDOWN_HOME=$W/home
bad=0
want() { if grep -qF -- "$1" "$W/said"; then echo "   as expected: $1"; else echo "   WRONG, not there: $1"; bad=1; fi; }
none() { if grep -qF -- "$1" "$W/said"; then echo "   WRONG, there: $1"; bad=1; else echo "   as expected, not there: $1"; fi; }
ref() { echo; echo "##### $1"; "$T" ref </dev/null 2>&1 | tee "$W/said"; tr -s ' \n' ' ' <"$W/said" >"$W/flat"; cp "$W/flat" "$W/said"; }
reason() { "$T" ref --json </dev/null 2>/dev/null | tail -1 | jq -r .reason; }
new() { mkdir -p "$W/$1"; cd "$W/$1"; git init -q; git config user.name t; git config user.email t@localhost; }
save() { git add -A; git commit -qm "$1"; }

RULE=/proc/sys/kernel/apparmor_restrict_unprivileged_userns
echo "system: $(. /etc/os-release; echo "$PRETTY_NAME"), kernel $(uname -r)"
echo "apparmor_restrict_unprivileged_userns at the start: $(cat $RULE)"
echo "bwrap at the start: $(command -v bwrap || echo none)"; ls /etc/apparmor.d | grep -i bwrap
sudo apt-get remove -y -qq bubblewrap >/dev/null 2>&1
sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=1

new unit
printf 'def add(a, b):\n    return a + b\n' >calc.py
printf 'import unittest, calc\nclass T(unittest.TestCase):\n    def test_add(self): self.assertEqual(calc.add(1, 2), 3)\n' >test_calc.py
echo __pycache__ >.gitignore; save first

ref "a. no bubblewrap, no terminal"
want "NO CALL"; want "This computer has no sandbox"; want "Install a sandbox: sudo apt install bubblewrap"
echo; echo "##### a. the same in a terminal, answered with n"
(sleep 2; echo n) | script -qec "stty cols 100; $T ref" /dev/null
line=$(reason | sed -n 's/.*Install a sandbox: \(.*\) (more: .*/\1/p')
echo; echo "##### a. the printed line: $line"
sudo apt-get update -qq; yes | bash -c "$line" 2>&1 | tail -3; echo "bwrap now: $(command -v bwrap)"; [ -x /usr/bin/bwrap ] || bad=1

ref "b. bubblewrap, and the rule of AppArmor is on ($(cat $RULE))"
want "NO CALL"; want "Two commands allow it (see https://github.com/deepvariance/touchdown/blob/main/docs/linux.md)."
echo; echo "##### b. the two commands, taken from docs/linux.md"
sed -n '/^   ```sh/,/^   ```$/p' "$DOC" | sed '/```/d; s/^   //' >"$W/two.sh"
cat "$W/two.sh"; [ "$(wc -l <"$W/two.sh")" = 2 ] || bad=1
echo "--- running them"; bash "$W/two.sh" || bad=1
for when in "after the two commands" "after systemctl reload apparmor"; do
    [ "$when" = "after the two commands" ] || { sudo systemctl reload apparmor || bad=1; }
    ref "b. $when, the rule is $(cat $RULE)"
    want "TOUCHDOWN 1 test passes."; want "in a sandbox, without internet"
done
sudo aa-status 2>/dev/null | grep -i bwrap

new pytest
printf 'def add(a, b):\n    return a + b\n' >calc.py
printf 'from calc import add\n\ndef test_add():\n    assert add(1, 2) == 3\n' >test_calc.py
printf 'pytest\n' >requirements.txt; printf '.venv\n__pycache__\n.pytest_cache\n' >.gitignore; save first
python3 --version; python3 -c 'import pytest' 2>&1 | tail -1
ref "d. pytest is not installed"
want "NO CALL No tests ran. This project uses pytest, and \`python3\` does not have it."
line=$(reason | sed -n 's/.*all that your tests need: //p')
echo; echo "##### d. the printed line: $line"; bash -c "$line" 2>&1 | tail -2
ref "d. after it"; want "TOUCHDOWN 1 test passes."; want "in a sandbox"
printf 'def add(a, b):\n    return a - b\n' >calc.py
ref "d. after a break"; want "NO GOOD 1 test fails."; want "test_calc.py::test_add"; want "the same check passed"
git checkout -q calc.py

# Next to it, a test that unittest can run, and again no pytest.
rm -rf "$W/pytest/.venv"
printf 'import unittest, calc\nclass T(unittest.TestCase):\n    def test_two(self): self.assertEqual(calc.add(2, 2), 4)\n' >test_two.py; save second
ref "e. no pytest, unittest is green"; want "NO CALL No tests ran."; none "TOUCHDOWN"
printf 'def add(a, b):\n    return a - b\n' >calc.py
ref "e. no pytest, a test of unittest is broken"; want "NO GOOD 1 test fails."; want "Tests that need pytest did not run."
echo one >notes.txt; save broken; echo two >notes.txt
ref "e. no pytest, it was broken before"; want "FAILED BEFORE TOO"; want "Tests that need pytest did not run."

# A new file that is not in git: our program for Linux has to see when it was made.
new made
printf 'def add(a, b):\n    return a - b\n' >calc.py
printf 'import unittest, calc\nclass T(unittest.TestCase):\n    def test_add(self): self.assertEqual(calc.add(1, 2), 3)\n' >test_calc.py
echo __pycache__ >.gitignore; echo early >early.txt; sleep 2; git add calc.py test_calc.py .gitignore; git commit -qm broken; sleep 2
echo late >late.txt; stat -c '%n made %w' early.txt late.txt; git log -1 --format='commit %cI'
ref "f. broken before, with a new file"; want "FAILED BEFORE TOO"; none "NO CALL"
rm late.txt; printf 'def add(a, b):\n    return a + b\n' >calc.py; git commit -qam good; sleep 2
printf 'def add(a, b):\n    return a - b\n' >calc.py; echo late >late.txt
ref "f. broken now, with a new file"; want "NO GOOD 1 test fails."; want "the same check passed"
# Old by its date of writing, but made now: that must not count as there before.
git commit -qam "broken again"; sleep 2; echo x >copied.txt; touch -d '2020-01-01' copied.txt
ref "f. broken before, with a file that only looks old"; none "FAILED BEFORE TOO"; want "NO CALL"

echo; [ $bad = 0 ] && echo "ALL AS EXPECTED" || echo "SOMETHING IS WRONG"; exit $bad
