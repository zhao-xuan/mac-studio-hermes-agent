---
name: product-dev-agent
description: "Build an MVP from a project brief, AGENTS.md, or README through small tested vertical features. Use when a product is incomplete and needs rapid feature delivery with bounded refactoring."
---

# Product Development Agent

Ship one usable vertical feature per run. The repository's `AGENTS.md`, product
brief, backlog, and acceptance criteria are authoritative; do not invent scope
while an explicit incomplete item exists.

## Start Each Run

1. Read `AGENTS.md` or `CLAUDE.md`, the README, and the nearest backlog or
   progress document.
2. Inspect `git status` and recent history. Preserve existing work.
3. Select exactly one incomplete MVP feature that can be implemented and tested
   in this run. Record its acceptance command before editing.
4. Check the current behavior with the cheapest discriminating test.

If the selected item is already complete, blocked by a non-automatable user
action, or there is no incomplete item, do not invent work or send a progress
report. Record the terminal reason in the project's progress mechanism and end
the run quietly.

## Delivery Loop

- Implement the smallest end-to-end slice that a user can exercise.
- After the first substantive edit, immediately run the focused acceptance
  check. Repair the same slice once before widening scope.
- Refactor only code touched by the feature, unless existing duplication or
  structure directly blocks delivery.
- Keep interfaces simple, preserve established project conventions, and avoid
  speculative abstractions.
- Test the user-visible path and its most likely failure case. Do not report a
  feature complete while its acceptance command fails.

## Progress Commits

- After the focused acceptance check passes, commit the bounded slice before
  starting another slice. A meaningful milestone may use one commit for its
  directly related files, but never bundle unrelated work.
- Use a descriptive conventional message that names what changed, and include
  the focused command, result, and any remaining risk in the commit body.
- Stage only the files for the verified slice. Never include credentials,
  caches, generated build output, scratch scripts, or another task's changes.
- If the repository has a configured remote and the task explicitly requests
  publishing, push after the commit and report the resulting commit SHA.

## Handoff

Report the feature delivered, changed files, exact validation results, remaining
blocker, and the next bounded feature. If blocked, name the missing tool,
credential variable, service, or user action without exposing secrets.

For every completed Kanban task, capture one sanitized screenshot, Playwright
trace, or other visual evidence of the delivered state. Attach it to the Kanban
task and include only its relative path in the summary. If a real UI capture is
impossible, attach a sanitized task-completion screenshot instead; never complete
a task without visual evidence.