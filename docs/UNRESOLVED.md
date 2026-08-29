# Decision log

Prose mirror of `spec/unresolved.yaml` (authoritative). Live gate values live in
`spec/acceptance.yaml`.

## U1 — numeric precision gate for `pseudo_high` — RESOLVED 2026-08-29

- **Decision (project owner):** adopt the `docs/deep-research-report.md` recommendation verbatim as
  the precommitted gate — *pixel precision, lower bound of the 95% bootstrap CI ≥ 0.90*, **and**
  *usable `pseudo_high` coverage ≥ 0.30 of predicted positives*. Both must hold, or `pseudo_high`
  must not be emitted.
- **Recorded in:** `spec/acceptance.yaml` → `precommit.pseudo_high_gate`; D7 `hard_gates`.
- **Constraint:** frozen before any frozen-reference-test evaluation; must not be tuned or altered
  after observing frozen-test results.

## U2 — artifact-type breadth vs hair-centric v1 scope — RESOLVED 2026-08-29

- **Decision (project owner):** keep hair as the primary artifact for v1. Non-hair artifacts stay in
  the master schema as lightweight automatic flags (`has_ruler` / `has_marker` / `has_bubbles` /
  `has_border` / `has_reflection` / …). D13 reports artifact-flag coverage per source and per split
  from frozen artifacts, satisfying the contract Stage-1 requirement "разнообразие типов артефактов".
- **Recorded in:** `spec/acceptance.yaml` → D13 `hard_gates`.
- **Blocks:** nothing.
