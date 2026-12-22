import subprocess
import tempfile
import unittest
from pathlib import Path

from semver_forge.errors import ReleaseFailure
from semver_forge.release import plan, resolve_changelog_path


class VersionPlanningTests(unittest.TestCase):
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
        with tempfile.TemporaryDirectory() as directory:
            def run(*args):
                return subprocess.run(args, cwd=directory, check=True, capture_output=True)

            run("git", "init", "-q")
            run("git", "config", "user.name", "Test")
            run("git", "config", "user.email", "test@example.invalid")
            (Path(directory) / "VERSION").write_text("1.0.0\n", encoding="utf-8")
            run("git", "add", "VERSION")
            run("git", "commit", "-m", "chore: initial")
            run("git", "tag", "v1.0.0")
            (Path(directory) / "a").write_text("x", encoding="utf-8")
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
            result = plan(Path(directory), cfg)
            self.assertEqual(str(result["next"]), "1.1.0")
