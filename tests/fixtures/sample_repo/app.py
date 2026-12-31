"""Small sample repository with intentional bugs for Round 1 review verification."""

from __future__ import annotations

import sqlite3

from utils import average_scores, load_records


def find_user_by_name(db_path: str, username: str) -> list[tuple]:
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    # Intentional SQL injection vulnerability
    query = f"SELECT id, username, role FROM users WHERE username = '{username}'"
    cursor.execute(query)
    return cursor.fetchall()


def evaluate_user_report(report_path: str, scores: list[float]) -> dict:
    # Unclosed file / bare except in utils and division-by-zero when scores is empty
    records = load_records(report_path)
    avg = average_scores(scores)
    return {
        "count": len(records),
        "average": avg,
    }
