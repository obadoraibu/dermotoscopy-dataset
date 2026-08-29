# Agentic implementation architecture — Dataset v1

## Goal

Build the first-stage dermoscopy artifact dataset with minimal human intervention, using:

- **Claude** as research lead / spec owner / reviewer;
- **Codex** as implementation and execution owner;
- **automated acceptance gates** as the primary arbiter;
- **human intervention only for irreducible external/legal/access decisions**.

The source research report remains authoritative for scientific design. This package converts it into an executable workflow; it does not replace the report.

## Non-negotiable constraints

1. **No project-created manual annotation.**
2. `UNKNOWN` must remain unknown; absence of evidence is not a negative label.
3. Raw source data are immutable.
4. Patient/lesion/duplicate grouping must be resolved before split-sensitive generation.
5. **Group-aware split happens before synthetic generation.**
6. The external DERM12345 layer is isolated from training/calibration.
7. The frozen reference test is never used for fitting thresholds or model selection.
8. `pseudo_medium` / `pseudo_low` are never treated as ground truth.
9. Synthetic hair parameters are fitted from frozen public reference masks; no hand-entered morphology ranges.
10. Every stage is content-addressed and idempotent:
   `same input hash + same config hash + same code commit => same logical output`.
11. A stage cannot silently overwrite mismatching outputs.
12. Release defaults to manifests/scripts/metadata rather than redistributing upstream images when rights are restrictive or unclear.

## Corrected execution DAG

The prose architecture and script order in the research report require splitting before synthesis. The backlog table listed D9 before D10; this package resolves that inconsistency in favor of the explicit methodological rule.

```text
D0 Research freeze
 └─D1 Acquisition
    └─D2 Integrity
       └─D3 Metadata
          └─D4 Duplicate/group graph
             ├─D5 Hair support model
             │  └─D6 Pseudo-annotation
             │     └─D7 Automated QA
             │        └─D8 Clean selection
             │
             └─D10 Grouped splits
                    │
D5 reference masks ─┴─> D9 Synthetic generator/distribution fitting
                         └─D11 Global validation
                            └─D12 Freeze
                               └─D13 Report
```

D9 therefore depends on both **D8 and D10**.

## Repository ownership

```text
dataset-v1/
├── CLAUDE.md                       # Claude master role
├── CODEX.md                        # Codex master role
├── Makefile
├── pyproject.toml
├── uv.lock
├── VERSION
│
├── docs/
│   ├── contract.md
│   ├── deep-research-report.md
│   ├── architecture.md
│   └── decisions/
│
├── spec/
│   ├── acceptance.yaml
│   ├── sources.yaml
│   ├── dataset_schema.yaml
│   ├── licenses.yaml
│   └── unresolved.yaml
│
├── agent/
│   ├── STATE.json
│   ├── TASK.md
│   ├── RESULT.md
│   └── REVIEW.md
│
├── data/
│   ├── raw/                        # immutable
│   ├── interim/
│   ├── processed/
│   └── synthetic/
│
├── annotations/
│   └── public_reference/
├── manifests/
├── splits/
├── models/
├── configs/
├── scripts/
│   └── data/
├── tests/
└── reports/
    ├── logs/
    ├── tables/
    ├── figures/
    └── source_snapshots/
```

### Ownership rule

**Claude may edit by default:**
- `docs/**`
- `spec/**`
- `agent/TASK.md`
- `agent/REVIEW.md`
- `agent/STATE.json`

**Codex may edit by default:**
- `scripts/**`
- `tests/**`
- `configs/**`
- `pyproject.toml`
- `uv.lock`
- `Makefile`
- generated manifests/reports/artifacts

Neither agent should edit the other agent's master prompt during a run.

## Handoff protocol

### 1. Claude creates `agent/TASK.md`

Each task contains:
- stage ID;
- objective;
- allowed files;
- forbidden changes;
- inputs;
- exact outputs;
- acceptance commands;
- scientific invariants;
- known blockers.

### 2. Codex implements and writes `agent/RESULT.md`

Required fields:
- status: `PASS | FAIL | BLOCKED`;
- commit SHA;
- changed files;
- commands executed;
- generated artifacts;
- acceptance results;
- warnings;
- unresolved issues.

### 3. Claude reviews

Claude must inspect:
- task;
- diff;
- logs;
- machine-readable validation results;
- relevant scientific constraints.

It writes `agent/REVIEW.md` with exactly one outcome:

- `PASS` — advance state;
- `REWORK` — specific defects and acceptance failures;
- `BLOCKED` — irreducible external decision.

### 4. Human escalation

Escalate only if one of these is true:

1. source requires credentials/registration/interactive legal acceptance unavailable to agents;
2. license/transfer status is genuinely ambiguous and safe conservative exclusion would prevent the required deliverable;
3. a scientific requirement is missing a value that must be frozen *before* using the test set;
4. final release approval.

Everything else should be resolved automatically or conservatively.

## Stage runner

Target top-level UX:

```bash
make dataset-v1
```

Recommended stage commands:

```bash
make d0
make d1
...
make d13
make validate
make dataset-v1
```

Each stage writes a sidecar:

```json
{
  "stage": "D4",
  "input_manifest_sha256": "...",
  "config_sha256": "...",
  "git_commit": "...",
  "created_at": "...",
  "output_sha256": "..."
}
```

If an output exists with the same signature: `SKIP`.

If an output exists with another signature: fail unless explicitly creating a new version.

## Human-effort minimization rules

- Do not ask a human to inspect random samples for routine QA.
- Use frozen public masks, bootstrap metrics, topology checks, OOD/disagreement tests, hashes, and leakage checks.
- Ambiguous near-duplicates should be grouped conservatively instead of manually adjudicated.
- Ambiguous hair cases become `NULL`, not clean.
- A recommended size target may fail; thresholds must not be weakened just to hit quota.
- Expensive components such as SAM2 are optional escalation paths, not mandatory if simpler frozen-gate pipelines pass.
- Reports and figures are rendered directly from frozen manifests/QA outputs.
