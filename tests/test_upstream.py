# SPDX-License-Identifier: 0BSD
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import upstream


class UpstreamTests(unittest.TestCase):
    recipe = "pkgver=2.3.4\npkgrel=3\n_build=200\n_sha256=" + "a" * 64 + "\n"

    @staticmethod
    def link(version="2.3.4", build="200", suffix="linux-x64/Antigravity.tar.gz"):
        return f'<a href="{upstream.CDN}/{version}-{build}/{suffix}">Download</a>'

    def test_selects_only_official_linux_x64_app(self):
        self.assertEqual(upstream.discover(
            self.link() * 2 + self.link(suffix="linux-arm/Antigravity.tar.gz")
            + self.link().replace("storage.googleapis.com", "example.org")),
            ("2.3.4", "200"))

    def test_rejects_ambiguous_or_absent_release(self):
        for page in ("", self.link() + self.link(build="201"), self.link(version="02.3.4")):
            with self.subTest(page=page), self.assertRaises(ValueError):
                upstream.discover(page)

    def test_release_replacement_and_update(self):
        self.assertEqual(upstream.derive(self.recipe, "2.3.4", "200", "a" * 64),
                         (self.recipe, False))
        for version, build, digest, expected_rel, replacement in (
            ("2.3.4", "200", "b" * 64, "4", True),
            ("2.3.4", "201", "a" * 64, "4", True),
            ("2.4.0", "201", "b" * 64, "1", False),
        ):
            with self.subTest(version=version, build=build):
                recipe, result = upstream.derive(self.recipe, version, build, digest)
                self.assertEqual(upstream.recipe_values(recipe),
                                 {"pkgver": version, "pkgrel": expected_rel,
                                  "_build": build, "_sha256": digest})
                self.assertIs(result, replacement)

    def test_rejects_downgrade_invalid_digest_and_injection(self):
        for version, build, digest in (
            ("2.3.3", "200", "b" * 64), ("2.4.0", "201", "NO"), ("2.4.0", "201\nfoo", "a" * 64),
        ):
            with self.subTest(version=version, build=build), self.assertRaises(ValueError):
                upstream.derive(self.recipe, version, build, digest)

    def unpack(self, specs):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with tarfile.open(root / "upstream.tar.gz", "w:gz") as archive:
                entry = tarfile.TarInfo(upstream.ARCHIVE_ROOT)
                entry.type = tarfile.DIRTYPE
                entry.mode = 0o755
                archive.addfile(entry)
                for name, kind, mode, uid in specs:
                    entry = tarfile.TarInfo(name)
                    entry.type = kind
                    entry.mode = mode
                    entry.uid = uid
                    entry.linkname = "/tmp"
                    entry.size = 1 if entry.isfile() else 0
                    archive.addfile(entry, io.BytesIO(b"x") if entry.isfile() else None)
            dest = root / "stage"
            dest.mkdir()
            staged = upstream.unpack(root / "upstream.tar.gz", dest)
            return [p.relative_to(staged).as_posix() for p in staged.rglob("*")]

    def test_accepts_regular_vendor_tree(self):
        vendor = upstream.ARCHIVE_ROOT
        self.assertEqual(self.unpack([(f"{vendor}/app", tarfile.REGTYPE, 0o755, 0)]), ["app"])

    def test_blocks_unsafe_archive_entries(self):
        vendor = upstream.ARCHIVE_ROOT
        standard = (f"{vendor}/app", tarfile.REGTYPE, 0o644, 0)
        for entries in (
            [(f"{vendor}/../escape", tarfile.REGTYPE, 0o644, 0)],
            [("/outside", tarfile.REGTYPE, 0o644, 0)],
            [(f"{vendor}/link", tarfile.SYMTYPE, 0o755, 0)],
            [(f"{vendor}/link", tarfile.LNKTYPE, 0o755, 0)],
            [(f"{vendor}/app", tarfile.REGTYPE, 0o4755, 0)],
            [(f"{vendor}/app", tarfile.REGTYPE, 0o644, 1000)],
            [(f"{vendor}/missing/child", tarfile.REGTYPE, 0o644, 0)],
            [standard, standard],
            [standard, (f"{vendor}/app/child", tarfile.REGTYPE, 0o644, 0)],
        ):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                self.unpack(entries)

    def test_renamed_launcher_reports_review_without_writing_recipe(self):
        def fetch(url, dest, limit):
            dest.write_text(self.link(version="3.0.0") if url == upstream.PAGE else "fixture")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "PKGBUILD").write_text(self.recipe)
            (root / "renamed-app").touch()
            report = root / "report.json"
            with (patch.object(upstream, "ROOT", root),
                  patch.object(upstream, "fetch", fetch),
                  patch.object(upstream, "unpack", return_value=root)):
                upstream.check(update=True, workflow=True, report_path=report)
            result = json.loads(report.read_text())
            self.assertEqual(result["outcome"], "requires_review")
            self.assertEqual(result["findings"], ["archive lacks required file: antigravity-app"])
            self.assertEqual((root / "PKGBUILD").read_text(), self.recipe)

    def test_dependency_drift_requires_review(self):
        names = ("antigravity-app", "chrome-sandbox", "chrome_crashpad_handler",
                 "resources/app.asar", "resources/bin/language_server",
                 "resources/app-update.yml", "LICENSE.electron.txt", "LICENSES.chromium.html")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / upstream.ARCHIVE_ROOT
            for name in names:
                path = app / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            baseline = root / "baseline.json"
            baseline.write_text(json.dumps({"elf_needed": {"antigravity-app": ["libc.so.6"]}}))
            changed = {"elf_needed": {"antigravity-app": ["libc.so.6", "libnew.so.1"]}}
            with patch.object(upstream, "unpack", return_value=app):
                with patch.object(upstream, "inspect_tree", return_value=(changed, b"icon")):
                    with self.assertRaisesRegex(upstream.Review, "elf_needed"):
                        upstream.stage(root / "fixture.tar.gz", "2.33.0", baseline, root)
            self.assertFalse((root / "icon.png").exists())

    def test_integration_matches_reviewed_protocol(self):
        policy = json.loads((upstream.ROOT / "upstream-layout.json").read_text())
        desktop = (upstream.ROOT / "antigravity.desktop").read_text()
        self.assertIn(f"MimeType=x-scheme-handler/{policy['oauth_scheme']};", desktop.splitlines())
        self.assertIn("Exec=/usr/bin/antigravity %U", desktop.splitlines())


if __name__ == "__main__":
    unittest.main()
