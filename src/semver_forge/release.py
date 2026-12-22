"""Version planning and release-boundary discovery for SemVer Forge."""

from pathlib import Path

from .conventional_commits import classify
from .errors import ReleaseFailure
from .semver import Version
from .vcs import backend_for


def resolve_changelog_path(root, notes_file):
    """Return a changelog path confined to the project root."""
    project_root = Path(root).resolve()
    configured = Path(notes_file)
    if configured.is_absolute():
        raise ReleaseFailure("release.notes_file must be a relative path inside the project")
    destination = (project_root / configured).resolve()
    try:
        destination.relative_to(project_root)
    except ValueError as exc:
        raise ReleaseFailure(
            "release.notes_file must resolve to a path inside the project root"
        ) from exc
    return destination


def latest_release(root, cfg):
    backend = backend_for(root)
    prefix = cfg["git"].get("tag_prefix", "v")
    found = []
    for tag in backend.tags(root):
        value = tag[len(prefix) :] if prefix and tag.startswith(prefix) else tag
        try:
            v = Version.parse(value)
        except ValueError:
            continue
        found.append((v, tag))
    if not found:
        return None, None
    found.sort(key=lambda x: x[0].precedence_key())
    # Ambiguous tags at the same precedence but distinct names are unsafe.
    top = found[-1][0]
    names = [tag for v, tag in found if v.compare(top) == 0]
    if len(names) > 1:
        raise ReleaseFailure(f"ambiguous tags for version {top}: {', '.join(names)}")
    tag = names[0]
    return top, tag


def plan(root, cfg, override=None, prerelease=None):
    current = Version.parse(
        __import__("semver_forge.version_sources", fromlist=["read_version"]).read_version(
            root, cfg["version"]["source"]
        )
    )
    previous, tag = latest_release(root, cfg)
    baseline = cfg["git"].get("baseline") or tag
    commits = backend_for(root).commits(root, baseline)
    rules = dict(cfg.get("commits", {}))
    rules["unknown"] = cfg["git"].get("unknown_commit", rules.get("unknown", "ignore"))
    impacts = [classify(c["message"], rules) for c in commits]
    rank = {"patch": 1, "minor": 2, "major": 3}
    impact = max((x for x in impacts if x in rank), key=lambda x: rank[x], default=None)
    if override in rank:
        nextv = current.bump(override)
    elif override:
        nextv = Version.parse(override)
        if nextv.compare(current) <= 0:
            raise ReleaseFailure(
                f"explicit release version {nextv} must be greater than current version {current}"
            )
    elif prerelease:
        base = current.bump(impact or "patch") if not current.prerelease else current
        nextv = base.prerelease_next(prerelease)
    elif impact:
        nextv = current.bump(impact)
    else:
        nextv = current
    return {
        "current": current,
        "previous": previous,
        "tag": tag,
        "commits": commits,
        "impact": impact,
        "next": nextv,
        "rules": rules,
    }
