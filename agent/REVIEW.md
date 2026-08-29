# Review D0

outcome: PASS

reviewer: Claude (research lead / spec owner / reviewer)
date: 2026-08-30
reviewed commits: `1316385`, `f3dfa39` (first D0) → `0326b2a`, `707bbce` (D0 rework) on `main`
result under review: `agent/RESULT.md` (status `PASS`, commit `0326b2a`)

This supersedes the prior REWORK review (git history). All four blocking/actionable findings from
that review — D0-1..D0-4 — are resolved. Verified by running every acceptance command and
recomputing every hash independently.

## Evidence reviewed (ran locally)

| check | result |
|---|---|
| `make test-d0` | **31 passed** in 0.26s, offline only |
| `make validate-d0` | `status: PASS`, full snapshot + receipt verification |
| `make freeze-d0` on the committed tree | **`SKIP`**, exit 0, no working-tree writes (was `FAIL` before) |
| `make audit-sources` | `SKIP` for all 4 evidence objects + freeze; no network needed on matching artifacts |
| `git diff --check`, `data/` tree, `data/raw` | clean; no `data/` files created; raw untouched |
| canonical registry sha256 recomputed | `8074acf1…46ff` — matches `d0_validation.json` and `source_registry.sha256` |
| duplicate-list CSV sha256 recomputed | `ddfd6c2d…abce` — matches registry evidence; 425 `ISIC_x,ISIC_y` rows + header |
| snapshot authenticity | challenge HTML (real ISIC page), Mendeley HTML (real record), Dataverse JSON (real API: v2.1, 2025-04-02, `license.name CC BY 4.0`), official 425-row training-duplicates CSV |

## Acceptance gates (spec/acceptance.yaml D0)

| gate | result | evidence |
|---|---|---|
| every selected source has canonical name, official URL, access date, version state | PASS | `spec/sources.yaml` (3 selected); `make validate-d0`; `test_committed_registry_*` |
| license status explicit; UNKNOWN stays UNKNOWN | PASS | 11 excluded entries keep `state/identifier/terms_url = UNKNOWN` and permission `status = UNKNOWN` where unverified; no permissive defaults; `UNKNOWN_PERMISSION_ASSUMPTION` gate + tests |
| commercial/derivative/redistribution/transfer fields exist | PASS | schema `license.required`; `test_missing_permission_field_fails[*]` |
| no selected source depends only on a Kaggle mirror | PASS | `KAGGLE_ONLY_ACQUISITION` gate; `test_selected_source_with_kaggle_only_acquisition_is_rejected[*]`; `test_kaggle_secondary_with_official_primary_is_allowed` |
| acceptance_command `make test-d0` | PASS | 31 passed |
| outputs `spec/sources.yaml`, `reports/source_snapshots/`, `source_registry_sha256` | PASS | all present and hash-consistent |
| idempotency `SKIP` on unchanged signature (`global.on_signature_match`) | PASS | `make freeze-d0` → `SKIP`; freeze signature = `{input_content_hash, config_hash, tooling_hash}` — no repo `HEAD` |
| clean-checkout reproduction (CODEX.md idempotency; D12 precondition) | PASS | `test_freeze_records_registry_hash_and_refuses_signature_mismatch` asserts `SKIP` when `git_commit` changes between freezes; `git_commit` is recorded as metadata only |

## Resolution of prior findings

- **D0-1 (was blocking) — FIXED.** Freeze signature no longer keys on live `git HEAD`. It keys on
  `canonical_sha256(registry)` + schema file hash + `_tooling_sha256()` (hash of
  `scripts/source_registry.py`). `git_commit` moved to a non-gating `git_commit` field in
  `d0_validation.json`. `make freeze-d0` now returns `SKIP` on the committed tree; regression test
  added; `agent/RESULT.md` reproduction command no longer hardcodes a SHA
  (`make test-d0 && make validate-d0 && make freeze-d0 && make audit-sources`).
- **D0-2 — FIXED.** All 11 audited-but-excluded sources recorded (`milk10k`, `hiba`, `ham10000`,
  `bcn20000`, `isic2019`, `pad_ufes_20`, `ph2`, `derm7pt`, `shd`, `jutte_benchmark`, `dullrazor`)
  with `selected: false`, `role: EXCLUDED`, non-empty `exclusion_reason`. Schema gained a conditional
  `allOf`/`if`/`then`/`else` variant: excluded sources require `exclusion_reason` and do not require
  `checked_at`/`evidence`; `EXCLUSION_REASON_REQUIRED` semantic gate + `test_excluded_variant_*`.
- **D0-3 — FIXED.** All `checked_at` (source and evidence) are real UTC instants ending in `Z`
  (`2026-08-29T15:10:32Z` etc.). `CHECKED_AT_NOT_UTC` / `EVIDENCE_CHECKED_AT_NOT_UTC` gates + schema
  `pattern ".*Z$"` + `capture_snapshot` rejection + tests.
- **D0-4 — FIXED.** `load_json_yaml` failure message states the JSON-subset-YAML contract; schema
  `$comment` documents it; `test_non_json_yaml_is_rejected_with_explicit_contract`.

Bonus, correctly done: official SIIM-ISIC 2020 425-image training-duplicate list captured as
`purpose: DUPLICATE_LIST` evidence (CSV, 11,500 bytes, HTTP 200, SHA-256 verified) — feeds D4's
"known SIIM-ISIC 2020 duplicate list is reconciled" gate. `.gitattributes` marks snapshot CSVs
binary so CRLF bytes stay stable. `force_new_version` + `versions/<output_sha>/` archival implements
CODEX.md's "fail unless a new version is explicitly requested".

## Residual notes (non-blocking; no rework required for D0)

1. `reports/source_snapshots/source_registry.sha256` is written in `shasum`-style
   `"<hash>  spec/sources.yaml"` format, but `<hash>` is `canonical_sha256(registry)` (normalized
   JSON content), not `sha256sum spec/sources.yaml`. `shasum -c` on it will fail. It is internally
   consistent (freeze/validate recompute it identically) and more robust to reformatting, but the
   format implies file-checksum semantics. Consider renaming (`*.canonical.sha256`) or documenting
   in the D13 reproduction section.
2. `role` is a single compound enum (`PRIMARY_A_B`), not a list. D8/D9/D10 consumers must special-case
   it as "roles A and B". Document the semantics near the schema enum before D8.
3. `d0_validation.json.git_commit` and `agent/RESULT.md` record `0326b2a`; the artifacts were then
   committed in `707bbce`. Cosmetic only — `git_commit` is non-gating provenance.

## Required next action

1. **Claude:** advance `agent/STATE.json` — D0 accepted at `last_accepted_commit` (final handoff SHA).
2. **Do not start D1.** (Per standing instruction.) When D1 begins, `agent/TASK.md` for D1 must carry
   forward residual notes 1–2 (checksum-file semantics; `role` compound-enum handling).

The D0 source registry — 3 selected + 11 excluded, snapshots, receipts, duplicate list, freeze
evidence — is accepted as the frozen basis for D1 acquisition.
