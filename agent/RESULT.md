# Result D0

status: PASS
commit: 0326b2ae6febfbdd01cdcd298eaa27e0aaf91073

## Changed files

- `scripts/source_registry.py` — canonical registry normalization/hash, UTC validation, selected/excluded variants, duplicate-list evidence support, tooling-bound freeze signatures and versioned replacement.
- `scripts/data/00_audit_sources.py` — D0-only snapshot audit entry point; verifies immutable local evidence and fetches only missing declared source documents.
- `configs/source_registry.schema.json` — documented JSON-subset YAML contract and excluded-source schema variant.
- `spec/sources.yaml` — 3 selected sources plus all 11 audited-but-excluded sources, real UTC capture timestamps and the official SIIM-ISIC duplicate-list evidence.
- `tests/test_d0_source_registry.py` — offline regression coverage for D0-1 through D0-4, checksum determinism, receipts and committed registry completeness.
- `reports/source_snapshots/**` — corrected UTC receipts, official SIIM-ISIC duplicate list, current freeze evidence and archived preceding freeze version.
- `.gitattributes` — byte-preserving treatment for immutable upstream CSV snapshots.
- `Makefile` — `audit-sources` target and explicit force-new-version support for freeze/audit.
- `agent/RESULT.md` — this D0 REWORK execution record.

## Commands executed

- `python3 scripts/source_registry.py snapshot --registry spec/sources.yaml --source-id siim_isic_2020 --snapshot-id training_duplicates_20260830 --purpose DUPLICATE_LIST --url https://isic-archive.s3.amazonaws.com/challenges/2020/ISIC_2020_Training_Duplicates.csv`
- `make test-d0`
- `make validate-d0`
- `make freeze-d0 FORCE_NEW_VERSION=1`
- `make freeze-d0`
- `make audit-sources`
- `python3 -m json.tool configs/source_registry.schema.json`
- `python3 -m json.tool spec/sources.yaml`
- `git diff --check`

## Acceptance results

| gate | result | evidence |
|---|---|---|
| Every selected source has canonical name, official URL, access date and version state | PASS | `make validate-d0`; committed-registry tests |
| License state is explicit and `UNKNOWN` remains `UNKNOWN` | PASS | schema/semantic tests and deterministic UNKNOWN round-trip test |
| Commercial, derivative, redistribution and transfer fields exist | PASS | schema required fields and parametrized negative tests |
| No selected source depends only on a Kaggle mirror | PASS | Kaggle-only rejection tests and committed registry validation |
| D0-1: freeze remains reproducible after unrelated repository commits | PASS | signature keys on canonical input/config/tooling hashes; regression test changes `git_commit` and receives `SKIP`; final `make freeze-d0` returned `SKIP` |
| D0-2: every audited exclusion is recorded | PASS | exactly 11 excluded IDs with non-empty reasons; selected evidence remains required while excluded evidence is optional |
| D0-3: capture times are real UTC instants | PASS | selected receipts and registry timestamps end in `Z`; exact committed timestamp regression |
| D0-4: JSON-subset YAML contract is explicit | PASS | schema comment, clear loader failure and non-JSON YAML negative test |
| Official duplicate-image list is frozen without image payloads | PASS | HTTP 200 CSV receipt, 11,500 bytes, SHA-256 verified by `make validate-d0` |
| `make test-d0` | PASS | 31 passed in 0.27 s; offline only |
| `make validate-d0` | PASS | `status: PASS` with all snapshots and receipts verified |
| `make audit-sources` | PASS | all 4 evidence objects and freeze returned deterministic `SKIP`; no network request needed on matching artifacts |

## Generated artifacts

- `reports/source_snapshots/source_registry.sha256`: `8074acf1e1bb8dcfdfad68ac27ca3f35b4b66e78de4775f797bdf8f2b35a46ff`
- `reports/source_snapshots/d0_validation.json`: `status=PASS`, `output_sha256=3b3f9f5163631c3312a39aa135c79468aa8c5d524c96b514990c136ed3974123`, provenance commit `0326b2ae6febfbdd01cdcd298eaa27e0aaf91073`
- `reports/source_snapshots/versions/2796cf8caee5c72bbbddf1e7f20a09aebcee5a105d92ce4066454fe59392abc1/` — immutable prior freeze report and registry checksum.
- Official SIIM-ISIC duplicate-list snapshot SHA-256: `ddfd6c2d42430bd3581f3b2116bdb1433462a7109c715a02bf7f51115fcfabce`
- SIIM-ISIC 2020 landing snapshot SHA-256: `8cae889887358eae6b0208740331c171c81389488d07f829f47de1cf164da991`
- Hossain Hair Masks v2 snapshot SHA-256: `12ee6ad0ac254c21459bff59727d85ebc459839547f85c7b92775857ca2f4ce0`
- DERM12345 Dataverse metadata snapshot SHA-256: `fd8131649dc304fd7919acd681cd17f26661113409da5a9889ce9cd7559500aa`

## Warnings

- Excluded-source license facts remain `UNKNOWN` wherever no authoritative primary terms were verified; no permissive defaults were inferred.
- The CSV snapshot preserves the official response bytes, including CRLF line endings, and is marked binary for Git line-ending safety.
- No files under `data/` were created or modified; no dataset image payloads or project annotations were produced.

## Unresolved issues

- None for D0 REWORK.

## Reproduction command

```bash
make test-d0 && make validate-d0 && make freeze-d0 && make audit-sources
```
