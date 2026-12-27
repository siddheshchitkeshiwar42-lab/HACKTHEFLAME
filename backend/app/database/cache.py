"""SQLite snapshot cache with fetched_at and source_date for inspect() and open()."""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from app.retrieval.splitter import Section

DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "agentseek_cache.db"
DEFAULT_CACHE_MAX_AGE_S = 3600


@dataclass
class CachedSnapshot:
    snapshot_id: str
    url: str
    final_url: str
    title: str | None
    raw_tokens: int
    clean_tokens: int
    warnings: list[str]
    sections: list[Section]
    created_at: str
    fetched_at: str
    source_date: str | None = None
    query: str = ""


def _get_db_path() -> Path:
    env_path = os.getenv("AGENTSEEK_DB_PATH")
    return Path(env_path) if env_path else DEFAULT_DB_PATH


def get_cache_max_age_seconds() -> int:
    raw = os.getenv("AGENTSEEK_CACHE_MAX_AGE_SECONDS", "")
    if raw.isdigit():
        return int(raw)
    return DEFAULT_CACHE_MAX_AGE_S


def _ensure_column(conn: sqlite3.Connection, cols: set[str], name: str, ddl: str) -> None:
    if name not in cols:
        try:
            conn.execute(f"ALTER TABLE snapshots ADD COLUMN {name} {ddl}")
        except sqlite3.OperationalError as exc:
            if "duplicate column" not in str(exc).lower():
                raise


def _connect() -> sqlite3.Connection:
    db_path = _get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS snapshots (
            snapshot_id TEXT PRIMARY KEY,
            url TEXT NOT NULL,
            final_url TEXT NOT NULL,
            title TEXT,
            raw_tokens INTEGER NOT NULL,
            clean_tokens INTEGER NOT NULL,
            warnings_json TEXT NOT NULL,
            sections_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            fetched_at TEXT NOT NULL,
            source_date TEXT,
            query TEXT NOT NULL DEFAULT ''
        )
        """
    )
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(snapshots)").fetchall()}
    _ensure_column(conn, cols, "fetched_at", "TEXT")
    _ensure_column(conn, cols, "source_date", "TEXT")
    _ensure_column(conn, cols, "query", "TEXT NOT NULL DEFAULT ''")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_snapshots_url ON snapshots(url, created_at DESC)")
    conn.commit()
    return conn


def save_snapshot(
    url: str,
    final_url: str,
    title: str | None,
    raw_tokens: int,
    clean_tokens: int,
    warnings: list[str],
    sections: list[Section],
    source_date: str | None = None,
    fetched_at: str | None = None,
    query: str = "",
) -> str:
    """Persist a parsed page snapshot and return its snapshot_id."""
    snapshot_id = uuid.uuid4().hex[:12]
    now_iso = datetime.now(timezone.utc).isoformat()
    fetched_iso = fetched_at or now_iso
    sections_payload = [
        {
            "slice_id": s.slice_id,
            "heading": s.heading,
            "heading_path": s.heading_path,
            "level": s.level,
            "text": s.text,
            "token_count": s.token_count,
            "kind": s.kind,
        }
        for s in sections
    ]

    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO snapshots (
                snapshot_id, url, final_url, title, raw_tokens, clean_tokens,
                warnings_json, sections_json, created_at, fetched_at, source_date, query
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                snapshot_id,
                url,
                final_url,
                title,
                raw_tokens,
                clean_tokens,
                json.dumps(warnings),
                json.dumps(sections_payload),
                now_iso,
                fetched_iso,
                source_date,
                query or "",
            ),
        )
        conn.commit()

    return snapshot_id


def _row_to_snapshot(row: sqlite3.Row) -> CachedSnapshot:
    valid_fields = {"slice_id", "heading", "heading_path", "level", "text", "token_count", "kind"}
    sections = [
        Section(**{k: v for k, v in item.items() if k in valid_fields})
        for item in json.loads(row["sections_json"])
    ]
    fetched_at = row["fetched_at"] or row["created_at"]
    row_keys = row.keys()
    return CachedSnapshot(
        snapshot_id=row["snapshot_id"],
        url=row["url"],
        final_url=row["final_url"],
        title=row["title"],
        raw_tokens=row["raw_tokens"],
        clean_tokens=row["clean_tokens"],
        warnings=json.loads(row["warnings_json"]),
        sections=sections,
        created_at=row["created_at"],
        fetched_at=fetched_at,
        source_date=row["source_date"],
        query=row["query"] if "query" in row_keys else "",
    )


def is_snapshot_expired(snapshot: CachedSnapshot, max_age_seconds: int | None = None) -> bool:
    """Return True if snapshot.fetched_at is older than max_age_seconds."""
    limit = get_cache_max_age_seconds() if max_age_seconds is None else max_age_seconds
    try:
        fetched_dt = datetime.fromisoformat(snapshot.fetched_at)
        if fetched_dt.tzinfo is None:
            fetched_dt = fetched_dt.replace(tzinfo=timezone.utc)
        age = (datetime.now(timezone.utc) - fetched_dt).total_seconds()
        return age > limit
    except Exception:
        return True


def get_snapshot(snapshot_id: str) -> CachedSnapshot | None:
    """Retrieve a cached snapshot by snapshot_id."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM snapshots WHERE snapshot_id = ?",
            (snapshot_id,),
        ).fetchone()
    return _row_to_snapshot(row) if row else None


def get_latest_snapshot_by_url(url: str) -> CachedSnapshot | None:
    """Retrieve the most recent cached snapshot for a URL."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM snapshots WHERE url = ? OR final_url = ? ORDER BY created_at DESC LIMIT 1",
            (url, url),
        ).fetchone()
    return _row_to_snapshot(row) if row else None
