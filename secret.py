#!/usr/bin/env python3
"""Write a credential into one project's Hermes profile.

Values are read from a TTY prompt or piped stdin and are never echoed, never
passed as an argv (which would land in shell history and `ps`), and never
printed back. Only key names are ever displayed.

In multiplex mode Hermes loads each profile's `.env` into an isolated mapping
rather than the process environment, so a secret written here is visible to that
one agent and not to the other ten.
"""

from __future__ import annotations

import argparse
import getpass
import os
import re
import sys
from pathlib import Path

PROFILES = Path.home() / ".hermes" / "profiles"
GLOBAL_ENV = Path.home() / ".hermes" / ".env"
KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")


def env_path(profile: str) -> Path:
    directory = PROFILES / profile
    if not directory.is_dir():
        known = ", ".join(sorted(p.name for p in PROFILES.iterdir() if p.is_dir()))
        raise SystemExit(f"secret: no profile '{profile}'. Known: {known}")
    return directory / ".env"


def read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def write_lines(path: Path, lines: list[str]) -> None:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def key_names(lines: list[str]) -> list[str]:
    names = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            names.append(stripped.split("=", 1)[0].strip())
    return names


def cmd_set(args) -> int:
    if not KEY_RE.match(args.key):
        raise SystemExit(f"secret: '{args.key}' is not a valid env var name (A-Z, 0-9, _)")
    path = env_path(args.profile)

    if sys.stdin.isatty():
        value = getpass.getpass(f"Value for {args.key} (input hidden): ")
    else:
        value = sys.stdin.readline().rstrip("\n")
    if not value:
        raise SystemExit("secret: empty value, nothing written")

    lines = read_lines(path)
    replaced = False
    for index, line in enumerate(lines):
        if line.strip().startswith(f"{args.key}="):
            lines[index] = f"{args.key}={value}"
            replaced = True
            break
    if not replaced:
        lines.append(f"{args.key}={value}")
    write_lines(path, lines)

    print(f"{'updated' if replaced else 'added'} {args.key} in profile '{args.profile}'")
    print("Restart the gateway for a running agent to pick it up: hermes gateway restart")
    return 0


def cmd_list(args) -> int:
    names = key_names(read_lines(env_path(args.profile)))
    if not names:
        print(f"profile '{args.profile}' has no keys")
        return 0
    print(f"profile '{args.profile}' ({len(names)} keys, values not shown):")
    for name in sorted(names):
        print(f"  {name}")
    return 0


def cmd_rm(args) -> int:
    path = env_path(args.profile)
    lines = read_lines(path)
    kept = [line for line in lines if not line.strip().startswith(f"{args.key}=")]
    if len(kept) == len(lines):
        print(f"secret: {args.key} not present in '{args.profile}'", file=sys.stderr)
        return 1
    write_lines(path, kept)
    print(f"removed {args.key} from profile '{args.profile}'")
    return 0


def cmd_prune(args) -> int:
    """Drop keys a profile inherited verbatim from the global .env.

    `hermes profile create --clone` copies the whole global `.env`, which hands
    every project agent every unrelated credential. Only keys whose value
    differs from the global one are project-specific and worth keeping.

    Platform credentials in particular MUST NOT be duplicated: under multiplex
    the default profile owns the single shared listener, and a secondary profile
    holding the same TELEGRAM_BOT_TOKEN makes the gateway refuse to start that
    profile ("one credential cannot be consumed twice") and can trip the
    restart-loop breaker.
    """
    global_pairs = {}
    for line in read_lines(GLOBAL_ENV):
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            name, value = stripped.split("=", 1)
            global_pairs[name.strip()] = value

    profiles = sorted(p.name for p in PROFILES.iterdir() if p.is_dir())
    total = 0
    for profile in profiles:
        path = PROFILES / profile / ".env"
        lines = read_lines(path)
        if not lines:
            continue
        kept, dropped = [], []
        for line in lines:
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and "=" in stripped:
                name, value = stripped.split("=", 1)
                name = name.strip()
                protected = any(name.startswith(prefix) for prefix in args.keep)
                if not protected and global_pairs.get(name) == value:
                    dropped.append(name)
                    continue
            kept.append(line)
        if not dropped:
            continue
        total += len(dropped)
        print(f"{profile:<14} drop {len(dropped)}: {', '.join(sorted(dropped))}")
        if args.apply:
            backup = path.with_suffix(".env.bak")
            backup.write_text("\n".join(lines) + "\n", encoding="utf-8")
            os.chmod(backup, 0o600)
            write_lines(path, kept)

    if total == 0:
        print("nothing to prune")
    elif args.apply:
        print(f"\npruned {total} inherited key(s); backups written as .env.bak")
    else:
        print(f"\n{total} inherited key(s) would be pruned (use --apply)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="action", required=True)

    set_parser = subparsers.add_parser("set", help="Store a credential (value read from tty/stdin)")
    set_parser.add_argument("profile")
    set_parser.add_argument("key")
    set_parser.set_defaults(func=cmd_set)

    list_parser = subparsers.add_parser("list", help="List key names in a profile")
    list_parser.add_argument("profile")
    list_parser.set_defaults(func=cmd_list)

    rm_parser = subparsers.add_parser("rm", help="Remove a key from a profile")
    rm_parser.add_argument("profile")
    rm_parser.add_argument("key")
    rm_parser.set_defaults(func=cmd_rm)

    prune_parser = subparsers.add_parser(
        "prune", help="Drop keys profiles inherited verbatim from the global .env"
    )
    prune_parser.add_argument("--apply", action="store_true", help="Write changes (default: dry run)")
    prune_parser.add_argument(
        "--keep",
        action="append",
        default=[],
        metavar="PREFIX",
        help="Key prefix to protect (repeatable). Do not protect platform credentials.",
    )
    prune_parser.set_defaults(func=cmd_prune)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
