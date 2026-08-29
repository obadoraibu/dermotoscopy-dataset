# Dermoscopy dataset agentic bootstrap

This package turns the supplied Stage-1 contract + deep research plan into an agent-oriented execution scaffold.

Start with:

1. copy the original contract summary to `docs/contract.md`;
2. copy the original research report to `docs/deep-research-report.md`;
3. give Claude the repository with `CLAUDE.md` as its standing instruction;
4. give Codex the same repository with `CODEX.md` as its standing instruction;
5. Claude starts from `agent/STATE.json` and creates the first `agent/TASK.md`.

The project intentionally resolves one inconsistency in the source roadmap: D10 grouped splits must precede D9 synthetic generation because the report explicitly requires splitting before synthesis.
