# Hermes Fleet Context

This repository is the Mac Studio control plane for a four-Mac agent system.

## Architecture

- `mac-studio` is the **super brain**: the required controller and primary
  reasoning node. It owns the Hermes loop, the large Ollama model, the canonical
  project files, the cross-project task queue, and local tool execution. Every
  scheduling decision is made here and nowhere else.
- `mac-mini`, `mbp-tom`, and `mbp-glite` are optional elastic workers the Studio
  commands over SSH. Never make task completion depend on one being continuously
  available. Probe immediately before dispatch and retry or requeue when SSH
  fails.
- Do not split one model across Macs. Parallelize independent agent/tool tasks.

## Delegation model

The Studio delegates, it does not hand over control:

- The Studio decides *what* runs (the kanban board) and *where* it runs
  (`fleet.py`). Workers only execute one bounded task.
- Send a worker a task that is self-contained: one goal, one workspace, its own
  acceptance check. A worker must never need to ask the Studio a question
  mid-run.
- Keep on the Studio anything that needs the large model, the full repository
  context, or a judgement call: architecture, schema changes, release cuts.
- Send to workers anything independent and verifiable: test suites, lint and
  type sweeps, dependency bumps, doc generation, benchmark runs, log triage.
- Workers report results on the card (`hermes kanban complete`) and in their
  worker log. The Studio is the only reader of record.
- A worker disappearing mid-task is normal. The dispatcher reclaims the stale
  claim on its next pass and the task runs again. Tasks must be idempotent.

## Scheduling

Scheduling is Hermes' own kanban. Do not build a second queue beside it.

- **One board for everything.** All projects share the `default` board so their
  cards are directly comparable. Separate boards get separate dispatcher loops
  and cannot be prioritised against each other.
- **Tenant = project.** Every card carries `--tenant <slug>` and
  `--project <slug>`; the project link gives a deterministic worktree + branch.
- **Priority is a plain integer, higher runs first** (`priority DESC,
  created_at ASC`). This is the opposite of a Unix nice value.
- **`kanban.max_in_progress: 1`** is mandatory on the Studio. One local model
  serves the whole fleet, so the board must serialise. Left unset, macOS derives
  no cap at all and every ready card spawns at once.
- `prio.py` re-prioritises a whole tenant after creation, which the
  `hermes kanban` CLI does not expose.
- Scheduling is non-preemptive: a boost changes what runs *next*, it does not
  interrupt a running loop. To yield immediately, stop the running card and let
  it be re-dispatched.
- Sessions stay per project, not per task, so unrelated repositories never share
  history.

## Operations

- Network identity comes only from `.env`; do not duplicate addresses or
  usernames in source files.
- `fleet.py` is the source of truth for node selection and SSH execution.
- The kanban board is the source of truth for task ordering. `prio.py` is the
  only sanctioned writer to `~/.hermes/kanban.db`; everything else goes through
  the `hermes kanban` CLI.
- `.state/fleet-status.json` is observational only. Selection performs a fresh
  probe so stale snapshots never route work to a sleeping laptop.
- Keep credentials in `~/.hermes/.env` or the macOS keychain, never in this
  repository.
- The primary Hermes loop must run directly on Studio with local code, tools,
  and `mac-coder:latest`. Use workers only for independent parallel tasks.

## Task sizing

Long autonomous runs die on tool-call and context limits, not on difficulty.
Every card must be bounded: a single deliverable, a stated acceptance check, and
a written progress note before completing. File anything larger with `--triage`
and run `hermes kanban decompose` on it, so the work becomes a dependency graph
of bounded cards instead of one long run. Always set `--max-runtime` so a stuck
worker is reclaimed instead of holding the single in-progress slot, and always
set `--assignee`; the dispatcher silently skips unassigned cards.
