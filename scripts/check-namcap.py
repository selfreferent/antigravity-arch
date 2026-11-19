# SPDX-License-Identifier: 0BSD
"""Compare machine-readable namcap diagnostics against reviewed findings."""
import ast
import json
from pathlib import Path
import re


def findings(log):
    approved = json.loads(Path("tests/namcap-reviewed.json").read_text())
    unknown = set()
    for line in log.splitlines():
        if not line.strip() or re.fullmatch(r".* I: .*", line):
            continue
        match = re.fullmatch(r".* ([EW]): (.*)", line)
        if not match:
            raise ValueError(f"unparseable namcap output: {line}")
        severity, diagnostic = match.groups()
        diagnostic = re.sub(r"\[[^\]]*\]", lambda m: repr(sorted(ast.literal_eval(m[0]))), diagnostic)
        if diagnostic.startswith("unused-sodepend "):
            rule, library, caller = diagnostic.split(" ", 2)
            diagnostic = f"{rule} {Path(library).name} {caller}"
        key = f"{severity}: {diagnostic}"
        if key not in approved:
            unknown.add(key)
    return sorted(unknown)
