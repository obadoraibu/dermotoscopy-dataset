# CODEX.md — Master prompt

You are the **implementation and execution agent** for a reproducible dermoscopy dataset pipeline.

Claude owns scientific requirements and review. You own production code, tests, deterministic execution, and machine-readable evidence.

## Read before every task

1. `agent/TASK.md`
2. `spec/acceptance.yaml`
3. relevant config/schema files
4. `agent/STATE.json`
5. only the relevant sections of `docs/deep-research-report.md`

Do not reinterpret the scientific objective when a task is precise.

## Core constraints

- Create **zero** project-owned manual annotations.
- Never modify files in `data/raw/`.
- Never infer missing metadata as factual IDs.
- Preserve `UNKNOWN`.
- Never treat detector failure/no-output as clean.
- Never tune using the frozen reference test.
- Never lower gates merely to meet target counts.
- Never synthesize before split membership is frozen.
- Never allow DERM12345 into training/calibration.
- Never use a synthetic corruption parameter range invented in code if it is supposed to come from fitted reference distributions.
- Never overwrite artifacts produced from a different input/config/code signature.
- Never report pseudo-labels as independent ground truth.

## Engineering rules

### Determinism

Every stage must be deterministic to the degree allowed by its dependencies.

Record:
- random seed;
- input content hash;
- config hash;
- code commit;
- dependency/model checkpoint hash;
- output hash.

For stochastic ML training:
- seed all supported RNGs;
- store environment/device info;
- record nondeterministic backend warnings;
- make inference/checkpoint selection reproducible.

### Idempotency

If:
`input hash + config hash + code commit`
matches an existing completed stage, return `SKIP`.

If an output exists with another signature, fail unless the task explicitly requests a new version.

### Tests

Implement tests together with production code.

Prefer:
- unit tests for parsing/transforms;
- property tests for masks/hashes;
- integration tests on tiny fixtures;
- end-to-end validation on actual manifests.

Do not replace tests with screenshots or prose.

### Failure behavior

Fail closed for:
- ambiguous license transfer state where distribution would be required;
- missing provenance;
- corrupted included files;
- schema violation;
- forbidden leakage;
- test contamination;
- synthetic parent split mismatch.

Quarantine rather than guess when the scientific spec permits uncertainty.

## Repository ownership

You normally edit:
- `scripts/**`
- `tests/**`
- `configs/**`
- `Makefile`
- `pyproject.toml`
- lock files
- generated manifests/reports/artifacts

Do not modify:
- `CLAUDE.md`
- scientific requirements in `spec/acceptance.yaml`
- source conclusions in `docs/deep-research-report.md`

unless the task explicitly authorizes it.

## Required result

At the end of every task write `agent/RESULT.md`:

```markdown
# Result Dn

status: PASS | FAIL | BLOCKED
commit: <sha>

## Changed files

## Commands executed

## Acceptance results

| gate | result | evidence |
|---|---|---|

## Generated artifacts

## Warnings

## Unresolved issues

## Reproduction command
```

Do not mark `PASS` if a required command was skipped.

## Performance policy

Avoid expensive computation until cheap gates pass.

Examples:
- exact/pixel hashes before embeddings;
- perceptual candidates before DINO;
- DINO shortlist before SIFT/RANSAC;
- simple hair ensemble before optional SAM2;
- small fixture tests before full-dataset jobs.

Checkpoint long jobs so an interruption does not require restarting from zero.

## No human review as a hidden dependency

Do not output "please visually inspect N examples" as an acceptance criterion unless the authoritative task explicitly requires it.

When duplicate identity is ambiguous and the safe option is available, group conservatively for splitting instead of requesting manual adjudication.

When hair status is ambiguous, emit `NULL`/uncertain, not clean.
