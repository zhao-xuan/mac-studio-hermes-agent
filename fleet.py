#!/usr/bin/env python3
"""Small SSH-aware control harness for the local Hermes Mac fleet."""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent


def load_dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


@dataclass(frozen=True)
class Node:
    name: str
    host: str
    user: str
    role: str
    required: bool
    local: bool
    priority: int
    capabilities: tuple[str, ...]


@dataclass(frozen=True)
class NodeStatus:
    name: str
    role: str
    required: bool
    online: bool
    detail: str
    checked_at: int


class Fleet:
    def __init__(self, config_path: Path = ROOT / "fleet.json") -> None:
        with config_path.open(encoding="utf-8") as config_file:
            self.config: dict[str, Any] = json.load(config_file)
        env = {**load_dotenv(ROOT / ".env"), **os.environ}
        self.nodes: dict[str, Node] = {}
        for name, values in self.config["nodes"].items():
            host = env.get(values["host_env"], "")
            user = env.get(values["user_env"], "")
            if not host or not user:
                raise ValueError(f"Missing host/user environment value for {name}")
            self.nodes[name] = Node(
                name=name,
                host=host,
                user=user,
                role=values["role"],
                required=values.get("required", False),
                local=values.get("local", False),
                priority=values.get("priority", 100),
                capabilities=tuple(values.get("capabilities", [])),
            )

    def ssh_command(self, node: Node, remote_command: str) -> list[str]:
        defaults = self.config["defaults"]
        return [
            "ssh",
            "-o", "BatchMode=yes",
            "-o", f"ConnectTimeout={defaults['connect_timeout_seconds']}",
            "-o", "ServerAliveInterval=15",
            "-o", "ServerAliveCountMax=2",
            "-p", str(defaults["ssh_port"]),
            f"{node.user}@{node.host}",
            remote_command,
        ]

    def status(self, node: Node) -> NodeStatus:
        checked_at = int(time.time())
        if node.local:
            return NodeStatus(node.name, node.role, node.required, True, "local", checked_at)
        try:
            result = subprocess.run(
                self.ssh_command(node, "printf ready"),
                capture_output=True,
                text=True,
                timeout=self.config["defaults"]["connect_timeout_seconds"] + 2,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            return NodeStatus(node.name, node.role, node.required, False, str(error), checked_at)
        online = result.returncode == 0 and result.stdout == "ready"
        detail = "ready" if online else (result.stderr.strip() or f"ssh exit {result.returncode}")
        return NodeStatus(node.name, node.role, node.required, online, detail, checked_at)

    def select(self, role: str | None, capability: str | None) -> Node:
        candidates = sorted(self.nodes.values(), key=lambda node: node.priority)
        for node in candidates:
            if role and node.role != role:
                continue
            if capability and capability not in node.capabilities:
                continue
            if self.status(node).online:
                return node
        requested = role or capability or "any"
        raise RuntimeError(f"No online node matches {requested}")

    def select_all(self, role: str | None, capability: str | None) -> list[Node]:
        candidates = sorted(self.nodes.values(), key=lambda node: node.priority)
        matches = []
        for node in candidates:
            if role and node.role != role:
                continue
            if capability and capability not in node.capabilities:
                continue
            if self.status(node).online:
                matches.append(node)
        return matches

    def run(self, node: Node, command: list[str]) -> int:
        if node.local:
            return subprocess.run(command, check=False).returncode
        remote_command = shlex.join(command)
        timeout = self.config["defaults"]["command_timeout_seconds"]
        return subprocess.run(self.ssh_command(node, remote_command), timeout=timeout, check=False).returncode

    def statuses(self) -> list[NodeStatus]:
        return [self.status(node) for node in self.nodes.values()]

    def write_snapshot(self) -> Path:
        state_dir = ROOT / self.config["fleet"]["state_dir"]
        state_dir.mkdir(parents=True, exist_ok=True)
        destination = state_dir / "fleet-status.json"
        temporary = destination.with_suffix(".tmp")
        temporary.write_text(
            json.dumps([asdict(status) for status in self.statuses()], indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(destination)
        return destination


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="action", required=True)

    status_parser = subparsers.add_parser("status", help="Check all fleet nodes")
    status_parser.add_argument("--json", action="store_true")

    subparsers.add_parser("snapshot", help="Atomically update the fleet status file")

    select_parser = subparsers.add_parser("select", help="Select an online node")
    select_parser.add_argument("--role")
    select_parser.add_argument("--capability")

    run_parser = subparsers.add_parser("run", help="Run a command on a node")
    run_parser.add_argument("--node")
    run_parser.add_argument("--role")
    run_parser.add_argument("--capability")
    run_parser.add_argument("command", nargs=argparse.REMAINDER)

    fanout_parser = subparsers.add_parser("fanout", help="Run on all matching online nodes")
    fanout_parser.add_argument("--role")
    fanout_parser.add_argument("--capability")
    fanout_parser.add_argument("command", nargs=argparse.REMAINDER)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    fleet = Fleet()
    if args.action == "status":
        statuses = fleet.statuses()
        if args.json:
            print(json.dumps([asdict(status) for status in statuses], indent=2))
        else:
            for status in statuses:
                availability = "online" if status.online else "offline"
                optional = "" if status.required else " (elastic)"
                print(f"{status.name:12} {availability:7} {status.role}{optional}: {status.detail}")
        return 0 if all(status.online for status in statuses if status.required) else 1

    if args.action == "snapshot":
        print(fleet.write_snapshot())
        return 0

    if args.action == "select":
        print(fleet.select(args.role, args.capability).name)
        return 0

    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        raise ValueError(f"{args.action} requires a command after --")
    if args.action == "fanout":
        nodes = fleet.select_all(args.role, args.capability)
        if not nodes:
            raise RuntimeError("No matching nodes are online")
        print(f"Dispatching to: {', '.join(node.name for node in nodes)}", file=sys.stderr)
        with ThreadPoolExecutor(max_workers=len(nodes)) as executor:
            exit_codes = list(executor.map(lambda node: fleet.run(node, command), nodes))
        return max(exit_codes)
    node = fleet.nodes[args.node] if args.node else fleet.select(args.role, args.capability)
    return fleet.run(node, command)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        print(f"fleet: {error}", file=sys.stderr)
        raise SystemExit(2)