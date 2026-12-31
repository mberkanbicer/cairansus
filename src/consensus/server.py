"""Standalone CLI and Uvicorn entrypoint for the Consensus local server."""

from __future__ import annotations

import argparse
import os
import socket
import threading
import webbrowser
from pathlib import Path

import uvicorn

from consensus.config import get_default_db_path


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
        prog="consensus",
        description="Start the standalone Consensus local web server.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Preferred port (default: 8000)")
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

    if args.db is not None:
        os.environ["CONSENSUS_DB_PATH"] = str(args.db.expanduser().resolve())

    port = _find_available_port(args.host, args.port)
    url = f"http://{args.host}:{port}/"
    db_path = get_default_db_path()

    print(f"Consensus başlatılıyor: {url}")
    print(f"Veritabanı (kalıcı): {db_path}")
    if port != args.port:
        print(f"Not: {args.port} portu meşguldü, {port} seçildi.")

    if not args.no_browser:
        timer = threading.Timer(1.2, webbrowser.open, args=[url])
        timer.daemon = True
        timer.start()

    uvicorn.run("consensus.api:app", host=args.host, port=port, reload=False)


if __name__ == "__main__":
    main()
