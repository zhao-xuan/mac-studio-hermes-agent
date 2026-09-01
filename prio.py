#!/usr/bin/env python3
"""Re-prioritise a whole project on the shared Hermes kanban board.

`hermes kanban create --priority N` only sets priority at creation time, and
the dispatcher orders ready tasks by `priority DESC, created_at ASC`. This
raises or lowers every open task of one tenant so a project can be moved to the
front of the queue mid-flight.
"""

from __future__ import annotations

import argparse
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

DB_PATH = Path(os.environ.get("HERMES_KANBAN_DB", Path.home() / ".hermes" / "kanban.db"))
OPEN_STATES = ("todo", "ready", "blocked", "scheduled", "review", "triage")


def connect() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise SystemExit(f"prio: no kanban database at {DB_PATH}; run `hermes kanban init`")
    connection = sqlite3.connect(DB_PATH, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout=30000")
    return connection


def set_priority(connection: sqlite3.Connection, tenant: str, priority: int) -> int:
    placeholders = ",".join("?" for _ in OPEN_STATES)
    with connection:
        cursor = connection.execute(
            f"UPDATE tasks SET priority = ? WHERE tenant = ? AND status IN ({placeholders})",
            (priority, tenant, *OPEN_STATES),
        )
    return cursor.rowcount


def highest_priority(connection: sqlite3.Connection) -> int:
    placeholders = ",".join("?" for _ in OPEN_STATES)
    row = connection.execute(
        f"SELECT MAX(priority) AS top FROM tasks WHERE status IN ({placeholders})", OPEN_STATES
    ).fetchone()
    return row["top"] or 0


def show(connection: sqlite3.Connection) -> str:
    placeholders = ",".join("?" for _ in OPEN_STATES)
    rows = connection.execute(
        f"SELECT COALESCE(tenant, '-') AS tenant, MAX(priority) AS priority, COUNT(*) AS open_tasks"
        f" FROM tasks WHERE status IN ({placeholders})"
        " GROUP BY tenant ORDER BY priority DESC, tenant ASC",
        OPEN_STATES,
    ).fetchall()
    if not rows:
        return "no open tasks"
    lines = ["tenant        prio   open"]
    lines += [f"{row['tenant']:<12} {row['priority']:>5} {row['open_tasks']:>6}" for row in rows]
    return "\n".join(lines)


def project_of(slug: str) -> tuple[str, str] | None:
    """Resolve a project slug to its (id, primary path) via the hermes CLI."""
    result = subprocess.run(
        ["hermes", "project", "show", slug], capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        return None
    identifier = re.search(r"\[(p_[0-9a-f]+)\]", result.stdout)
    primary = re.search(r"^\s*primary:\s*(.+)$", result.stdout, re.MULTILINE)
    if not identifier or not primary:
        return None
    return identifier.group(1), primary.group(1).strip()


def repair(connection: sqlite3.Connection, apply: bool) -> list[str]:
    """Anchor open cards to their tenant's project.

    Agent-created and decomposed cards routinely land with `project_id` NULL and
    a scratch workspace, which makes a worker run in an empty temp dir instead
    of the repository. Tenant is always correct, so it is the safe key to
    re-derive the project from.
    """
    placeholders = ",".join("?" for _ in OPEN_STATES)
    rows = connection.execute(
        f"SELECT id, tenant FROM tasks WHERE status IN ({placeholders})"
        " AND tenant IS NOT NULL AND project_id IS NULL",
        OPEN_STATES,
    ).fetchall()

    fixed, resolved = [], {}
    for row in rows:
        tenant = row["tenant"]
        if tenant not in resolved:
            resolved[tenant] = project_of(tenant)
        project = resolved[tenant]
        if project is None:
            print(f"  ! {row['id']}: no project for tenant '{tenant}'", file=sys.stderr)
            continue
        project_id, primary = project
        workspace = f"{primary.rstrip('/')}/.worktrees/{row['id']}"
        if apply:
            connection.execute(
                "UPDATE tasks SET project_id = ?, workspace_kind = 'worktree', workspace_path = ?"
                " WHERE id = ?",
                (project_id, workspace, row["id"]),
            )
        fixed.append(f"{row['id']}  {tenant:<14} -> {workspace}")
    if apply and fixed:
        connection.commit()
    return fixed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="action", required=True)
    subparsers.add_parser("show", help="Per-tenant priority and open task counts")

    set_parser = subparsers.add_parser("set", help="Set a tenant's priority")
    set_parser.add_argument("tenant")
    set_parser.add_argument("priority", type=int)

    boost_parser = subparsers.add_parser("boost", help="Move a tenant ahead of every other tenant")
    boost_parser.add_argument("tenant")

    repair_parser = subparsers.add_parser(
        "repair", help="Anchor open cards with no project link to their tenant's repo"
    )
    repair_parser.add_argument("--apply", action="store_true", help="Write changes (default: dry run)")

    args = parser.parse_args()
    connection = connect()

    if args.action == "show":
        print(show(connection))
        return 0

    if args.action == "repair":
        fixed = repair(connection, args.apply)
        if not fixed:
            print("nothing to repair")
            return 0
        print("\n".join(fixed))
        print(f"\n{len(fixed)} card(s) {'repaired' if args.apply else 'would be repaired (use --apply)'}")
        return 0

    priority = args.priority if args.action == "set" else highest_priority(connection) + 10
    updated = set_priority(connection, args.tenant, priority)
    if updated == 0:
        print(f"prio: no open tasks for tenant '{args.tenant}'", file=sys.stderr)
        return 1
    print(f"{args.tenant} -> priority {priority} ({updated} task(s))\n")
    print(show(connection))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
