#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HERMES="${HERMES_BIN:-$HOME/.local/bin/hermes}"
RUNTIME="$HOME/.local/share/hermes-fleet"
BIN_DIR="$HOME/.local/bin"
ROLES=(
  product-dev-agent
  product-refactor-debug-agent
  product-usability-agent
  product-ui-improve-agent
)

install -d -m 700 "$RUNTIME" "$BIN_DIR"
install -m 700 "$ROOT/studio_agentctl.py" "$RUNTIME/studio_agentctl.py"
install -m 600 "$ROOT/project-roles.json" "$RUNTIME/project-roles.json"
ln -sfn "$RUNTIME/studio_agentctl.py" "$BIN_DIR/studio-agentctl"

profile_exists() {
  "$HERMES" profile list | awk 'NR > 2 {print $1}' | grep -Fxq "$1"
}

for role in "${ROLES[@]}"; do
  description="$(python3 - "$ROOT/skills/$role/SKILL.md" <<'PY'
import sys, yaml
from pathlib import Path

text = Path(sys.argv[1]).read_text(encoding="utf-8")
print(yaml.safe_load(text.split("---", 2)[1])["description"])
PY
)"
  if ! profile_exists "$role"; then
    "$HERMES" profile create "$role" --no-skills --description "$description" >/dev/null
  else
    "$HERMES" profile describe "$role" --text "$description" >/dev/null
  fi
  install -d "$HOME/.hermes/profiles/$role/skills"
  install -m 600 "$ROOT/skills/$role/SKILL.md" "$HOME/.hermes/profiles/$role/skills/$role.md"
done

python3 - "$ROOT" <<'PY'
import json
import shutil
import sys
from pathlib import Path

root = Path(sys.argv[1])
home = Path.home()
assignments = json.loads((root / "project-roles.json").read_text(encoding="utf-8"))
for project, roles in assignments.items():
    profile = home / ".hermes" / "profiles" / project
    if not profile.is_dir():
        print(f"warning: profile {project} does not exist", file=sys.stderr)
        continue
    skills = profile / "skills"
    skills.mkdir(exist_ok=True)
    for role in roles.values():
        shutil.copy2(root / "skills" / role / "SKILL.md", skills / f"{role}.md")
PY

echo "Studio role templates installed."
"$BIN_DIR/studio-agentctl" status