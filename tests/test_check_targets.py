"""Read-only diagnostics for projects with several version references."""

import json

import pytest

from semver_forge.cli import main


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PREFIX", str(tmp_path))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    root = tmp_path / "project"
    root.mkdir()
    (root / "VERSION").write_text("1.2.3+build.2\n")
    (root / "sample.1").write_text(
        '.TH SAMPLE 1 "sample 1.2.3+build.2"\nAs of sample 1.2.3+build.1.\n'
    )
    (root / ".semver-forge.toml").write_text(
        '[project]\nname = "sample"\n[sync]\ntargets = [\n'
        '  { type = "text-pattern", file = "sample.1", pattern = \'"sample {version}"\' },\n'
        '  { type = "text-pattern", file = "sample.1", pattern = "As of sample {version}." },\n'
        "]\n"
    )
    return root


def check(root, capsys, *args):
    before = {path: path.read_bytes() for path in root.iterdir() if path.is_file()}
    code = main(["--project", str(root), *args])
    output = capsys.readouterr()
    assert not output.err
    assert {path: path.read_bytes() for path in root.iterdir() if path.is_file()} == before
    return code, json.loads(output.out) if "--json" in args else output.out


def test_check_reports_second_pattern_drift_without_claiming_file_is_current(project, capsys):
    code, text = check(project, capsys, "check")
    assert code == 0
    assert "drift" in text
    assert "As of sample {version}." in text
    assert "\nsample.1\n" not in text

    code, report = check(project, capsys, "--json", "check")
    assert code == 0
    source, header, footer = report["synchronization"]
    assert source["status"] == header["status"] == "matching"
    assert header["pattern"] == '"sample {version}"'
    assert footer["pattern"] == "As of sample {version}."
    assert footer["status"] == "drift"
    assert footer["expected_version"] == "1.2.3+build.2"
    assert footer["actual_version"] == "1.2.3+build.1"
    assert "diagnostics" not in report


def test_bad_target_does_not_hide_other_configured_targets(project, capsys):
    (project / "broken.txt").write_text("1.2.3-01\n")
    (project / ".semver-forge.toml").write_text(
        "[sync]\ntargets = [\n"
        '  { type = "text-pattern", file = "sample.1", pattern = "missing placeholder" },\n'
        '  { type = "text", file = "absent.txt" },\n'
        '  { type = "text", file = "broken.txt" },\n'
        '  { type = "text-pattern", file = "sample.1", pattern = "As of sample {version}." },\n'
        "]\n"
    )
    code, report = check(project, capsys, "check", "--json")
    assert code == 0
    canonical, invalid, missing, bad_value, drift = report["synchronization"]
    assert canonical["status"] == "matching"
    assert invalid["status"] == "invalid"
    assert "{version}" in invalid["error"]
    assert missing["status"] == "missing"
    assert missing["actual_version"] is None
    assert bad_value["status"] == "invalid"
    assert bad_value["actual_version"] == "1.2.3-01"
    assert drift["status"] == "drift"
    assert all(row["expected_version"] == "1.2.3+build.2" for row in report["synchronization"])
