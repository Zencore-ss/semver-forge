from __future__ import annotations

import os
import tempfile

from .config_scopes import _atomic_write
from .errors import ConfigError
from .semver import SemVerError, Version
from .version_sources import _path, read_version, render_version, unique_targets


def sync(root, cfg, version, dry_run=False, *, config_update=None):
    try:
        version = str(Version.parse(str(version)))
    except SemVerError as exc:
        raise ConfigError(f"invalid target version {version!r}: {exc}") from exc

    targets = [cfg["version"]["source"], *cfg.get("sync", {}).get("targets", [])]
    sources = list(unique_targets(root, targets))
    seen_sources = {}
    for source in sources:
        path = _path(root, source["file"])
        previous = seen_sources.get(path)
        if previous and (previous["type"] != "text-pattern" or source["type"] != "text-pattern"):
            raise ConfigError(
                f"conflicting synchronization definitions for {path}: {previous} and {source}"
            )
        seen_sources[path] = source

    changes = []
    for source in sources:
        path = _path(root, source["file"])
        if not path.exists():
            raise ConfigError(f"synchronization target missing: {path}")
        old = read_version(root, source)
        new = render_version(root, source, version)
        if config_update and path == config_update[0].resolve() and old != version:
            raise ConfigError(f"cannot rewrite sync targets and version in the same file: {path}")
        changes.append((path, old, new, source))

    if dry_run:
        return [
            {
                "file": str(path),
                "old_version": old,
                "new_version": version,
                "changed": old != version,
            }
            for path, old, _new, _source in changes
        ]

    # Validate every file before any writes; backups are in memory and restored on failure.
    originals = {path: path.read_bytes() for path, _, _, _ in changes}
    written = []
    try:
        for path, old, _new, source in changes:
            if old == version:
                continue
            # Re-render from the current file contents so multiple text-pattern
            # targets on one file accumulate instead of overwriting each other.
            new = render_version(root, source, version)
            fd, temporary_path = tempfile.mkstemp(
                prefix=".semver-forge-",
                dir=path.parent,
            )
            try:
                with os.fdopen(
                    fd,
                    "w",
                    encoding="utf-8",
                    newline="",
                ) as file_handle:
                    file_handle.write(new)
                    file_handle.flush()
                    os.fsync(file_handle.fileno())
                os.chmod(temporary_path, path.stat().st_mode)
                os.replace(temporary_path, path)
                written.append(path)
            finally:
                if os.path.exists(temporary_path):
                    os.unlink(temporary_path)

        for path, _old, _new, source in changes:
            if read_version(root, source) != version:
                raise ConfigError(f"post-write verification failed for {path}")
        # The atomic configuration replacement is the final step. A failure here
        # must roll back the metadata, just like a failed target verification.
        if config_update:
            _atomic_write(*config_update)
    except Exception:
        for path in reversed(dict.fromkeys(written)):
            fd, temporary_path = tempfile.mkstemp(
                prefix=".semver-forge-rollback-",
                dir=path.parent,
            )
            try:
                with os.fdopen(fd, "wb") as file_handle:
                    file_handle.write(originals[path])
                    file_handle.flush()
                    os.fsync(file_handle.fileno())
                os.chmod(temporary_path, path.stat().st_mode)
                os.replace(temporary_path, path)
            finally:
                if os.path.exists(temporary_path):
                    os.unlink(temporary_path)
        raise

    return [
        {
            "file": str(path),
            "old_version": old,
            "new_version": version,
            "changed": old != version,
        }
        for path, old, _new, _source in changes
    ]
