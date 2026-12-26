"""End-to-end synchronization with manually configured embedded references."""

import subprocess

import pytest

from semver_forge.check import inspect_project
from semver_forge.cli import main
from semver_forge.config_scopes import config_get

HEADER = """{ type = "text-pattern", file = "sample.1", pattern = '"sample {version}"' }"""
CLOSING = '{ type = "text-pattern", file = "sample.1", pattern = "as of sample {version}." }'


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PREFIX", str(tmp_path))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    root = tmp_path / "project"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    (root / "VERSION").write_text("1.2.3\n", encoding="utf-8")
    (root / "sample.1").write_text(
        '.TH SAMPLE 1 "sample 1.2.3"\nCurrent as of sample 1.0.0.\n', encoding="utf-8"
    )
    return root


def discover(root, *extra):
    return main(["--project", str(root), "sync", "--discover", "--yes", *extra])


def test_single_line_merge_keeps_both_patterns_and_drops_only_duplicates(project):
    config = project / ".semver-forge.toml"
    config.write_text(f"[sync]\ntargets = [{HEADER}, {CLOSING}, {CLOSING}]\n", encoding="utf-8")
    (project / "package.json").write_text('{"version":"1.1.0"}\n', encoding="utf-8")

    entries = inspect_project(project)["synchronization"]
    assert [item["status"] for item in entries] == ["matching", "matching", "drift"]
    assert [item["pattern"] for item in entries[1:]] == [
        '"sample {version}"',
        "as of sample {version}.",
    ]
    assert discover(project) == 0
    targets = config_get(project, "sync.targets")["value"]
    assert [item["file"] for item in targets] == ["sample.1", "sample.1", "package.json"]
    assert (project / "sample.1").read_text().endswith("as of sample 1.2.3.\n")
    before = config.read_bytes()
    assert discover(project) == 0
    assert config.read_bytes() == before


def test_default_field_and_path_aliases_match_discovery(project):
    config = project / ".semver-forge.toml"
    initial = '[sync]\ntargets = [{ type = "json", file = "./package.json" }]\n'
    config.write_text(initial, encoding="utf-8")
    (project / "package.json").write_text('{"version":"1.1.0"}\n', encoding="utf-8")
    assert inspect_project(project)["discovery"]["unconfigured"] == []
    assert discover(project) == 0
    assert config.read_text() == initial
