# SPDX-License-Identifier: 0BSD
"""Validate the vendor archive and discover updates from Google's download page."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from html.parser import HTMLParser
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parent
PAGE = "https://antigravity.google/download/?platform=linux"
CDN = "https://storage.googleapis.com/antigravity-public/antigravity-hub"
VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
BUILD = r"[1-9][0-9]{0,19}"
URL = re.compile(rf"{re.escape(CDN)}/({VERSION})-({BUILD})/linux-x64/Antigravity\.tar\.gz")
ARCHIVE_ROOT = "Antigravity-x64"
LIMIT = 2 * 1024**3


class Review(ValueError):
    """Well-formed upstream change requiring maintainer review."""


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.releases = set()

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            for key, value in attrs:
                if key == "href" and value and (match := URL.fullmatch(value)):
                    self.releases.add(match.groups())


def discover(html):
    links = Links()
    links.feed(html)
    if len(links.releases) != 1:
        raise ValueError("expected exactly one official Linux x64 app release")
    return next(iter(links.releases))


def fetch(url, dest, limit):
    subprocess.run(
        ["curl", "--disable", "--fail", "--location", "--max-redirs", "5",
         "--silent", "--show-error", "--proto", "=https", "--proto-redir", "=https",
         "--connect-timeout", "15", "--max-time", "180",
         "--max-filesize", str(limit), "--output", dest, url],
        check=True,
    )


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def asar_files(path, *paths):
    """Read selected packed files without extracting a vendor-controlled path."""
    with path.open("rb") as stream:
        magic, header, payload, length = struct.unpack("<4I", stream.read(16))
        if (magic != 4 or header != payload + 4 or not 0 < length <= 8 * 1024**2
                or payload != 4 + (length + 3) // 4 * 4):
            raise ValueError("invalid ASAR header")
        index = json.loads(stream.read(length))
        result = {}
        for name in paths:
            entry = index
            for part in name.split("/"):
                if part not in entry["files"]:
                    raise Review(f"ASAR lacks required file: {name}")
                entry = entry["files"][part]
            size, offset = entry["size"], int(entry["offset"])
            start = 8 + header + offset
            if not 0 < size <= 16 * 1024**2 or offset < 0 or start + size > path.stat().st_size:
                raise ValueError(f"invalid ASAR entry range: {name}")
            stream.seek(start)
            data = stream.read(size)
            if hashlib.sha256(data).hexdigest() != entry["integrity"]["hash"]:
                raise ValueError(f"ASAR integrity failure: {name}")
            result[name] = data
        return result


def unpack(archive, dest):
    members = {}
    total = 0
    with tarfile.open(archive, "r|gz") as tar:
        for member in tar:
            parts = member.name.split("/")
            if (parts[0] != ARCHIVE_ROOT or any(p in {"", ".", ".."} for p in parts)
                    or any(ord(c) < 32 or ord(c) == 127 for c in member.name)
                    or member.name in members or member.uid != 0 or member.gid != 0
                    or member.issparse() or member.size < 0
                    or not (member.isdir() and member.mode == 0o755 and member.size == 0
                            or member.isfile() and member.mode in {0o644, 0o755})):
                raise ValueError(f"unsafe archive member: {member.name!r}")
            if len(parts) > 1 and members.get("/".join(parts[:-1])) != "directory":
                raise ValueError(f"archive member lacks an explicit directory parent: {member.name!r}")
            total += member.size
            if len(members) >= 30000 or total > LIMIT:
                raise ValueError("archive exceeds extraction limits")
            target = dest.joinpath(*parts)
            if member.isdir():
                target.mkdir(mode=0o755)
                members[member.name] = "directory"
            else:
                with tar.extractfile(member) as content, target.open("xb") as output:
                    shutil.copyfileobj(content, output, 1024**2)
                target.chmod(member.mode)
                members[member.name] = "file"
    if members.get(ARCHIVE_ROOT) != "directory":
        raise ValueError("archive lacks the application root")
    return dest / ARCHIVE_ROOT


def inspect_tree(root, version):
    files = asar_files(root / "resources/app.asar", "package.json", "icon.png", "dist/main.js",
                       "dist/remote/signInReturn.js")
    metadata = json.loads(files["package.json"])
    if metadata["version"] != version or metadata["name"] != "antigravity":
        raise ValueError("archive application identity/version differs from release metadata")
    icon = files["icon.png"]
    if icon[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">II", icon[16:24]) != (512, 512):
        raise Review("vendor desktop icon is no longer a 512 × 512 PNG")
    elf = {}
    symbol_versions = set()
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        with path.open("rb") as file:
            if file.read(4) != b"\x7fELF":
                continue
        output = subprocess.check_output(["readelf", "-W", "-h", "-d", "--version-info", path], text=True,
                                         env={**os.environ, "LC_ALL": "C"})
        if not re.search(r"^\s*Machine:\s+Advanced Micro Devices X86-64\s*$", output, re.M):
            raise Review(f"unexpected ELF architecture: {path.relative_to(root)}")
        elf[str(path.relative_to(root))] = sorted(set(re.findall(r"\(NEEDED\).*?\[([^\]]+)\]", output)))
        # Version definitions describe what this ELF provides. Only the
        # version-needs section describes dependencies on other libraries.
        requirements = output.partition("Version needs section ")[2]
        symbol_versions.update(re.findall(r"\bName: (\S+)\s+Flags:", requirements))
    main = files["dist/main.js"]
    protocol = re.search(rb"function protocolSchemeFor\(appName\) \{[^}]+\}",
                         files["dist/remote/signInReturn.js"])
    binding = b"(0, signInReturn_1.protocolSchemeFor)(electron_1.app.getName())"
    if not protocol or binding not in main:
        raise Review("could not verify vendor OAuth scheme declaration")
    scheme = re.sub(r"[^a-z0-9]+", "-", metadata["productName"].lower()).strip("-")
    facts = {
        "root_entries": sorted(path.name for path in root.iterdir()),
        "resources_entries": sorted(path.name for path in (root / "resources").iterdir()),
        "elf_needed": elf,
        "elf_symbol_versions": sorted(symbol_versions),
        "oauth_scheme": scheme,
        "oauth_scheme_function": protocol.group().decode(),
        "updater_configuration": (root / "resources/app-update.yml").read_text(),
    }
    return facts, icon


def stage(archive, version, baseline, dest):
    root = unpack(archive, dest)
    for name in (
        "antigravity-app", "chrome-sandbox", "chrome_crashpad_handler",
        "resources/app.asar", "resources/bin/language_server",
        "resources/app-update.yml", "LICENSE.electron.txt", "LICENSES.chromium.html",
    ):
        if not (root / name).is_file():
            raise Review(f"archive lacks required file: {name}")
    facts, icon = inspect_tree(root, version)
    expected = json.loads(baseline.read_text())
    changes = [field for field in facts if facts[field] != expected[field]]
    if changes:
        raise Review("upstream integration or dependencies changed: " + ", ".join(changes))
    (dest / "icon.png").write_bytes(icon)


FIELD_PATTERNS = {
    "pkgver": VERSION, "pkgrel": r"[1-9][0-9]*", "_build": BUILD, "_sha256": r"[0-9a-f]{64}",
}


def recipe_values(recipe):
    return {key: recipe_field(recipe, key) for key in FIELD_PATTERNS}


def recipe_field(recipe, key):
    matches = re.findall(rf"^{key}=({FIELD_PATTERNS[key]})$", recipe, re.M)
    if len(matches) != 1:
        raise ValueError(f"invalid recipe field: {key}")
    return matches[0]


def derive(recipe, version, build, digest):
    previous = recipe_values(recipe)
    new = dict(zip(("pkgver", "_build", "_sha256"), (version, build, digest)))
    for key, value in new.items():
        if not isinstance(value, str) or not re.fullmatch(FIELD_PATTERNS[key], value):
            raise ValueError(f"invalid release field: {key}")
    order = subprocess.check_output(["vercmp", version, previous["pkgver"]], text=True).strip()
    if order == "-1":
        raise ValueError("Google returned an older version")
    if all(previous[k] == v for k, v in new.items()):
        return recipe, False
    new["pkgrel"] = "1" if order == "1" else str(int(previous["pkgrel"]) + 1)
    for key, value in new.items():
        recipe = re.sub(rf"^{key}=.*$", f"{key}={value}", recipe, flags=re.M)
    return recipe, order == "0"


def write_recipe(directory, recipe):
    # Generate both outputs in isolation before changing the checkout.
    with tempfile.TemporaryDirectory() as tmp:
        staged = Path(tmp) / "PKGBUILD"
        staged.write_text(recipe)
        srcinfo = subprocess.check_output(["makepkg", "--printsrcinfo"], cwd=tmp)
    # Keep individual files atomic if the updater is interrupted.
    for name, content in (("PKGBUILD", recipe.encode()), (".SRCINFO", srcinfo)):
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as output:
            temporary = Path(output.name)
            try:
                output.write(content)
                output.flush()
                temporary.chmod(0o644)
                temporary.replace(directory / name)
            finally:
                temporary.unlink(missing_ok=True)


def check(update, workflow, report_path):
    recipe = (ROOT / "PKGBUILD").read_text()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        page = work / "download"
        fetch(PAGE, page, 4 * 1024**2)
        version, build = discover(page.read_text())
        archive = work / "Antigravity.tar.gz"
        fetch(f"{CDN}/{version}-{build}/linux-x64/Antigravity.tar.gz", archive, LIMIT)
        digest = sha256(archive)
        revised, replacement = derive(recipe, version, build, digest)
        report = {"outcome": "candidate" if revised != recipe else "no_change",
                  "version": version, "build": build, "sha256": digest,
                  "same_version_replacement": replacement, "findings": []}
        try:
            stage(archive, version, ROOT / "upstream-layout.json", work)
        except Review as error:
            if not workflow:
                raise
            report.update(outcome="requires_review", findings=[str(error)])
        else:
            if update and revised != recipe:
                write_recipe(ROOT, revised)
    if report_path:
        report_path.write_text(json.dumps(report, indent=2) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("check", "update"):
        cli = commands.add_parser(command)
        cli.add_argument("--json", action="store_true")
        cli.add_argument("--workflow-report", type=Path)
    cli = commands.add_parser("stage")
    cli.add_argument("archive", type=Path)
    cli.add_argument("version")
    cli.add_argument("baseline", type=Path)
    cli.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "stage":
            stage(args.archive, args.version, args.baseline, args.destination)
            return 0
        report = check(args.command == "update", bool(args.workflow_report), args.workflow_report)
        print(json.dumps(report) if args.json else f"{report['version']} {report['outcome']}")
        return 10 if args.command == "check" and report["outcome"] == "candidate" else 0
    except (ValueError, OSError, subprocess.CalledProcessError, tarfile.TarError,
            KeyError, TypeError, struct.error) as error:
        if getattr(args, "json", False):
            print(json.dumps({"outcome": "error", "error": str(error)}))
        else:
            print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
