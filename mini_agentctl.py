#!/usr/bin/env python3
"""Mac Mini client for the restricted Studio Hermes control interface."""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path


CONFIG = Path(os.environ.get("MINI_AGENT_ENV", "~/.config/hermes-fleet/mini-agent.env")).expanduser()
SAFE_ID = re.compile(r"^[a-f0-9]{10,32}$")
SAFE_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
SAFE_SCHEDULE = re.compile(r"^(?:every )?[1-9][0-9]*[mhd]$")


def load_config() -> dict[str, str]:
    values: dict[str, str] = {}
    if CONFIG.exists():
        for raw_line in CONFIG.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    values.update({key: value for key, value in os.environ.items() if key.startswith("STUDIO_")})
    return values


def validate_token(value: str, pattern: re.Pattern[str], label: str) -> str:
    if not pattern.fullmatch(value):
        raise ValueError(f"invalid {label}")
    return value


def remote(arguments: list[str]) -> subprocess.CompletedProcess[str]:
    config = load_config()
    host = config.get("STUDIO_HOST", "")
    user = config.get("STUDIO_USER", "")
    if not re.fullmatch(r"[A-Za-z0-9.-]+", host):
        raise ValueError("STUDIO_HOST is missing or invalid")
    if not re.fullmatch(r"[A-Za-z0-9._-]+", user):
        raise ValueError("STUDIO_USER is missing or invalid")
    expected_ctl = f"/Users/{user}/.local/bin/studio-agentctl"
    remote_ctl = config.get("STUDIO_AGENTCTL", expected_ctl)
    if remote_ctl != expected_ctl:
        raise ValueError("STUDIO_AGENTCTL must use the installed restricted controller")
    command = shlex.join([remote_ctl, *arguments])
    return subprocess.run(
        [
            "/usr/bin/ssh",
            "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=8",
            "-o", "ServerAliveInterval=15",
            f"{user}@{host}",
            command,
        ],
        text=True,
        capture_output=True,
    )


def invoke(arguments: list[str]) -> tuple[int, str]:
    result = remote(arguments)
    output = (result.stdout + result.stderr).strip()
    return result.returncode, output


def watch() -> tuple[int, dict[str, object]]:
    status_code, status_output = invoke(["status"])
    if status_code != 0:
        return status_code, {"ok": False, "action": "none", "status": status_output}
    try:
        current = json.loads(status_output)
    except json.JSONDecodeError:
        return 2, {"ok": False, "action": "none", "status": status_output}

    action = "none"
    recovery: object = None
    if not current.get("gateway", {}).get("ok", False):
        action = "recover-gateway"
        recovery_code, recovery_output = invoke(["recover-gateway"])
        try:
            recovery = json.loads(recovery_output)
        except json.JSONDecodeError:
            recovery = recovery_output
        if recovery_code != 0:
            return recovery_code, {"ok": False, "action": action, "recovery": recovery}

    diagnosis_code, diagnosis_output = invoke(["diagnose"])
    return 0, {
        "ok": True,
        "action": action,
        "studio": current,
        "diagnosis_ok": diagnosis_code == 0,
        "diagnosis": json.loads(diagnosis_output) if diagnosis_output.startswith("{") else diagnosis_output,
        "recovery": recovery,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("status", "diagnose", "watch", "gateway-restart", "cron-list"):
        subparsers.add_parser(command)
    for command in ("cron-pause", "cron-resume"):
        child = subparsers.add_parser(command)
        child.add_argument("job_id")
    create = subparsers.add_parser("create-loop")
    create.add_argument("--project", required=True)
    create.add_argument("--role", required=True)
    create.add_argument("--schedule", default="every 30m")
    return parser


def main() -> int:
    arguments = build_parser().parse_args()
    try:
        if arguments.command == "watch":
            code, payload = watch()
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return code
        if arguments.command in {"status", "diagnose", "cron-list"}:
            remote_arguments = [arguments.command]
        elif arguments.command == "gateway-restart":
            remote_arguments = ["recover-gateway"]
        elif arguments.command in {"cron-pause", "cron-resume"}:
            remote_arguments = [
                arguments.command,
                validate_token(arguments.job_id, SAFE_ID, "cron job id"),
            ]
        else:
            project = validate_token(arguments.project, SAFE_SLUG, "project slug")
            role = validate_token(arguments.role, SAFE_SLUG, "role")
            schedule = validate_token(arguments.schedule, SAFE_SCHEDULE, "schedule")
            remote_arguments = [
                "create-loop", "--project", project,
                "--role", role,
                "--schedule", schedule,
            ]
        code, output = invoke(remote_arguments)
        print(output)
        return code
    except (OSError, ValueError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    sys.exit(main())