# SPDX-License-Identifier: 0BSD
"""Regression tests for compressed package validation."""

import importlib.util
import io
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent

spec = importlib.util.spec_from_file_location(
    "validate_package",
    ROOT / "scripts/validate-package.py",
)
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)


@unittest.skipUnless(shutil.which("zstd"), "zstd required")
class PackageValidationTests(unittest.TestCase):

    def test_trailing_tar_padding(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            expected = root / "expected"
            payload = expected / validator.upstream.ARCHIVE_ROOT
            payload.mkdir(parents=True)

            (payload / "example").write_bytes(b"vendor payload")
            (payload / "example").chmod(0o644)
            (expected / "icon.png").write_bytes(b"test icon")

            files = {
                ".BUILDINFO": (b"build metadata", 0o644),
                ".MTREE": (b"mtree metadata", 0o644),
                ".PKGINFO": (b"package metadata", 0o644),
                "usr/lib/antigravity/example": (
                    b"vendor payload", 0o644
                ),
                "usr/bin/antigravity": (
                    (ROOT / "antigravity").read_bytes(), 0o755
                ),
                "usr/share/applications/antigravity.desktop": (
                    (ROOT / "antigravity.desktop").read_bytes(), 0o644
                ),
                "usr/share/icons/hicolor/512x512/apps/antigravity.png": (
                    b"test icon", 0o644
                ),
            }

            raw = root / "package.tar"
            with tarfile.open(raw, "w") as archive:
                for name, (data, mode) in files.items():
                    member = tarfile.TarInfo(name)
                    member.size = len(data)
                    member.mode = mode
                    member.uid = member.gid = 0
                    archive.addfile(member, io.BytesIO(data))

            # Force the decompressor to continue writing after
            # tarfile encounters the end-of-archive marker.
            with raw.open("ab") as stream:
                stream.write(b"\0" * (8 * 1024 * 1024))

            package = root / "package.pkg.tar.zst"
            subprocess.run(
                ["zstd", "-q", "-f", str(raw), "-o", str(package)],
                check=True,
            )

            previous = Path.cwd()
            try:
                os.chdir(ROOT)
                validator.compare(package, expected)

                # A nonzero decompressor exit must still be rejected.
                with patch.object(
                    validator.subprocess,
                    "Popen",
                    wraps=subprocess.Popen,
                ) as popen:
                    with package.open("r+b") as stream:
                        stream.truncate(package.stat().st_size - 4)

                    with self.assertRaises(
                        (subprocess.CalledProcessError, tarfile.TarError)
                    ):
                        validator.compare(package, expected)

                    self.assertTrue(popen.called)
            finally:
                os.chdir(previous)


if __name__ == "__main__":
    unittest.main()
