#!/usr/bin/env python3
"""Seed one bounded, role-specific task for each project without a dedicated loop."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parent
HERMES = Path.home() / ".local" / "bin" / "hermes"

TASKS = {
    "charme": (
        "Audit and fix one mobile customizer usability blocker",
        "product-usability-agent",
    ),
    "glite": (
        "Fix one evidenced backend type or lint blocker",
        "product-refactor-debug-agent",
    ),
    "ai-auditing": (
        "Implement one incomplete rule-driven audit risk slice",
        "product-dev-agent",
    ),
    "homepage": (
        "Fix the highest-impact accessibility or responsive issue",
        "product-usability-agent",
    ),
    "kuri": (
        "Implement one bounded geolocation or budget-matching slice",
        "product-dev-agent",
    ),
    "lingomusic": (
        "Implement one bounded tokenization-to-annotation slice",
        "product-dev-agent",
    ),
    "freesplit": (
        "Audit and fix one receipt workflow usability failure",
        "product-usability-agent",
    ),
    "cmdchronicle": (
        "Complete one bounded history-analysis pipeline slice",
        "product-dev-agent",
    ),
    "encorediary": (
        "Fix one concert-card creation or sharing usability issue",
        "product-usability-agent",
    ),
    "papersignal": (
        "Reproduce and fix one portal tracking usability failure",
        "product-usability-agent",
    ),
}


def body(project: str, role: str) -> str:
    return f"""Use the {role} skill and work only in the {project} project.

Read the repository instructions, README, backlog/progress files, git status,
recent history, and package metadata. Confirm the requested problem is still the
highest-priority incomplete item; if repository evidence identifies a more
urgent broken or half-finished item in the same role, take that instead and
record why.

Deliver exactly one user-visible or behaviorally testable improvement. Before
editing, name one focused acceptance command. After the first substantive edit,
run it immediately; before completion also run `git diff --check`. Preserve
existing changes and do not commit secrets.

Update the project's existing progress record with the result and exact checks.
If more MVP work remains and no equivalent open card exists, create exactly one
bounded successor card for project/tenant/assignee `{project}`, attach skill
`{role}`, use priority 50 and max runtime 45m. Do not create a successor when a
credential, permission, hardware action, or product decision requires the user;
record that blocker instead."""


def prepare_worktree(task: dict[str, object]) -> str:
    workspace = Path(str(task["workspace_path"])).expanduser()
    branch = str(task["branch_name"])
    project_root = workspace.parent.parent
    if workspace.is_dir():
        check = subprocess.run(
            ["git", "-C", str(workspace), "rev-parse", "--show-toplevel"],
            text=True,
            capture_output=True,
        )
        if check.returncode != 0:
            raise RuntimeError(f"existing workspace is not a Git worktree: {workspace}")
        return "existing"

    workspace.parent.mkdir(parents=True, exist_ok=True)
    branch_check = subprocess.run(
        ["git", "-C", str(project_root), "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"],
    )
    command = ["git", "-C", str(project_root), "worktree", "add", str(workspace)]
    command.extend([branch] if branch_check.returncode == 0 else ["-b", branch])
    created = subprocess.run(command, text=True, capture_output=True)
    if created.returncode != 0:
        raise RuntimeError(created.stderr.strip() or created.stdout.strip())
    return "created"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    arguments = parser.parse_args()
    results = []
    for project, (title, role) in TASKS.items():
        command = [
            str(HERMES), "kanban", "create", title,
            "--body", body(project, role),
            "--project", project,
            "--tenant", project,
            "--assignee", project,
            "--priority", "50",
            "--max-runtime", "45m",
            "--max-retries", "2",
            "--skill", role,
            "--idempotency-key", f"project-role-loop-v1-{project}",
            "--created-by", "studio-role-bootstrap",
            "--json",
        ]
        if arguments.dry_run:
            results.append({"project": project, "role": role, "command": command})
            continue
        completed = subprocess.run(command, text=True, capture_output=True)
        if completed.returncode != 0:
            results.append({"project": project, "ok": False, "error": completed.stderr.strip()})
            continue
        payload = json.loads(completed.stdout)
        try:
            worktree = prepare_worktree(payload)
        except RuntimeError as error:
            results.append({"project": project, "ok": False, "error": str(error), "task": payload})
            continue
        results.append({
            "project": project,
            "role": role,
            "ok": True,
            "worktree": worktree,
            "task": payload,
        })
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0 if all(result.get("ok", True) for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())