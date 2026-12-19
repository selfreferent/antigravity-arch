#!/usr/bin/env bash
# SPDX-License-Identifier: 0BSD
# Run as root only inside a disposable validation container.
set -euo pipefail
package=$(<"$1")
pacman -U --noconfirm -- "$package"
pacman -Qkk antigravity-official-bin
test -x /usr/bin/antigravity
test ! -u /usr/lib/antigravity/chrome-sandbox
desktop-file-validate /usr/share/applications/antigravity.desktop
grep -Fx 'MimeType=x-scheme-handler/antigravity;' /usr/share/applications/antigravity.desktop
if ! output=$(ldd /usr/lib/antigravity/antigravity-app) || grep -F 'not found' <<< "$output"; then
    echo 'Installed ELF dependencies could not be resolved' >&2
    exit 1
fi
pacman -R --noconfirm antigravity-official-bin
test ! -e /usr/bin/antigravity
