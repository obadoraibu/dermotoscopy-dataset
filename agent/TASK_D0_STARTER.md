# Task D0 — Research freeze scaffold

## Objective

Implement the machine-readable source registry and validation tooling required to freeze source identity, access evidence, license state and source snapshots before any dataset download.

## Inputs

- `docs/deep-research-report.md`
- `spec/acceptance.yaml`
- official-source evidence gathered by Claude

## Allowed edits

- `scripts/**`
- `tests/**`
- `configs/**`
- `Makefile`
- `pyproject.toml`
- `uv.lock`
- generated `reports/source_snapshots/**`

## Forbidden edits

- `CLAUDE.md`
- `CODEX.md`
- scientific requirements in `spec/acceptance.yaml`
- source conclusions in `docs/deep-research-report.md`

## Required implementation

1. Define/validate a `spec/sources.yaml` schema.
2. Require canonical name, role, official URL, version/release state, checked_at, DOI/paper where available, access method, license state, commercial/derivative/redistribution/transfer status.
3. Preserve `UNKNOWN` explicitly.
4. Implement source-page snapshot metadata and SHA-256 recording.
5. Reject a selected source whose only configured acquisition path is a Kaggle mirror.
6. Add tests using local fixtures; network access must not be required by unit tests.

## Required outputs

- source registry schema/validator
- source snapshot/receipt tooling
- tests
- `make test-d0`

## Acceptance commands

```bash
make test-d0
```

## Hard invariants

- No secondary-source license may silently override per-image/source authoritative terms.
- `UNKNOWN` may not be replaced with a permissive assumption.
- No dataset payload is downloaded in D0.

## Failure behavior

Fail closed on missing required provenance fields. Report unresolved fields instead of inventing values.

## Deliverable format

Write `agent/RESULT.md` with PASS/FAIL/BLOCKED, changed files, commands, gate evidence and reproduction command.
