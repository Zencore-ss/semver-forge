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


@pytest.mark.parametrize("trailing", ["", ","])
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_multiline_discovery_preserves_comments_and_adds_new_target(project, trailing, newline):
    config = project / ".semver-forge.toml"
    first = HEADER.replace("sample {version}", "sample [#] {version}")
    doc = project / "sample.1"
    doc.write_text(doc.read_text().replace("sample 1.2.3", "sample [#] 1.2.3"))
    before = (
        '# original\n[project]\nname = "Demo"\n[sync]  # local\n'
        "targets  = [ # ignored ]\n"
        f"  {first}, # header\n"
        f"  {CLOSING}{trailing} # footer ]\n"
        "  # keep me\n"
        '] # end ]\ndiscovery_keys = []\n\n[git]\ntag_prefix = "release-"'
    )
    config.write_bytes(before.replace("\n", newline).encode())
    (project / "version.txt").write_text("1.0.0\n")
    assert discover(project) == 0
    expected = before.replace(f"{CLOSING}{trailing} #", f"{CLOSING}, #").replace(
        "] # end", '  { type = "text", file = "version.txt" },\n] # end'
    )
    assert config.read_bytes() == expected.replace("\n", newline).encode()
    assert (project / "version.txt").read_text() == "1.2.3\n"
    assert len(config_get(project, "sync.targets")["value"]) == 3
    assert discover(project) == 0
    assert config.read_bytes() == expected.replace("\n", newline).encode()


def test_manual_multiline_config_set_and_unset(project):
    from semver_forge.config_scopes import config_write

    config = project / ".semver-forge.toml"
    config.write_text(
        f"[sync]\ntargets = [\n  {HEADER},\n  {CLOSING},\n]\n[git]\ntag_prefix = 'v'\n"
    )
    config_write(project, "project", "sync.targets", f"[{CLOSING}, {CLOSING}]")
    assert config_get(project, "sync.targets")["value"] == [
        {"type": "text-pattern", "file": "sample.1", "pattern": "as of sample {version}."}
    ]
    config_write(project, "project", "sync.targets", None, unset=True)
    assert config.read_text() == "[sync]\n[git]\ntag_prefix = 'v'\n"


def test_discovery_does_not_rewrite_multiline_config_if_nothing_new(project):
    config = project / ".semver-forge.toml"
    config.write_text(f"[sync]\ntargets = [\n  {HEADER},\n  {CLOSING},\n]\n")
    before = config.stat().st_mtime_ns
    assert discover(project) == 0
    assert config.stat().st_mtime_ns == before
    assert (project / "sample.1").read_text().endswith("as of sample 1.2.3.\n")


@pytest.mark.parametrize(
    "settings", ["[sync]", "[sync]\ntargets = [\n  # add here\n]", "[sync]\ntargets = [] # keep"]
)
def test_discovery_handles_absent_and_empty_arrays(project, settings):
    config = project / ".semver-forge.toml"
    config.write_text(settings)
    (project / "version.txt").write_text("0.1.0\n")
    assert discover(project) == 0
    assert config_get(project, "sync.targets")["value"] == [{"type": "text", "file": "version.txt"}]
    assert all(
        line.strip() in config.read_text()
        for line in settings.splitlines()
        if line.strip().startswith("#")
    )


@pytest.mark.parametrize("failure", ["bad-version", "missing", "invalid-pattern"])
def test_discovery_does_not_save_targets_on_validation_failure(project, failure):
    config = project / ".semver-forge.toml"
    config.write_text(f"[sync]\ntargets = [{HEADER}, {CLOSING}]\n")
    extra = []
    doc = project / "sample.1"
    if failure == "missing":
        doc.unlink()
    elif failure == "bad-version":
        extra = ["--version", "bogus"]
    else:
        doc.write_text("no matching references\n")
    (project / "version.txt").write_text("1.0.0\n")
    original = {p: p.read_bytes() for p in project.iterdir() if p.is_file()}
    assert discover(project, *extra) == 3
    assert {p: p.read_bytes() for p in project.iterdir() if p.is_file()} == original


@pytest.mark.parametrize("failed_file", ["version.txt", ".semver-forge.toml"])
def test_discovery_rolls_back_file_bytes_and_modes(project, monkeypatch, failed_file):
    import os

    config = project / ".semver-forge.toml"
    config.write_bytes(f"[sync]\r\ntargets = [{HEADER}, {CLOSING}]\r\n".encode())
    (project / "version.txt").write_bytes(b"1.0.0\r\n")
    (project / "sample.1").chmod(0o754)

    def snapshot():
        return {p: (p.read_bytes(), p.stat().st_mode) for p in project.iterdir() if p.is_file()}

    replace = os.replace
    written = []

    def interrupt(source, destination):
        if destination == project / failed_file:
            raise OSError("simulated atomic replacement failure")
        if destination in before:
            written.append(destination.name)
        replace(source, destination)

    before = snapshot()
    monkeypatch.setattr(os, "replace", interrupt)
    assert discover(project, "--version", "2.0.0") == 2
    assert "sample.1" in written
    assert config.name not in written
    assert snapshot() == before
