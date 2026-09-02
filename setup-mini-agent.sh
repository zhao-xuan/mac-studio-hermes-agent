#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$ROOT/.env"

MINI_HOST="${IP_MAC_MINI:?IP_MAC_MINI is required}"
MINI_USER="${USERNAME_MAC_MINI:?USERNAME_MAC_MINI is required}"
STUDIO_HOST="${IP_MAC_STUDIO:?IP_MAC_STUDIO is required}"
STUDIO_USER="${USERNAME_MAC_STUDIO:?USERNAME_MAC_STUDIO is required}"
TARGET="$MINI_USER@$MINI_HOST"
REMOTE_RUNTIME="/Users/$MINI_USER/.local/share/hermes-fleet"

ssh -o BatchMode=yes "$TARGET" "install -d -m 700 '$REMOTE_RUNTIME' '$HOME/.local/bin' '$HOME/.config/hermes-fleet' '$HOME/.hermes/skills' '$HOME/.hermes/scripts'"
scp -q "$ROOT/mini_agentctl.py" "$TARGET:$REMOTE_RUNTIME/mini_agentctl.py"
scp -q "$ROOT/mini-watch.sh" "$TARGET:$REMOTE_RUNTIME/mini-watch.sh"
scp -q "$ROOT/skills/studio-operator/SKILL.md" "$TARGET:$REMOTE_RUNTIME/studio-operator.md"

config_file="$ROOT/.state/mini-agent.env"
install -d -m 700 "$ROOT/.state"
cat > "$config_file" <<EOF
STUDIO_HOST=$STUDIO_HOST
STUDIO_USER=$STUDIO_USER
STUDIO_AGENTCTL=/Users/$STUDIO_USER/.local/bin/studio-agentctl
EOF
chmod 600 "$config_file"
scp -q "$config_file" "$TARGET:/Users/$MINI_USER/.config/hermes-fleet/mini-agent.env"

ssh -o BatchMode=yes "$TARGET" "chmod 700 '$REMOTE_RUNTIME/mini_agentctl.py' '$REMOTE_RUNTIME/mini-watch.sh'; chmod 600 '$REMOTE_RUNTIME/studio-operator.md' '/Users/$MINI_USER/.config/hermes-fleet/mini-agent.env'; ln -sfn '$REMOTE_RUNTIME/mini_agentctl.py' '/Users/$MINI_USER/.local/bin/mini-agentctl'; ln -sfn '$REMOTE_RUNTIME/studio-operator.md' '/Users/$MINI_USER/.hermes/skills/studio-operator.md'"

ssh -o BatchMode=yes "$TARGET" /bin/bash <<'REMOTE'
set -euo pipefail
HERMES=("$HOME/.hermes/hermes-agent/venv/bin/python" -m hermes_cli.main)
STUDIO_HOST="$(sed -n 's/^STUDIO_HOST=//p' "$HOME/.config/hermes-fleet/mini-agent.env" | head -n 1)"

if ! "${HERMES[@]}" profile list | awk 'NR > 2 {print $1}' | grep -Fxq mini-agent; then
  "${HERMES[@]}" profile create mini-agent --no-skills \
    --description "Monitor and safely operate the Mac Studio Hermes controller over an allowlisted SSH interface." >/dev/null
fi
install -d "$HOME/.hermes/profiles/mini-agent/skills" "$HOME/.hermes/profiles/mini-agent/scripts"
install -m 600 "$HOME/.local/share/hermes-fleet/studio-operator.md" \
  "$HOME/.hermes/profiles/mini-agent/skills/studio-operator.md"
install -m 700 "$HOME/.local/share/hermes-fleet/mini-watch.sh" \
  "$HOME/.hermes/scripts/mini-watch.sh"
install -m 700 "$HOME/.local/share/hermes-fleet/mini-watch.sh" \
  "$HOME/.hermes/profiles/mini-agent/scripts/mini-watch.sh"

"${HERMES[@]}" -p mini-agent config set model.default mac-coder:latest >/dev/null
"${HERMES[@]}" -p mini-agent config set model.provider custom >/dev/null
"${HERMES[@]}" -p mini-agent config set model.base_url "http://$STUDIO_HOST:11434/v1" >/dev/null

if ! "${HERMES[@]}" -p mini-agent cron list | grep -Fq 'Mac Studio Hermes Health Watch'; then
  "${HERMES[@]}" -p mini-agent cron create 'every 15m' \
    --name 'Mac Studio Hermes Health Watch' \
    --script "mini-watch.sh" \
    --no-agent --deliver local
fi
if ! "${HERMES[@]}" -p mini-agent cron list | grep -Fq 'Mac Studio Agent Operations Review'; then
  "${HERMES[@]}" -p mini-agent cron create 'every 1h' \
    'Use the studio-operator skill. Run mini-agentctl status, diagnose, and cron-list. Correlate current kanban and cron execution state with recent errors. If and only if the Studio gateway is unhealthy, run mini-agentctl watch and verify recovery. Identify repeated task blockers or missing tools. Apply no arbitrary shell changes on Studio. Report a concise progress summary, autonomous action taken, and exact non-secret manual actions still required. Pause a project role loop only when its documented acceptance criteria are complete or repeated no-progress is evidenced; never pause the dedicated Onshape chain without explicit user instruction.' \
    --name 'Mac Studio Agent Operations Review' \
    --skill studio-operator \
    --continuity --deliver local
fi
"${HERMES[@]}" -p mini-agent cron list | grep -Fq 'Mac Studio Hermes Health Watch'
"${HERMES[@]}" -p mini-agent cron list | grep -Fq 'Mac Studio Agent Operations Review'
gateway_status="$("${HERMES[@]}" -p mini-agent gateway status 2>&1 || true)"
if ! grep -Fq 'supervised by launchd' <<<"$gateway_status"; then
  label="ai.hermes.gateway-mini-agent"
  plist="$HOME/Library/LaunchAgents/$label.plist"
  "${HERMES[@]}" -p mini-agent gateway stop >/dev/null 2>&1 || true
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
  if [[ -f "$plist" ]]; then
    launchctl bootstrap "gui/$(id -u)" "$plist"
    launchctl kickstart -k "gui/$(id -u)/$label"
  else
    "${HERMES[@]}" -p mini-agent gateway install --start-now
  fi
else
  "${HERMES[@]}" -p mini-agent gateway start >/dev/null
fi
REMOTE

echo "Mini agent control layer installed on $TARGET."
ssh -o BatchMode=yes "$TARGET" "/Users/$MINI_USER/.local/bin/mini-agentctl status"