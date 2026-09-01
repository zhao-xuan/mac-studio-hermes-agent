#!/usr/bin/env bash
# Provision one Hermes agent per project.
#
# Profile name == project slug == kanban tenant == kanban assignee. Keeping the
# four identifiers equal is what lets the shared project-agent skill work out
# which repository it owns from $HERMES_PROFILE alone.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESKTOP="$HOME/Desktop"

# slug|Display Name|absolute path|description used by the kanban decomposer
AGENTS=(
"onshape|Onshape CAD Visualizer|$HOME/Projects/onshape-3d-cad-visualizer|Next.js + Three.js CAD viewer and PDM over the Onshape API. Owns the assembly viewer, component spec admin, sync worker, and Chrome extension."
"charme|Charme Customizer|$DESKTOP/charme-customizer|Shopify charm-customizer app on Cloudflare Workers. Owns the product customizer UI, Shopify extensions, and D1 schema."
"glite|Glite|$DESKTOP/concept_extractor_package/glite|Glite monorepo with a Python backend and a PNPM frontend workspace. Follows the project's own style guide and release flow."
"ai-auditing|AI Auditing|$DESKTOP/AI-Auditing|Multi-surface AI auditing platform: Python backend, web frontend, desktop, mobile, and benchmarking harness."
"homepage|My Homepage|$DESKTOP/我的项目/MyHomepage|Personal homepage published as a GitHub Pages site. Owns content, layout, and deploy."
"kuri|PocketKuri|$DESKTOP/我的项目/PocketKuri|React Native budget-based local suggestion app with a Node backend over Google Places, Yelp, and Ticketmaster."
"lingomusic|LingoMusic|$DESKTOP/我的项目/LingoMusic|Full-stack app for learning Japanese through songs: MeCab tokenisation, Gemini grammar analysis, YouTube-synced lyrics."
"freesplit|FreeSplit|$DESKTOP/我的项目/FreeSplit|Expo bill-splitting app with on-device receipt OCR and pluggable serverless sync backends including P2P WebRTC."
"cmdchronicle|CmdChronicle|$DESKTOP/我的项目/CmdChronicle|CLI that mines shell history for patterns and automation opportunities using a local Ollama model."
"encorediary|EncoreDiary|$DESKTOP/我的项目/EncoreDiary|Next.js 14 + Supabase concert diary that turns each show into a shareable memory card."
"papersignal|PaperSignal|$DESKTOP/PaperSignal|Privacy-first Chrome extension that tracks manuscript status across Editorial Manager, ScholarOne, MDPI, Nature, Wiley, IEEE, ACS and OpenReview, keeping history locally."
)

have_project() { hermes project show "$1" >/dev/null 2>&1; }
have_profile() { hermes -p "$1" profile show "$1" >/dev/null 2>&1; }

for entry in "${AGENTS[@]}"; do
  IFS='|' read -r slug name path description <<<"$entry"

  if [[ ! -d "$path" ]]; then
    echo "✗ $slug: missing path $path" >&2
    continue
  fi

  # Register the real path: a symlinked workspace confuses git worktree creation
  # and makes the same repo look like two projects.
  path="$(cd "$path" && pwd -P)"

  if have_project "$slug"; then
    echo "· project $slug already registered"
  else
    hermes project create "$name" "$path" --slug "$slug" --board default >/dev/null
    echo "✓ project $slug -> $path"
  fi

  if have_profile "$slug"; then
    echo "· profile $slug already exists"
  else
    hermes profile create "$slug" --clone --description "$description" >/dev/null
    echo "✓ profile $slug"
  fi

  # `hermes config set` targets whichever profile -p names; the env var is not
  # honoured here and would silently write the global config instead.
  hermes -p "$slug" config set terminal.cwd "$path" >/dev/null

  # `kanban` is not a registry toolset, so `hermes tools enable` rejects it.
  # tools/kanban_tools.py reads the raw `toolsets` list, so write it directly.
  python3 - "$slug" <<'PY'
import sys, yaml
from pathlib import Path

path = Path.home() / ".hermes" / "profiles" / sys.argv[1] / "config.yaml"
config = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
toolsets = config.get("toolsets") or []
if "kanban" not in toolsets:
    toolsets.append("kanban")
    config["toolsets"] = toolsets
    path.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True), encoding="utf-8")
PY

  install -d "$HOME/.hermes/profiles/$slug/skills"
  cp "$ROOT/skills/project-agent/SKILL.md" "$HOME/.hermes/profiles/$slug/skills/project-agent.md"
  echo "  cwd + kanban toolset + skill installed"
done

echo
echo "Profiles:"
hermes profile list
