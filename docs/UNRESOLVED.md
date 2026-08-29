# Unresolved decisions

This file contains only issues that cannot be safely inferred from the supplied source documents.

## U1 — numeric precision gate for `pseudo_high`

- **Status:** unresolved from supplied research report.
- **Constraint:** must be committed before evaluation on the frozen reference test.
- **Forbidden:** choosing or changing the value after inspecting frozen-test performance.
- **Safe automated behavior until resolved:** D7 remains BLOCKED before final frozen-test acceptance. Earlier implementation/calibration work may proceed without consuming the frozen test.
