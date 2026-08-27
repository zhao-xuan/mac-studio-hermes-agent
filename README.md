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

## Status watcher

Install the 60-second launchd status watcher on the Studio after copying or
updating this directory:

```bash
./install-watcher.sh
```

## SSH prerequisite

Remote execution requires the Studio's own key-based, non-interactive SSH
access to every worker. Do not rely on the Mini's SSH key or copy private keys
between machines. Verify from the Studio with:

```bash
./fleet.py status
```

An open port is not sufficient: a node is considered online only when
`BatchMode=yes` authentication succeeds and a probe command completes.