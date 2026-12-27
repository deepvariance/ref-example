#!/bin/bash
# The sandbox, as Touchdown's own action sets it up, and Touchdown v0.7.0 from its release.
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
curl -sSfL https://github.com/deepvariance/touchdown/releases/download/v0.7.0/touchdown-linux-x64.tar.gz -o "$RUNNER_TEMP/td.tar.gz"
echo "e4112d6484708a6cf68b2918e798418cba49b93a4e5bc7bcb26fd19bfb0906bf  $RUNNER_TEMP/td.tar.gz" | sha256sum -c
tar -xzf "$RUNNER_TEMP/td.tar.gz" -C "$HOME/td"
find "$HOME/td" -name touchdown -type f -exec "{}" --version \;
