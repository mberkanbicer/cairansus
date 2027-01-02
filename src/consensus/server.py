"""Standalone CLI and Uvicorn entrypoint for the Cairensus local server."""

from __future__ import annotations

import argparse
import os
import secrets
import socket
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn

from consensus.config import get_default_db_path

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _find_available_port(host: str, preferred_port: int, max_tries: int = 20) -> int:
    for offset in range(max_tries):
        port = preferred_port + offset
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((host, port))
                return port
            except OSError:
                continue
    raise RuntimeError(
        f"No available port found in range {preferred_port}..{preferred_port + max_tries - 1}"
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="cairensus",
        description="Start the standalone Cairensus local web server.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Preferred port (default: 8000)")
    parser.add_argument(
        "--allow-remote",
        action="store_true",
        help="Explicitly allow binding to a non-loopback host (enforces Bearer API token auth).",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open the web UI automatically in the default browser.",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="Optional override path for the SQLite Blackboard database.",
    )
    args = parser.parse_args(argv)

    is_loopback = args.host.strip().lower() in _LOOPBACK_HOSTS
    if not is_loopback and not args.allow_remote:
        print(
            f"Security error: refusing to bind to non-loopback host {args.host!r} without --allow-remote.\n"
            "Cairensus exposes local repository inspection and CLI login helpers. "
            "Use --host 127.0.0.1 (default) or pass --allow-remote to enable Bearer token auth.",
            file=sys.stderr,
        )
        raise SystemExit(2)

    if not is_loopback:
        token = os.environ.get("CAIRENSUS_API_TOKEN") or secrets.token_urlsafe(32)
        os.environ["CAIRENSUS_API_TOKEN"] = token
        print(f"Remote mode enabled — API Bearer Token: {token}")

    if args.db is not None:
        resolved_db = str(args.db.expanduser().resolve())
        os.environ["CAIRENSUS_DB_PATH"] = resolved_db
        os.environ["CONSENSUS_DB_PATH"] = resolved_db

    port = _find_available_port(args.host, args.port)
    url = f"http://{args.host}:{port}/"
    db_path = get_default_db_path()

    print(f"Cairensus starting: {url}")
    print(f"Database (persistent): {db_path}")
    if port != args.port:
        print(f"Note: port {args.port} was busy, using {port}.")

    if not args.no_browser:
        timer = threading.Timer(1.2, webbrowser.open, args=[url])
        timer.daemon = True
        timer.start()

    uvicorn.run("consensus.api:app", host=args.host, port=port, reload=False)


if __name__ == "__main__":
    main()
