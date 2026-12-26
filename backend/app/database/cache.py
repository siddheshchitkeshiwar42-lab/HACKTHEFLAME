"""SQLite snapshot cache for inspect() and open()."""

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
    query: str = ""


def _get_db_path() -> Path:
    env_path = os.getenv("AGENTSEEK_DB_PATH")
    return Path(env_path) if env_path else DEFAULT_DB_PATH


def _connect() -> sqlite3.Connection:
    db_path = _get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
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
            query TEXT NOT NULL DEFAULT ''
        )
        """
    )
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(snapshots)").fetchall()}
    if "query" not in cols:
        conn.execute("ALTER TABLE snapshots ADD COLUMN query TEXT NOT NULL DEFAULT ''")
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
    query: str = "",
) -> str:
    """Persist a parsed page snapshot and return its snapshot_id."""
    snapshot_id = uuid.uuid4().hex[:12]
    created_at = datetime.now(timezone.utc).isoformat()
    sections_payload = [
        {
            "slice_id": s.slice_id,
            "heading": s.heading,
            "heading_path": s.heading_path,
            "level": s.level,
            "text": s.text,
            "token_count": s.token_count,
        }
        for s in sections
    ]

    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO snapshots (
                snapshot_id, url, final_url, title, raw_tokens, clean_tokens,
                warnings_json, sections_json, created_at, query
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                created_at,
                query or "",
            ),
        )
        conn.commit()

    return snapshot_id


def _row_to_snapshot(row: sqlite3.Row) -> CachedSnapshot:
    sections = [Section(**item) for item in json.loads(row["sections_json"])]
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
        query=row["query"] if "query" in row_keys else "",
    )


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
