"""SQLite persistence for navigation logs and analytics."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from backend.config import DATA_DIR, LOG_DB_PATH


def init_db() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS navigation_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                event_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                instruction TEXT NOT NULL,
                direction TEXT,
                objects_json TEXT NOT NULL,
                metadata_json TEXT NOT NULL
            )
            """
        )
        conn.commit()


@contextmanager
def get_connection(db_path: Path = LOG_DB_PATH) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def add_log(
    event_type: str,
    severity: str,
    instruction: str,
    direction: str | None = None,
    objects: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    init_db()
    timestamp = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO navigation_logs
            (timestamp, event_type, severity, instruction, direction, objects_json, metadata_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                timestamp,
                event_type,
                severity,
                instruction,
                direction,
                json.dumps(objects or []),
                json.dumps(metadata or {}),
            ),
        )
        conn.commit()
        log_id = int(cursor.lastrowid)
    return {
        "id": log_id,
        "timestamp": timestamp,
        "event_type": event_type,
        "severity": severity,
        "instruction": instruction,
        "direction": direction,
        "objects": objects or [],
        "metadata": metadata or {},
    }


def list_logs(limit: int = 100) -> list[dict[str, Any]]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM navigation_logs
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [_row_to_log(row) for row in rows]


def clear_logs() -> None:
    init_db()
    with get_connection() as conn:
        conn.execute("DELETE FROM navigation_logs")
        conn.commit()


def analytics_summary() -> dict[str, Any]:
    logs = list_logs(limit=1000)
    object_counts: dict[str, int] = {}
    for log in logs:
        for object_name in log["objects"]:
            if object_name == "path_opening":
                continue
            object_counts[object_name] = object_counts.get(object_name, 0) + 1

    sorted_counts = sorted(object_counts.items(), key=lambda item: item[1], reverse=True)
    return {
        "total_obstacles": sum(object_counts.values()),
        "total_events": len([log for log in logs if log["event_type"] == "guidance"]),
        "total_alerts": len([log for log in logs if log["event_type"] == "emergency"]),
        "most_common_obstacle": sorted_counts[0][0] if sorted_counts else None,
        "object_counts": dict(sorted_counts),
        "recent_logs": logs[:50],
    }


def _row_to_log(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "timestamp": row["timestamp"],
        "event_type": row["event_type"],
        "severity": row["severity"],
        "instruction": row["instruction"],
        "direction": row["direction"],
        "objects": json.loads(row["objects_json"] or "[]"),
        "metadata": json.loads(row["metadata_json"] or "{}"),
    }
