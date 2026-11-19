#!/usr/bin/env bash
# SPDX-License-Identifier: 0BSD
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ${1:-} != "" && ${1:-} != --full ]]; then
    echo 'usage: scripts/validate.sh [--full [--workflow]]' >&2
    exit 2
fi
export LC_ALL=C
python3 -m unittest discover -s tests
for script in PKGBUILD antigravity scripts/*.sh; do bash -n "$script"; done
desktop-file-validate antigravity.desktop
makepkg --printsrcinfo | diff -u .SRCINFO -
git diff --check
if [[ ${1:-} == --full ]]; then
    python3 scripts/validate-package.py "${@:2}"
fi
