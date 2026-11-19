# SPDX-License-Identifier: 0BSD
"""Assert checkout credential availability without printing authentication details."""
import os
import subprocess
import sys

mode = sys.argv[1]
if mode == "absent":
    config = subprocess.run(
        ["git", "config", "--get-regexp", r"^http\..*\.extraheader$"],
        capture_output=True,
    )
    if config.returncode not in (0, 1) or b"AUTHORIZATION:" in config.stdout.upper():
        sys.exit("Checkout exposed unexpected authentication configuration.")
elif mode == "present":
    probe = subprocess.run(
        ["git", "ls-remote", "--exit-code", "origin", "HEAD"],
        env=dict(os.environ, GIT_TERMINAL_PROMPT="0"),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    if probe.returncode:
        sys.exit("The unprivileged publisher cannot use the checkout credentials.")
else:
    sys.exit("Expected credential mode: absent or present.")
