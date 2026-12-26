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


def test_debug_reports_configuration_indices_match_positions_and_status(project, capsys):
    code, text = check(project, capsys, "check", "--debug")
    assert code == 1
    assert "sync.targets[1]" in text
    assert "As of sample {version}." in text
    assert "2:14" in text
    assert "expected 1.2.3+build.2" in text
    assert "observed 1.2.3+build.1" in text
    assert "drift" in text
    code, report = check(project, capsys, "--debug", "--json", "check")
    assert code == report["diagnostics"]["exit_code"] == 1
    assert report["diagnostics"]["status_counts"] == {"matching": 2, "drift": 1}
    source, header, footer = report["synchronization"]
    assert source["origin"] == "version.source"
    assert header["origin"] == "sync.targets[0]"
    assert footer["origin"] == "sync.targets[1]"
    assert footer["matches"] == [{"line": 2, "column": 14, "version": "1.2.3+build.1"}]
    code, verbose = check(project, capsys, "check", "--verbose")
    assert code == 0
    assert "diagnostics:" not in verbose
    assert text != verbose


def test_debug_duplicate_and_unconfigured_files_do_not_create_drift(project, capsys):
    path = project / "sample.1"
    path.write_text(path.read_text().replace("build.1", "build.2"))
    (project / "version.txt").write_text("0.0.1\n")
    config = project / ".semver-forge.toml"
    lines = config.read_text().splitlines(keepends=True)
    lines.insert(-1, lines[-2])
    config.write_text("".join(lines))
    code, report = check(project, capsys, "check", "--json", "--debug")
    assert code == report["diagnostics"]["exit_code"] == 0
    assert report["diagnostics"]["status_counts"] == {"matching": 3}
    assert report["synchronization"][2]["duplicates"] == ["sync.targets[2]"]
    assert report["discovery"]["unconfigured"][0]["file"] == "version.txt"


@pytest.mark.parametrize(
    ("entry", "status"),
    [
        ('{ type = "text", file = "absent" }', "missing"),
        ('{ type = "text-pattern", file = "sample.1", pattern = "no placeholder" }', "invalid"),
        ('{ type = "text", file = "VERSION" }, { type = "json", file = "VERSION" }', "conflicting"),
        ('{ type = "text", file = "../outside" }', "invalid"),
        ('"bad entry"', "invalid"),
    ],
)
def test_debug_errors_take_priority_over_drift(project, capsys, entry, status):
    config = project / ".semver-forge.toml"
    config.write_text(config.read_text().removesuffix("]\n") + f"  {entry},\n]\n")
    code, report = check(project, capsys, "--json", "check", "--debug")
    assert code == report["diagnostics"]["exit_code"] == 3
    assert status in report["diagnostics"]["status_counts"]
    assert "drift" in report["diagnostics"]["status_counts"]
    code, text = check(project, capsys, "--debug", "check")
    assert code == 3
    assert status in text


def test_debug_retains_conflicting_matches_on_one_pattern(project, capsys):
    (project / "sample.1").write_text('"sample 1.2.3"\nAs of sample 1.0.0.\nAs of sample 1.1.0.\n')
    code, report = check(project, capsys, "--json", "check", "--debug")
    assert code == 3
    entry = report["synchronization"][-1]
    assert entry["status"] == "invalid"
    assert "multiple different" in entry["error"]
    assert [m["version"] for m in entry["matches"]] == ["1.0.0", "1.1.0"]


@pytest.mark.parametrize("problem", ["no_source", "invalid_source", "bad_toml"])
def test_debug_reports_unavailable_canonical_version(project, capsys, problem):
    if problem == "no_source":
        (project / "VERSION").unlink()
    elif problem == "invalid_source":
        (project / "VERSION").write_text("v1.0")
    else:
        (project / ".semver-forge.toml").write_text("[sync]\ntargets = [")
    code, report = check(project, capsys, "check", "--debug", "--json")
    assert code == report["diagnostics"]["exit_code"] == 3
    assert report["errors"]
    code, text = check(project, capsys, "check", "--debug")
    assert code == 3
    assert report["canonical"]["status"] in text
    assert check(project, capsys, "--json", "check")[0] == 0


@pytest.mark.parametrize("file", [".semver-forge.toml", "broken.yaml"])
def test_debug_keeps_json_report_for_undecodable_inputs(project, capsys, file):
    config = project / ".semver-forge.toml"
    config.write_text('[sync]\ntargets = [{ type = "yaml", file = "broken.yaml" }]\n')
    (project / file).write_bytes(b"version: \xff\n")
    code, report = check(project, capsys, "--json", "check", "--debug")
    assert code == 3
    assert report["errors"]
    if file == "broken.yaml":
        assert report["synchronization"][-1]["status"] == "invalid"
        assert report["discovery"]["errors"]
    else:
        assert report["canonical"]["status"] == "configuration_error"


def test_debug_reports_unreadable_file_and_keeps_other_targets(project, monkeypatch, capsys):
    from pathlib import Path

    path = project / "blocked.txt"
    path.write_text("1.2.3\n")
    config = project / ".semver-forge.toml"
    config.write_text(
        config.read_text().removesuffix("]\n") + '{type="text",file="blocked.txt"}]\n'
    )
    read = Path.read_text

    def deny_read(self, *args, **kwargs):
        if self == path:
            raise PermissionError("access denied")
        return read(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", deny_read)
    code, report = check(project, capsys, "--json", "check", "--debug")
    assert code == 3
    assert report["diagnostics"]["status_counts"] == {"matching": 2, "drift": 1, "unreadable": 1}
    assert report["synchronization"][-1]["error"] == "access denied"
