# Task D0 — Research freeze: source registry, snapshots, validator

## Objective

Produce the machine-readable, content-addressed **source registry** that freezes, for every dataset
source considered for Dataset v1: identity, official location, frozen version state, access method,
and license / redistribution / transfer status — together with dated, integrity-checked snapshots of
each selected source's landing page and terms page. **No dataset image payloads are acquired in D0.**

Scope is exactly the four D0 hard gates in `spec/acceptance.yaml`:

1. every selected source has canonical name, official URL, access date and version state;
2. license status is explicit; `UNKNOWN` stays `UNKNOWN`;
3. commercial / derivative / redistribution / transfer fields exist;
4. no selected source depends only on a Kaggle mirror.

Do **not** implement acquisition, decoding, manifests, image hashing, or any later-stage logic.

## Inputs

- `docs/deep-research-report.md` — authoritative for source selection, roles, DOIs, URLs and license
  findings. Relevant sections: "Verified source, hair-specific and licensing audit" (the identity /
  paper / access / licensing tables), "Critical redistribution matrix", "Final technical decisions"
  items 1–3 and 28, "Reproducible source commands".
- `docs/contract.pdf` — Stage-1 scope ("Сбор дерматоскопических изображений из открытых источников",
  "Отсутствие дубликатов и повреждённых изображений") and full transfer of intellectual-property
  rights to the customer (clause 5). D0 implication: per-source `redistribute_source_images` and
  `transfer_prepared_dataset` status must be explicit, because the deliverable transfers rights only
  over project-created artifacts — never over upstream image licenses.
- `spec/acceptance.yaml` — `stages.D0`, `global` (D0 is unaffected by `precommit.pseudo_high_gate`).
- `agent/STATE.json`.
- **Appendix A of this task** — the authoritative source facts to encode, each traceable to
  `docs/deep-research-report.md`.
- Live official source pages — for snapshot capture only (`make audit-sources`).

## Allowed edits

- `scripts/**` — registry loader / normalizer / validator; `scripts/data/00_audit_sources.py`
  (snapshot + receipt capture).
- `tests/**`.
- `spec/sources.yaml` — **create and populate**. This task explicitly authorizes Codex to author
  this one file under `spec/`; its schema and values must conform to Appendix A and
  `docs/deep-research-report.md`.
- `configs/**` — only if a config/loader file is genuinely needed.
- `Makefile`, `pyproject.toml`, `uv.lock`.
- `reports/source_snapshots/**` (generated), including `reports/source_snapshots/source_registry.sha256`.
- `agent/RESULT.md`.

## Forbidden edits

- `CLAUDE.md`, `AGENTS.md` (a.k.a. `CODEX.md`).
- `spec/acceptance.yaml`, `spec/unresolved.yaml`, `docs/UNRESOLVED.md`.
- `docs/deep-research-report.md`, `docs/contract.pdf`, `docs/architecture.md`.
- `agent/TASK.md`, `agent/STATE.json`, `agent/AUDIT_D0.md`, `agent/*TEMPLATE*.md`.
- Anything under `data/`. No image payloads anywhere in the tree.

## Required implementation

1. **Registry schema.** Define an explicit, validated schema for `spec/sources.yaml`. Each source
   entry carries at least:
   - `key` (namespaced slug, e.g. `isic2020`), `canonical_name`, `official_name`
   - `selected` (bool); `roles` (list ⊆ {`R`,`A`,`B`,`C`}, non-empty iff `selected: true`);
     `exclusion_reason` (non-empty string iff `selected: false`)
   - `official_url`, `terms_of_use_url`
   - `version_state` — a frozen identifier (challenge-year collection id, DOI version, dated release).
     The literal `latest` is forbidden.
   - `paper_doi` (nullable → `UNKNOWN` allowed), `dataset_doi` (nullable → `UNKNOWN`)
   - `access_method` (enum incl. `isic_cli`, `mendeley_download_all`, `harvard_dataverse_bundle`,
     `direct_bundle`, `http`); `registration_required` (`YES`/`NO`/`UNKNOWN`)
   - `acquisition_paths` — ordered list; each `{type, url}`; `kaggle_mirror` is a valid `type`
     but see gate 4
   - `license` — normalized token: `CC0-1.0`, `CC-BY-4.0`, `CC-BY-NC-4.0`, `CC-BY` (version unknown),
     `custom`, `UNKNOWN`
   - `commercial_use`, `derivative_annotations`, `redistribute_source_images`,
     `transfer_prepared_dataset` — each `YES` / `NO` / `YES_WITH_CONDITIONS` / `UNKNOWN`
   - `license_transfer_status` — enum {`distributable`, `noncommercial_only`, `nonredistributable`,
     `unknown`}
   - `checked_at` — UTC ISO-8601 timestamp of the snapshot run that backs this entry
   - `source_ref` — pointer(s) into `docs/deep-research-report.md` for non-obvious fields
   - `notes` — free text; provenance caveats
2. **`UNKNOWN` preservation.** `UNKNOWN` is a first-class value. The loader/validator must never
   substitute a default, infer a permissive value, or coerce `UNKNOWN` → `NO` / `YES` / `clean`.
   A round-trip (load → normalize → dump) keeps every `UNKNOWN` verbatim.
3. **No aggregate-license override.** For a `selected` source, an asserted permissive `license` must
   be backed by that source's own `terms_of_use_url` **and** a captured snapshot of it. An ISIC
   challenge-bundle / Archive-collection aggregate license may not be applied where the report
   records per-source or per-image terms as authoritative.
4. **Kaggle-only rejection.** A `selected: true` source whose `acquisition_paths` contains no entry
   with `type != kaggle_mirror` is a hard validation failure. A non-Kaggle primary path with a
   Kaggle secondary path is allowed but must be flagged in `notes`.
5. **Snapshot + receipt tool** — `scripts/data/00_audit_sources.py --config spec/sources.yaml`.
   For each `selected` source, fetch `official_url` and `terms_of_use_url` (HTML/JSON only, no
   payloads); for `isic2020` also fetch the official SIIM-ISIC 2020 duplicate-image list. Write to
   `reports/source_snapshots/<key>/`:
   - the raw response body (`.html` / `.json`)
   - a receipt: `{url, http_status, retrieved_at_utc, content_sha256, content_type, bytes, local_path}`
   - on any non-2xx, or a redirect to an unexpected host: record it, set
     `snapshot_status: FAILED` for that source, and **do not** follow to a mirror.
6. **Registry checksum.** Emit `reports/source_snapshots/source_registry.sha256` = SHA-256 of the
   canonical (sorted-key, fixed-format) serialization of `spec/sources.yaml`. Re-running with
   unchanged inputs reproduces identical registry bytes and identical hash.
7. **Idempotency.** If `spec/sources.yaml` + config + code commit are unchanged and outputs exist
   with a matching signature → `SKIP`. If an output exists with a different signature → `FAIL`
   unless `--force-new-version`. Never overwrite a mismatching output.
8. **Tests** — `tests/`, offline, fixture-driven; **no network in unit tests**:
   - a valid fixture registry passes
   - each hard-gate violation fails with a specific error: missing `official_url` / `checked_at` /
     `version_state` on a selected source; any of the four
     commercial/derivative/redistribution/transfer fields absent; `license` absent;
     `selected: false` with empty `exclusion_reason`; `selected: true` with empty `roles`
   - `UNKNOWN` round-trips unchanged and is never coerced
   - a Kaggle-only selected source is rejected; a non-Kaggle + Kaggle-secondary source is flagged,
     not rejected
   - a permissive `license` with no `terms_of_use_url` / snapshot is rejected
   - receipt schema: missing `content_sha256` or `retrieved_at_utc` fails
   - the registry checksum is stable across re-serialization and changes when any field changes
   - the normalizer is deterministic (run twice → byte-identical)
9. **Make targets.** `make test-d0` runs the offline suite only. `make audit-sources` runs the
   network snapshot capture (separate target; may BLOCK — see Failure behavior).

## Required outputs

- `spec/sources.yaml` — populated per Appendix A: the 3 selected sources (`isic2020` roles `[A, B]`;
  `hossain500` role `[R]`; `derm12345` role `[C]`) plus every audited-but-excluded source in
  Appendix A with `selected: false` and a non-empty `exclusion_reason`.
- `scripts/**` — schema, loader/normalizer, validator, `00_audit_sources.py`.
- `tests/**` and a passing `make test-d0`.
- `reports/source_snapshots/<key>/` — bodies + receipts for every selected source (landing + terms;
  plus the ISIC-2020 duplicate list).
- `reports/source_snapshots/source_registry.sha256`.
- `Makefile` targets `test-d0` and `audit-sources`; `pyproject.toml` / `uv.lock` updated if deps added.
- `agent/RESULT.md`.

## Acceptance commands

```bash
make test-d0
make audit-sources   # network; may BLOCK — see Failure behavior
```

## Hard invariants

- No dataset image payload is downloaded in D0 — only HTML/JSON landing pages, terms pages, and the
  ISIC-2020 duplicate list.
- `UNKNOWN` is never replaced by a permissive assumption, a default, or `NO`.
- No secondary / aggregate / collection license silently overrides a source's own authoritative
  terms; every asserted `license` on a selected source is backed by that source's
  `terms_of_use_url` snapshot.
- No `selected: true` source depends only on a Kaggle mirror.
- `derm12345` has `roles: [C]` and `notes` recording that it is external-only and mirrored
  (Harvard Dataverse + ISIC) = **one logical source**; it must remain isolatable downstream.
- `isic2020` has `roles: [A, B]` — one physical source, two logical roles; `version_state` pins the
  2020 challenge **training** collection (id `70`, to be re-verified at D1), not an Archive
  collection name.
- Output is deterministic and content-addressed; a mismatching pre-existing output fails rather than
  being overwritten.
- Zero project-created annotations of any kind — the registry carries license / provenance only.

## Failure behavior

- Any required provenance field missing on a `selected` source → **FAIL closed**; `agent/RESULT.md`
  lists the exact missing fields. Do not invent values.
- Network unavailable or blocked for `make audit-sources` → that step is **BLOCKED**:
  `agent/RESULT.md` status `BLOCKED` for the snapshot deliverable, listing every URL required; the
  schema + validator + `make test-d0` portion still runs and is reported PASS/FAIL independently.
- A source's license genuinely indeterminate (e.g. HIBA) → keep `selected: false`,
  `license: UNKNOWN`, `license_transfer_status: unknown`, `exclusion_reason` set. Do not guess.
- Upstream `official_url` returns non-2xx or redirects off-host → record it, set
  `snapshot_status: FAILED`, do not fall back to a mirror; overall status `BLOCKED` if a selected
  source cannot be snapshotted.

## Deliverable format

Write `agent/RESULT.md` per the repository result schema: `status: PASS | FAIL | BLOCKED`, commit
SHA, changed files, commands executed, an acceptance table (`gate | result | evidence`) covering the
four D0 hard gates + `make test-d0` + the snapshot capture, generated artifacts (including the
`source_registry.sha256` value), warnings, unresolved issues, and the exact reproduction command.

---

## Appendix A — Authoritative source facts

Transcribe these into `spec/sources.yaml`. Every value is traceable to `docs/deep-research-report.md`
("Verified source… audit" tables, "Critical redistribution matrix", "Final technical decisions").
Claude verifies each field against the report and the captured snapshots during review — a value
copied here is a seed, not evidence. Where the report says `UNKNOWN` / `NOT VERIFIED`, keep
`UNKNOWN`. Fill `checked_at` from the actual snapshot run.

### Selected — v1

**`isic2020`**
- canonical_name: SIIM-ISIC 2020 Challenge Dataset (training set)
- roles: `[A, B]`  (A = real-hair corpus; B = high-confidence clean subset → synthetic parents; same physical source)
- official_url: `https://challenge.isic-archive.com/data/`  (2020 challenge)
- terms_of_use_url: the 2020 challenge data/terms page (capture whatever that page states)
- version_state: 2020 Challenge **training** collection, ISIC collection id `70` (re-verify via `isic collection list` at D1 — not in D0 scope)
- paper_doi: `10.1038/s41597-021-00815-z`   dataset_doi: `10.34970/2020-ds01`
- access_method: `isic_cli` (also `direct_bundle`); registration_required: `NO` (challenge downloads)
- acquisition_paths: `[{type: isic_cli, url: https://challenge.isic-archive.com/data/}, {type: direct_bundle, url: <challenge bundle>}]`  — **no Kaggle**
- license: `CC-BY-NC-4.0`
- commercial_use: `NO`; derivative_annotations: `YES_WITH_CONDITIONS` (NC); redistribute_source_images: `YES_WITH_CONDITIONS` (NC); transfer_prepared_dataset: `YES_WITH_CONDITIONS` (NC)
- license_transfer_status: `noncommercial_only`
- notes: 33,126 training JPEGs; patient_id present; lesion_id present in metadata **v2**; official duplicate list of **425** images (capture it; downstream D4 reconciles it). Acquisition (D1) must pin an explicit `isic-cli` version and re-verify collection `70`.

**`hossain500`**
- canonical_name: A skin lesion hair mask dataset with fine-grained annotations (v2)
- roles: `[R]`  (public reference hair masks — training/calibration + independent Dice/IoU reference)
- official_url: `https://data.mendeley.com/datasets/j5ywpd2p27/2`
- terms_of_use_url: the Mendeley Data record's licence section (CC BY 4.0)
- version_state: Mendeley Data **v2**, dataset DOI `10.17632/j5ywpd2p27.2`
- paper_doi: `10.1016/j.dib.2023.109249`   dataset_doi: `10.17632/j5ywpd2p27.2`
- access_method: `mendeley_download_all`; registration_required: `NO` apparent
- acquisition_paths: `[{type: mendeley_download_all, url: https://data.mendeley.com/datasets/j5ywpd2p27/2}]`
- license: `CC-BY-4.0`
- commercial_use: `YES_WITH_CONDITIONS` (attribution); derivative_annotations: `YES`; redistribute_source_images: `YES_WITH_CONDITIONS` (underlying images are a CC0 ISIC-2018 subset); transfer_prepared_dataset: `YES_WITH_CONDITIONS`
- license_transfer_status: `distributable`
- notes: 500 dermoscopic images + binary hair masks (white = hair). Images hand-picked from CC0-licensed ISIC 2018; **original ISIC filenames retained** → must be cross-linked and deduped against any ISIC-2018-derived data at D4/D5. No published inter-annotator reliability → treat as *public reference labels*, not gold standard.

**`derm12345`**
- canonical_name: DERM12345 — a large, multisource dermatoscopic skin-lesion dataset with 40 subclasses
- roles: `[C]`  (external real-world test — **quarantined** from all training/calibration)
- official_url: Harvard Dataverse record for DOI `10.7910/DVN/DAXZ7P` (also mirrored in ISIC — treat Harvard + ISIC as one logical source, not two domains)
- terms_of_use_url: the Dataverse record's licence/terms section
- version_state: frozen Harvard Dataverse release, dataset DOI `10.7910/DVN/DAXZ7P`
- paper_doi: `10.1038/s41597-024-04104-3`   dataset_doi: `10.7910/DVN/DAXZ7P`
- access_method: `harvard_dataverse_bundle`; registration_required: `NO` for public data
- acquisition_paths: `[{type: harvard_dataverse_bundle, url: <Dataverse record>}]`
- license: `CC-BY`  (report states "CC BY"; record exact version from the snapshot, keep `UNKNOWN` for the point version if the page does not state it)
- commercial_use: `YES_WITH_CONDITIONS` (attribution); derivative_annotations: `YES_WITH_CONDITIONS`; redistribute_source_images: `YES_WITH_CONDITIONS`; transfer_prepared_dataset: `YES_WITH_CONDITIONS`
- license_transfer_status: `distributable`
- notes: 12,345 dermoscopic JPEGs; 1,627 patients; patient_id present; dermoscopy-only. Authors removed 280 raw duplicate files during construction. External-only: must be absent from training/calibration; cross-source dedup vs `isic2020` is mandatory at D4/D8/D10.

### Audited — NOT selected for v1 (record with `selected: false` + `exclusion_reason`)

| key | exclusion_reason (summarise from the report) |
|---|---|
| `milk10k` | Extended-QA source only — MONET concept probabilities, not pixel hair masks; not required for v1 frozen gates. `CC-BY-NC-4.0`; dataset_doi `10.34970/648456`. |
| `hiba` | Licence `UNKNOWN` in verified material — needs separate legal clearance before any inclusion. dataset_doi `10.34970/587329`; `license_transfer_status: unknown`. |
| `ham10000` | Nested in ISIC 2018 Task 3 / ISIC 2019; not an independent cohort; cross-source leakage risk. |
| `bcn20000` | Component of the ISIC 2019 aggregate; not independent; acquisition-site confounds. |
| `isic2019` | Explicitly aggregates BCN20000 + HAM10000 + MSK; would inject overlap/leakage; not an independent source. |
| `pad_ufes_20` | Clinical smartphone modality, not dermoscopy. |
| `ph2` | Redistribution and commercial use prohibited; research/education only; 200 images; not needed for the core build. |
| `derm7pt` | Mixed clinical/dermoscopy; dataset licence NOT VERIFIED. |
| `shd` | Research Use Agreement prohibits derivative works and redistribution — cannot build a transferable derived dataset from it. |
| `jutte_benchmark` | No verified openly downloadable package (data "available upon reasonable request"); literature precedent only. paper_doi `10.1117/1.JBO.29.11.116003`. |
| `dullrazor` | 1997 hair-removal algorithm/paper; no canonical downloadable dataset; classical detector component only. |

### Out of D0 scope (do not implement here)

`isic-cli` install / version pin and collection-`70` re-verification → D1. Any parquet manifest,
image hashing, decoding → D2+. The `pseudo_high` precision + coverage gate is resolved
(`spec/acceptance.yaml` `precommit.pseudo_high_gate`) and applies at D7 — it does not affect D0.
