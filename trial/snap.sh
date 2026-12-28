#!/bin/bash
# Obsolete snapshots with the real Jest, next to an old test that fails and without one.
set -uo pipefail
T=$HOME/td-new/touchdown; L=$HOME/td-new/last; export TOUCHDOWN_HOME=$HOME/td-home; bad=0
# Not in CI, as on a developer's computer. The script itself asks for --ci.
unset CI; for v in $(env | sed -n 's/^\(GITHUB_[A-Z_]*\|ACTIONS_[A-Z_]*\)=.*/\1/p'); do unset "$v"; done
B=$HOME/snap; mkdir -p "$B/base"; cd "$B/base"
printf '{"name":"s","private":true,"scripts":{"test":"jest --ci"}}\n' >package.json; echo node_modules >.gitignore
npm i -s --no-audit --no-fund "jest@$1" || exit 1
printf 'test("shows the page", () => expect({a: 1}).toMatchSnapshot());\ntest("shows the list", () => expect([1]).toMatchSnapshot());\n' >a.test.js
npx jest >/dev/null 2>&1; [ -f __snapshots__/a.test.js.snap ] || { echo "no snapshot"; exit 1; }
say() { echo; echo "##### $1, expected: $3"; ( npm test 2>&1; echo "exit $?" ) | tail -25
  for p in "$L" "$T"; do j=$("$p" ref --json </dev/null 2>/dev/null | tail -1); echo "$(basename "$p"): $(jq -r '.verdict+" | "+(.reason//"")' <<<"$j")"; done
  v=$(jq -r .verdict <<<"$j" | tr '_-' '  ' | tr a-z A-Z); [[ "$v" == "$3"* ]] || { echo "WRONG: $v"; bad=1; }; }
for old in no yes; do
  cp -R "$B/base" "$B/$old"; cd "$B/$old"; [ $old = yes ] && printf 'test("old", () => expect(1).toBe(2));\n' >old.test.js
  git init -q; git add -A; git -c user.name=t -c user.email=t@localhost commit -qm base
  printf 'test("shows the list", () => expect([1]).toMatchSnapshot());\n' >a.test.js
  # What Jest itself says decides: only a run that it fails can be NO GOOD.
  if npm test 2>&1 | tee out.txt | grep -q '[0-9] snapshot.* obsolete'; then echo "Jest names an obsolete snapshot"; fi; rm out.txt
  say "obsolete snapshot, old failure: $old" x "${2:-NO GOOD}"
  grep -q "shows the page" <<<"$j" || { echo "WRONG: no name"; bad=1; }
done
# One is obsolete at the commit already, next to an old failure.
P='test("shows the page", () => expect({a: 1}).toMatchSnapshot());'; Q='test("shows the list", () => expect([1]).toMatchSnapshot());'
cp -R "$B/base" "$B/was"; cd "$B/was"; printf 'test("old", () => expect(1).toBe(2));\n' >old.test.js
echo "$Q" >a.test.js; echo 1 >notes.txt; git init -q; git add -A; git -c user.name=t -c user.email=t@localhost commit -qm base
echo 2 >notes.txt; say "the same obsolete snapshot as before" x "FAILED BEFORE"
echo "$P" >a.test.js; say "another obsolete snapshot than before" x "NO GOOD"; grep -q "shows the list" <<<"$j" || { echo "WRONG: no name"; bad=1; }
exit $bad
