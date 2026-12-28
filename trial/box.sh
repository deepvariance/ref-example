#!/bin/bash
# The same in a plain container, as root.
set -uo pipefail
bad=0; export TOUCHDOWN_HOME=/tmp/home
apt-get update -qq; apt-get install -y -qq git python3 >/dev/null 2>&1
mkdir /tmp/unit; cd /tmp/unit; git init -q; git config user.name t; git config user.email t@localhost
printf 'import unittest\nclass T(unittest.TestCase):\n    def test_a(self): pass\n' >test_a.py; git add -A; git commit -qm first
ls -la /.dockerenv; echo "rule: $(cat /proc/sys/kernel/apparmor_restrict_unprivileged_userns)"
ref() { echo; echo "##### $1"; /new/touchdown ref </dev/null 2>&1 | tee /tmp/said; tr -s ' \n' ' ' </tmp/said >/tmp/flat; grep -qF "NO CALL" /tmp/flat && grep -qF -- "$2" /tmp/flat && echo "   as expected: $2" || { echo "   WRONG, not there: $2"; bad=1; }; }
ref "c. container, no bubblewrap" "Install a sandbox: sudo apt install bubblewrap"
command -v sudo || echo "there is no sudo in this container"
apt-get install -y -qq bubblewrap >/dev/null 2>&1; bwrap --ro-bind / / true
ref "c. container, with bubblewrap" "That is common in containers"
exit $bad
