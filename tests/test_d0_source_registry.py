from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from scripts.source_registry import (
    RegistryError,
    canonical_registry_bytes,
    canonical_sha256,
    capture_snapshot,
    freeze_registry,
    load_json_yaml,
    normalize_registry,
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
        "publications",
        "access",
        "license",
    }.issubset(required)
    selected_variant = source["allOf"][0]["then"]
    assert {"checked_at", "evidence"}.issubset(selected_variant["required"])
    license_required = set(schema["$defs"]["license"]["required"])  # type: ignore[index]
    assert {"commercial", "derivatives", "redistribution", "transfer"}.issubset(
        license_required
    )


def test_valid_unknown_is_preserved_without_permission_assumptions(schema: dict[str, object]) -> None:
    issues = validate_registry_document(_registry(), schema, verify_snapshots=False)
    assert issues == []


def test_unknown_round_trip_and_normalizer_are_byte_deterministic() -> None:
    registry = _registry()
    first = canonical_registry_bytes(normalize_registry(registry))
    second = canonical_registry_bytes(normalize_registry(normalize_registry(registry)))
    assert first == second
    assert first.count(b'"UNKNOWN"') == canonical_registry_bytes(registry).count(b'"UNKNOWN"')

    changed = copy.deepcopy(registry)
    changed["sources"][0]["canonical_name"] = "Changed Fixture Dataset"  # type: ignore[index]
    assert canonical_sha256(registry) != canonical_sha256(changed)


def test_non_json_yaml_is_rejected_with_explicit_contract(tmp_path: Path) -> None:
    registry_path = tmp_path / "sources.yaml"
    registry_path.write_text("registry_version: 1.0.0\nstage: D0\n", encoding="utf-8")
    with pytest.raises(RegistryError, match="intentionally restricted to JSON-subset YAML"):
        load_json_yaml(registry_path)


def test_missing_required_provenance_fails_closed(schema: dict[str, object]) -> None:
    registry = _registry()
    del registry["sources"][0]["canonical_name"]  # type: ignore[index]
    issues = validate_registry_document(registry, schema, verify_snapshots=False)
    assert "SCHEMA_REQUIRED" in _codes(issues)


@pytest.mark.parametrize("field", ["official_url", "checked_at", "version"])
def test_selected_source_missing_required_provenance_field_fails(
    schema: dict[str, object], field: str
) -> None:
    registry = _registry()
    del registry["sources"][0][field]  # type: ignore[index]
    issues = validate_registry_document(registry, schema, verify_snapshots=False)
    assert issues
    if field == "checked_at":
        assert "SELECTED_CHECKED_AT_REQUIRED" in _codes(issues)


@pytest.mark.parametrize(
    "field", ["commercial", "derivatives", "redistribution", "transfer"]
)
def test_missing_permission_field_fails(schema: dict[str, object], field: str) -> None:
    registry = _registry()
    del registry["sources"][0]["license"][field]  # type: ignore[index]
    assert "SCHEMA_REQUIRED" in _codes(
        validate_registry_document(registry, schema, verify_snapshots=False)
    )


def test_excluded_variant_requires_reason_but_not_snapshot(
    schema: dict[str, object],
) -> None:
    registry = _registry()
    selected = copy.deepcopy(registry["sources"][0])  # type: ignore[index]
    selected["id"] = "selected_fixture"
    selected["canonical_name"] = "Selected Fixture Dataset"
    registry["sources"].append(selected)  # type: ignore[union-attr]
    source = registry["sources"][0]  # type: ignore[index]
    source["selected"] = False
    source["role"] = "EXCLUDED"
    source["exclusion_reason"] = "Not an independent source."
    source.pop("checked_at")
    source.pop("evidence")
    assert validate_registry_document(registry, schema, verify_snapshots=True) == []

    source["exclusion_reason"] = ""
    assert "EXCLUSION_REASON_REQUIRED" in _codes(
        validate_registry_document(registry, schema, verify_snapshots=False)
    )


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


def test_kaggle_secondary_with_official_primary_is_allowed(schema: dict[str, object]) -> None:
    registry = _registry()
    registry["sources"][0]["access"]["methods"].append(  # type: ignore[index]
        {
            "id": "documented_secondary_mirror",
            "type": "KAGGLE_MIRROR",
            "url": "https://www.kaggle.com/datasets/example/mirror",
            "selected": False,
            "requires_registration": "YES",
            "notes": "Secondary Kaggle mirror is documented but is never a primary path.",
        }
    )
    assert validate_registry_document(registry, schema, verify_snapshots=False) == []


def test_selected_permissive_license_requires_terms_snapshot(schema: dict[str, object]) -> None:
    registry = _registry([])
    license_data = registry["sources"][0]["license"]  # type: ignore[index]
    license_data["state"] = "VERIFIED"
    license_data["identifier"] = "CC BY 4.0"
    license_data["authoritative_scope"] = "DATASET_RELEASE"
    license_data["terms_url"] = "https://example.edu/dataset/v1"
    license_data["per_item_license_handling"] = "APPLY_MOST_RESTRICTIVE"
    for permission in ("commercial", "derivatives", "redistribution", "transfer"):
        license_data[permission] = {
            "status": "CONDITIONAL",
            "conditions": "Attribution required.",
        }
    issues = validate_registry_document(registry, schema, verify_snapshots=False)
    assert {"SOURCE_EVIDENCE_MISSING", "TERMS_EVIDENCE_MISSING"}.issubset(_codes(issues))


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


@pytest.mark.parametrize("receipt_field", ["sha256", "retrieved_at"])
def test_receipt_missing_integrity_or_utc_timestamp_fails(
    tmp_path: Path, schema: dict[str, object], receipt_field: str
) -> None:
    registry, receipt = _captured_fixture(tmp_path)
    receipt_path = (
        tmp_path / registry["sources"][0]["evidence"][0]["receipt_path"]  # type: ignore[index]
    )
    receipt.pop(receipt_field)
    receipt_path.write_text(json.dumps(receipt, sort_keys=True) + "\n", encoding="utf-8")
    assert "RECEIPT_MISMATCH" in _codes(
        validate_registry_document(
            registry, schema, project_root=tmp_path, verify_snapshots=True
        )
    )


def test_selected_and_evidence_timestamps_must_be_utc_z(schema: dict[str, object]) -> None:
    registry = _registry()
    registry["sources"][0]["checked_at"] = "2026-08-30T00:00:00+09:00"  # type: ignore[index]
    registry["sources"][0]["evidence"][0]["checked_at"] = (  # type: ignore[index]
        "2026-08-30T00:00:00+09:00"
    )
    issues = validate_registry_document(registry, schema, verify_snapshots=False)
    assert {"CHECKED_AT_NOT_UTC", "EVIDENCE_CHECKED_AT_NOT_UTC"}.issubset(_codes(issues))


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

    duplicate_csv = tmp_path / "duplicates.csv"
    duplicate_csv.write_text("image_name_1,image_name_2\na,b\n", encoding="utf-8")
    status, _ = capture_snapshot(
        source_id="fixture",
        snapshot_id="duplicate_list",
        purpose="DUPLICATE_LIST",
        source_url="https://example.edu/duplicates.csv",
        output_root=tmp_path / "reports/source_snapshots",
        project_root=tmp_path,
        input_file=duplicate_csv,
        content_type="text/csv",
        checked_at="2026-08-29T00:00:00Z",
    )
    assert status == "PASS"

    with pytest.raises(RegistryError, match="UTC date-time ending in Z"):
        capture_snapshot(
            source_id="fixture",
            snapshot_id="non_utc",
            purpose="SOURCE",
            source_url="https://example.edu/page",
            output_root=tmp_path / "reports/source_snapshots",
            project_root=tmp_path,
            input_file=FIXTURE_PAGE,
            content_type="text/html",
            checked_at="2026-08-30T00:00:00+09:00",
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
        "tooling_hash": report["signature"]["tooling_hash"],
    }
    assert report["git_commit"] == "a" * 40

    # An unrelated repository commit changes provenance, not the D0 equality gate.
    status, repeated = freeze_registry(
        registry_path,
        schema_path,
        project_root=tmp_path,
        output_root=tmp_path / "reports/source_snapshots",
        created_at="2026-08-29T03:00:00Z",
        git_commit="b" * 40,
    )
    assert status == "SKIP"
    assert repeated["output_sha256"] == report["output_sha256"]
    assert repeated["git_commit"] == "a" * 40

    # Equivalent JSON formatting has the same canonical registry content hash.
    registry_path.write_bytes(canonical_registry_bytes(registry))
    status, reformatted = freeze_registry(
        registry_path,
        schema_path,
        project_root=tmp_path,
        output_root=tmp_path / "reports/source_snapshots",
        created_at="2026-08-29T03:30:00Z",
        git_commit="c" * 40,
    )
    assert status == "SKIP"
    assert reformatted["source_registry_sha256"] == canonical_sha256(registry)

    changed = copy.deepcopy(registry)
    changed["sources"][0]["canonical_name"] = "Changed Fixture Dataset"  # type: ignore[index]
    registry_path.write_text(json.dumps(changed, indent=2) + "\n", encoding="utf-8")
    with pytest.raises(RegistryError, match="different stage signature"):
        freeze_registry(
            registry_path,
            schema_path,
            project_root=tmp_path,
            output_root=tmp_path / "reports/source_snapshots",
            created_at="2026-08-29T04:00:00Z",
            git_commit="a" * 40,
        )

    status, replacement = freeze_registry(
        registry_path,
        schema_path,
        project_root=tmp_path,
        output_root=tmp_path / "reports/source_snapshots",
        created_at="2026-08-29T05:00:00Z",
        git_commit="d" * 40,
        force_new_version=True,
    )
    assert status == "PASS"
    assert replacement["git_commit"] == "d" * 40
    archive = (
        tmp_path
        / "reports/source_snapshots/versions"
        / report["output_sha256"]
        / "d0_validation.json"
    )
    assert archive.is_file()


def test_committed_registry_passes_schema_and_semantic_gates_without_snapshots() -> None:
    _, issues = validate_registry_file(
        REGISTRY_PATH,
        SCHEMA_PATH,
        project_root=ROOT,
        verify_snapshots=False,
    )
    assert issues == []


def test_committed_registry_records_all_selected_and_excluded_sources() -> None:
    registry = load_json_yaml(REGISTRY_PATH)
    sources = registry["sources"]
    selected = {source["id"] for source in sources if source["selected"]}
    excluded = {source["id"] for source in sources if not source["selected"]}

    assert selected == {"siim_isic_2020", "hossain_hair_masks_v2", "derm12345"}
    assert excluded == {
        "milk10k",
        "hiba",
        "ham10000",
        "bcn20000",
        "isic2019",
        "pad_ufes_20",
        "ph2",
        "derm7pt",
        "shd",
        "jutte_benchmark",
        "dullrazor",
    }
    assert all(source["exclusion_reason"].strip() for source in sources if not source["selected"])
    assert all("checked_at" not in source for source in sources if not source["selected"])
    assert all("evidence" not in source for source in sources if not source["selected"])


def test_committed_capture_timestamps_are_real_utc_instants() -> None:
    registry = load_json_yaml(REGISTRY_PATH)
    expected = {
        "siim_isic_2020": "2026-08-29T15:10:32Z",
        "hossain_hair_masks_v2": "2026-08-29T15:12:09Z",
        "derm12345": "2026-08-29T15:40:35Z",
    }
    for source in (item for item in registry["sources"] if item["selected"]):
        assert source["checked_at"] == expected[source["id"]]
        for evidence in source["evidence"]:
            assert evidence["checked_at"].endswith("Z")


def test_committed_registry_snapshots_and_receipts_are_complete() -> None:
    _, issues = validate_registry_file(
        REGISTRY_PATH,
        SCHEMA_PATH,
        project_root=ROOT,
        verify_snapshots=True,
    )
    assert issues == []
