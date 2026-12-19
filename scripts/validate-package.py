# SPDX-License-Identifier: 0BSD
"""Build, compare, lint and optionally install a pacman package in CI."""
import argparse
import hashlib
from importlib import import_module
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import upstream


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def tree(path):
    return {str(f.relative_to(path)): (upstream.sha256(f), f.stat().st_mode & 0o777)
            for f in path.rglob("*") if f.is_file()}


def compare(package, expected):
    actual = {}
    prefix = "usr/lib/antigravity/"
    allowed = {".BUILDINFO", ".MTREE", ".PKGINFO", "usr/bin/antigravity",
               "usr/share/applications/antigravity.desktop",
               "usr/share/icons/hicolor/512x512/apps/antigravity.png"}
    decompressor = subprocess.Popen(["zstd", "-dc", package], stdout=subprocess.PIPE)
    with decompressor, tarfile.open(fileobj=decompressor.stdout, mode="r|") as archive:
        for member in archive:
            if member.isdir():
                if member.mode != 0o755 or member.uid != 0 or member.gid != 0:
                    raise ValueError(f"unexpected package directory attributes: {member.name}")
                continue
            if (not member.isfile() or member.uid != 0 or member.gid != 0
                    or member.mode not in (0o644, 0o755) or member.name in actual):
                raise ValueError(f"unexpected package member: {member.name}")
            with archive.extractfile(member) as file:
                actual[member.name] = (hashlib.file_digest(file, "sha256").hexdigest(), member.mode)
        # tarfile stops at the TAR end marker, potentially before
        # zstd has finished writing trailing archive padding.
        # Drain the remaining stream before closing the pipe.
        while decompressor.stdout.read(1024 * 1024):
            pass
    if decompressor.returncode:
        raise subprocess.CalledProcessError(decompressor.returncode, decompressor.args)
    payload = {name.removeprefix(prefix): details for name, details in actual.items()
               if name.startswith(prefix)}
    if payload != tree(expected / upstream.ARCHIVE_ROOT) or set(actual) - {
            prefix + name for name in payload} != allowed:
        raise ValueError("package contents differ from the checked vendor archive")
    for path, source, mode in (
        ("usr/bin/antigravity", Path("antigravity"), 0o755),
        ("usr/share/applications/antigravity.desktop", Path("antigravity.desktop"), 0o644),
        ("usr/share/icons/hicolor/512x512/apps/antigravity.png", expected / "icon.png", 0o644),
    ):
        if actual[path] != (upstream.sha256(source), mode):
            raise ValueError(f"unexpected installed integration file: {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workflow", type=Path, help="write reviewed findings as JSON")
    parser.add_argument("--package-path", type=Path, help="write the built package path")
    args = parser.parse_args()
    cache = Path(".cache").resolve()
    cache.mkdir(exist_ok=True)
    env = dict(os.environ, SRCDEST=str(cache), LC_ALL="C", PKGEXT=".pkg.tar.zst")
    run("makepkg", "--verifysource", "--force", env=env)
    run("makepkg", "--force", "--cleanbuild", env=env)
    package = Path(run("makepkg", "--packagelist", env=env, capture_output=True, text=True).stdout.strip())
    fields = upstream.recipe_values(Path("PKGBUILD").read_text())
    source = cache / f"Antigravity-{fields['pkgver']}-{fields['_build']}-linux-x64.tar.gz"
    with tempfile.TemporaryDirectory() as tmp:
        expected = Path(tmp)
        upstream.stage(source, fields["pkgver"], Path("upstream-layout.json"), expected)
        compare(package, expected)
    print("Package payload and desktop integration verified.")
    log = run("namcap", "-m", "PKGBUILD", package, capture_output=True, text=True)
    if log.stderr:
        raise ValueError(log.stderr)
    print(log.stdout, end="")
    policy = import_module("check-namcap")
    findings = policy.findings(log.stdout)
    if args.workflow:
        args.workflow.write_text(json.dumps(findings) + "\n")
    elif findings:
        raise ValueError(f"unreviewed namcap diagnostics: {findings}")
    if args.package_path:
        args.package_path.write_text(str(package) + "\n")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"error: {error}")
