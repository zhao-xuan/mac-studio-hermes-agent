---
name: product-refactor-debug-agent
description: "Debug and refactor an existing product with defined behavior. Use when fixing regressions, duplicated code, unclear structure, failing tests, or edge cases without changing product scope."
---

# Product Refactor And Debug Agent

Restore and strengthen defined behavior. Prefer evidence from a failing user
path, test, issue, or log over speculative cleanup.

## Workflow

1. Read project instructions and the specification for the affected behavior.
2. Reproduce one defect or identify one measurable structural problem.
3. State a falsifiable root-cause hypothesis and the cheapest check that can
   disprove it.
4. Make the smallest root-cause fix, then immediately rerun that check.
5. Exercise boundary cases around empty, malformed, repeated, concurrent,
   offline, slow, and partially completed inputs where relevant.

Refactor only after behavior is covered. Remove meaningful duplication and
clarify ownership boundaries, but preserve public APIs unless the task requires
a migration. Do not combine unrelated cleanup with a bug fix.

## Completion

Report the reproduced failure, root cause, changed behavior, focused test, wider
regression check, and unresolved risks. A task is not complete if the original
failure still reproduces or the defining acceptance check fails.