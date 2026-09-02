#!/usr/bin/env python3
"""Restricted operations for observing and recovering the Studio Hermes agent."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path


HERMES = Path(os.environ.get("HERMES_BIN", "~/.local/bin/hermes")).expanduser()
OLLAMA = Path(os.environ.get("OLLAMA_BIN", "/usr/local/bin/ollama"))
HERMES_HOME = Path(os.environ.get("HERMES_HOME", "~/.hermes")).expanduser()
ROOT = Path(__file__).resolve().parent
ROLES_FILE = ROOT / "project-roles.json"
SAFE_ID = re.compile(r"^[a-f0-9]{10,32}$")
SAFE_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
SAFE_SCHEDULE = re.compile(r"^(?:every )?[1-9][0-9]*[mhd]$")


def run(command: list[str], *, check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, text=True, capture_output=True, check=check)


def hermes(*arguments: str, check: bool = False) -> subprocess.CompletedProcess[str]:
    return run([str(HERMES), *arguments], check=check)


def command_output(command: list[str]) -> dict[str, object]:
    result = run(command)
    return {
        "ok": result.returncode == 0,
        "output": (result.stdout + result.stderr).strip(),
    }


def system_metrics() -> dict[str, object]:
    load = os.getloadavg()
    top = run(["/usr/bin/top", "-l", "1", "-n", "0"])
    top_lines = top.stdout.splitlines()
    cpu = next((line for line in top_lines if line.startswith("CPU usage:")), "unavailable")
    physical_memory = next((line for line in top_lines if line.startswith("PhysMem:")), "unavailable")
    memory = command_output(["/usr/bin/memory_pressure", "-Q"])
    model = command_output([str(OLLAMA), "ps"]) if OLLAMA.exists() else {
        "ok": False,
        "output": "ollama is not installed",
    }
    return {
        "load_average": [round(value, 2) for value in load],
        "cpu_usage": cpu,
        "physical_memory": physical_memory,
        "memory_pressure": memory,
        "ollama": model,
    }


def status() -> dict[str, object]:
    checks = {
        "host": command_output(["/usr/sbin/scutil", "--get", "ComputerName"]),
        "gateway": command_output([str(HERMES), "gateway", "status"]),
        "cron": command_output([str(HERMES), "cron", "status"]),
        "kanban": command_output([str(HERMES), "kanban", "stats"]),
        "system": system_metrics(),
    }
    checks["ok"] = all(checks[name]["ok"] for name in ("host", "gateway", "cron", "kanban"))
    return checks


def tail_lines(path: Path, count: int) -> list[str]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        return handle.readlines()[-count:]


def diagnose() -> dict[str, object]:
    patterns = re.compile(
        r"ERROR|Traceback|timed out|BLOCKED|missing|unavailable|restart.loop|rate limited",
        re.IGNORECASE,
    )
    findings: list[str] = []
    for name in ("gateway.log", "gateway.error.log", "errors.log"):
        path = HERMES_HOME / "logs" / name
        for line in tail_lines(path, 500):
            if patterns.search(line):
                findings.append(f"{name}: {line.rstrip()}")
    incidents = hermes("cron", "incidents")
    return {
        "recent_findings": findings[-80:],
        "cron_incidents": (incidents.stdout + incidents.stderr).strip(),
    }


def recover_gateway() -> dict[str, object]:
    breaker = HERMES_HOME / "gateway" / "restart_loop.json"
    breaker_removed = breaker.exists()
    breaker.unlink(missing_ok=True)
    result = hermes("gateway", "restart")
    verification = hermes("gateway", "status")
    return {
        "breaker_removed": breaker_removed,
        "restart": (result.stdout + result.stderr).strip(),
        "restart_ok": result.returncode == 0,
        "verification": (verification.stdout + verification.stderr).strip(),
        "healthy": verification.returncode == 0 and "supervised by launchd" in verification.stdout,
    }


def load_roles() -> dict[str, dict[str, str]]:
    return json.loads(ROLES_FILE.read_text(encoding="utf-8"))


def project_workdir(slug: str) -> Path:
    if not SAFE_SLUG.fullmatch(slug):
        raise ValueError("invalid project slug")
    result = hermes("project", "show", slug)
    if result.returncode != 0:
        raise ValueError(f"unknown Hermes project: {slug}")
    match = re.search(r"^\s*primary:\s+(.+)$", result.stdout, re.MULTILINE)
    if not match:
        raise ValueError(f"project has no primary workspace: {slug}")
    workdir = Path(match.group(1)).expanduser().resolve()
    if not workdir.is_dir():
        raise ValueError(f"project workspace is missing: {workdir}")
    return workdir


def create_loop(project: str, role: str, schedule: str) -> dict[str, object]:
    roles = load_roles()
    if project not in roles:
        raise ValueError(f"project has no role assignment: {project}")
    if role not in roles[project].values():
        raise ValueError(f"role {role} is not assigned to {project}")
    if not SAFE_SCHEDULE.fullmatch(schedule):
        raise ValueError("schedule must look like '30m', 'every 2h', or '1d'")

    name = f"{project} {role} loop"
    existing = hermes("cron", "list")
    if name in existing.stdout:
        raise ValueError(f"loop already exists: {name}")
    workdir = project_workdir(project)
    prompt = (
        f"Use the {role} skill. Work on exactly one bounded, highest-priority "
        "incomplete item supported by repository evidence. Run its acceptance "
        "check, update the project's progress record, and leave a factual handoff. "
        "Do not start a second item in this run."
    )
    result = hermes(
        "cron", "create", schedule, prompt,
        "--name", name,
        "--deliver", "local",
        "--skill", role,
        "--workdir", str(workdir),
        "--continuity",
    )
    return {
        "ok": result.returncode == 0,
        "project": project,
        "role": role,
        "workdir": str(workdir),
        "output": (result.stdout + result.stderr).strip(),
    }


def validate_job_id(job_id: str) -> str:
    if not SAFE_ID.fullmatch(job_id):
        raise ValueError("invalid cron job id")
    return job_id


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("status")
    subparsers.add_parser("diagnose")
    subparsers.add_parser("recover-gateway")
    subparsers.add_parser("cron-list")

    for action in ("cron-pause", "cron-resume"):
        child = subparsers.add_parser(action)
        child.add_argument("job_id")

    create = subparsers.add_parser("create-loop")
    create.add_argument("--project", required=True)
    create.add_argument("--role", required=True)
    create.add_argument("--schedule", default="every 30m")
    return parser


def main() -> int:
    arguments = build_parser().parse_args()
    try:
        if arguments.command == "status":
            result = status()
        elif arguments.command == "diagnose":
            result = diagnose()
        elif arguments.command == "recover-gateway":
            result = recover_gateway()
        elif arguments.command == "cron-list":
            cron = hermes("cron", "list")
            result = {"ok": cron.returncode == 0, "output": (cron.stdout + cron.stderr).strip()}
        elif arguments.command in {"cron-pause", "cron-resume"}:
            action = arguments.command.removeprefix("cron-")
            cron = hermes("cron", action, validate_job_id(arguments.job_id))
            result = {"ok": cron.returncode == 0, "output": (cron.stdout + cron.stderr).strip()}
        else:
            result = create_loop(arguments.project, arguments.role, arguments.schedule)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        return 2

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())