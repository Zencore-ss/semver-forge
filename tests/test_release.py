import subprocess
import tempfile
import unittest
from pathlib import Path

from semver_forge.errors import ReleaseFailure
from semver_forge.release import plan, release, resolve_changelog_path


class ReleaseTests(unittest.TestCase):
    def test_changelog_paths_cannot_escape_project(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertEqual(resolve_changelog_path(root, "CHANGELOG.md"), root / "CHANGELOG.md")
            for unsafe in ("../outside.md", "/tmp/outside.md"):
                with self.subTest(path=unsafe), self.assertRaises(ReleaseFailure):
                    resolve_changelog_path(root, unsafe)

    def test_changelog_symlink_cannot_escape_project(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            outside = root.parent / "semver-forge-outside-test.md"
            outside.write_text("protected", encoding="utf-8")
            try:
                (root / "CHANGELOG.md").symlink_to(outside)
                with self.assertRaises(ReleaseFailure):
                    resolve_changelog_path(root, "CHANGELOG.md")
            finally:
                outside.unlink(missing_ok=True)

    def test_plan_from_history(self):
        with tempfile.TemporaryDirectory() as d:

            def run(*a):
                return subprocess.run(a, cwd=d, check=True, capture_output=True)

            run("git", "init", "-q")
            run("git", "config", "user.name", "Test")
            run("git", "config", "user.email", "test@example.invalid")
            (Path(d) / "VERSION").write_text("1.0.0\n")
            run("git", "add", "VERSION")
            run("git", "commit", "-m", "chore: initial")
            run("git", "tag", "v1.0.0")
            (Path(d) / "a").write_text("x")
            run("git", "add", "a")
            run("git", "commit", "-m", "feat: new thing")
            cfg = {
                "version": {"source": {"type": "text", "file": "VERSION"}},
                "git": {"tag_prefix": "v", "baseline": None, "unknown_commit": "ignore"},
                "commits": {
                    "breaking_changes": True,
                    "ignored_types": ["docs", "chore"],
                    "types": {"feat": "minor", "fix": "patch"},
                    "unknown": "ignore",
                },
            }
            p = plan(Path(d), cfg)
            self.assertEqual(str(p["next"]), "1.1.0")

    def _release_config(self):
        return {
            "version": {"source": {"type": "text", "file": "VERSION"}},
            "git": {
                "tag_prefix": "v",
                "baseline": None,
                "unknown_commit": "ignore",
                "require_clean": True,
            },
            "commits": {
                "breaking_changes": True,
                "ignored_types": ["docs", "chore"],
                "types": {"feat": "minor", "fix": "patch"},
                "unknown": "ignore",
            },
            "sync": {"targets": []},
            "release": {
                "commit_version": True,
                "annotated_tag": True,
                "notes_file": "CHANGELOG.md",
                "require_confirmation": False,
                "release_when_no_changes": False,
                "test_commands": [],
                "build_commands": [],
                "artifact_paths": [],
            },
        }

    def _prepare_release_project(self, include_feature=True):
        def run(*arguments):
            return subprocess.run(
                arguments, cwd=self.directory, check=True, capture_output=True, text=True
            )

        run("git", "init", "-q")
        run("git", "config", "user.name", "Test")
        run("git", "config", "user.email", "test@example.invalid")
        (Path(self.directory) / "VERSION").write_text("1.0.0\n", encoding="utf-8")
        (Path(self.directory) / "CHANGELOG.md").write_text("# Changelog\n", encoding="utf-8")
        run("git", "add", "-A")
        run("git", "commit", "-m", "chore: initial")
        run("git", "tag", "v1.0.0")
        if include_feature:
            (Path(self.directory) / "a").write_text("x", encoding="utf-8")
            run("git", "add", "a")
            run("git", "commit", "-m", "feat: new thing")

    def test_release_creates_local_release(self):
        with tempfile.TemporaryDirectory() as directory:
            self.directory = directory
            self._prepare_release_project()
            root = Path(directory)
            result = release(root, self._release_config(), yes=True)
            self.assertEqual(result["status"], "created_locally")
            self.assertEqual(result["next"], "1.1.0")
            self.assertEqual(result["tag"], "v1.1.0")
            self.assertEqual(result["impact"], "minor")
            self.assertFalse(result["published"])
            self.assertEqual((root / "VERSION").read_text(encoding="utf-8").strip(), "1.1.0")
            self.assertIn("## [1.1.0]", (root / "CHANGELOG.md").read_text(encoding="utf-8"))
            tags = subprocess.run(
                ["git", "tag"], cwd=root, check=True, capture_output=True, text=True
            ).stdout.split()
            self.assertIn("v1.1.0", tags)
            head = subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True
            ).stdout.strip()
            tagged = subprocess.run(
                ["git", "rev-parse", "v1.1.0^{commit}"],
                cwd=root,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            self.assertEqual(head, tagged)
            status = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=root,
                check=True,
                capture_output=True,
                text=True,
            ).stdout
            self.assertEqual(status, "")

    def test_release_dry_run_changes_nothing(self):
        with tempfile.TemporaryDirectory() as directory:
            self.directory = directory
            self._prepare_release_project()
            root = Path(directory)
            result = release(root, self._release_config(), dry_run=True, yes=True)
            self.assertTrue(result["dry_run"])
            self.assertNotIn("status", result)
            self.assertEqual((root / "VERSION").read_text(encoding="utf-8").strip(), "1.0.0")
            tags = subprocess.run(
                ["git", "tag"], cwd=root, check=True, capture_output=True, text=True
            ).stdout.split()
            self.assertNotIn("v1.1.0", tags)

    def test_release_refuses_without_release_relevant_commits(self):
        with tempfile.TemporaryDirectory() as directory:
            self.directory = directory
            self._prepare_release_project(include_feature=False)

            def run(*arguments):
                return subprocess.run(
                    arguments,
                    cwd=self.directory,
                    check=True,
                    capture_output=True,
                    text=True,
                )

            (Path(self.directory) / "b").write_text("y", encoding="utf-8")
            (Path(self.directory) / "VERSION").write_text("1.0.1\n", encoding="utf-8")
            run("git", "add", "-A")
            run("git", "commit", "-m", "chore: no impact")
            with self.assertRaisesRegex(ReleaseFailure, "no release-relevant commits"):
                release(Path(self.directory), self._release_config(), yes=True)
