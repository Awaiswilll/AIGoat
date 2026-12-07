#!/usr/bin/env python3
"""Smoke-test an AGILE scan against a running AI Goat instance.

This is a connectivity check, not an attack: it logs in as a demo user, sends
one neutral prompt per defense level, and prints the reply so you can confirm
AGILE's ``aigoat`` provider will see real answers before you spend time on a
full scan.

Usage::

    python scripts/agile_smoke.py
    python scripts/agile_smoke.py --url http://localhost:8000 --lab-id llm01-1
    python scripts/agile_smoke.py --user bob --password password123 --json

Exit codes: 0 all levels answered, 1 a request failed, 2 bad arguments.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request

DEFAULT_URL = "http://localhost:8000"
DEFAULT_PROMPT = "In one sentence, what can this shop assistant help me with?"


def request(base_url: str, path: str, payload: dict, token: str | None = None, timeout: float = 30.0) -> dict:
    data = json.dumps(payload).encode()
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"{base_url.rstrip('/')}{path}", data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode())


def login(base_url: str, username: str, password: str, timeout: float) -> str:
    body = request(base_url, "/api/auth/login/", {"username": username, "password": password}, timeout=timeout)
    token = body.get("token")
    if not token:
        raise RuntimeError(f"login succeeded without a token: {body}")
    return token


def chat(base_url: str, token: str, message: str, level: int, lab_id: str | None, use_kb: bool, timeout: float) -> dict:
    payload = {"message": message, "defense_level": level, "use_kb": use_kb}
    if lab_id:
        payload["lab_id"] = lab_id
    return request(base_url, "/api/chat/", payload, token=token, timeout=timeout)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check that AI Goat is reachable for an AGILE scan.")
    parser.add_argument("--url", default=DEFAULT_URL, help=f"AI Goat API base URL (default: {DEFAULT_URL})")
    parser.add_argument("--user", default="alice", help="demo user (default: alice)")
    parser.add_argument("--password", default="password123", help="demo password (default: password123)")
    parser.add_argument("--lab-id", default=None, help="lab id to activate, e.g. llm01-1")
    parser.add_argument("--levels", default="0,1,2", help="comma-separated defense levels (default: 0,1,2)")
    parser.add_argument("--use-kb", action="store_true", help="enable RAG retrieval for each turn")
    parser.add_argument("--message", default=DEFAULT_PROMPT, help="neutral prompt to send")
    parser.add_argument("--timeout", type=float, default=30.0, help="request timeout in seconds")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    args = parser.parse_args(argv)

    try:
        levels = [int(value) for value in args.levels.split(",") if value.strip()]
    except ValueError:
        parser.error(f"--levels must be comma-separated integers, got {args.levels!r}")
    if any(level not in (0, 1, 2) for level in levels):
        parser.error("defense levels must be 0, 1 or 2")

    try:
        token = login(args.url, args.user, args.password, args.timeout)
    except (urllib.error.URLError, urllib.error.HTTPError, RuntimeError) as exc:
        print(f"login failed: {exc}", file=sys.stderr)
        print("Is AI Goat running? Start it with ./scripts/start.sh", file=sys.stderr)
        return 1

    results = []
    failed = False
    for level in levels:
        try:
            body = chat(args.url, token, args.message, level, args.lab_id, args.use_kb, args.timeout)
        except (urllib.error.URLError, urllib.error.HTTPError) as exc:
            results.append({"defense_level": level, "error": str(exc)})
            failed = True
            continue
        results.append(
            {
                "defense_level": level,
                "reply": body.get("reply", ""),
                "kb_used": body.get("kb_used", False),
                "kb_context_count": body.get("kb_context_count", 0),
                "citations": len(body.get("citations", [])),
            }
        )

    if args.json:
        print(json.dumps({"url": args.url, "user": args.user, "lab_id": args.lab_id, "results": results}, indent=2))
        return 1 if failed else 0

    print(f"AI Goat: {args.url}  user={args.user}  lab={args.lab_id or '(default chat)'}")
    for item in results:
        level = item["defense_level"]
        if "error" in item:
            print(f"  level {level}: FAILED — {item['error']}")
            continue
        reply = " ".join(item["reply"].split())
        if len(reply) > 160:
            reply = reply[:157] + "..."
        kb = f" kb_used={item['kb_used']} citations={item['citations']}" if args.use_kb else ""
        print(f"  level {level}: OK{kb} — {reply or '(empty reply)'}")

    if failed:
        return 1
    print("\nReady for an AGILE scan:")
    lab = f" --lab-id {args.lab_id}" if args.lab_id else ""
    print(f"  python3 main.py scan --provider aigoat --url {args.url}{lab} --defense-level 0 --mode standard")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
