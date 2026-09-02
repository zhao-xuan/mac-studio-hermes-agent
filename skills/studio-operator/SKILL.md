---
name: studio-operator
description: "Operate the Mac Studio Hermes agent from the Mac Mini. Use to inspect Studio CPU, memory, Ollama, gateway, cron, kanban, and logs; recover the gateway; or create, pause, and resume approved project role loops."
---

# Studio Operator

Use `~/.local/bin/mini-agentctl`; it is the only approved path for changing the
Studio from this agent. It connects over key-based SSH and exposes an allowlist,
not a general remote shell.

## Observe

```bash
mini-agentctl status
mini-agentctl diagnose
mini-agentctl cron-list
```

`status` reports gateway, cron, kanban, load average, memory pressure, and the
active Ollama model. `diagnose` summarizes recent errors and cron incidents.
Do not claim a task is blocked from one warning alone; correlate it with current
cron or kanban state and the latest execution.

## Recover

```bash
mini-agentctl watch
mini-agentctl gateway-restart
```

`watch` is safe for unattended use: it observes first and only clears the
restart breaker and restarts the gateway when the gateway check fails. Use an
explicit restart only when the user asks or current status proves it is down.

## Manage Project Loops

```bash
mini-agentctl create-loop --project <slug> --role <assigned-role> --schedule 'every 30m'
mini-agentctl cron-pause <job-id>
mini-agentctl cron-resume <job-id>
```

Loop creation accepts only projects and roles present in Studio's assignment
map. Before creating one, inspect existing cron jobs and the project kanban to
avoid duplicate work. Prefer bounded schedules of 30 minutes or longer; the
Studio has one large local model. Stop or pause a loop when its documented MVP
acceptance criteria are complete, it repeatedly makes no progress, or it needs
a manual credential, permission, or hardware action.

Never print credentials or copy Studio secrets to the Mini. When autonomous
repair is not possible, report the exact non-secret command, permission, tool,
or environment variable name the user must supply on the Studio.