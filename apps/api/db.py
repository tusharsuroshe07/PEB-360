"""SQLite persistence layer for saved projects and Check-mode review logs (no auth)."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parents[2] / "data" / "peb_designer.db"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    conn = get_conn()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                mode TEXT NOT NULL DEFAULT 'build',
                primary_code TEXT NOT NULL DEFAULT 'IS800',
                load_code TEXT NOT NULL DEFAULT 'IS800',
                status TEXT NOT NULL DEFAULT 'DRAFT',
                max_dc REAL NOT NULL DEFAULT 0.0,
                total_steel_mt REAL NOT NULL DEFAULT 0.0,
                model_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS review_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                reviewer_name TEXT NOT NULL DEFAULT 'Engineer',
                action TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            );
            """
        )
        conn.commit()
    finally:
        conn.close()


def list_projects() -> list[dict[str, Any]]:
    conn = get_conn()
    try:
        rows = conn.execute(
            """
            SELECT id, name, mode, primary_code, load_code, status, max_dc, total_steel_mt, created_at, updated_at
            FROM projects
            ORDER BY updated_at DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def save_project(
    name: str,
    mode: str,
    primary_code: str,
    load_code: str,
    status: str,
    max_dc: float,
    total_steel_mt: float,
    model_dict: dict[str, Any],
    project_id: int | None = None,
) -> dict[str, Any]:
    conn = get_conn()
    now = _now_iso()
    raw = json.dumps(model_dict)
    try:
        if project_id is not None:
            existing = conn.execute("SELECT id FROM projects WHERE id = ?", (project_id,)).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE projects
                    SET name = ?, mode = ?, primary_code = ?, load_code = ?, status = ?,
                        max_dc = ?, total_steel_mt = ?, model_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (name, mode, primary_code, load_code, status, max_dc, total_steel_mt, raw, now, project_id),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT id, name, mode, primary_code, load_code, status, max_dc, total_steel_mt, created_at, updated_at FROM projects WHERE id = ?",
                    (project_id,),
                ).fetchone()
                return dict(row)

        cur = conn.execute(
            """
            INSERT INTO projects (name, mode, primary_code, load_code, status, max_dc, total_steel_mt, model_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (name, mode, primary_code, load_code, status, max_dc, total_steel_mt, raw, now, now),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, name, mode, primary_code, load_code, status, max_dc, total_steel_mt, created_at, updated_at FROM projects WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


def get_project_detail(project_id: int) -> dict[str, Any] | None:
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["model"] = json.loads(d.pop("model_json"))
        logs = conn.execute(
            "SELECT id, reviewer_name, action, note, created_at FROM review_logs WHERE project_id = ? ORDER BY created_at DESC",
            (project_id,),
        ).fetchall()
        d["review_logs"] = [dict(l) for l in logs]
        return d
    finally:
        conn.close()


def delete_project(project_id: int) -> bool:
    conn = get_conn()
    try:
        cur = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def add_review_log(
    project_id: int,
    action: str,
    note: str,
    reviewer_name: str = "Engineer",
) -> dict[str, Any] | None:
    conn = get_conn()
    now = _now_iso()
    try:
        row = conn.execute("SELECT id FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not row:
            return None
        new_status = "APPROVED" if action == "APPROVED" else "REVISE"
        conn.execute("UPDATE projects SET status = ?, updated_at = ? WHERE id = ?", (new_status, now, project_id))
        cur = conn.execute(
            "INSERT INTO review_logs (project_id, reviewer_name, action, note, created_at) VALUES (?, ?, ?, ?, ?)",
            (project_id, reviewer_name, action, note.strip(), now),
        )
        conn.commit()
        out = conn.execute(
            "SELECT id, reviewer_name, action, note, created_at FROM review_logs WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()
        return dict(out)
    finally:
        conn.close()
