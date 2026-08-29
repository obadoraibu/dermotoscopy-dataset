# Scaffold audit — pre-D0

date: 2026-08-29
auditor: Claude (research lead / spec owner / reviewer)
inputs read in full: `docs/contract.pdf`, `docs/deep-research-report.md`, `spec/acceptance.yaml`,
`spec/unresolved.yaml`, `agent/STATE.json`, `CLAUDE.md`, `AGENTS.md`, `docs/architecture.md`,
`docs/UNRESOLVED.md`, all `agent/*TEMPLATE*` and `agent/TASK_D0_STARTER.md`.

## Verdict

**No critical contradiction blocks issuing D0.** The scaffold faithfully encodes the research
report for D0's scope. `agent/TASK.md` for D0 has been written.

Two items require a human decision, but **neither blocks D0 or D1–D4** — they gate D7 and D13
respectively. Recorded as `U1` (updated) and `U2` (new) in `spec/unresolved.yaml`.

## Consistency checks that PASS (scaffold vs research report vs contract)

| Check | Result |
|---|---|
| Four logical layers R/A/B/C | `spec/acceptance.yaml` targets + stages match report Executive summary and Final decisions #1–6 |
| Recommended targets (A 4000 / R 500 / B 6000 / synthetic 14400 / C 800) | exact match, incl. synthetic split 4200×3 + 900×1 + 900×1 = 14400 |
| D5 reference allocation 300/100/100 by leakage-safe groups | matches report "Reference split and automatic calibration" |
| D10 split 70/15/15, leakage constraints over stratification | matches report "Split protocol" |
| D9 depends on D5 + D8 + **D10** (split before synthesis) | matches report Executive summary, mermaid, and the labelled correction in `docs/architecture.md`; report backlog table's D9-before-D10 ordering is the inconsistency the scaffold explicitly resolves |
| Zero project-created manual annotation; `has_hair` tri-state; UNKNOWN preserved; frozen test never used for tuning; DERM12345 isolated; SAM2 optional; pseudo_medium/low never GT; synthetic morphology fitted not hand-entered | consistent across `CLAUDE.md`, `AGENTS.md`, `docs/architecture.md`, `spec/acceptance.yaml` |
| Contract Stage-1 scope ("сбор из открытых источников", "отсутствие дубликатов и повреждённых изображений", "описание структуры датасета") | covered by D0–D4 + D13; delivery is by email to the customer (contract 4.1), a human step at D12/D13 |
| Contract clause 5 (full IP transfer to customer) vs upstream image licenses | consistent with the report's "manifests/scripts, not source images" transfer model and per-source `license_transfer_status`; D0 hard gates already require the commercial/derivative/redistribution/transfer fields |
| Contract "полнота и корректность разметки" | reconciled by the report: automatic pseudo-annotation + third-party public reference masks (Hossain) + frozen QA gates, not manual labelling |

## Non-blocking issues (housekeeping / later stages)

- **N1** `AGENTS.md` is internally titled "CODEX.md" and is referenced as `CODEX.md` in `CLAUDE.md`,
  `docs/architecture.md` and `agent/TASK_D0_STARTER.md`. No such file exists. Rename or fix the
  three references. No scientific impact.
- **N2** `.DS_Store` and `docs/.DS_Store` are tracked in git (commit `5c21464`). Add `.gitignore`.
- **N3** Two unresolved-issue registries: `spec/unresolved.yaml` (authoritative per `CLAUDE.md`) and
  `docs/UNRESOLVED.md` (prose mirror). Kept in sync in this pass; risk of future drift.
- **N4** Path: the report puts the source registry at `configs/sources.yaml`; the scaffold
  (`spec/acceptance.yaml`, `docs/architecture.md`, starter) uses `spec/sources.yaml`. Scaffold wins;
  `agent/TASK.md` pins `spec/sources.yaml`.
- **N5** `agent/TASK_D0_STARTER.md` under-specifies the D0 Claude/Codex split and does not name the
  concrete source list, role vocabulary, `license_transfer_status` enum, multi-role sources
  (`isic2020` = A+B), or the DERM12345 "one logical source" rule. `agent/TASK.md` fixes all of this
  (see its Appendix A).
- **N6** `isic-cli` version pin (report: 12.5.2, 2026-05-25) and re-verification of ISIC collection
  `70` belong to D1 acquisition, not D0. Noted in the task, deferred.

## Decisions required from the human (do not block D0) — BOTH RESOLVED 2026-08-29

Resolution recorded in `spec/acceptance.yaml` (`precommit.pseudo_high_gate`; D7 and D13
`hard_gates`), `spec/unresolved.yaml` and `docs/UNRESOLVED.md`.

- **U1 — RESOLVED.** Gate = pixel-precision lower-95%-CI ≥ 0.90 **and** usable `pseudo_high`
  coverage ≥ 0.30 of predicted positives (report recommendation adopted verbatim). Frozen; not to be
  tuned on the frozen test.
- **U2 — RESOLVED.** Hair-primary scope kept; non-hair artifacts stay as automatic flags; D13 must
  report artifact-flag coverage per source and per split.

### Original write-up (for the record)

- **U1 — `pseudo_high` precision gate.** `spec/acceptance.yaml` / `spec/unresolved.yaml` mark this
  `UNRESOLVED_FROM_SOURCE` with `value: null`. The research report **does** supply a usable
  recommendation: *pixel-precision lower bound of the 95% bootstrap CI ≥ 0.90*, together with
  *usable pseudo-high coverage ≥ 30% of predicted positives* ("Annotation-free QA"; "Final technical
  decisions"). It is explicitly a project quality requirement, not a published metric. **Recommend:**
  adopt the report's recommendation as the precommitted gate now, before any D6/D7 work; or set a
  different explicit value. Must be frozen before D7 frozen-test evaluation and never tuned on that
  test. Conservative path until then: D0–D6 proceed, D7 stays BLOCKED.
- **U2 — artifact-type breadth.** `docs/contract.pdf` Stage-1 quality requirement lists "разнообразие
  типов артефактов". The report deliberately scopes v1 to **hair** as the primary artifact, with
  non-hair artifacts (`has_ruler` / `has_marker` / `has_bubbles` / `has_border` / `has_reflection` …)
  kept only as lightweight automatic flags. **Recommend:** keep hair-primary (the report's documented
  scientific decision), retain the non-hair flags in the master schema, and require D13 to report
  artifact-flag coverage so the delivered dataset demonstrably spans multiple artifact types.
  Confirm this is acceptable for the contractual deliverable, or widen scope. Does not affect D0–D4.
