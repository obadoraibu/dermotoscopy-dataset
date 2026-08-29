from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from scripts.source_registry import (
    RegistryError,
    capture_snapshot,
    freeze_registry,
    load_json_yaml,
    validate_registry_document,
    validate_registry_file,
)


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "configs/source_registry.schema.json"
REGISTRY_PATH = ROOT / "spec/sources.yaml"
FIXTURE_PAGE = ROOT / "tests/fixtures/d0/source_page.html"


def _unknown_permission() -> dict[str, str]:
    return {
        "status": "UNKNOWN",
        "conditions": "UNKNOWN — no authoritative permission evidence is available.",
    }


def _registry(evidence: list[dict[str, object]] | None = None) -> dict[str, object]:
    if evidence is None:
        evidence = [
            {
                "id": "official_page_20260829",
                "authority": "PRIMARY_SOURCE",
                "purpose": "SOURCE_AND_TERMS",
                "source_url": "https://example.edu/dataset/v1",
                "snapshot_path": "reports/source_snapshots/fixture/official_page_20260829.html",
                "receipt_path": "reports/source_snapshots/fixture/official_page_20260829.receipt.json",
                "sha256": "0" * 64,
                "checked_at": "2026-08-29T00:00:00Z",
                "expected_markers": ["Fixture Dataset version 1", "License: UNKNOWN"],
            }
        ]
    return {
        "registry_version": "1.0.0",
        "stage": "D0",
        "sources": [
            {
                "id": "fixture",
                "selected": True,
                "canonical_name": "Fixture Dataset",
                "role": "PRIMARY_A_B",
                "official_url": "https://example.edu/dataset/v1",
                "version": {"state": "FIXED_RELEASE", "identifier": "v1"},
                "checked_at": "2026-08-29T00:00:00Z",
                "publications": [
                    {"title": "Fixture Dataset paper", "doi": "10.1234/fixture.1"}
                ],
                "access": {
                    "currently_accessible": "YES",
                    "methods": [
                        {
                            "id": "official_repository",
                            "type": "OFFICIAL_REPOSITORY",
                            "url": "https://example.edu/dataset/v1",
                            "selected": True,
                            "requires_registration": "NO",
                            "notes": "Official fixture repository.",
                        }
                    ],
                },
                "license": {
                    "state": "UNKNOWN",
                    "identifier": "UNKNOWN",
                    "authoritative_scope": "UNKNOWN",
                    "terms_url": "UNKNOWN",
                    "authoritative_terms_precedence": True,
                    "per_item_license_handling": "UNKNOWN",
                    "commercial": _unknown_permission(),
                    "derivatives": _unknown_permission(),
                    "redistribution": _unknown_permission(),
                    "transfer": _unknown_permission(),
                },
                "evidence": evidence,
            }
        ],
    }


@pytest.fixture(scope="module")
def schema() -> dict[str, object]:
    loaded = load_json_yaml(SCHEMA_PATH)
    assert isinstance(loaded, dict)
    return loaded


def _codes(issues: list[object]) -> set[str]:
    return {issue.code for issue in issues}  # type: ignore[attr-defined]


def test_schema_requires_every_d0_provenance_and_permission_field(schema: dict[str, object]) -> None:
    source = schema["$defs"]["source"]  # type: ignore[index]
    required = set(source["required"])
    assert {
        "canonical_name",
        "role",
        "official_url",
        "version",
        "checked_at",
        "publications",
        "access",
        "license",
        "evidence",
    }.issubset(required)
    license_required = set(schema["$defs"]["license"]["required"])  # type: ignore[index]
    assert {"commercial", "derivatives", "redistribution", "transfer"}.issubset(
        license_required
    )


def test_valid_unknown_is_preserved_without_permission_assumptions(schema: dict[str, object]) -> None:
    issues = validate_registry_document(_registry(), schema, verify_snapshots=False)
    assert issues == []


def test_missing_required_provenance_fails_closed(schema: dict[str, object]) -> None:
    registry = _registry()
    del registry["sources"][0]["canonical_name"]  # type: ignore[index]
    issues = validate_registry_document(registry, schema, verify_snapshots=False)
    assert "SCHEMA_REQUIRED" in _codes(issues)


def test_unknown_license_cannot_be_replaced_by_permissive_assumption(
    schema: dict[str, object],
) -> None:
    registry = _registry()
    registry["sources"][0]["license"]["commercial"] = {  # type: ignore[index]
        "status": "ALLOWED",
        "conditions": "Assumed because no restriction was found.",
    }
    issues = validate_registry_document(registry, schema, verify_snapshots=False)
    assert "UNKNOWN_PERMISSION_ASSUMPTION" in _codes(issues)


@pytest.mark.parametrize(
    "method_type,url",
    [
        ("KAGGLE_MIRROR", "https://www.kaggle.com/datasets/example/mirror"),
        ("OFFICIAL_REPOSITORY", "https://kaggle.com/datasets/example/mislabeled"),
    ],
)
def test_selected_source_with_kaggle_only_acquisition_is_rejected(
    schema: dict[str, object], method_type: str, url: str
) -> None:
    registry = _registry()
    registry["sources"][0]["access"]["methods"] = [  # type: ignore[index]
        {
            "id": "mirror",
            "type": method_type,
            "url": url,
            "selected": True,
            "requires_registration": "UNKNOWN",
            "notes": "Mirror only.",
        }
    ]
    issues = validate_registry_document(registry, schema, verify_snapshots=False)
    assert "KAGGLE_ONLY_ACQUISITION" in _codes(issues)


def test_secondary_license_cannot_override_authoritative_terms(schema: dict[str, object]) -> None:
    registry = _registry()
    registry["sources"][0]["license"]["authoritative_terms_precedence"] = False  # type: ignore[index]
    issues = validate_registry_document(registry, schema, verify_snapshots=False)
    assert "SECONDARY_LICENSE_OVERRIDE" in _codes(issues)


def _captured_fixture(tmp_path: Path) -> tuple[dict[str, object], dict[str, object]]:
    project_root = tmp_path
    fixture_input = project_root / "fixtures/source_page.html"
    fixture_input.parent.mkdir(parents=True)
    fixture_input.write_bytes(FIXTURE_PAGE.read_bytes())
    status, receipt = capture_snapshot(
        source_id="fixture",
        snapshot_id="official_page_20260829",
        purpose="SOURCE_AND_TERMS",
        source_url="https://example.edu/dataset/v1",
        output_root=project_root / "reports/source_snapshots",
        project_root=project_root,
        input_file=fixture_input,
        content_type="text/html",
        checked_at="2026-08-29T00:00:00Z",
    )
    assert status == "PASS"
    evidence = {
        "id": receipt["snapshot_id"],
        "authority": "PRIMARY_SOURCE",
        "purpose": receipt["purpose"],
        "source_url": receipt["source_url"],
        "snapshot_path": receipt["snapshot_path"],
        "receipt_path": str(receipt["snapshot_path"]).rsplit(".", 1)[0] + ".receipt.json",
        "sha256": receipt["sha256"],
        "checked_at": receipt["retrieved_at"],
        "expected_markers": ["Fixture Dataset version 1", "License: UNKNOWN"],
    }
    return _registry([evidence]), dict(receipt)


def test_local_snapshot_receipt_and_sha256_validate_without_network(
    tmp_path: Path, schema: dict[str, object]
) -> None:
    registry, _ = _captured_fixture(tmp_path)
    issues = validate_registry_document(
        registry, schema, project_root=tmp_path, verify_snapshots=True
    )
    assert issues == []

    snapshot = tmp_path / registry["sources"][0]["evidence"][0]["snapshot_path"]  # type: ignore[index]
    snapshot.write_bytes(snapshot.read_bytes() + b"tampered")
    issues = validate_registry_document(
        registry, schema, project_root=tmp_path, verify_snapshots=True
    )
    assert "SNAPSHOT_HASH_MISMATCH" in _codes(issues)


def test_snapshot_required_markers_and_evidence_url_are_enforced(
    tmp_path: Path, schema: dict[str, object]
) -> None:
    registry, _ = _captured_fixture(tmp_path)
    registry["sources"][0]["evidence"][0]["expected_markers"] = ["not present"]  # type: ignore[index]
    registry["sources"][0]["evidence"][0]["source_url"] = "https://other.example/page"  # type: ignore[index]
    issues = validate_registry_document(
        registry, schema, project_root=tmp_path, verify_snapshots=True
    )
    assert {"SNAPSHOT_MARKER_MISSING", "UNRELATED_EVIDENCE_URL"}.issubset(_codes(issues))


def test_snapshot_is_idempotent_and_refuses_changed_content(tmp_path: Path) -> None:
    _, receipt = _captured_fixture(tmp_path)
    fixture_input = tmp_path / "fixtures/source_page.html"
    status, repeated = capture_snapshot(
        source_id="fixture",
        snapshot_id="official_page_20260829",
        purpose="SOURCE_AND_TERMS",
        source_url="https://example.edu/dataset/v1",
        output_root=tmp_path / "reports/source_snapshots",
        project_root=tmp_path,
        input_file=fixture_input,
        content_type="text/html",
        checked_at="2026-08-29T01:00:00Z",
    )
    assert status == "SKIP"
    assert repeated["sha256"] == receipt["sha256"]

    fixture_input.write_text("changed official page", encoding="utf-8")
    with pytest.raises(RegistryError, match="collision"):
        capture_snapshot(
            source_id="fixture",
            snapshot_id="official_page_20260829",
            purpose="SOURCE_AND_TERMS",
            source_url="https://example.edu/dataset/v1",
            output_root=tmp_path / "reports/source_snapshots",
            project_root=tmp_path,
            input_file=fixture_input,
            content_type="text/html",
            checked_at="2026-08-29T02:00:00Z",
        )


def test_snapshot_tool_refuses_dataset_payloads_and_raw_paths(tmp_path: Path) -> None:
    payload = tmp_path / "payload.zip"
    payload.write_bytes(b"not a source page")
    with pytest.raises(RegistryError, match="source/terms documents only"):
        capture_snapshot(
            source_id="fixture",
            snapshot_id="payload",
            purpose="SOURCE",
            source_url="https://example.edu/payload.zip",
            output_root=tmp_path / "reports/source_snapshots",
            project_root=tmp_path,
            input_file=payload,
            content_type="application/zip",
        )

    with pytest.raises(RegistryError, match="source/terms documents only"):
        capture_snapshot(
            source_id="fixture",
            snapshot_id="csv_payload",
            purpose="SOURCE",
            source_url="https://example.edu/metadata.csv",
            output_root=tmp_path / "reports/source_snapshots",
            project_root=tmp_path,
            input_file=payload,
            content_type="text/csv",
        )

    with pytest.raises(RegistryError, match="immutable dataset payload area"):
        capture_snapshot(
            source_id="fixture",
            snapshot_id="raw_output",
            purpose="SOURCE",
            source_url="https://example.edu/page",
            output_root=tmp_path / "data/raw/snapshots",
            project_root=tmp_path,
            input_file=FIXTURE_PAGE,
            content_type="text/html",
        )


def test_freeze_records_registry_hash_and_refuses_signature_mismatch(
    tmp_path: Path,
) -> None:
    registry, _ = _captured_fixture(tmp_path)
    registry_path = tmp_path / "spec/sources.yaml"
    schema_path = tmp_path / "configs/source_registry.schema.json"
    registry_path.parent.mkdir(parents=True)
    schema_path.parent.mkdir(parents=True)
    registry_path.write_text(json.dumps(registry, indent=2) + "\n", encoding="utf-8")
    schema_path.write_bytes(SCHEMA_PATH.read_bytes())

    status, report = freeze_registry(
        registry_path,
        schema_path,
        project_root=tmp_path,
        output_root=tmp_path / "reports/source_snapshots",
        created_at="2026-08-29T00:00:00Z",
        git_commit="a" * 40,
    )
    assert status == "PASS"
    assert len(report["source_registry_sha256"]) == 64
    assert len(report["dependency_checkpoint_sha256"]) == 64
    assert report["signature"] == {
        "input_content_hash": report["source_registry_sha256"],
        "config_hash": report["schema_sha256"],
        "git_commit": "a" * 40,
    }

    status, repeated = freeze_registry(
        registry_path,
        schema_path,
        project_root=tmp_path,
        output_root=tmp_path / "reports/source_snapshots",
        created_at="2026-08-29T03:00:00Z",
        git_commit="a" * 40,
    )
    assert status == "SKIP"
    assert repeated["output_sha256"] == report["output_sha256"]

    changed = copy.deepcopy(registry)
    changed["sources"][0]["canonical_name"] = "Changed Fixture Dataset"  # type: ignore[index]
    registry_path.write_text(json.dumps(changed, indent=2) + "\n", encoding="utf-8")
    with pytest.raises(RegistryError, match="different input signature"):
        freeze_registry(
            registry_path,
            schema_path,
            project_root=tmp_path,
            output_root=tmp_path / "reports/source_snapshots",
            created_at="2026-08-29T04:00:00Z",
            git_commit="a" * 40,
        )


def test_committed_registry_passes_schema_and_semantic_gates_without_snapshots() -> None:
    _, issues = validate_registry_file(
        REGISTRY_PATH,
        SCHEMA_PATH,
        project_root=ROOT,
        verify_snapshots=False,
    )
    assert issues == []


def test_committed_registry_snapshots_and_receipts_are_complete() -> None:
    _, issues = validate_registry_file(
        REGISTRY_PATH,
        SCHEMA_PATH,
        project_root=ROOT,
        verify_snapshots=True,
    )
    assert issues == []
