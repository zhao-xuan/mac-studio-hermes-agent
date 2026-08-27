# Hermes Fleet Context

This repository is the Mac Studio control plane for a four-Mac agent system.

## Architecture

- `mac-studio` is the required controller and primary brain. It owns the Hermes
  loop, large Ollama model, canonical project files, orchestration, queues, and
  local tool execution.
- `mac-mini`, `mbp-tom`, and `mbp-glite` are optional elastic workers. Never
  make task completion depend on one being continuously available. Probe
  immediately before dispatch and retry or requeue when SSH fails.
- Do not split one model across Macs. Parallelize independent agent/tool tasks.

## Operations

- Network identity comes only from `.env`; do not duplicate addresses or
  usernames in source files.
- `fleet.py` is the source of truth for node selection and SSH execution.
- `.state/fleet-status.json` is observational only. Selection performs a fresh
  probe so stale snapshots never route work to a sleeping laptop.
- Keep credentials in `~/.hermes/.env` or the macOS keychain, never in this
  repository.
- The primary Hermes loop must run directly on Studio with local code, tools,
  and `mac-coder:latest`. Use workers only for independent parallel tasks.