#!/bin/bash
# The sandbox, as Touchdown's own action sets it up, Touchdown v0.7.1 from its release, and the new build.
set -euo pipefail
mkdir -p out
if ! command -v bwrap >/dev/null; then
    sudo apt-get update -qq && sudo apt-get install -y -qq bubblewrap >/dev/null
fi
if ! bwrap --ro-bind / / --unshare-pid --unshare-net true 2>/dev/null; then
    printf 'abi <abi/4.0>,\ninclude <tunables/global>\nprofile touchdown-bwrap /usr/bin/bwrap flags=(unconfined) {\n  userns,\n}\n' > "$RUNNER_TEMP/bwrap"
    sudo apparmor_parser -r "$RUNNER_TEMP/bwrap"
fi
bwrap --ro-bind / / --unshare-pid --unshare-net true
mkdir -p "$HOME/td"
curl -sSfL https://github.com/deepvariance/touchdown/releases/download/v0.7.1/touchdown-linux-x64.tar.gz -o "$RUNNER_TEMP/td.tar.gz"
echo "fd880e58c78953400cd56b6d05bebfb9bc35c2308f88a190e67930af447121d0  $RUNNER_TEMP/td.tar.gz" | sha256sum -c
tar -xzf "$RUNNER_TEMP/td.tar.gz" -C "$HOME/td"
find "$HOME/td" -name touchdown -type f -exec "{}" --version \;
mkdir -p "$HOME/td-new"
install -m 755 new/touchdown "$HOME/td-new/touchdown"
sha256sum "$HOME/td-new/touchdown"
"$HOME/td-new/touchdown" --version
if [ -f new/last ]; then install -m 755 new/last "$HOME/td-new/last"; fi

if [ -f new/v8 ]; then install -m 755 new/v8 "$HOME/td-new/v8"; fi
