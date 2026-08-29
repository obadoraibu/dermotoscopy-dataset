# Review D0

outcome: REWORK

reviewer: Claude (research lead / spec owner / reviewer)
date: 2026-08-30
reviewed commits: `1316385` (freeze source registry provenance), `f3dfa39` (record acceptance evidence) on `main`
result under review: `agent/RESULT.md` (status `PASS`)

## Evidence reviewed

- `agent/RESULT.md`, `spec/sources.yaml`, `configs/source_registry.schema.json`,
  `scripts/source_registry.py`, `tests/test_d0_source_registry.py`, `Makefile`, `pyproject.toml`.
- All three snapshots + receipts re-hashed locally (`shasum -a 256`) → match `spec/sources.yaml`,
  the receipts, `source_registry.sha256` and `d0_validation.json`.
- Snapshot authenticity spot-checked:
  - `siim_isic_2020`: genuine `challenge.isic-archive.com/data/` page (real Sentry CDN, GA tag
    `G-CH3R8SVJ79`, Bulma, ISIC navbar); contains `10.34970/2020-ds01` and the CC BY-NC 4.0 text.
  - `hossain_hair_masks_v2`: genuine Mendeley Data record (react-helmet citation metadata, exact
    dataset description, `citation_doi 10.17632/j5ywpd2p27.2`, `citation_volume 2`); contains
    "CC BY 4.0".
  - `derm12345`: genuine Harvard Dataverse metadata API JSON — `latestVersion.versionNumber 2`,
    `versionMinorNumber 1`, `releaseTime 2025-04-02T10:46:10Z`,
    `license {"name":"CC BY 4.0","uri":"http://creativecommons.org/licenses/by/4.0"}`.
- Ran locally: `make test-d0` → 14 passed. `make validate-d0` → `status PASS`.
  `make freeze-d0` → **FAIL** (see defect D0-1).

## Acceptance gates

| gate (spec/acceptance.yaml D0) | result | evidence |
|---|---|---|
| every selected source has canonical name, official URL, access date, version state | PASS | `spec/sources.yaml`; `make validate-d0` PASS; `test_committed_registry_*` |
| license status explicit; UNKNOWN stays UNKNOWN | PASS | `UNKNOWN_PERMISSION_ASSUMPTION` / `UNKNOWN_LICENSE_INCONSISTENT` gates + tests; 3 selected sources all `state: VERIFIED` with terms snapshots |
| commercial/derivative/redistribution/transfer fields exist | PASS | schema `license.required`; every source carries all four permission objects |
| no selected source depends only on a Kaggle mirror | PASS | `KAGGLE_ONLY_ACQUISITION` / `KAGGLE_OFFICIAL_URL` gates + 2 parametrised tests; no Kaggle path present |
| `make test-d0` (acceptance_command) | PASS | 14 passed in 0.15s |
| outputs: `spec/sources.yaml`, `reports/source_snapshots/`, `source_registry_sha256` | PASS | all present; `source_registry.sha256` = `ac5db566…063a0b` matches recomputation |
| idempotency `SKIP` on unchanged signature (`global.on_signature_match`) | **FAIL** | `make freeze-d0` on the committed state raises "D0 validation report exists with a different stage signature" |
| clean-checkout reproduction (CODEX.md idempotency rule; D12 precondition) | **FAIL** | reproduction only succeeds with a hardcoded stale `--git-commit 13163852…`; the documented `make freeze-d0` does not |

## Defects / blockers

### D0-1 (REWORK, blocking sign-off) — freeze signature keys on live `HEAD`, so the stage is not reproducible

`freeze_registry` puts `git_commit` (live `git rev-parse HEAD`, or a passed value) into the
equality-compared `signature`. The committed `d0_validation.json` recorded
`git_commit = 1316385…` (the first D0 commit). HEAD is now `f3dfa39…` (the evidence commit that
*contains* `d0_validation.json`). Therefore:

- `make freeze-d0` on the exact committed tree → `FAIL` (`exit 2`), not `SKIP`.
- The `SKIP` / idempotency path is unreachable for the rest of the project, because every later
  commit changes `HEAD`.
- `agent/RESULT.md`'s reproduction command hardcodes `--git-commit 13163852…`; a clean checkout
  cannot rerun D0 without first learning that SHA out of band.

This contradicts `CODEX.md` ("same input hash + config hash + code commit ⇒ SKIP") and the D12
gate "clean checkout can reproduce logical manifest and split hashes".

Fix direction (no scientific change): make the `SKIP` decision compare on
`input_content_hash` + `config_hash` (+ optionally a hash of the D0 tooling files) only; record
`git_commit` as provenance metadata, not part of the equality gate. Or bind the signature to the
commit/hash of the D0 *tooling* (`scripts/source_registry.py`, schema), not repo `HEAD`. Update the
`make freeze-d0` target and the RESULT.md reproduction command accordingly. Add a test that
`freeze` returns `SKIP` after an unrelated commit changes `HEAD`.

### D0-2 (REWORK) — audited-but-excluded sources are not recorded

`spec/sources.yaml` contains only the 3 selected sources. `docs/deep-research-report.md`
("Verified source… audit", "Final technical decisions" #3, Definition of Done) and the Dataset Card
tables (Table 1/2/3, built at D13 from frozen artifacts) require the considered-and-rejected
sources to be on record with an explicit reason: `milk10k`, `hiba`, `ham10000`, `bcn20000`,
`isic2019`, `pad_ufes_20`, `ph2`, `derm7pt`, `shd`, `jutte_benchmark`, `dullrazor`. The schema
already reserves `role: EXCLUDED` / `EXTENDED_QA` but no entries use them, and its `required`
list (`evidence` min 1, full `license` block, `authoritative_terms_precedence: const true`) is not
satisfiable for an excluded source without a snapshot — so the schema needs an `excluded` variant
(evidence optional; `license.state: UNKNOWN` acceptable; `exclusion_reason` required and non-empty).

### D0-3 (REWORK, minor) — evidence timestamps are a non-UTC placeholder

All receipts / `checked_at` = `2026-08-29T00:00:00+09:00`. The real capture was ~`2026-08-29T15:47Z`
(`d0_validation.json.created_at`). `_utc_now()` exists and yields a proper `…Z` value. Record the
actual retrieval instant in UTC; the "access date" gate should reflect a true capture time.

### D0-4 (REWORK, minor) — `spec/sources.yaml` is JSON, not YAML

Deliberate and documented (dependency-free bootstrap), but `load_json_yaml` only does `json.loads`,
so the file silently stops loading if anyone later edits it with real YAML syntax. Either commit to
a YAML parser once deps exist, or rename to `spec/sources.json` and keep `spec/sources.yaml` as a
generated mirror, or add a guard/test that rejects non-JSON-subset YAML with a clear message.

### D0-5 (note, not blocking) — cosmetic deviations from the intended task

- `role` is a single enum (`PRIMARY_A_B`) rather than a `roles: [A, B]` list; downstream D8/D9/D10
  consumers must special-case the compound value. Acceptable if documented in the schema.
- Make targets are `validate-d0` / `freeze-d0` (fine) but there is no `audit-sources` alias; not
  required by `spec/acceptance.yaml` (`make test-d0` only).

## Coordination issue for the human (outside Codex's control)

Codex ran on `main` and correctly noted "`agent/TASK.md` was absent" — it built to
`agent/TASK_D0_STARTER.md`. The detailed `agent/TASK.md` (Appendix A: the exclusion list, explicit
roles, UTC timestamps), `agent/AUDIT_D0.md`, and the confirmed **U1/U2 resolutions**
(`spec/acceptance.yaml` `precommit.pseudo_high_gate`; D7/D13 gates; `spec/unresolved.yaml`) are all
committed only on branch `claude/dermoscopy-audit-d0-task-40fa77` and never reached `main`.
`main`'s `spec/acceptance.yaml` still says `unresolved_precommit … value: null`.

D0-2 in particular is a direct consequence: the STARTER does not ask for the exclusion list; the
real `agent/TASK.md` does. These branches must be reconciled before D0 rework and before D1.

## Required next action

1. **Human:** decide the hand-off channel and merge branch
   `claude/dermoscopy-audit-d0-task-40fa77` (real `agent/TASK.md`, `agent/AUDIT_D0.md`,
   `agent/REVIEW.md`, U1/U2 spec resolutions) into `main` so Codex works from the intended task and
   the frozen `pseudo_high` gate.
2. **Codex (D0 rework, on `main` after step 1):**
   - Fix D0-1: freeze `SKIP` must not key on repo `HEAD`; make `make freeze-d0` return `SKIP` on the
     committed tree; add a regression test; fix the RESULT.md reproduction command.
   - Fix D0-2: add the 11 excluded sources per `agent/TASK.md` Appendix A; extend the schema with an
     `excluded` variant (`exclusion_reason` required).
   - Fix D0-3 and D0-4.
   - Re-run `make test-d0`, `make validate-d0`, `make freeze-d0`; update `agent/RESULT.md`.
3. **Claude:** re-review; on PASS, advance `agent/STATE.json` to D0 accepted and open D1.

The 3 selected-source registry entries and their snapshots are verified correct and do **not** need
to be rebuilt.
