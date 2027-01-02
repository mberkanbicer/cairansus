"""SQLite persistence layer for the shared Blackboard (`aiosqlite`)."""

from __future__ import annotations

import asyncio
import base64
import ctypes
import json
import os
import shutil
import sys
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import aiosqlite

from consensus.config import DEFAULT_TEAM, AgentPersona, get_default_db_path

_DPAPI_PREFIX = "dpapi:"


class _WinDataBlob(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.c_uint32),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def _protect_secret(secret: str) -> str:
    """Encrypt API key secret at rest using Windows DPAPI when available."""
    if sys.platform != "win32":
        return secret
    try:
        raw = secret.encode("utf-8")
        buf = ctypes.create_string_buffer(raw, len(raw))
        in_blob = _WinDataBlob(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        out_blob = _WinDataBlob()
        ok = ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(in_blob),
            None,
            None,
            None,
            None,
            0,
            ctypes.byref(out_blob),
        )
        if not ok:
            return secret
        try:
            protected = ctypes.string_at(out_blob.pbData, out_blob.cbData)
            return _DPAPI_PREFIX + base64.b64encode(protected).decode("ascii")
        finally:
            ctypes.windll.kernel32.LocalFree(out_blob.pbData)
    except Exception:
        return secret


def _unprotect_secret(stored: str) -> str:
    """Decrypt DPAPI-protected API keys transparently; legacy plaintext passes through."""
    if not stored.startswith(_DPAPI_PREFIX):
        return stored
    if sys.platform != "win32":
        return stored
    try:
        raw = base64.b64decode(stored[len(_DPAPI_PREFIX) :])
        buf = ctypes.create_string_buffer(raw, len(raw))
        in_blob = _WinDataBlob(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        out_blob = _WinDataBlob()
        ok = ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(in_blob),
            None,
            None,
            None,
            None,
            0,
            ctypes.byref(out_blob),
        )
        if not ok:
            return stored
        try:
            plain = ctypes.string_at(out_blob.pbData, out_blob.cbData)
            return plain.decode("utf-8")
        finally:
            ctypes.windll.kernel32.LocalFree(out_blob.pbData)
    except Exception:
        return stored


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    target_dir TEXT NOT NULL,
    task TEXT NOT NULL,
    max_rounds INTEGER NOT NULL,
    phase TEXT NOT NULL,
    status TEXT NOT NULL,
    current_round INTEGER NOT NULL,
    team_json TEXT NOT NULL,
    allowed_extra_dirs_json TEXT NOT NULL DEFAULT '[]',
    language TEXT NOT NULL DEFAULT 'tr',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    phase TEXT NOT NULL,
    round_number INTEGER NOT NULL,
    round_type TEXT NOT NULL,
    codename TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT,
    success INTEGER NOT NULL,
    payload_json TEXT,
    error TEXT,
    duration_seconds REAL NOT NULL,
    usage_json TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS user_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    phase TEXT NOT NULL,
    round_number INTEGER NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS artifacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    markdown TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS provider_quotas (
    provider TEXT PRIMARY KEY,
    five_hour_remaining_pct REAL,
    five_hour_resets_at TEXT,
    weekly_remaining_pct REAL,
    weekly_resets_at TEXT,
    baseline_five_hour_pct REAL,
    baseline_weekly_pct REAL,
    source TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS api_keys (
    id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    secret TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_entries_session ON entries(session_id, phase, round_number);
CREATE INDEX IF NOT EXISTS idx_notes_session ON user_notes(session_id);
CREATE INDEX IF NOT EXISTS idx_artifacts_session ON artifacts(session_id, kind);
"""


def _row_to_session(row: aiosqlite.Row) -> dict[str, Any]:
    keys = row.keys()
    extra_raw = row["allowed_extra_dirs_json"] if "allowed_extra_dirs_json" in keys else "[]"
    lang_val = row["language"] if "language" in keys and row["language"] else "tr"
    return {
        "id": row["id"],
        "title": row["title"],
        "target_dir": row["target_dir"],
        "task": row["task"],
        "max_rounds": row["max_rounds"],
        "phase": row["phase"],
        "status": row["status"],
        "current_round": row["current_round"],
        "team": json.loads(row["team_json"]),
        "allowed_extra_dirs": json.loads(extra_raw or "[]"),
        "language": str(lang_val),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _row_to_entry(row: aiosqlite.Row) -> dict[str, Any]:
    payload_raw = row["payload_json"]
    keys = row.keys()
    usage_raw = row["usage_json"] if "usage_json" in keys else None
    return {
        "id": row["id"],
        "session_id": row["session_id"],
        "phase": row["phase"],
        "round_number": row["round_number"],
        "round_type": row["round_type"],
        "codename": row["codename"],
        "provider": row["provider"],
        "model": row["model"],
        "success": bool(row["success"]),
        "payload": json.loads(payload_raw) if payload_raw else None,
        "error": row["error"],
        "duration_seconds": row["duration_seconds"],
        "usage": json.loads(usage_raw) if usage_raw else None,
        "created_at": row["created_at"],
    }


class BlackboardDB:
    """Async SQLite repository storing sessions, Blackboard entries, notes, and artifacts."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = (db_path if db_path is not None else get_default_db_path()).resolve()
        self._shared_conn: aiosqlite.Connection | None = None
        self._shared_loop: asyncio.AbstractEventLoop | None = None
        self._shared_lock: asyncio.Lock | None = None

    def _migrate_legacy_db_if_needed(self) -> None:
        default_path = get_default_db_path()
        if self.db_path != default_path or self.db_path.exists():
            return
        legacy_db = (Path.cwd() / ".consensus" / "consensus.db").resolve()
        if legacy_db == self.db_path or not legacy_db.is_file():
            return
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(legacy_db, self.db_path)
        for suffix in ("-wal", "-shm"):
            sidecar = Path(f"{legacy_db}{suffix}")
            if sidecar.is_file():
                shutil.copy2(sidecar, Path(f"{self.db_path}{suffix}"))

    async def _connect(self) -> aiosqlite.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = await aiosqlite.connect(str(self.db_path))
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA foreign_keys = ON;")
        await conn.execute("PRAGMA busy_timeout = 10000;")
        return conn

    async def open(self) -> None:
        """Open a persistent loop-bound connection (used by FastAPI lifespan)."""
        loop = asyncio.get_running_loop()
        if self._shared_conn is not None and self._shared_loop is loop:
            return
        await self.close()
        self._shared_conn = await self._connect()
        self._shared_loop = loop
        self._shared_lock = asyncio.Lock()

    async def close(self) -> None:
        """Close the persistent shared connection cleanly."""
        conn = self._shared_conn
        self._shared_conn = None
        self._shared_loop = None
        self._shared_lock = None
        if conn is not None:
            try:
                await conn.close()
            except Exception:
                pass

    @asynccontextmanager
    async def _connection(self):
        loop = asyncio.get_running_loop()
        if (
            self._shared_conn is not None
            and self._shared_loop is loop
            and self._shared_lock is not None
        ):
            async with self._shared_lock:
                yield self._shared_conn
            return
        conn = await self._connect()
        try:
            yield conn
        finally:
            await conn.close()

    async def init(self) -> None:
        self._migrate_legacy_db_if_needed()
        async with self._connection() as conn:
            await conn.execute("PRAGMA journal_mode = WAL;")
            await conn.execute("PRAGMA synchronous = NORMAL;")
            await conn.executescript(SCHEMA_SQL)
            cursor = await conn.execute("PRAGMA table_info(entries)")
            columns = {row["name"] for row in await cursor.fetchall()}
            if "usage_json" not in columns:
                await conn.execute("ALTER TABLE entries ADD COLUMN usage_json TEXT")
            sess_cursor = await conn.execute("PRAGMA table_info(sessions)")
            sess_cols = {row["name"] for row in await sess_cursor.fetchall()}
            if "allowed_extra_dirs_json" not in sess_cols:
                await conn.execute(
                    "ALTER TABLE sessions ADD COLUMN allowed_extra_dirs_json TEXT NOT NULL DEFAULT '[]'"
                )
            if "language" not in sess_cols:
                await conn.execute(
                    "ALTER TABLE sessions ADD COLUMN language TEXT NOT NULL DEFAULT 'tr'"
                )
            # Recover any zombie running sessions left behind by an abrupt server stop.
            await conn.execute(
                """
                UPDATE sessions
                SET status = 'stopped', updated_at = ?
                WHERE status IN ('running', 'synthesizing', 'paused')
                """,
                (_utc_now(),),
            )
            await conn.commit()
        if sys.platform != "win32" and self.db_path.exists():
            try:
                os.chmod(self.db_path, 0o600)
            except OSError:
                pass

    async def create_session(
        self,
        *,
        title: str,
        target_dir: str,
        task: str,
        max_rounds: int = 3,
        team: list[AgentPersona] | None = None,
        allowed_extra_dirs: list[str] | None = None,
        language: str = "tr",
    ) -> dict[str, Any]:
        session_id = uuid.uuid4().hex[:12]
        now = _utc_now()
        team_list = team if team is not None else DEFAULT_TEAM
        team_json = json.dumps([p.model_dump() for p in team_list], ensure_ascii=False)
        extra_json = json.dumps(list(allowed_extra_dirs or []), ensure_ascii=False)
        lang_code = (language or "tr").strip().lower() or "tr"

        async with self._connection() as conn:
            await conn.execute(
                """
                INSERT INTO sessions (
                    id, title, target_dir, task, max_rounds, phase, status,
                    current_round, team_json, allowed_extra_dirs_json, language, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    title.strip(),
                    target_dir.strip(),
                    task.strip(),
                    max(3, min(int(max_rounds), 8)),
                    "analysis",
                    "idle",
                    0,
                    team_json,
                    extra_json,
                    lang_code,
                    now,
                    now,
                ),
            )
            await conn.commit()
            cursor = await conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,))
            row = await cursor.fetchone()
            assert row is not None
            return _row_to_session(row)

    async def get_session(self, session_id: str) -> dict[str, Any] | None:
        async with self._connection() as conn:
            cursor = await conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,))
            row = await cursor.fetchone()
            return _row_to_session(row) if row else None

    async def list_sessions(self) -> list[dict[str, Any]]:
        async with self._connection() as conn:
            cursor = await conn.execute("SELECT * FROM sessions ORDER BY updated_at DESC")
            rows = await cursor.fetchall()
            return [_row_to_session(r) for r in rows]

    async def update_session_state(
        self,
        session_id: str,
        *,
        phase: str | None = None,
        status: str | None = None,
        current_round: int | None = None,
    ) -> dict[str, Any] | None:
        updates: list[str] = ["updated_at = ?"]
        params: list[Any] = [_utc_now()]
        if phase is not None:
            updates.append("phase = ?")
            params.append(phase)
        if status is not None:
            updates.append("status = ?")
            params.append(status)
        if current_round is not None:
            updates.append("current_round = ?")
            params.append(current_round)
        params.append(session_id)

        async with self._connection() as conn:
            await conn.execute(
                f"UPDATE sessions SET {', '.join(updates)} WHERE id = ?",
                params,
            )
            await conn.commit()
            cursor = await conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,))
            row = await cursor.fetchone()
            return _row_to_session(row) if row else None

    async def update_session_team(
        self,
        session_id: str,
        team: list[AgentPersona],
    ) -> dict[str, Any] | None:
        """Persist an updated team roster (e.g. toggling a quota-exhausted member) for a session."""
        now = _utc_now()
        team_json = json.dumps([p.model_dump() for p in team], ensure_ascii=False)
        async with self._connection() as conn:
            await conn.execute(
                "UPDATE sessions SET team_json = ?, updated_at = ? WHERE id = ?",
                (team_json, now, session_id),
            )
            await conn.commit()
            cursor = await conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,))
            row = await cursor.fetchone()
            return _row_to_session(row) if row else None

    async def delete_session(self, session_id: str) -> bool:
        async with self._connection() as conn:
            cursor = await conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            await conn.commit()
            return cursor.rowcount > 0

    async def clear_session_data(self, session_id: str) -> dict[str, Any] | None:
        now = _utc_now()
        async with self._connection() as conn:
            await conn.execute("DELETE FROM entries WHERE session_id = ?", (session_id,))
            await conn.execute("DELETE FROM user_notes WHERE session_id = ?", (session_id,))
            await conn.execute("DELETE FROM artifacts WHERE session_id = ?", (session_id,))
            await conn.execute(
                """
                UPDATE sessions
                SET phase = 'analysis', status = 'idle', current_round = 0, updated_at = ?
                WHERE id = ?
                """,
                (now, session_id),
            )
            await conn.commit()
            cursor = await conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,))
            row = await cursor.fetchone()
            return _row_to_session(row) if row else None

    async def clear_phase_data(self, session_id: str, phase: str) -> dict[str, Any] | None:
        """Delete only the specified phase's entries and artifact, preserving prior phases and notes."""
        artifact_map = {
            "analysis": "analysis_report",
            "planning": "implementation_plan",
            "playbook": "project_playbook",
        }
        artifact_kind = artifact_map.get(phase)
        if artifact_kind is None:
            raise ValueError(f"Unknown phase: {phase}")
        now = _utc_now()
        async with self._connection() as conn:
            await conn.execute(
                "DELETE FROM entries WHERE session_id = ? AND phase = ?",
                (session_id, phase),
            )
            await conn.execute(
                "DELETE FROM artifacts WHERE session_id = ? AND kind = ?",
                (session_id, artifact_kind),
            )
            await conn.execute(
                """
                UPDATE sessions
                SET phase = ?, status = 'idle', current_round = 0, updated_at = ?
                WHERE id = ?
                """,
                (phase, now, session_id),
            )
            await conn.commit()
            cursor = await conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,))
            row = await cursor.fetchone()
            return _row_to_session(row) if row else None

    async def add_entry(
        self,
        *,
        session_id: str,
        phase: str,
        round_number: int,
        round_type: str,
        codename: str,
        provider: str,
        model: str | None,
        success: bool,
        payload: dict[str, Any] | None,
        error: str | None,
        duration_seconds: float,
        usage: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        now = _utc_now()
        payload_json = json.dumps(payload, ensure_ascii=False) if payload is not None else None
        usage_json = json.dumps(usage, ensure_ascii=False) if usage is not None else None
        async with self._connection() as conn:
            cursor = await conn.execute(
                """
                INSERT INTO entries (
                    session_id, phase, round_number, round_type, codename, provider,
                    model, success, payload_json, error, duration_seconds, usage_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    phase,
                    round_number,
                    round_type,
                    codename,
                    provider,
                    model,
                    1 if success else 0,
                    payload_json,
                    error,
                    duration_seconds,
                    usage_json,
                    now,
                ),
            )
            await conn.execute(
                "UPDATE sessions SET updated_at = ? WHERE id = ?",
                (now, session_id),
            )
            await conn.commit()
            entry_id = cursor.lastrowid
            fetch = await conn.execute("SELECT * FROM entries WHERE id = ?", (entry_id,))
            row = await fetch.fetchone()
            assert row is not None
            return _row_to_entry(row)

    async def list_entries(
        self,
        session_id: str,
        *,
        phase: str | None = None,
    ) -> list[dict[str, Any]]:
        async with self._connection() as conn:
            if phase is not None:
                cursor = await conn.execute(
                    """
                    SELECT * FROM entries
                    WHERE session_id = ? AND phase = ?
                    ORDER BY round_number ASC, id ASC
                    """,
                    (session_id, phase),
                )
            else:
                cursor = await conn.execute(
                    """
                    SELECT * FROM entries
                    WHERE session_id = ?
                    ORDER BY id ASC
                    """,
                    (session_id,),
                )
            rows = await cursor.fetchall()
            return [_row_to_entry(r) for r in rows]

    async def add_user_note(
        self,
        *,
        session_id: str,
        phase: str,
        round_number: int,
        content: str,
    ) -> dict[str, Any]:
        now = _utc_now()
        async with self._connection() as conn:
            cursor = await conn.execute(
                """
                INSERT INTO user_notes (session_id, phase, round_number, content, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, phase, round_number, content.strip(), now),
            )
            await conn.execute(
                "UPDATE sessions SET updated_at = ? WHERE id = ?",
                (now, session_id),
            )
            await conn.commit()
            note_id = cursor.lastrowid
            return {
                "id": note_id,
                "session_id": session_id,
                "phase": phase,
                "round_number": round_number,
                "content": content.strip(),
                "created_at": now,
            }

    async def list_user_notes(
        self,
        session_id: str,
        *,
        phase: str | None = None,
    ) -> list[dict[str, Any]]:
        async with self._connection() as conn:
            if phase is not None:
                cursor = await conn.execute(
                    """
                    SELECT * FROM user_notes
                    WHERE session_id = ? AND phase = ?
                    ORDER BY id ASC
                    """,
                    (session_id, phase),
                )
            else:
                cursor = await conn.execute(
                    "SELECT * FROM user_notes WHERE session_id = ? ORDER BY id ASC",
                    (session_id,),
                )
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def save_artifact(
        self,
        *,
        session_id: str,
        kind: str,
        payload: dict[str, Any],
        markdown: str,
    ) -> dict[str, Any]:
        now = _utc_now()
        payload_json = json.dumps(payload, ensure_ascii=False)
        async with self._connection() as conn:
            cursor = await conn.execute(
                """
                INSERT INTO artifacts (session_id, kind, payload_json, markdown, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, kind, payload_json, markdown, now),
            )
            await conn.execute(
                "UPDATE sessions SET updated_at = ? WHERE id = ?",
                (now, session_id),
            )
            await conn.commit()
            return {
                "id": cursor.lastrowid,
                "session_id": session_id,
                "kind": kind,
                "payload": payload,
                "markdown": markdown,
                "created_at": now,
            }

    async def get_latest_artifact(
        self,
        session_id: str,
        kind: str,
    ) -> dict[str, Any] | None:
        async with self._connection() as conn:
            cursor = await conn.execute(
                """
                SELECT * FROM artifacts
                WHERE session_id = ? AND kind = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (session_id, kind),
            )
            row = await cursor.fetchone()
            if not row:
                return None
            return {
                "id": row["id"],
                "session_id": row["session_id"],
                "kind": row["kind"],
                "payload": json.loads(row["payload_json"]),
                "markdown": row["markdown"],
                "created_at": row["created_at"],
            }

    async def upsert_quota(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        provider = str(snapshot["provider"])
        five_pct = snapshot.get("five_hour_remaining_pct")
        five_reset = snapshot.get("five_hour_resets_at")
        week_pct = snapshot.get("weekly_remaining_pct")
        week_reset = snapshot.get("weekly_resets_at")
        source = str(snapshot.get("source") or "")
        updated_at = str(snapshot.get("updated_at") or _utc_now())

        async with self._connection() as conn:
            cursor = await conn.execute(
                "SELECT * FROM provider_quotas WHERE provider = ?",
                (provider,),
            )
            existing = await cursor.fetchone()
            if existing is None:
                base_five = five_pct
                base_week = week_pct
            else:
                if five_reset and existing["five_hour_resets_at"] and five_reset != existing["five_hour_resets_at"]:
                    base_five = five_pct
                else:
                    base_five = (
                        existing["baseline_five_hour_pct"]
                        if existing["baseline_five_hour_pct"] is not None
                        else five_pct
                    )
                if week_reset and existing["weekly_resets_at"] and week_reset != existing["weekly_resets_at"]:
                    base_week = week_pct
                else:
                    base_week = (
                        existing["baseline_weekly_pct"]
                        if existing["baseline_weekly_pct"] is not None
                        else week_pct
                    )

            await conn.execute(
                """
                INSERT INTO provider_quotas (
                    provider, five_hour_remaining_pct, five_hour_resets_at,
                    weekly_remaining_pct, weekly_resets_at,
                    baseline_five_hour_pct, baseline_weekly_pct,
                    source, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(provider) DO UPDATE SET
                    five_hour_remaining_pct = excluded.five_hour_remaining_pct,
                    five_hour_resets_at = excluded.five_hour_resets_at,
                    weekly_remaining_pct = excluded.weekly_remaining_pct,
                    weekly_resets_at = excluded.weekly_resets_at,
                    baseline_five_hour_pct = excluded.baseline_five_hour_pct,
                    baseline_weekly_pct = excluded.baseline_weekly_pct,
                    source = excluded.source,
                    updated_at = excluded.updated_at
                """,
                (
                    provider,
                    five_pct,
                    five_reset,
                    week_pct,
                    week_reset,
                    base_five,
                    base_week,
                    source,
                    updated_at,
                ),
            )
            await conn.commit()

        quotas = await self.list_quotas()
        return quotas[provider]

    async def list_quotas(self) -> dict[str, dict[str, Any]]:
        async with self._connection() as conn:
            cursor = await conn.execute("SELECT * FROM provider_quotas")
            rows = await cursor.fetchall()
            out: dict[str, dict[str, Any]] = {}
            for r in rows:
                five_pct = r["five_hour_remaining_pct"]
                base_five = r["baseline_five_hour_pct"]
                week_pct = r["weekly_remaining_pct"]
                base_week = r["baseline_weekly_pct"]
                five_delta = (
                    round(float(five_pct) - float(base_five), 1)
                    if five_pct is not None and base_five is not None
                    else None
                )
                week_delta = (
                    round(float(week_pct) - float(base_week), 1)
                    if week_pct is not None and base_week is not None
                    else None
                )
                out[r["provider"]] = {
                    "provider": r["provider"],
                    "five_hour_remaining_pct": five_pct,
                    "five_hour_resets_at": r["five_hour_resets_at"],
                    "five_hour_delta": five_delta,
                    "weekly_remaining_pct": week_pct,
                    "weekly_resets_at": r["weekly_resets_at"],
                    "weekly_delta": week_delta,
                    "source": r["source"],
                    "updated_at": r["updated_at"],
                }
            return out

    async def reset_quota_baselines(self) -> dict[str, dict[str, Any]]:
        async with self._connection() as conn:
            await conn.execute(
                """
                UPDATE provider_quotas
                SET baseline_five_hour_pct = five_hour_remaining_pct,
                    baseline_weekly_pct = weekly_remaining_pct
                """
            )
            await conn.commit()
        return await self.list_quotas()

    async def get_default_team(self) -> list[dict[str, Any]]:
        async with self._connection() as conn:
            cursor = await conn.execute(
                "SELECT value_json FROM app_settings WHERE key = 'default_team'"
            )
            row = await cursor.fetchone()
            if row is not None:
                parsed = json.loads(row["value_json"])
                if isinstance(parsed, list) and parsed:
                    return [AgentPersona.model_validate(item).model_dump() for item in parsed]
            return [p.model_dump() for p in DEFAULT_TEAM]

    async def save_default_team(self, team: list[AgentPersona]) -> list[dict[str, Any]]:
        payload = [p.model_dump() for p in team]
        now = _utc_now()
        async with self._connection() as conn:
            await conn.execute(
                """
                INSERT INTO app_settings (key, value_json, updated_at)
                VALUES ('default_team', ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value_json = excluded.value_json,
                    updated_at = excluded.updated_at
                """,
                (json.dumps(payload, ensure_ascii=False), now),
            )
            await conn.commit()
            return payload

    @staticmethod
    def _mask_secret(secret: str) -> str:
        s = secret.strip()
        if len(s) <= 8:
            return "*" * max(4, len(s))
        return f"{s[:4]}...{s[-4:]}"

    async def save_api_key(
        self,
        label: str,
        secret: str,
        key_id: str | None = None,
    ) -> dict[str, Any]:
        clean_id = (key_id or uuid.uuid4().hex[:12]).strip()
        clean_label = label.strip()
        clean_secret = secret.strip()
        stored_secret = _protect_secret(clean_secret)
        now = _utc_now()
        async with self._connection() as conn:
            await conn.execute(
                """
                INSERT INTO api_keys (id, label, secret, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    label = excluded.label,
                    secret = excluded.secret
                """,
                (clean_id, clean_label, stored_secret, now),
            )
            await conn.commit()
            return {
                "id": clean_id,
                "label": clean_label,
                "masked": self._mask_secret(clean_secret),
                "created_at": now,
            }

    async def list_api_keys(self) -> list[dict[str, Any]]:
        async with self._connection() as conn:
            cursor = await conn.execute(
                "SELECT id, label, secret, created_at FROM api_keys ORDER BY created_at DESC"
            )
            rows = await cursor.fetchall()
            return [
                {
                    "id": r["id"],
                    "label": r["label"],
                    "masked": self._mask_secret(_unprotect_secret(str(r["secret"]))),
                    "created_at": r["created_at"],
                }
                for r in rows
            ]

    async def get_api_key_secret(self, key_id: str) -> str | None:
        async with self._connection() as conn:
            cursor = await conn.execute(
                "SELECT secret FROM api_keys WHERE id = ?",
                (key_id,),
            )
            row = await cursor.fetchone()
            return _unprotect_secret(str(row["secret"])) if row is not None else None

    async def delete_api_key(self, key_id: str) -> bool:
        async with self._connection() as conn:
            cursor = await conn.execute("DELETE FROM api_keys WHERE id = ?", (key_id,))
            await conn.commit()
            return cursor.rowcount > 0
