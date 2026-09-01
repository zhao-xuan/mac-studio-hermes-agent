#!/usr/bin/env python3
"""Bind Telegram chats/topics to Hermes profiles.

`auto` is the normal path: point it at a forum supergroup the bot administrates
and it creates one topic per profile, then writes a `gateway.profile_routes`
entry per topic. `scan` is the fallback for chats the bot cannot create topics
in — send `bind <profile>` in each chat and it reads them back.

The gateway long-polls getUpdates, so it must be stopped while we read them;
this script stops and restarts it around any poll.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

HERMES_HOME = Path.home() / ".hermes"
CONFIG_PATH = HERMES_HOME / "config.yaml"
ENV_PATH = HERMES_HOME / ".env"
PLATFORM = "telegram"

# Topic titles are what you actually read in Telegram, so keep them human.
TITLES = {
    "onshape": "Onshape CAD",
    "charme": "Charme Customizer",
    "glite": "Glite",
    "ai-auditing": "AI Auditing",
    "homepage": "My Homepage",
    "kuri": "PocketKuri",
    "lingomusic": "LingoMusic",
    "freesplit": "FreeSplit",
    "cmdchronicle": "CmdChronicle",
    "encorediary": "EncoreDiary",
    "papersignal": "PaperSignal",
}


def bot_token() -> str:
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        if line.startswith("TELEGRAM_BOT_TOKEN="):
            token = line.split("=", 1)[1].strip().strip('"').strip("'")
            if token:
                return token
    raise SystemExit("bind-telegram: TELEGRAM_BOT_TOKEN is not set in ~/.hermes/.env")


def api(token: str, method: str, **params) -> dict:
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = urllib.parse.urlencode(params).encode() if params else None
    try:
        with urllib.request.urlopen(url, data=data, timeout=30) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as error:
        payload = json.load(error)
    if not payload.get("ok"):
        raise RuntimeError(payload.get("description", "unknown Telegram error"))
    return payload["result"]


def known_profiles() -> list[str]:
    root = HERMES_HOME / "profiles"
    return sorted(path.name for path in root.iterdir() if path.is_dir())


def gateway(action: str) -> None:
    subprocess.run(["hermes", "gateway", action], check=False, capture_output=True)


class GatewayPaused:
    """Free the getUpdates long poll for the duration of a read.

    Every stop posts a shutdown notice to Telegram and counts toward the
    restart-loop breaker, so the gateway is only ever cycled once per run and
    only when an update read is actually required.
    """

    def __enter__(self) -> "GatewayPaused":
        gateway("stop")
        return self

    def __exit__(self, *_exc) -> None:
        gateway("start")


def load_config() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}


def configured_routes() -> list[dict]:
    return (load_config().get("gateway") or {}).get("profile_routes") or []


def write_routes(new_routes: dict[tuple[str, str | None], str]) -> int:
    config = load_config()
    section = config.setdefault("gateway", {})
    merged = {(r.get("chat_id"), r.get("thread_id")): r for r in section.get("profile_routes") or []}
    for (chat_id, thread_id), slug in new_routes.items():
        merged[(chat_id, thread_id)] = {
            "name": f"{PLATFORM}-{slug}",
            "platform": PLATFORM,
            "profile": slug,
            "chat_id": chat_id,
            **({"thread_id": thread_id} if thread_id else {}),
            "enabled": True,
        }
    section["multiplex_profiles"] = True
    section["profile_routes"] = sorted(merged.values(), key=lambda route: route["name"])

    CONFIG_PATH.with_suffix(".yaml.bak").write_text(
        CONFIG_PATH.read_text(encoding="utf-8"), encoding="utf-8"
    )
    CONFIG_PATH.write_text(
        yaml.safe_dump(config, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    return len(section["profile_routes"])


def find_forum_chat(token: str) -> str | None:
    """Find a forum group the bot already talks in, using Hermes' own state.

    getUpdates is useless for discovery here: the running gateway has already
    consumed those updates and advanced the offset, so they are gone whether or
    not the gateway is stopped. Every chat the gateway has seen is recorded in
    state.db, so read that and confirm with getChat.
    """
    state_db = HERMES_HOME / "state.db"
    if not state_db.exists():
        return None
    connection = sqlite3.connect(f"file:{state_db}?mode=ro", uri=True)
    try:
        rows = connection.execute(
            "SELECT entry_json FROM gateway_routing WHERE session_key LIKE 'agent:main:telegram:%'"
        ).fetchall()
    finally:
        connection.close()

    seen: list[str] = []
    for (entry,) in rows:
        origin = (json.loads(entry) or {}).get("origin") or {}
        chat_id = origin.get("chat_id")
        if chat_id and origin.get("chat_type") in {"group", "supergroup"} and chat_id not in seen:
            seen.append(str(chat_id))

    for chat_id in seen:
        try:
            if api(token, "getChat", chat_id=chat_id).get("is_forum"):
                return chat_id
        except RuntimeError:
            continue
    return None


def cmd_auto(args) -> int:
    token = bot_token()

    # Nothing here needs the gateway stopped: discovery reads state.db, and
    # creating topics / sending messages does not conflict with its long poll.
    chat_id = args.chat_id or find_forum_chat(token)
    if not chat_id:
        print(
            "bind-telegram: no forum supergroup found.\n"
            "Create a Telegram group, turn on Topics, add the bot as an admin with the\n"
            "'Manage Topics' permission, send any message in it, then re-run.\n"
            "Already know the group id? Pass --chat-id.",
            file=sys.stderr,
        )
        return 1

    chat = api(token, "getChat", chat_id=chat_id)
    if not chat.get("is_forum"):
        print(f"bind-telegram: chat {chat_id} does not have Topics enabled", file=sys.stderr)
        return 1
    print(f"Forum: {chat.get('title', chat_id)} ({chat_id})\n")

    bound = {route["profile"] for route in configured_routes()}
    new_routes: dict[tuple[str, str | None], str] = {}
    try:
        for slug in known_profiles():
            if slug in bound and not args.recreate:
                print(f"  · {slug:<14} already bound")
                continue
            title = TITLES.get(slug, slug)
            try:
                topic = api(token, "createForumTopic", chat_id=chat_id, name=title)
            except RuntimeError as error:
                print(f"  ✗ {slug:<14} {error}", file=sys.stderr)
                continue
            thread_id = str(topic["message_thread_id"])
            new_routes[(chat_id, thread_id)] = slug
            print(f"  ✓ {slug:<14} topic {thread_id} — {title}")
            try:
                api(
                    token,
                    "sendMessage",
                    chat_id=chat_id,
                    message_thread_id=thread_id,
                    text=f"Bound to the {slug} agent. Ask it what to work on next.",
                )
            except RuntimeError:
                pass  # The topic exists and is routed; the greeting is cosmetic.
            time.sleep(args.delay)
    finally:
        # Telegram rate-limits topic creation, so persist whatever succeeded —
        # otherwise a re-run creates a second topic for every bound profile.
        if new_routes:
            total = write_routes(new_routes)
            print(f"\nWrote {total} route(s) to {CONFIG_PATH.name} (backup: config.yaml.bak)")

    if not new_routes:
        print("\nNothing new to bind.")
        return 0
    gateway("restart")
    print("Gateway restarted to pick up the new routes.")
    return 0


def cmd_adopt(args) -> int:
    """Record topics that already exist, e.g. after a partially failed auto run."""
    pairs: dict[tuple[str, str | None], str] = {}
    profiles = set(known_profiles())
    for item in args.mapping:
        if "=" not in item:
            raise SystemExit(f"bind-telegram: expected slug=thread_id, got '{item}'")
        slug, thread_id = item.split("=", 1)
        if slug not in profiles:
            raise SystemExit(f"bind-telegram: no such profile '{slug}'")
        pairs[(args.chat_id, thread_id.strip())] = slug
        print(f"  {slug:<14} topic {thread_id.strip()}")
    total = write_routes(pairs)
    print(f"\nWrote {total} route(s) to {CONFIG_PATH.name}")
    gateway("restart")
    return 0


def cmd_scan(args) -> int:
    token = bot_token()
    profiles = set(known_profiles())
    with GatewayPaused():
        updates = api(token, "getUpdates", timeout=0, limit=100)

    new_routes: dict[tuple[str, str | None], str] = {}
    for update in updates:
        message = update.get("message") or update.get("channel_post") or {}
        text = (message.get("text") or "").strip()
        if not text.lower().startswith("bind "):
            continue
        slug = text.split(None, 1)[1].strip().lower()
        if slug not in profiles:
            print(f"  ! ignoring 'bind {slug}': no such profile", file=sys.stderr)
            continue
        thread_id = message.get("message_thread_id")
        new_routes[(str(message["chat"]["id"]), str(thread_id) if thread_id else None)] = slug

    if not new_routes:
        print(
            "bind-telegram: no `bind <profile>` messages found.\n"
            f"Profiles: {', '.join(sorted(profiles))}",
            file=sys.stderr,
        )
        return 1
    for (chat_id, thread_id), slug in sorted(new_routes.items(), key=lambda item: item[1]):
        print(f"  {slug:<14} <- chat {chat_id}" + (f" topic {thread_id}" if thread_id else ""))
    if args.dry_run:
        return 0
    total = write_routes(new_routes)
    print(f"\nWrote {total} route(s) to {CONFIG_PATH.name}")
    gateway("restart")
    return 0


def cmd_list(_args) -> int:
    routes = configured_routes()
    if not routes:
        print("no routes configured")
    else:
        print("profile        chat            topic")
        for route in routes:
            print(f"{route['profile']:<14} {route.get('chat_id', '-'):<15} {route.get('thread_id', '-')}")
    unbound = set(known_profiles()) - {route["profile"] for route in routes}
    if unbound:
        print(f"\nunbound: {', '.join(sorted(unbound))}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="action", required=True)

    auto_parser = subparsers.add_parser("auto", help="Create one forum topic per profile and bind it")
    auto_parser.add_argument("--chat-id", help="Forum supergroup id (default: auto-detect)")
    auto_parser.add_argument("--recreate", action="store_true", help="Re-create topics for bound profiles")
    auto_parser.add_argument(
        "--delay", type=float, default=1.5, help="Seconds between topic creations (rate limiting)"
    )
    auto_parser.set_defaults(func=cmd_auto)

    adopt_parser = subparsers.add_parser(
        "adopt", help="Record already-created topics, e.g. slug=threadid slug=threadid"
    )
    adopt_parser.add_argument("--chat-id", required=True)
    adopt_parser.add_argument("mapping", nargs="+", metavar="slug=thread_id")
    adopt_parser.set_defaults(func=cmd_adopt)

    scan_parser = subparsers.add_parser("scan", help="Read `bind <profile>` messages instead")
    scan_parser.add_argument("--dry-run", action="store_true")
    scan_parser.set_defaults(func=cmd_scan)

    list_parser = subparsers.add_parser("list", help="Show configured routes")
    list_parser.set_defaults(func=cmd_list)

    args = parser.parse_args()
    try:
        return args.func(args)
    except RuntimeError as error:
        print(f"bind-telegram: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
