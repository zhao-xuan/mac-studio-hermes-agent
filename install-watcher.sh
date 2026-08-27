#!/bin/zsh
set -euo pipefail

root="${0:A:h}"
runtime="$HOME/.local/share/hermes-fleet"
label="com.tomzhao.hermes-fleet-watch"
plist="$HOME/Library/LaunchAgents/$label.plist"

install -d -m 700 "$runtime/.state"
install -m 700 "$root/fleet.py" "$runtime/fleet.py"
install -m 600 "$root/fleet.json" "$root/.env" "$runtime/"
mkdir -p "$HOME/Library/LaunchAgents"
cat > "$plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>Label</key><string>$label</string>
	<key>ProgramArguments</key>
	<array>
		<string>/usr/bin/python3</string>
		<string>$runtime/fleet.py</string>
		<string>snapshot</string>
	</array>
	<key>RunAtLoad</key><true/>
	<key>StartInterval</key><integer>60</integer>
	<key>WorkingDirectory</key><string>$runtime</string>
	<key>StandardOutPath</key><string>$runtime/.state/fleet-watch.log</string>
	<key>StandardErrorPath</key><string>$runtime/.state/fleet-watch.err</string>
</dict>
</plist>
PLIST
plutil -lint "$plist"
launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$plist"
launchctl kickstart -k "gui/$(id -u)/$label"