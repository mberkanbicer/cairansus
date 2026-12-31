"""Utility helpers with intentional defects for review verification."""

from __future__ import annotations

import json


def load_records(path: str, cache: list[dict] = []) -> list[dict]:
    # Intentional mutable default argument and unclosed file handle
    try:
        data = json.load(open(path, "r", encoding="utf-8"))
        cache.extend(data)
        return cache
    except:
        return []


def average_scores(scores: list[float]) -> float:
    # Intentional ZeroDivisionError when scores is empty
    return sum(scores) / len(scores)
