---
name: hermes-fleet
description: Control the Mac Studio super brain — inspect the four-Mac fleet, queue work on the shared kanban board, and change project priority. Use when the user asks about fleet or board status, wants to add/archive a card, reprioritise, boost, or pause a project (onshape, charme, dvsa, ukdriving, ai-auditing), or asks "what is the agent working on".
---

# Hermes Fleet Control

Run everything from `~/Desktop/hermes-agent`. All projects share the one
`default` kanban board, so their cards compete directly on priority.

**Priority is higher-runs-first** (`priority DESC, created_at ASC`). Do not
treat it like a nice value.

## Read state

```bash
hermes kanban list          # board in dispatch order
hermes kanban stats         # per-status counts + oldest-ready age
hermes kanban show <id>     # one card with comments and events
./prio.py show              # per-project priority + open card counts
./fleet.py status           # which Macs are awake
```

## Change priority

`hermes kanban create --priority` only applies at creation, so use `prio.py` to
move an existing project:

```bash
./prio.py set charme 200    # explicit priority
./prio.py boost charme      # ahead of every other project
```

Scheduling is **non-preemptive**. A boost changes what runs next; it does not
interrupt a card that is already running. If the user wants current work to stop
right now, confirm with them before stopping it.

## Queue work

```bash
hermes kanban create "Fix checkout preview crash" \
  --project charme --tenant charme --assignee default \
  --priority 50 --max-runtime 30m
hermes kanban archive <id>
```

`--assignee` is not optional in practice: the dispatcher reports unassigned
cards as `Skipped (unassigned)` and never runs them. Always pass both
`--project` and `--tenant` with the project slug, and always set
`--max-runtime`, because `kanban.max_in_progress` is 1 and a stuck worker blocks
every other project.

For anything bigger than one deliverable, file it with `--triage` and split it
before it runs:

```bash
hermes kanban create "<backlog item>" --body "$(cat item.md)" \
  --project onshape --tenant onshape --triage
hermes kanban decompose <id>     # ~2 min on the local model
```

`decompose` writes a dependency graph — independent children go to `ready`,
dependent ones stay `todo` until their parents finish — which is what keeps a
single run from exhausting its tool-call budget.

## Rules

- Never edit `~/.hermes/kanban.db` directly; use `hermes kanban` or `prio.py`.
- After any batch of agent-filed cards, run `./prio.py repair --apply`. Cards
  created by an agent or by `decompose` often have no project link and a
  `scratch` workspace, which would run the worker in an empty temp dir.
- Never lower `onshape` below another project unless the user says so.
- After any priority change, reply with `./prio.py show` so the user sees the
  new ordering.
- Report card ids (`t_3ff282b0`) so the user can follow up or archive.
- Cards are drained by the gateway dispatcher. If `hermes status` shows the
  gateway down, say so instead of silently creating more cards.
- If `./fleet.py status` shows a required node offline, report it.
