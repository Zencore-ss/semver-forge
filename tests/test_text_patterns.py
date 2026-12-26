"""Check embedded version extraction and rendering against complete file contents."""

import pytest

from semver_forge.errors import ConfigError
from semver_forge.version_sources import read_version, render_version


@pytest.mark.parametrize(
    "version", ["1.2.3", "1.2.3-rc.1", "1.2.3+build.5", "1.2.3-pre-x.2+build.7"]
)
@pytest.mark.parametrize(
    ("name", "template", "pattern"),
    [
        ("sample.1", "Current as of sample {}.\n", "sample {version}"),
        ("sample.1", "Current as of sample {}.\n", "as of sample {version}."),
        ("guide.md", "See (sample {}), then sample {}!\n", "sample {version}"),
        ("guide.md", "Get sample-{}.tar.gz\n", "sample-{version}.tar.gz"),
        ("app.toml", 'value = "sample {}" # keep\n', 'value = "sample {version}"'),
        ("app.py", "RELEASE = 'sample {}'\n", "sample {version}"),
    ],
)
def test_embedded_versions_preserve_surroundings(tmp_path, version, name, template, pattern):
    path = tmp_path / name
    source = {"type": "text-pattern", "file": name, "pattern": pattern}
    path.write_text(template.format(version, version), encoding="utf-8")
    assert read_version(tmp_path, source) == version
    updated = render_version(tmp_path, source, "2.1.0-rc.2+build.8")
    assert updated == template.format("2.1.0-rc.2+build.8", "2.1.0-rc.2+build.8")
    path.write_text(updated, encoding="utf-8")
    assert read_version(tmp_path, source) == "2.1.0-rc.2+build.8"
    assert render_version(tmp_path, source, "2.1.0-rc.2+build.8") == updated


@pytest.mark.parametrize("bad", ["1.2.3-rc..1", "1.2.3-01", "1.2.3+build..7", "1.2.3+", "1.2.3.4"])
def test_malformed_version_cannot_match_a_shorter_prefix(tmp_path, bad):
    path = tmp_path / "sample.1"
    path.write_text(f"sample {bad}.\n")
    source = {"type": "text-pattern", "file": path.name, "pattern": "sample {version}"}
    with pytest.raises(ConfigError):
        render_version(tmp_path, source, "2.0.0")
