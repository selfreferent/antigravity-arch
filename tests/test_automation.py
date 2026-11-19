# SPDX-License-Identifier: 0BSD
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import upstream

spec = importlib.util.spec_from_file_location("automation", upstream.ROOT / "scripts/automation.py")
automation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(automation)


class AutomationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.report = {
            "outcome": "candidate", "validation": "validated", "version": "99.1.0",
            "build": "201", "sha256": "b" * 64, "same_version_replacement": False,
            "metadata": {"PKGBUILD": "abc", ".SRCINFO": "def"},
            "base": "a" * 40, "findings": [],
        }

    def results(self, *platforms, findings=()):
        results = []
        for index, platform in enumerate(platforms):
            path = self.root / f"{index}.json"
            path.write_text(json.dumps({"platform": platform, "metadata": self.report["metadata"],
                                        "findings": list(findings)}))
            results.append(path)
        return results

    def test_validation_requires_both_platforms_and_exact_metadata(self):
        for platforms in (("arch",), ("arch", "arch")):
            with self.assertRaises(ValueError):
                automation.summarize(self.report, self.results(*platforms))
        results = self.results("artix", "arch")
        self.report["metadata"] = {}
        with self.assertRaisesRegex(ValueError, "different recipe bytes"):
            automation.summarize(self.report, results)

    def test_namcap_drift_requires_review(self):
        self.report["validation"] = "pending"
        result = automation.summarize(self.report, self.results("arch", "artix", findings=["new warning"]))
        self.assertEqual(result["outcome"], "requires_review")
        self.assertEqual(result["findings"], ["arch: new warning", "artix: new warning"])
        self.assertEqual(result["validation"], "pending")

    def test_review_is_deduplicated_and_closes_on_validation(self):
        self.report.update(outcome="requires_review", findings=["changed layout"])
        with patch.object(automation, "api", side_effect=[[], {"number": 1}]) as api:
            automation.review(self.report)
        body = api.call_args.args[2]["body"]
        issue = {"number": 1, "state": "open", "body": body}
        with patch.object(automation, "api", return_value=[issue]) as api:
            automation.review(self.report)
            self.assertEqual(api.call_count, 1)
            self.report.update(outcome="no_change", validation="validated")
            automation.review(self.report)
            self.assertEqual(api.call_args.args,
                             ("PATCH", "/issues/1", {"state": "closed", "state_reason": "completed"}))

    def git(self, *args):
        return subprocess.check_output(["git", *args], text=True).strip()

    def setup_remote(self):
        remote = self.root / "remote.git"
        repo = self.root / "repo"
        repo.mkdir()
        previous = Path.cwd()
        os.chdir(repo)
        self.addCleanup(os.chdir, previous)
        self.git("init", "-q", "-b", "main")
        self.git("init", "-q", "--bare", str(remote))
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("remote", "add", "origin", str(remote))
        recipe = (upstream.ROOT / "PKGBUILD").read_text()
        upstream.write_recipe(repo, recipe)
        self.git("add", "PKGBUILD", ".SRCINFO")
        self.git("commit", "-qm", "Baseline")
        self.git("push", "-q", "origin", "main")
        self.report["base"] = self.git("rev-parse", "HEAD")
        revised, _ = upstream.derive(recipe, self.report["version"], self.report["build"], self.report["sha256"])
        upstream.write_recipe(repo, revised)
        self.report["metadata"] = automation.digests()
        self.git("restore", "PKGBUILD", ".SRCINFO")

    def test_tampered_handoff_never_pushes(self):
        self.setup_remote()
        self.report["metadata"][".SRCINFO"] = "0" * 64
        with patch.dict(os.environ, DEFAULT_BRANCH="main", GITHUB_REPOSITORY="owner/repo"):
            with patch.object(automation, "api") as api:
                with self.assertRaisesRegex(ValueError, "differs from validated bytes"):
                    automation.publish(self.report)
                api.assert_not_called()
        self.assertEqual(self.git("ls-remote", "origin", f"refs/heads/{automation.BRANCH}"), "")

    def test_stale_default_branch_never_pushes(self):
        self.setup_remote()
        self.git("commit", "--allow-empty", "-qm", "Unrelated change")
        self.git("push", "-q", "origin", "main")
        with patch.dict(os.environ, DEFAULT_BRANCH="main", GITHUB_REPOSITORY="owner/repo"):
            with patch.object(automation, "api") as api:
                with self.assertRaisesRegex(ValueError, "default branch changed"):
                    automation.publish(self.report)
                api.assert_not_called()

    def test_matching_metadata_pushes_only_automation_branch(self):
        self.setup_remote()
        with patch.dict(os.environ, DEFAULT_BRANCH="main", GITHUB_REPOSITORY="owner/repo"):
            with patch.object(automation, "api", side_effect=[[], {"html_url": "https://example.invalid/pr"}]) as api:
                automation.publish(self.report)
                self.assertEqual(api.call_args.args[0:2], ("POST", "/pulls"))
        branches = self.git("ls-remote", "--heads", "origin")
        self.assertIn(self.report["base"] + "\trefs/heads/main", branches)
        self.assertIn("\trefs/heads/" + automation.BRANCH, branches)
        self.assertEqual(set(self.git("diff", "--name-only", self.report["base"]).splitlines()),
                         {"PKGBUILD", ".SRCINFO"})


if __name__ == "__main__":
    unittest.main()
