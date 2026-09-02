# Hermes Mac Fleet

Mac Studio control plane for a four-node Hermes Agent setup. The Studio is the
canonical development environment: its Hermes loop, Ollama model, project
files, and tool execution all live on the same machine.

Run the commands in this document on the Mac Studio, from
`~/Desktop/hermes-agent`. If entering from another Mac over SSH, verify the
actual executor first:

```bash
scutil --get ComputerName
# Expected: Tom's Mac Studio
```

## Layout

| Node | Role | Availability |
| --- | --- | --- |
| Mac Studio | Primary Hermes brain, large Ollama model, canonical code and tools | Required |
| Mac mini | Queue, tools, shell, and background parallel worker | Elastic |
| MacBook Pro (Tom) | LLM/tool parallel worker | Elastic; may sleep |
| MacBook Pro (Glite) | LLM/tool parallel worker | Elastic; may sleep |

The harness reads addresses and usernames from `.env`; `fleet.json` contains no
credentials. All workers are optional: unavailable or sleeping Macs are skipped
during selection and automatically become eligible on the next dispatch after
SSH responds.

## Commands

```bash
./fleet.py status
./fleet.py status --json
./fleet.py select --capability parallel-worker
./fleet.py run --node mac-mini -- uname -a
./fleet.py run --capability parallel-worker -- hermes chat -Q -q "Run this task"
./fleet.py fanout --role elastic-worker -- hermes chat -Q -q "Run in parallel"
```

`fanout` probes every matching node, skips unavailable workers, and starts the
command concurrently on all remaining workers. Run the primary interactive
Hermes directly on the Studio:

```bash
cd ~/Desktop/hermes-agent
hermes
```

The Studio Hermes uses its local Ollama endpoint and `mac-coder:latest`; code and
tools also execute locally on the Studio. The Mini and MacBooks are delegated
independent work only when online. Keep API keys in `~/.hermes/.env`, not in
this repository.

## Multi-project scheduling

Scheduling uses Hermes' built-in kanban, not a separate queue. Every project
shares the **one `default` board** so their cards compete directly; a card's
`--tenant` names the project and `--project` anchors its worktree and branch.
Ordering is `priority DESC, created_at ASC` — **higher priority runs first**.

The Studio runs one local model for the whole fleet, so the board must
serialise. This is required, and is not the default on macOS:

```bash
hermes config set kanban.max_in_progress 1
```

Projects are registered once:

```bash
hermes project create "Charme Customizer" ~/Desktop/charme-customizer \
  --slug charme --board default
```

Day to day:

```bash
hermes kanban create "Fix checkout preview crash" \
  --project charme --tenant charme --assignee default \
  --priority 50 --max-runtime 30m
hermes kanban list                  # board, ordered by priority
hermes kanban stats                 # per-status / per-assignee counts
hermes kanban show t_3ff282b0
hermes kanban archive t_3ff282b0
```

`--assignee` is effectively required: the dispatcher reports unassigned cards as
`Skipped (unassigned)` and never runs them, no matter their priority.

Anything bigger than one deliverable is filed with `--triage` and split before
it runs, which is what keeps a single agent loop from exhausting its tool-call
budget:

```bash
hermes kanban create "geometry-asset-pipeline-v1" --body "$(cat item.md)" \
  --project onshape --tenant onshape --triage
hermes kanban decompose <id>
```

The decomposer builds a dependency graph: independent children become `ready`,
dependent ones stay `todo` until their parents complete.

The dispatcher runs inside the gateway (`kanban.dispatch_in_gateway`), so
`hermes gateway start` is what actually drains the board. `hermes pause` is the
emergency stop.

### Changing priority after a card exists

`hermes kanban create --priority` only applies at creation, so `prio.py` moves a
whole project mid-flight:

```bash
./prio.py show              # per-tenant priority + open card counts
./prio.py set charme 200    # set an explicit priority
./prio.py boost charme      # jump ahead of every other project
```

Scheduling is non-preemptive: a boost changes what runs **next**. To make a
running card yield immediately, stop it and let it be re-dispatched.

## Per-project agents

`./setup-agents.sh` provisions one agent per project and is idempotent. For each
one it registers a `hermes project` on the shared board, creates an isolated
`hermes profile`, pins `terminal.cwd` to the repository, opts the profile into
the `kanban` toolset, and installs the `project-agent` skill.

The profile name is deliberately also the project slug, the kanban tenant, and
the kanban assignee, so an agent can derive everything it owns from
`$HERMES_PROFILE`. Target a profile with `hermes -p <slug> ...` or the generated
`~/.local/bin/<slug>` wrapper.

Two Hermes behaviours are easy to get wrong here:

- `hermes config set` writes to whichever profile `-p` names. `HERMES_PROFILE`
  is **not** honoured and the write silently lands in the global config.
- `kanban` is not a registry toolset, so `hermes tools enable kanban` fails with
  "Unknown toolset". `tools/kanban_tools.py` reads the raw `toolsets` list, so
  the entry has to be written into the profile's `config.yaml` directly.

### Repairing agent-filed cards

Cards created by an agent — and children produced by `hermes kanban decompose` —
routinely land with no project link and a `scratch` workspace, which would make
the worker run in an empty temp dir instead of the repository. Tenant is always
correct, so it is used to re-derive the project:

```bash
./prio.py repair            # dry run
./prio.py repair --apply
```

Run this after any batch of agent-filed cards.

## Credentials

A credential belongs in the profile of the project that needs it. In multiplex
mode Hermes loads each profile's `.env` into an isolated mapping instead of the
process environment, so a key written to one profile is not visible to the other
ten.

```bash
./secret.py set onshape ONSHAPE_ACCESS_KEY   # prompts; input hidden
./secret.py list onshape                     # key names only, never values
./secret.py rm onshape ONSHAPE_ACCESS_KEY
hermes gateway restart                       # running agents re-read .env
```

The value is read from the terminal or piped stdin, never from argv, so it does
not reach shell history or `ps`. It is never printed back.

Never paste a credential into Telegram. Inbound message text is written verbatim
to `messages.content` in `~/.hermes/state.db` and indexed into two FTS tables;
`security.redact_secrets` only filters log files, and Hermes never calls
`deleteMessage`. Send the variable *name* instead and let the agent read it from
the environment.

### Pruning cloned secrets

`hermes profile create --clone` copies the whole global `.env`, so every project
agent starts out holding every unrelated credential. This is not just untidy: it
breaks the gateway. Under multiplex the `default` profile owns the single shared
Telegram listener, and a secondary profile holding the same `TELEGRAM_BOT_TOKEN`
makes the gateway log

```
Profile 'default' and 'onshape' both configure telegram with the same credential
 — refusing to start the duplicate (one credential cannot be consumed twice).
```

for every profile on every boot, which in turn trips the restart-loop breaker and
spams "Gateway shutting down" into Telegram. Prune the inherited copies:

```bash
./secret.py prune            # dry run
./secret.py prune --apply    # backs each profile up to .env.bak
```

Platform credentials must stay in the global `.env` only. After pruning, each
project profile should hold nothing but its own keys — verify with
`./secret.py list <profile>`.

If the breaker has already tripped, clear it and restart:

```bash
rm -f ~/.hermes/gateway/restart_loop.json
hermes gateway restart
```

## Telegram

One bot serves every project. The gateway multiplexes profiles and routes each
forum topic to its own agent, so every project gets an independent session with
its own history.

Telegram's Bot API cannot create a group, so that one step is manual:

1. Create a Telegram group, open **Manage group → Topics** and turn it on.
2. Add the bot and promote it to admin with the **Manage Topics** permission.
3. Send any message in the group so the bot can see it.

Then the binder does the rest — it creates one topic per profile, posts a hello
in each, and writes the routes:

```bash
./bind-telegram.py auto                      # detects the forum, creates + binds every topic
./bind-telegram.py auto --chat-id -100123…   # skips the gateway restart
./bind-telegram.py list                      # show routes, and which profiles are still unbound
```

Reading Telegram updates conflicts with the gateway's own long poll, so `auto`
stops the gateway only when it has to discover the group id — and each stop
posts a shutdown notice to the chat and counts toward the restart-loop breaker.
Pass `--chat-id` once you know the group and it never cycles the gateway.

`auto` skips profiles that are already bound, so re-running it after adding a
new agent binds only the new one. Discovery reads the group id out of Hermes'
own `state.db` rather than Telegram's `getUpdates`, because the running gateway
has already consumed those updates and advanced the offset — stopping the
gateway does not bring them back.

Telegram rate-limits topic creation. Whatever succeeded is persisted before the
error propagates, so a re-run never creates duplicate topics. If topics exist
but routes were lost, record them without recreating:

```bash
./bind-telegram.py adopt --chat-id -100123... onshape=387 papersignal=390
```

If the bot cannot manage topics in some chat, fall back to sending
`bind <slug>` in that chat and running `./bind-telegram.py scan`.

Routes are keyed by chat id plus the topic's thread id, the previous config is
kept as `config.yaml.bak`, and the gateway is stopped and restarted around the
poll because it long-polls getUpdates itself.


## Status watcher

Install the 60-second launchd status watcher on the Studio after copying or
updating this directory:

```bash
./install-watcher.sh
```

## Studio roles and Mini operator

Install the four reusable product roles on the Studio and attach the assigned
primary/secondary roles from `project-roles.json` to every project profile:

```bash
./setup-studio-roles.sh
./seed-project-tasks.py
```

The seeder is idempotent. It creates one bounded card per project without a
dedicated loop, prepares the card's Git worktree, and attaches the assigned
role skill. Onshape keeps its dedicated implementation/reviewer/watchdog cron
chain. All other projects run serially through the shared board with
`kanban.max_in_progress: 1`.

Install the Mac Mini operator from the Studio:

```bash
./setup-mini-agent.sh
```

This creates the Mini's `mini-agent` profile, installs a launchd-supervised
gateway, and schedules a no-LLM health check every 15 minutes. The Mini reaches
only the allowlisted Studio controller over SSH:

```bash
mini-agentctl status
mini-agentctl diagnose
mini-agentctl gateway-restart
mini-agentctl cron-list
mini-agentctl create-loop --project charme \
  --role product-usability-agent --schedule 'every 30m'
mini-agentctl cron-pause <job-id>
mini-agentctl cron-resume <job-id>
```

`status` includes CPU usage, load average, physical memory, memory pressure,
and Ollama model/GPU placement. Precise macOS GPU utilization requires
privileged `powermetrics` and is intentionally not granted to the Mini agent.

### Mini Telegram bot

Use a separate Telegram bot token for the Mini. Reusing the Studio token makes
the two gateways compete for the same update stream. On the Mini, run the
profile-scoped setup and enter the token directly in that terminal when asked:

```bash
ssh tomzhao@10.130.141.146
~/.hermes/hermes-agent/venv/bin/python -m hermes_cli.main \
  -p mini-agent gateway setup
~/.hermes/hermes-agent/venv/bin/python -m hermes_cli.main \
  -p mini-agent gateway restart
```

Then open the new bot in Telegram and send `/start`. The `studio-operator`
skill lets that bot inspect Studio health, summarize blockers, recover the
gateway, and manage only assigned project-role loops. Never paste the Studio's
token into the Mini or into chat.

## SSH prerequisite

Remote execution requires the Studio's own key-based, non-interactive SSH
access to every worker. Do not rely on the Mini's SSH key or copy private keys
between machines. Verify from the Studio with:

```bash
./fleet.py status
```

An open port is not sufficient: a node is considered online only when
`BatchMode=yes` authentication succeeds and a probe command completes.