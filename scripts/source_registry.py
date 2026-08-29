#!/usr/bin/env python3
"""Validate and freeze D0 source provenance without downloading dataset payloads.

``spec/sources.yaml`` deliberately uses JSON syntax, which is a valid YAML 1.2
document.  Keeping the D0 bootstrap dependency-free means the validator can run
before a package manager or any source data is available.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
import platform
import re
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence
from urllib.parse import urlparse
from urllib.request import Request, urlopen


UNKNOWN = "UNKNOWN"
DEFAULT_REGISTRY = Path("spec/sources.yaml")
DEFAULT_SCHEMA = Path("configs/source_registry.schema.json")
DEFAULT_SNAPSHOT_ROOT = Path("reports/source_snapshots")
MAX_SNAPSHOT_BYTES = 5 * 1024 * 1024
SAFE_ID = re.compile(r"^[a-z][a-z0-9_]*$")
PERMISSION_NAMES = ("commercial", "derivatives", "redistribution", "transfer")
ALLOWED_SNAPSHOT_CONTENT_TYPES = {
    "application/json",
    "application/ld+json",
    "application/pdf",
    "application/xml",
    "text/html",
    "text/plain",
    "text/xml",
}
DUPLICATE_LIST_CONTENT_TYPES = {"application/csv", "text/csv"}


@dataclass(frozen=True, order=True)
class ValidationIssue:
    """One deterministic, machine-readable validation finding."""

    code: str
    path: str
    message: str


class RegistryError(RuntimeError):
    """Base class for D0 registry and snapshot failures."""


class RegistryValidationError(RegistryError):
    """Raised when a registry fails one or more closed gates."""

    def __init__(self, issues: Sequence[ValidationIssue]):
        self.issues = tuple(sorted(issues))
        super().__init__(f"source registry has {len(self.issues)} validation error(s)")


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    return sha256_bytes(canonical_registry_bytes(value))


def canonical_registry_bytes(value: Any) -> bytes:
    """Return the one canonical serialization used for D0 content hashes."""

    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def normalize_registry(value: Any) -> Any:
    """Round-trip through canonical JSON without defaulting or coercing values."""

    return json.loads(canonical_registry_bytes(value))


def load_json_yaml(path: Path) -> Any:
    """Load a JSON-compatible YAML document without third-party dependencies."""

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RegistryError(f"required file does not exist: {path}") from exc
    except json.JSONDecodeError as exc:
        raise RegistryError(
            f"{path} is intentionally restricted to JSON-subset YAML; "
            f"non-JSON YAML syntax is rejected: {exc}"
        ) from exc


def _json_type_matches(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "null":
        return value is None
    return False


def _resolve_ref(root_schema: Mapping[str, Any], reference: str) -> Mapping[str, Any]:
    if not reference.startswith("#/"):
        raise RegistryError(f"unsupported external schema reference: {reference}")
    current: Any = root_schema
    for raw_part in reference[2:].split("/"):
        part = raw_part.replace("~1", "/").replace("~0", "~")
        if not isinstance(current, Mapping) or part not in current:
            raise RegistryError(f"invalid schema reference: {reference}")
        current = current[part]
    if not isinstance(current, Mapping):
        raise RegistryError(f"schema reference does not point to an object: {reference}")
    return current


def _is_uri(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _is_datetime(value: str) -> bool:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None


def _is_utc_datetime(value: str) -> bool:
    return value.endswith("Z") and _is_datetime(value)


def _schema_issues(
    value: Any,
    schema: Mapping[str, Any],
    root_schema: Mapping[str, Any],
    path: str = "$",
) -> list[ValidationIssue]:
    """Validate the deliberately small JSON-Schema subset used by D0."""

    if "$ref" in schema:
        return _schema_issues(value, _resolve_ref(root_schema, schema["$ref"]), root_schema, path)

    issues: list[ValidationIssue] = []
    for subschema in schema.get("allOf", []):
        issues.extend(_schema_issues(value, subschema, root_schema, path))
    condition = schema.get("if")
    if isinstance(condition, Mapping):
        condition_matches = not _schema_issues(value, condition, root_schema, path)
        branch = schema.get("then" if condition_matches else "else")
        if isinstance(branch, Mapping):
            issues.extend(_schema_issues(value, branch, root_schema, path))
    expected_type = schema.get("type")
    if expected_type is not None and not _json_type_matches(value, expected_type):
        return [
            ValidationIssue(
                "SCHEMA_TYPE",
                path,
                f"expected JSON type {expected_type}, got {type(value).__name__}",
            )
        ]

    if "const" in schema and value != schema["const"]:
        issues.append(ValidationIssue("SCHEMA_CONST", path, f"must equal {schema['const']!r}"))
    if "enum" in schema and value not in schema["enum"]:
        issues.append(
            ValidationIssue("SCHEMA_ENUM", path, f"must be one of {schema['enum']!r}")
        )

    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            issues.append(ValidationIssue("SCHEMA_MIN_LENGTH", path, "must not be empty"))
        pattern = schema.get("pattern")
        if pattern is not None and re.fullmatch(pattern, value) is None:
            issues.append(ValidationIssue("SCHEMA_PATTERN", path, f"does not match {pattern!r}"))
        value_format = schema.get("format")
        if value_format == "uri" and not _is_uri(value):
            issues.append(ValidationIssue("SCHEMA_URI", path, "must be an absolute HTTP(S) URI"))
        if value_format == "date-time" and not _is_datetime(value):
            issues.append(
                ValidationIssue("SCHEMA_DATETIME", path, "must be an RFC 3339 date-time with timezone")
            )

    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            issues.append(
                ValidationIssue(
                    "SCHEMA_MIN_ITEMS", path, f"requires at least {schema['minItems']} item(s)"
                )
            )
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            issues.append(
                ValidationIssue(
                    "SCHEMA_MAX_ITEMS", path, f"allows at most {schema['maxItems']} item(s)"
                )
            )
        if schema.get("uniqueItems"):
            serialized = [json.dumps(item, sort_keys=True) for item in value]
            if len(serialized) != len(set(serialized)):
                issues.append(ValidationIssue("SCHEMA_UNIQUE_ITEMS", path, "items must be unique"))
        item_schema = schema.get("items")
        if isinstance(item_schema, Mapping):
            for index, item in enumerate(value):
                issues.extend(_schema_issues(item, item_schema, root_schema, f"{path}[{index}]"))

    if isinstance(value, dict):
        properties = schema.get("properties", {})
        for required in schema.get("required", []):
            if required not in value:
                issues.append(
                    ValidationIssue(
                        "SCHEMA_REQUIRED", f"{path}.{required}", "required property is missing"
                    )
                )
        if schema.get("additionalProperties") is False:
            for extra in sorted(set(value).difference(properties)):
                issues.append(
                    ValidationIssue(
                        "SCHEMA_ADDITIONAL_PROPERTY",
                        f"{path}.{extra}",
                        "unknown property is not allowed",
                    )
                )
        for key, child_schema in properties.items():
            if key in value and isinstance(child_schema, Mapping):
                issues.extend(_schema_issues(value[key], child_schema, root_schema, f"{path}.{key}"))

    return issues


def _is_kaggle_method(method: Mapping[str, Any]) -> bool:
    host = urlparse(str(method.get("url", ""))).hostname or ""
    return method.get("type") == "KAGGLE_MIRROR" or host == "kaggle.com" or host.endswith(
        ".kaggle.com"
    )


def _duplicate_issues(values: Iterable[Any], path: str, label: str) -> list[ValidationIssue]:
    seen: set[Any] = set()
    duplicates: set[Any] = set()
    for value in values:
        if value in seen:
            duplicates.add(value)
        seen.add(value)
    return [
        ValidationIssue("DUPLICATE_IDENTIFIER", path, f"duplicate {label}: {value!r}")
        for value in sorted(duplicates, key=repr)
    ]


def _safe_project_path(project_root: Path, relative: str, expected_root: Path) -> Path | None:
    candidate_path = Path(relative)
    if candidate_path.is_absolute() or ".." in candidate_path.parts:
        return None
    candidate = (project_root / candidate_path).resolve()
    expected = (project_root / expected_root).resolve()
    try:
        candidate.relative_to(expected)
    except ValueError:
        return None
    return candidate


def _verify_evidence(
    source: Mapping[str, Any],
    source_path: str,
    project_root: Path,
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for index, evidence in enumerate(source.get("evidence", [])):
        path = f"{source_path}.evidence[{index}]"
        if not isinstance(evidence, Mapping):
            continue
        snapshot = _safe_project_path(
            project_root, str(evidence.get("snapshot_path", "")), DEFAULT_SNAPSHOT_ROOT
        )
        receipt = _safe_project_path(
            project_root, str(evidence.get("receipt_path", "")), DEFAULT_SNAPSHOT_ROOT
        )
        if snapshot is None:
            issues.append(
                ValidationIssue("UNSAFE_SNAPSHOT_PATH", f"{path}.snapshot_path", "must remain under reports/source_snapshots")
            )
            continue
        if receipt is None:
            issues.append(
                ValidationIssue("UNSAFE_RECEIPT_PATH", f"{path}.receipt_path", "must remain under reports/source_snapshots")
            )
            continue
        if not snapshot.is_file():
            issues.append(ValidationIssue("SNAPSHOT_MISSING", f"{path}.snapshot_path", str(snapshot)))
            continue
        actual_sha = sha256_file(snapshot)
        if actual_sha != evidence.get("sha256"):
            issues.append(
                ValidationIssue(
                    "SNAPSHOT_HASH_MISMATCH",
                    f"{path}.sha256",
                    f"recorded {evidence.get('sha256')}, actual {actual_sha}",
                )
            )
        snapshot_content = snapshot.read_bytes()
        for marker_index, marker in enumerate(evidence.get("expected_markers", [])):
            if isinstance(marker, str) and marker.encode("utf-8") not in snapshot_content:
                issues.append(
                    ValidationIssue(
                        "SNAPSHOT_MARKER_MISSING",
                        f"{path}.expected_markers[{marker_index}]",
                        f"snapshot does not contain required marker {marker!r}",
                    )
                )
        if not receipt.is_file():
            issues.append(ValidationIssue("RECEIPT_MISSING", f"{path}.receipt_path", str(receipt)))
            continue
        try:
            receipt_data = json.loads(receipt.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            issues.append(ValidationIssue("RECEIPT_INVALID", f"{path}.receipt_path", str(exc)))
            continue
        expected_receipt = {
            "receipt_version": "1.0.0",
            "stage": "D0",
            "source_id": source.get("id"),
            "snapshot_id": evidence.get("id"),
            "purpose": evidence.get("purpose"),
            "source_url": evidence.get("source_url"),
            "retrieved_at": evidence.get("checked_at"),
            "snapshot_path": evidence.get("snapshot_path"),
            "sha256": evidence.get("sha256"),
        }
        for key, expected in expected_receipt.items():
            if receipt_data.get(key) != expected:
                issues.append(
                    ValidationIssue(
                        "RECEIPT_MISMATCH",
                        f"{path}.receipt_path",
                        f"receipt {key}={receipt_data.get(key)!r}, expected {expected!r}",
                    )
                )
        if receipt_data.get("content_length") != snapshot.stat().st_size:
            issues.append(
                ValidationIssue(
                    "RECEIPT_LENGTH_MISMATCH",
                    f"{path}.receipt_path",
                    "receipt content_length does not match snapshot size",
                )
            )
        try:
            _safe_snapshot_content_type(
                str(receipt_data.get("content_type", "")), str(evidence.get("purpose", ""))
            )
        except RegistryError as exc:
            issues.append(ValidationIssue("RECEIPT_CONTENT_TYPE", f"{path}.receipt_path", str(exc)))
        if snapshot.stat().st_size > MAX_SNAPSHOT_BYTES:
            issues.append(
                ValidationIssue(
                    "SNAPSHOT_TOO_LARGE",
                    f"{path}.snapshot_path",
                    f"source/terms document exceeds D0 limit of {MAX_SNAPSHOT_BYTES} bytes",
                )
            )
    return issues


def validate_registry_document(
    registry: Any,
    schema: Mapping[str, Any],
    *,
    project_root: Path | None = None,
    verify_snapshots: bool = False,
) -> list[ValidationIssue]:
    """Return every schema and D0 semantic issue, sorted deterministically."""

    issues = _schema_issues(registry, schema, schema)
    if not isinstance(registry, Mapping) or not isinstance(registry.get("sources"), list):
        return sorted(set(issues))

    sources = [source for source in registry["sources"] if isinstance(source, Mapping)]
    issues.extend(_duplicate_issues((source.get("id") for source in sources), "$.sources", "source id"))
    issues.extend(
        _duplicate_issues(
            (source.get("canonical_name") for source in sources), "$.sources", "canonical name"
        )
    )
    if not any(source.get("selected") is True for source in sources):
        issues.append(ValidationIssue("NO_SELECTED_SOURCES", "$.sources", "at least one source must be selected"))

    for index, source in enumerate(sources):
        path = f"$.sources[{index}]"
        version = source.get("version")
        if isinstance(version, Mapping):
            state = version.get("state")
            identifier = version.get("identifier")
            if state == UNKNOWN and identifier != UNKNOWN:
                issues.append(
                    ValidationIssue(
                        "UNKNOWN_VERSION_ASSUMPTION",
                        f"{path}.version.identifier",
                        "UNKNOWN version state requires the exact identifier UNKNOWN",
                    )
                )
            if state != UNKNOWN and identifier == UNKNOWN:
                issues.append(
                    ValidationIssue(
                        "MISSING_VERSION_IDENTIFIER",
                        f"{path}.version.identifier",
                        "known version state requires a factual identifier",
                    )
                )

        publications = source.get("publications", [])
        if isinstance(publications, list):
            for pub_index, publication in enumerate(publications):
                if not isinstance(publication, Mapping):
                    continue
                title = publication.get("title")
                doi = publication.get("doi")
                if isinstance(doi, str) and doi != UNKNOWN and not doi.startswith("10."):
                    issues.append(
                        ValidationIssue(
                            "INVALID_DOI",
                            f"{path}.publications[{pub_index}].doi",
                            "DOI must begin with '10.' or be exactly UNKNOWN",
                        )
                    )
                if title == UNKNOWN and doi != UNKNOWN:
                    issues.append(
                        ValidationIssue(
                            "PUBLICATION_TITLE_UNKNOWN",
                            f"{path}.publications[{pub_index}].title",
                            "a known DOI requires its publication title",
                        )
                    )

        methods: list[Mapping[str, Any]] = []
        access = source.get("access")
        if isinstance(access, Mapping) and isinstance(access.get("methods"), list):
            methods = [method for method in access["methods"] if isinstance(method, Mapping)]
            issues.extend(
                _duplicate_issues(
                    (method.get("id") for method in methods), f"{path}.access.methods", "access method id"
                )
            )
        if source.get("selected") is True:
            checked_at = source.get("checked_at")
            if checked_at is None:
                issues.append(
                    ValidationIssue(
                        "SELECTED_CHECKED_AT_REQUIRED",
                        f"{path}.checked_at",
                        "selected source requires a snapshot-backed UTC access timestamp",
                    )
                )
            elif not isinstance(checked_at, str) or not _is_utc_datetime(checked_at):
                issues.append(
                    ValidationIssue(
                        "CHECKED_AT_NOT_UTC",
                        f"{path}.checked_at",
                        "selected source checked_at must be an RFC 3339 UTC timestamp ending in Z",
                    )
                )
            if source.get("exclusion_reason") not in {None, ""}:
                issues.append(
                    ValidationIssue(
                        "SELECTED_SOURCE_HAS_EXCLUSION",
                        f"{path}.exclusion_reason",
                        "selected source cannot carry an exclusion reason",
                    )
                )
            official_host = urlparse(str(source.get("official_url", ""))).hostname or ""
            if official_host == "kaggle.com" or official_host.endswith(".kaggle.com"):
                issues.append(
                    ValidationIssue(
                        "KAGGLE_OFFICIAL_URL",
                        f"{path}.official_url",
                        "a selected source official URL cannot be a Kaggle mirror",
                    )
                )
            non_kaggle = [method for method in methods if not _is_kaggle_method(method)]
            selected_non_kaggle = [
                method for method in non_kaggle if method.get("selected") is True
            ]
            if not non_kaggle:
                issues.append(
                    ValidationIssue(
                        "KAGGLE_ONLY_ACQUISITION",
                        f"{path}.access.methods",
                        "selected source has no configured non-Kaggle acquisition path",
                    )
                )
            elif not selected_non_kaggle:
                issues.append(
                    ValidationIssue(
                        "NO_SELECTED_OFFICIAL_ACQUISITION",
                        f"{path}.access.methods",
                        "at least one non-Kaggle acquisition method must be selected",
                    )
                )
        elif source.get("selected") is False:
            exclusion_reason = source.get("exclusion_reason")
            if not isinstance(exclusion_reason, str) or not exclusion_reason.strip():
                issues.append(
                    ValidationIssue(
                        "EXCLUSION_REASON_REQUIRED",
                        f"{path}.exclusion_reason",
                        "excluded source requires a non-empty exclusion reason",
                    )
                )

        license_data = source.get("license")
        if isinstance(license_data, Mapping):
            license_state = license_data.get("state")
            identifier = license_data.get("identifier")
            terms_url = license_data.get("terms_url")
            if license_state == UNKNOWN:
                if identifier != UNKNOWN or terms_url != UNKNOWN:
                    issues.append(
                        ValidationIssue(
                            "UNKNOWN_LICENSE_INCONSISTENT",
                            f"{path}.license",
                            "UNKNOWN license requires identifier and terms_url to remain exactly UNKNOWN",
                        )
                    )
                for permission in PERMISSION_NAMES:
                    permission_data = license_data.get(permission)
                    if isinstance(permission_data, Mapping) and permission_data.get("status") != UNKNOWN:
                        issues.append(
                            ValidationIssue(
                                "UNKNOWN_PERMISSION_ASSUMPTION",
                                f"{path}.license.{permission}.status",
                                "an UNKNOWN license cannot imply a permissive or prohibitive permission",
                            )
                        )
            else:
                if identifier == UNKNOWN or terms_url == UNKNOWN:
                    issues.append(
                        ValidationIssue(
                            "MISSING_LICENSE_PROVENANCE",
                            f"{path}.license",
                            "verified/restricted license requires identifier and terms URL",
                        )
                    )
                elif not _is_uri(str(terms_url)):
                    issues.append(
                        ValidationIssue(
                            "INVALID_TERMS_URL",
                            f"{path}.license.terms_url",
                            "must be an absolute HTTP(S) URI",
                        )
                    )
            if license_data.get("authoritative_terms_precedence") is not True:
                issues.append(
                    ValidationIssue(
                        "SECONDARY_LICENSE_OVERRIDE",
                        f"{path}.license.authoritative_terms_precedence",
                        "authoritative source/per-item terms must take precedence",
                    )
                )
            if license_data.get("per_item_license_handling") == UNKNOWN and license_state != UNKNOWN:
                issues.append(
                    ValidationIssue(
                        "PER_ITEM_LICENSE_UNRESOLVED",
                        f"{path}.license.per_item_license_handling",
                        "known source license still requires explicit per-item handling",
                    )
                )

        evidence = source.get("evidence", [])
        if isinstance(evidence, list):
            evidence_items = [item for item in evidence if isinstance(item, Mapping)]
            configured_urls = {
                str(source.get("official_url")),
                *(str(method.get("url")) for method in methods),
            }
            if isinstance(license_data, Mapping) and license_data.get("terms_url") != UNKNOWN:
                configured_urls.add(str(license_data.get("terms_url")))
            issues.extend(
                _duplicate_issues(
                    (item.get("id") for item in evidence_items), f"{path}.evidence", "evidence id"
                )
            )
            for evidence_index, item in enumerate(evidence_items):
                evidence_checked_at = item.get("checked_at")
                if not isinstance(evidence_checked_at, str) or not _is_utc_datetime(
                    evidence_checked_at
                ):
                    issues.append(
                        ValidationIssue(
                            "EVIDENCE_CHECKED_AT_NOT_UTC",
                            f"{path}.evidence[{evidence_index}].checked_at",
                            "evidence checked_at must be an RFC 3339 UTC timestamp ending in Z",
                        )
                    )
                if str(item.get("source_url")) not in configured_urls:
                    issues.append(
                        ValidationIssue(
                            "UNRELATED_EVIDENCE_URL",
                            f"{path}.evidence[{evidence_index}].source_url",
                            "evidence URL must match an official, terms, or configured access URL",
                        )
                    )
            if source.get("selected") is True:
                purposes = {item.get("purpose") for item in evidence_items}
                source_covered = bool(purposes.intersection({"SOURCE", "SOURCE_AND_TERMS"}))
                terms_covered = bool(purposes.intersection({"TERMS", "SOURCE_AND_TERMS"}))
                if not source_covered:
                    issues.append(
                        ValidationIssue(
                            "SOURCE_EVIDENCE_MISSING", f"{path}.evidence", "official source evidence is required"
                        )
                    )
                if not terms_covered:
                    issues.append(
                        ValidationIssue(
                            "TERMS_EVIDENCE_MISSING", f"{path}.evidence", "official terms evidence is required"
                        )
                    )

        if verify_snapshots and project_root is not None:
            issues.extend(_verify_evidence(source, path, project_root.resolve()))

    return sorted(set(issues))


def validate_registry_file(
    registry_path: Path = DEFAULT_REGISTRY,
    schema_path: Path = DEFAULT_SCHEMA,
    *,
    project_root: Path = Path("."),
    verify_snapshots: bool = True,
) -> tuple[Mapping[str, Any], list[ValidationIssue]]:
    registry = load_json_yaml(registry_path)
    schema = load_json_yaml(schema_path)
    if not isinstance(schema, Mapping):
        raise RegistryError(f"schema must be an object: {schema_path}")
    issues = validate_registry_document(
        registry,
        schema,
        project_root=project_root,
        verify_snapshots=verify_snapshots,
    )
    if not isinstance(registry, Mapping):
        return {}, issues
    return registry, issues


def _assert_not_raw(path: Path, project_root: Path, label: str) -> None:
    raw_root = (project_root / "data/raw").resolve()
    resolved = path.resolve()
    try:
        resolved.relative_to(raw_root)
    except ValueError:
        return
    raise RegistryError(f"D0 refuses {label} inside immutable dataset payload area: {resolved}")


def _safe_snapshot_content_type(content_type: str, purpose: str | None = None) -> str:
    normalized = content_type.split(";", 1)[0].strip().lower()
    if purpose == "DUPLICATE_LIST" and normalized in DUPLICATE_LIST_CONTENT_TYPES:
        return normalized
    if (
        normalized not in ALLOWED_SNAPSHOT_CONTENT_TYPES
        and not normalized.endswith("+json")
        and not normalized.endswith("+xml")
    ):
        raise RegistryError(
            f"D0 snapshots accept source/terms documents only; refused content type {content_type!r}"
        )
    return normalized


def _extension_for_content_type(content_type: str) -> str:
    return {
        "application/json": ".json",
        "application/ld+json": ".json",
        "application/pdf": ".pdf",
        "application/xml": ".xml",
        "text/html": ".html",
        "text/plain": ".txt",
        "text/xml": ".xml",
        "application/csv": ".csv",
        "text/csv": ".csv",
    }.get(content_type, ".txt")


def _read_bounded(path: Path, max_bytes: int) -> bytes:
    with path.open("rb") as stream:
        content = stream.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise RegistryError(
            f"source-page snapshot exceeds {max_bytes} bytes; dataset payload downloads are forbidden in D0"
        )
    return content


def _fetch_bounded(url: str, max_bytes: int) -> tuple[bytes, str, int, str, dict[str, str]]:
    if not _is_uri(url):
        raise RegistryError(f"snapshot URL must be absolute HTTP(S): {url}")
    request = Request(url, headers={"User-Agent": "dermoscopy-dataset-d0/1.0"})
    with urlopen(request, timeout=30) as response:  # noqa: S310 - explicit official URL input
        content_type = response.headers.get("Content-Type", "")
        declared_length = response.headers.get("Content-Length")
        if declared_length is not None and int(declared_length) > max_bytes:
            raise RegistryError(
                f"source-page snapshot declares {declared_length} bytes; D0 limit is {max_bytes}"
            )
        content = response.read(max_bytes + 1)
        if len(content) > max_bytes:
            raise RegistryError(
                f"source-page snapshot exceeds {max_bytes} bytes; dataset payload downloads are forbidden in D0"
            )
        final_url = response.geturl()
        if "kaggle.com" in (urlparse(final_url).hostname or ""):
            raise RegistryError("official evidence snapshot redirected to a Kaggle mirror")
        headers = {
            key.lower(): value
            for key, value in response.headers.items()
            if key.lower() in {"content-length", "content-type", "etag", "last-modified"}
        }
        return content, final_url, int(response.status), content_type, headers


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def capture_snapshot(
    *,
    source_id: str,
    snapshot_id: str,
    purpose: str,
    source_url: str,
    output_root: Path = DEFAULT_SNAPSHOT_ROOT,
    project_root: Path = Path("."),
    input_file: Path | None = None,
    fetch_url: str | None = None,
    content_type: str | None = None,
    checked_at: str | None = None,
    max_bytes: int = MAX_SNAPSHOT_BYTES,
) -> tuple[str, Mapping[str, Any]]:
    """Capture one immutable official source/terms page and its receipt."""

    if SAFE_ID.fullmatch(source_id) is None or SAFE_ID.fullmatch(snapshot_id) is None:
        raise RegistryError("source_id and snapshot_id must match ^[a-z][a-z0-9_]*$")
    if purpose not in {"SOURCE", "TERMS", "SOURCE_AND_TERMS", "DUPLICATE_LIST"}:
        raise RegistryError(f"invalid snapshot purpose: {purpose}")
    if not _is_uri(source_url):
        raise RegistryError(f"source_url must be an absolute HTTP(S) URI: {source_url}")
    if (input_file is None) == (fetch_url is None):
        raise RegistryError("choose exactly one snapshot input: input_file or fetch_url")
    if max_bytes <= 0 or max_bytes > MAX_SNAPSHOT_BYTES:
        raise RegistryError(f"max_bytes must be between 1 and {MAX_SNAPSHOT_BYTES}")
    output_root = output_root.resolve()
    project_root = project_root.resolve()
    _assert_not_raw(output_root, project_root, "snapshot output")

    if checked_at is None:
        checked_at = _utc_now()
    if not _is_utc_datetime(checked_at):
        raise RegistryError("checked_at must be an RFC 3339 UTC date-time ending in Z")

    if input_file is not None:
        input_file = input_file.resolve()
        _assert_not_raw(input_file, project_root, "snapshot input")
        content = _read_bounded(input_file, max_bytes)
        guessed = mimetypes.guess_type(input_file.name)[0] or ""
        normalized_type = _safe_snapshot_content_type(content_type or guessed, purpose)
        final_url = source_url
        http_status: int | None = None
        response_headers: dict[str, str] = {}
        retrieval_method = "LOCAL_EVIDENCE_COPY"
    else:
        assert fetch_url is not None
        if fetch_url != source_url:
            raise RegistryError("network snapshot fetch_url must equal the recorded source_url")
        content, final_url, http_status, response_type, response_headers = _fetch_bounded(
            fetch_url, max_bytes
        )
        normalized_type = _safe_snapshot_content_type(response_type, purpose)
        retrieval_method = "HTTP_GET"

    snapshot_sha = sha256_bytes(content)
    extension = _extension_for_content_type(normalized_type)
    source_directory = output_root / source_id
    snapshot_path = source_directory / f"{snapshot_id}{extension}"
    receipt_path = source_directory / f"{snapshot_id}.receipt.json"
    _assert_not_raw(snapshot_path, project_root, "snapshot output")
    relative_snapshot = snapshot_path.relative_to(project_root).as_posix()
    relative_receipt = receipt_path.relative_to(project_root).as_posix()

    receipt: dict[str, Any] = {
        "receipt_version": "1.0.0",
        "stage": "D0",
        "source_id": source_id,
        "snapshot_id": snapshot_id,
        "purpose": purpose,
        "source_url": source_url,
        "final_url": final_url,
        "retrieved_at": checked_at,
        "retrieval_method": retrieval_method,
        "http_status": http_status,
        "content_type": normalized_type,
        "content_length": len(content),
        "sha256": snapshot_sha,
        "snapshot_path": relative_snapshot,
        "response_headers": response_headers,
    }

    existing_candidates = [
        path
        for path in source_directory.glob(f"{snapshot_id}.*")
        if path.name != receipt_path.name
    ] if source_directory.exists() else []
    if snapshot_path.exists() and receipt_path.exists():
        existing_receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        stable_keys = (
            "source_id",
            "snapshot_id",
            "purpose",
            "source_url",
            "content_type",
            "content_length",
            "sha256",
            "snapshot_path",
        )
        if sha256_file(snapshot_path) == snapshot_sha and all(
            existing_receipt.get(key) == receipt.get(key) for key in stable_keys
        ):
            return "SKIP", existing_receipt
        raise RegistryError(
            f"snapshot collision for {source_id}/{snapshot_id}; use a new snapshot_id for changed evidence"
        )
    if snapshot_path.exists() or receipt_path.exists() or existing_candidates:
        raise RegistryError(
            f"incomplete or differently typed snapshot exists for {source_id}/{snapshot_id}; refusing overwrite"
        )

    _atomic_write(snapshot_path, content)
    _atomic_write(
        receipt_path,
        (json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8"),
    )
    return "PASS", receipt


def _git_commit(project_root: Path) -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=project_root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return UNKNOWN


def _tooling_sha256() -> str:
    return canonical_sha256({"scripts/source_registry.py": sha256_file(Path(__file__).resolve())})


def _archive_existing_freeze(
    output_root: Path,
    report_path: Path,
    hash_path: Path,
) -> None:
    """Preserve a mismatching completed freeze before creating an explicit new version."""

    if not report_path.exists():
        return
    existing = json.loads(report_path.read_text(encoding="utf-8"))
    version_id = str(existing.get("output_sha256") or sha256_file(report_path))
    if re.fullmatch(r"[0-9a-f]{64}", version_id) is None:
        version_id = sha256_file(report_path)
    version_root = output_root / "versions" / version_id
    for source, destination in (
        (report_path, version_root / report_path.name),
        (hash_path, version_root / hash_path.name),
    ):
        if not source.exists():
            continue
        content = source.read_bytes()
        if destination.exists() and destination.read_bytes() != content:
            raise RegistryError(f"freeze archive collision: {destination}")
        if not destination.exists():
            _atomic_write(destination, content)


def freeze_registry(
    registry_path: Path = DEFAULT_REGISTRY,
    schema_path: Path = DEFAULT_SCHEMA,
    *,
    project_root: Path = Path("."),
    output_root: Path = DEFAULT_SNAPSHOT_ROOT,
    created_at: str | None = None,
    git_commit: str | None = None,
    force_new_version: bool = False,
) -> tuple[str, Mapping[str, Any]]:
    """Validate D0 and write immutable registry hash plus machine-readable evidence."""

    project_root = project_root.resolve()
    registry_path = registry_path.resolve()
    schema_path = schema_path.resolve()
    output_root = output_root.resolve()
    _assert_not_raw(output_root, project_root, "freeze output")
    registry, issues = validate_registry_file(
        registry_path,
        schema_path,
        project_root=project_root,
        verify_snapshots=True,
    )
    if issues:
        raise RegistryValidationError(issues)

    registry_sha = canonical_sha256(registry)
    schema_sha = sha256_file(schema_path)
    source_hashes = {
        source["id"]: sorted(item["sha256"] for item in source["evidence"])
        for source in registry["sources"]
        if source["selected"]
    }
    logical_output_sha = canonical_sha256(
        {
            "source_registry_sha256": registry_sha,
            "schema_sha256": schema_sha,
            "source_snapshot_sha256": source_hashes,
        }
    )
    signature = {
        "input_content_hash": registry_sha,
        "config_hash": schema_sha,
        "tooling_hash": _tooling_sha256(),
    }
    if created_at is None:
        created_at = _utc_now()
    if not _is_utc_datetime(created_at):
        raise RegistryError("created_at must be an RFC 3339 UTC date-time ending in Z")
    environment = {
        "python": platform.python_version(),
        "external_runtime_dependencies": [],
    }
    report: dict[str, Any] = {
        "report_version": "1.0.0",
        "stage": "D0",
        "status": "PASS",
        "created_at": created_at,
        "random_seed": "NOT_APPLICABLE",
        "model_checkpoint_sha256": "NOT_APPLICABLE",
        "environment": environment,
        "dependency_checkpoint_sha256": canonical_sha256(environment),
        "signature": signature,
        "git_commit": git_commit or _git_commit(project_root),
        "source_registry_path": registry_path.relative_to(project_root).as_posix(),
        "source_registry_sha256": registry_sha,
        "schema_path": schema_path.relative_to(project_root).as_posix(),
        "schema_sha256": schema_sha,
        "selected_source_ids": sorted(
            source["id"] for source in registry["sources"] if source["selected"]
        ),
        "source_snapshot_sha256": source_hashes,
        "output_sha256": logical_output_sha,
        "validation_errors": [],
    }

    output_root.mkdir(parents=True, exist_ok=True)
    hash_path = output_root / "source_registry.sha256"
    report_path = output_root / "d0_validation.json"
    hash_content = f"{registry_sha}  {registry_path.relative_to(project_root).as_posix()}\n".encode()
    hash_mismatch = hash_path.exists() and hash_path.read_bytes() != hash_content
    if report_path.exists():
        existing = json.loads(report_path.read_text(encoding="utf-8"))
        if existing.get("signature") == signature and existing.get("output_sha256") == logical_output_sha:
            if hash_mismatch:
                raise RegistryError("matching validation report has a mismatching registry hash artifact")
            if not hash_path.exists():
                _atomic_write(hash_path, hash_content)
            return "SKIP", existing
        if not force_new_version:
            raise RegistryError("D0 validation report exists with a different stage signature")
        _archive_existing_freeze(output_root, report_path, hash_path)
    elif hash_mismatch and not force_new_version:
        raise RegistryError("source registry hash artifact exists with a different input signature")
    if hash_mismatch or not hash_path.exists():
        _atomic_write(hash_path, hash_content)
    _atomic_write(
        report_path,
        (json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode(),
    )
    return "PASS", report


def _print_issues(issues: Sequence[ValidationIssue]) -> None:
    print(
        json.dumps(
            {"status": "FAIL", "errors": [asdict(issue) for issue in issues]},
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser("validate", help="validate registry and evidence receipts")
    validate.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    validate.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA)
    validate.add_argument("--project-root", type=Path, default=Path("."))
    validate.add_argument("--no-verify-snapshots", action="store_true")

    snapshot = subparsers.add_parser("snapshot", help="capture an official source/terms page")
    snapshot.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    snapshot.add_argument("--project-root", type=Path, default=Path("."))
    snapshot.add_argument("--output-root", type=Path, default=DEFAULT_SNAPSHOT_ROOT)
    snapshot.add_argument("--source-id", required=True)
    snapshot.add_argument("--snapshot-id", required=True)
    snapshot.add_argument(
        "--purpose",
        choices=("SOURCE", "TERMS", "SOURCE_AND_TERMS", "DUPLICATE_LIST"),
        required=True,
    )
    input_group = snapshot.add_mutually_exclusive_group(required=True)
    input_group.add_argument("--url")
    input_group.add_argument("--input-file", type=Path)
    snapshot.add_argument("--source-url")
    snapshot.add_argument("--content-type")
    snapshot.add_argument("--checked-at")
    snapshot.add_argument("--max-bytes", type=int, default=MAX_SNAPSHOT_BYTES)

    freeze = subparsers.add_parser("freeze", help="validate and freeze D0 hash evidence")
    freeze.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    freeze.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA)
    freeze.add_argument("--project-root", type=Path, default=Path("."))
    freeze.add_argument("--output-root", type=Path, default=DEFAULT_SNAPSHOT_ROOT)
    freeze.add_argument("--created-at")
    freeze.add_argument("--git-commit")
    freeze.add_argument("--force-new-version", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        project_root = args.project_root.resolve()
        if args.command == "validate":
            _, issues = validate_registry_file(
                args.registry.resolve(),
                args.schema.resolve(),
                project_root=project_root,
                verify_snapshots=not args.no_verify_snapshots,
            )
            if issues:
                _print_issues(issues)
                return 1
            print(json.dumps({"status": "PASS", "registry": str(args.registry)}, sort_keys=True))
            return 0

        if args.command == "snapshot":
            registry = load_json_yaml(args.registry.resolve())
            matching_sources = [
                source
                for source in registry.get("sources", [])
                if isinstance(source, Mapping) and source.get("id") == args.source_id
            ] if isinstance(registry, Mapping) else []
            if not matching_sources:
                raise RegistryError(f"source id is not present in registry: {args.source_id}")
            source_url = args.url or args.source_url
            if source_url is None:
                raise RegistryError("--source-url is required with --input-file")
            source = matching_sources[0]
            configured_urls = {str(source.get("official_url"))}
            access = source.get("access")
            if isinstance(access, Mapping):
                configured_urls.update(
                    str(method.get("url"))
                    for method in access.get("methods", [])
                    if isinstance(method, Mapping)
                )
            license_data = source.get("license")
            if isinstance(license_data, Mapping) and license_data.get("terms_url") != UNKNOWN:
                configured_urls.add(str(license_data.get("terms_url")))
            if source_url not in configured_urls:
                raise RegistryError(
                    "snapshot URL must match the source's official, terms, or configured access URL"
                )
            status, receipt = capture_snapshot(
                source_id=args.source_id,
                snapshot_id=args.snapshot_id,
                purpose=args.purpose,
                source_url=source_url,
                output_root=args.output_root,
                project_root=project_root,
                input_file=args.input_file,
                fetch_url=args.url,
                content_type=args.content_type,
                checked_at=args.checked_at,
                max_bytes=args.max_bytes,
            )
            print(json.dumps({"status": status, "receipt": receipt}, ensure_ascii=False, sort_keys=True))
            return 0

        if args.command == "freeze":
            status, report = freeze_registry(
                args.registry.resolve(),
                args.schema.resolve(),
                project_root=project_root,
                output_root=args.output_root,
                created_at=args.created_at,
                git_commit=args.git_commit,
                force_new_version=args.force_new_version,
            )
            print(
                json.dumps(
                    {
                        "status": status,
                        "source_registry_sha256": report["source_registry_sha256"],
                        "output_sha256": report["output_sha256"],
                    },
                    sort_keys=True,
                )
            )
            return 0
    except RegistryValidationError as exc:
        _print_issues(exc.issues)
        return 1
    except (RegistryError, OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, ensure_ascii=False, sort_keys=True))
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
