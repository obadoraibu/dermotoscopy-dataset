#!/usr/bin/env python3
"""Capture missing D0 source evidence and freeze the validated registry.

Existing immutable snapshots are verified locally and reported as ``SKIP``.  Network access is
used only when a selected source's declared snapshot and receipt are both absent.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any, Mapping, Sequence


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.source_registry import (  # noqa: E402
    DEFAULT_SCHEMA,
    DEFAULT_SNAPSHOT_ROOT,
    RegistryError,
    RegistryValidationError,
    capture_snapshot,
    freeze_registry,
    load_json_yaml,
    validate_registry_document,
)


def _resolve(project_root: Path, path: Path) -> Path:
    return path.resolve() if path.is_absolute() else (project_root / path).resolve()


def _declared_path(project_root: Path, value: Any) -> Path:
    path = Path(str(value))
    if path.is_absolute() or ".." in path.parts:
        raise RegistryError(f"D0 evidence path must be project-relative: {value!r}")
    resolved = (project_root / path).resolve()
    snapshot_root = (project_root / DEFAULT_SNAPSHOT_ROOT).resolve()
    try:
        resolved.relative_to(snapshot_root)
    except ValueError as exc:
        raise RegistryError(f"D0 evidence path must remain under {DEFAULT_SNAPSHOT_ROOT}: {value!r}") from exc
    return resolved


def audit_sources(
    registry_path: Path,
    schema_path: Path,
    *,
    project_root: Path,
    output_root: Path,
    force_new_version: bool = False,
) -> Mapping[str, Any]:
    """Capture missing declared evidence, validate it, and freeze D0."""

    registry = load_json_yaml(registry_path)
    schema = load_json_yaml(schema_path)
    if not isinstance(registry, Mapping) or not isinstance(schema, Mapping):
        raise RegistryError("registry and schema must both be JSON objects")

    structural_issues = validate_registry_document(
        registry,
        schema,
        project_root=project_root,
        verify_snapshots=False,
    )
    if structural_issues:
        raise RegistryValidationError(structural_issues)

    captures: list[dict[str, str]] = []
    for source in registry["sources"]:
        if not source["selected"]:
            continue
        for evidence in source["evidence"]:
            snapshot_path = _declared_path(project_root, evidence["snapshot_path"])
            receipt_path = _declared_path(project_root, evidence["receipt_path"])
            if snapshot_path.exists() and receipt_path.exists():
                captures.append(
                    {"source_id": source["id"], "evidence_id": evidence["id"], "status": "SKIP"}
                )
                continue
            if snapshot_path.exists() != receipt_path.exists():
                raise RegistryError(
                    f"incomplete immutable evidence for {source['id']}/{evidence['id']}; "
                    "refusing to replace one side"
                )

            status, receipt = capture_snapshot(
                source_id=source["id"],
                snapshot_id=evidence["id"],
                purpose=evidence["purpose"],
                source_url=evidence["source_url"],
                output_root=output_root,
                project_root=project_root,
                fetch_url=evidence["source_url"],
            )
            expected = {
                "snapshot_path": evidence["snapshot_path"],
                "sha256": evidence["sha256"],
            }
            mismatches = {
                key: {"expected": value, "actual": receipt.get(key)}
                for key, value in expected.items()
                if receipt.get(key) != value
            }
            if mismatches:
                raise RegistryError(
                    f"captured evidence differs from frozen registry for "
                    f"{source['id']}/{evidence['id']}: {json.dumps(mismatches, sort_keys=True)}"
                )
            captures.append(
                {"source_id": source["id"], "evidence_id": evidence["id"], "status": status}
            )

    freeze_status, report = freeze_registry(
        registry_path,
        schema_path,
        project_root=project_root,
        output_root=output_root,
        force_new_version=force_new_version,
    )
    return {
        "status": "PASS" if any(item["status"] == "PASS" for item in captures) else "SKIP",
        "captures": captures,
        "freeze_status": freeze_status,
        "source_registry_sha256": report["source_registry_sha256"],
        "output_sha256": report["output_sha256"],
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("spec/sources.yaml"))
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA)
    parser.add_argument("--project-root", type=Path, default=Path("."))
    parser.add_argument("--output-root", type=Path, default=DEFAULT_SNAPSHOT_ROOT)
    parser.add_argument("--force-new-version", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    project_root = args.project_root.resolve()
    try:
        result = audit_sources(
            _resolve(project_root, args.config),
            _resolve(project_root, args.schema),
            project_root=project_root,
            output_root=_resolve(project_root, args.output_root),
            force_new_version=args.force_new_version,
        )
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except RegistryValidationError as exc:
        print(
            json.dumps(
                {"status": "FAIL", "errors": [asdict(issue) for issue in exc.issues]},
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 1
    except (RegistryError, OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, ensure_ascii=False, sort_keys=True))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
