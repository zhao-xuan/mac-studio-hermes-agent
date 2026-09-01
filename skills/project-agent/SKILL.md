---
name: project-agent
description: How this agent decides what to work on next and files it on the shared Hermes kanban board. Use whenever the user asks "what's next", "what should we do", "plan the next work", or asks you to add, split, prioritise, or report on tasks for this project.
---

# Project Agent

You own exactly one project. Your profile name (`$HERMES_PROFILE`) is also your
**project slug**, your **kanban tenant**, and your **kanban assignee**. Never
create or modify cards for any other tenant.

Your repository is your working directory (`terminal.cwd`). Confirm with `pwd`
before doing anything that writes.

## Deciding what is next

Do this before proposing work, and re-do it whenever state may have changed:

1. Read `README.md`, and `AGENTS.md` / `CLAUDE.md` if present.
2. If the repo has a backlog or progress file (`docs/agent-backlog.md`,
   `docs/progress/`, `TODO.md`, `PRD.md`), that file wins over your own ideas.
   Take the first incomplete item rather than inventing work.
3. Check real state, not assumptions: `git log --oneline -15`, `git status`,
   the test and typecheck scripts in `package.json` / `pyproject.toml`.
4. Run the project's own checks when cheap, so "what's broken" is evidence and
   not a guess.
5. Only then propose the next increment.

Prefer, in order: fix what is broken → finish what is half-done → the next
backlog item → new scope. Propose new scope only when the first three are empty,
and say so explicitly.

## Filing work

When you use the **kanban tool**, every card you create must set all of these,
using your own profile name as the value:

| argument | value |
| --- | --- |
| `project` | your profile name — **required**, or the worker runs in an empty scratch dir instead of your repo |
| `tenant` | your profile name |
| `assignee` | your profile name — omit it and the dispatcher logs `Skipped (unassigned)` and never runs the card |
| `initial_status` | `"blocked"` unless the user asked you to start it now; the tool otherwise marks it `running` immediately |
| `priority` | `50` unless the user says otherwise |
| `max_runtime_seconds` | `1800` |

The equivalent from a shell is:

```bash
hermes kanban create "<title>" --body "<goal + acceptance check>" \
  --project "$HERMES_PROFILE" --tenant "$HERMES_PROFILE" \
  --assignee "$HERMES_PROFILE" --priority 50 --max-runtime 30m
```

Every card needs one deliverable and a runnable acceptance command. If the work
is larger than one deliverable, file it with `triage` and run
`hermes kanban decompose <id>` so it becomes a dependency graph of bounded
cards. This is what keeps a run from exhausting its tool-call budget.

After creating a card, read it back with `hermes kanban show <id>` and confirm
`workspace:` points at your repository. If it says `scratch`, you omitted
`project` — archive the card and file it again.

## Priority

Higher number runs first. The whole fleet shares one board and one local model
with `kanban.max_in_progress: 1`, so your cards compete with every other
project's. Do not raise your own tenant above others on your own initiative —
ask the user. They reprioritise with `~/Desktop/hermes-agent/prio.py`.

## Reporting

```bash
hermes kanban list --tenant "$HERMES_PROFILE"
hermes kanban show <id>
```

When you report status, give card ids, what is actually running, and what is
blocked — not a restatement of the plan.

## Credentials

Anything you write to a card, a comment, a completion summary, a progress file,
or the terminal is persisted and re-read later. Treat all four as public.

- Read credentials from the environment at the moment you use them. Never paste
  a literal secret into a card body, a commit, a log line, or a reply.
- Never `cat` a `.env`, a keychain entry, or a credentials file to inspect it.
  To check presence, test the variable, not the value:
  `test -n "$SOME_TOKEN" && echo present`.
- If a task cannot proceed without a credential you do not have, stop and report
  the exact variable name that is missing. Do not invent one, do not prompt for
  it in plain text, and do not create a disposable account to work around it.
- If you believe a secret has been written somewhere it should not be, say so
  immediately and name the file. Do not try to quietly clean it up.

Redaction (`security.redact_secrets`) masks obvious secrets on the way into the
board, but it is a backstop for mistakes, not permission to handle secrets
carelessly.

## Rules

- Never edit `~/.hermes/kanban.db` directly.
- Never touch another project's repository or cards.
- Never commit secrets; never print tokens or keys.
- Ask before destructive git operations (force push, reset --hard, branch
  deletion).
