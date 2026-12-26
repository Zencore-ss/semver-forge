"""Read-only project and configuration diagnostics."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from .config_scopes import config_report, scope_paths
from .errors import ConfigError
from .metadata_discovery import discover_sync_targets
from .semver import Version
from .version_sources import read_version, target_identity


def inspect_project(root: Path, project_config: Path | None = None, *, debug=False) -> dict:
    report = _inspect_project(root, debug=debug)
    if debug:
        counts = Counter(item["status"] for item in report["synchronization"])
        if report["errors"] or counts.keys() - {"matching", "drift"}:
            exit_code = ConfigError.exit_code
        else:
            exit_code = 1 if "drift" in counts else 0
        report["diagnostics"] = {"status_counts": dict(counts), "exit_code": exit_code}
    return report


def _inspect_project(root: Path, *, debug: bool) -> dict:
    root = Path(root).resolve()
    target_errors = {}
    try:
        configuration = config_report(root, target_errors=target_errors)
        cfg = configuration["effective"]
    except ConfigError as exc:
        try:
            paths = scope_paths(root)
        except ConfigError as path_error:
            return {
                "project": {"root": str(root), "name": None},
                "canonical": {
                    "source": None,
                    "version": None,
                    "status": "configuration_error",
                },
                "synchronization": [],
                "discovery": {"files": [], "unconfigured": [], "errors": []},
                "configuration": {
                    "precedence": ["system", "global", "project"],
                    "scopes": {},
                    "effective": None,
                    "sources": {},
                    "unknown_keys": [],
                },
                "errors": [str(exc), str(path_error)],
            }
        scopes = {}
        for scope, path in paths.items():
            try:
                from .config_scopes import _read

                values = _read(path)
                scopes[scope] = {
                    "file": str(path),
                    "exists": path.is_file(),
                    "values": values,
                }
            except ConfigError as scope_error:
                scopes[scope] = {
                    "file": str(path),
                    "exists": path.is_file(),
                    "error": str(scope_error),
                }
        return {
            "project": {"root": str(root), "name": None},
            "canonical": {
                "source": None,
                "version": None,
                "status": "configuration_error",
            },
            "synchronization": [],
            "discovery": {"files": [], "unconfigured": [], "errors": []},
            "configuration": {
                "precedence": ["system", "global", "project"],
                "scopes": scopes,
                "effective": None,
                "sources": {},
                "unknown_keys": [],
            },
            "errors": [str(exc)],
        }
    source = cfg["version"]["source"]
    result = {
        "project": {
            "root": str(root),
            "name": cfg.get("project", {}).get("name") or root.name,
        },
        "canonical": {
            "source": source,
            "version": None,
            "status": "missing",
        },
        "synchronization": [],
        "discovery": {"files": [], "unconfigured": [], "errors": []},
        "configuration": configuration,
        "errors": [],
    }
    current = None
    if not (root / source["file"]).exists():
        message = f"canonical version source missing: {source['file']}"
        result["canonical"].update(status="missing", error=message)
        result["errors"].append(message)
    else:
        try:
            current = Version.parse(read_version(root, source))
            result["canonical"].update(version=str(current), status="valid")
        except OSError as exc:
            result["canonical"].update(status="unreadable", error=str(exc))
            result["errors"].append(str(exc))
        except (ConfigError, ValueError, TypeError, KeyError) as exc:
            result["canonical"].update(status="invalid", error=str(exc))
            result["errors"].append(str(exc))

    configured = cfg.get("sync", {}).get("targets", [])
    seen = {}
    by_file = {}
    pending = []
    for index, target in enumerate([source, *configured], start=-1):
        fields = target if isinstance(target, dict) else {}
        item = {
            "file": fields.get("file"),
            "type": fields.get("type"),
            "key": fields.get("key"),
            "expected_version": result["canonical"]["version"],
            "actual_version": None,
        }
        if debug:
            item["origin"] = "version.source" if index == -1 else f"sync.targets[{index}]"
        if fields.get("type") == "text-pattern":
            item["pattern"] = fields.get("pattern")
        if index in target_errors:
            item.update(status="invalid", error=target_errors[index])
            result["synchronization"].append(item)
            result["errors"].append(target_errors[index])
            continue
        try:
            identity = target_identity(root, target)
        except (ConfigError, OSError, ValueError) as exc:
            item.update(status="invalid", error=str(exc))
            result["synchronization"].append(item)
            continue
        if identity in seen:
            if debug:
                seen[identity].setdefault("duplicates", []).append(item["origin"])
            continue
        seen[identity] = item
        if debug and identity[2] is not None:
            item["key"] = identity[2]
        path = identity[0]
        by_file.setdefault(path, []).append(target)
        result["synchronization"].append(item)
        pending.append((path, target, item))

    for path, target, item in pending:
        definitions = by_file[path]
        if len(definitions) > 1 and any(t["type"] != "text-pattern" for t in definitions):
            item.update(status="conflicting", definitions=definitions)
            continue
        if not path.exists():
            item["status"] = "missing"
            continue
        try:
            if debug and target["type"] == "text-pattern":
                item["matches"] = []
            item["actual_version"] = read_version(root, target, locations=item.get("matches"))
            actual = Version.parse(item["actual_version"])
            status = (
                "matching"
                if current and actual == current
                else "drift"
                if current
                else "canonical_unavailable"
            )
            item["status"] = status
        except OSError as exc:
            item.update(status="unreadable", error=str(exc))
        except (ConfigError, ValueError, TypeError, KeyError) as exc:
            item.update(status="invalid", error=str(exc))

    try:
        discovered = discover_sync_targets(root, source, cfg.get("sync", {}).get("discovery_keys"))
        file_status = []
        for item in discovered:
            identity = target_identity(root, item)
            file_status.append({**item, "configured": identity in seen})
        result["discovery"]["files"] = file_status
        result["discovery"]["unconfigured"] = [
            item for item in file_status if not item["configured"]
        ]
    except (ConfigError, OSError) as exc:
        result["discovery"]["errors"].append(str(exc))
        result["errors"].append(str(exc))
    return result
