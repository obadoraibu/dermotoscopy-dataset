# Result D0

status: PASS
commit: 13163852e12798834ef4d8fee0638ee8f2ff7087

## Changed files

- `spec/sources.yaml` — selected R/A-B/C source registry with explicit provenance, access, version, license and transfer states.
- `configs/source_registry.schema.json` — formal D0 source registry schema.
- `scripts/source_registry.py`, `scripts/__init__.py` — fail-closed validation, bounded source-page snapshot receipts, SHA-256 verification and idempotent freeze tooling.
- `tests/test_d0_source_registry.py`, `tests/fixtures/d0/source_page.html` — local, network-free schema, semantic, snapshot, idempotency and payload-refusal coverage.
- `reports/source_snapshots/**` — official SIIM-ISIC 2020, Hossain v2 and DERM12345 evidence snapshots, receipts, registry hash and D0 validation report.
- `Makefile`, `pyproject.toml` — dependency-free D0 test, validate and freeze entry points.
- `agent/RESULT.md` — this execution record.

## Commands executed

- `python3 scripts/source_registry.py snapshot --source-id siim_isic_2020 ... --url https://challenge.isic-archive.com/data/`
- `python3 scripts/source_registry.py snapshot --source-id hossain_hair_masks_v2 ... --url https://data.mendeley.com/datasets/j5ywpd2p27/2`
- `python3 scripts/source_registry.py snapshot --source-id derm12345 ... --url https://dataverse.harvard.edu/api/datasets/:persistentId/?persistentId=doi:10.7910/DVN/DAXZ7P`
- `python3 scripts/source_registry.py validate`
- `make validate-d0`
- `make test-d0`
- `make freeze-d0` (first run `PASS`, repeat run `SKIP`)
- `git diff --check -- . ':!reports/source_snapshots/**/*.html'`
- `git commit -m 'D0: freeze source registry provenance'`

## Acceptance results

| gate | result | evidence |
|---|---|---|
| Every selected source has canonical name, official URL, access date and version state | PASS | `spec/sources.yaml`; validator status `PASS` |
| License state and commercial/derivative/redistribution/transfer fields are explicit | PASS | `configs/source_registry.schema.json`; `spec/sources.yaml`; schema/semantic tests |
| `UNKNOWN` remains explicit and cannot imply permissions | PASS | `test_valid_unknown_is_preserved_without_permission_assumptions`; `test_unknown_license_cannot_be_replaced_by_permissive_assumption` |
| Authoritative source/per-item terms cannot be silently overridden | PASS | `authoritative_terms_precedence: true`; `APPLY_MOST_RESTRICTIVE`; negative test |
| No selected source depends only on a Kaggle mirror | PASS | official acquisition paths for all three sources; Kaggle-only and mislabeled-host negative tests |
| Official source/terms snapshots have metadata, content markers and SHA-256 receipts | PASS | `reports/source_snapshots/**`; snapshot hashes verified by `make validate-d0` |
| D0 tooling cannot write under `data/raw/` or accept dataset payload MIME types | PASS | ZIP, CSV and raw-path negative tests; `data/raw/` unchanged |
| `make test-d0` | PASS | 14 tests passed in 0.12 s |
| Idempotency | PASS | first `make freeze-d0` returned `PASS`; identical repeat returned `SKIP` |

## Generated artifacts

- `reports/source_snapshots/source_registry.sha256`: `ac5db56605a9fe191a57f15400e66cfefed3a933be37c95a624b7f9548063a0b`
- `reports/source_snapshots/d0_validation.json`: `status=PASS`, `output_sha256=2796cf8caee5c72bbbddf1e7f20a09aebcee5a105d92ce4066454fe59392abc1`
- SIIM-ISIC 2020 snapshot SHA-256: `8cae889887358eae6b0208740331c171c81389488d07f829f47de1cf164da991`
- Hossain Hair Masks v2 snapshot SHA-256: `12ee6ad0ac254c21459bff59727d85ebc459839547f85c7b92775857ca2f4ce0`
- DERM12345 Dataverse metadata snapshot SHA-256: `fd8131649dc304fd7919acd681cd17f26661113409da5a9889ce9cd7559500aa`

## Warnings

- `agent/TASK.md` was absent. The unambiguous current task was taken from `agent/STATE.json` (`current_stage: D0`), the explicit user instruction and `agent/TASK_D0_STARTER.md`.
- License/transfer fields encode the authoritative evidence and conservative conditions; they are not a legal guarantee. Per-item/source terms retain precedence.
- Official snapshot retrieval was slow, but all three bounded requests completed with HTTP 200 and no dataset payload was downloaded.

## Unresolved issues

- None for D0.
- Existing U1 (`pseudo_high` numeric precision gate) remains untouched because it belongs to a later stage.

## Reproduction command

```bash
make test-d0 && make validate-d0 && python3 scripts/source_registry.py freeze --git-commit 13163852e12798834ef4d8fee0638ee8f2ff7087
```
