"""SQLite persistence layer for users, sessions, saved projects, and review logs."""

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
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                full_name TEXT NOT NULL DEFAULT '',
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'engineer',
                created_at TEXT NOT NULL,
                last_login_at TEXT
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_user_id INTEGER,
                name TEXT NOT NULL,
                mode TEXT NOT NULL DEFAULT 'build',
                primary_code TEXT NOT NULL DEFAULT 'IS800',
                load_code TEXT NOT NULL DEFAULT 'IS800',
                status TEXT NOT NULL DEFAULT 'DRAFT',
                max_dc REAL NOT NULL DEFAULT 0.0,
                total_steel_mt REAL NOT NULL DEFAULT 0.0,
                model_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (owner_user_id) REFERENCES users(id) ON DELETE SET NULL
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
        # Safe idempotent migration for pre-auth SQLite databases
        proj_cols = {r[1] for r in conn.execute("PRAGMA table_info(projects)").fetchall()}
        if "owner_user_id" not in proj_cols:
            conn.execute("ALTER TABLE projects ADD COLUMN owner_user_id INTEGER;")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_projects_owner ON projects(owner_user_id);")
        conn.commit()
    finally:
        conn.close()


# ---- Users & Sessions ----

def create_user(email: str, full_name: str, password_hash: str, role: str = "engineer") -> dict[str, Any]:
    conn = get_conn()
    now = _now_iso()
    try:
        cur = conn.execute(
            """
            INSERT INTO users (email, full_name, password_hash, role, created_at, last_login_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (email, full_name.strip(), password_hash, role, now, now),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, email, full_name, role, created_at, last_login_at FROM users WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


def get_user_by_email(email: str) -> dict[str, Any] | None:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT id, email, full_name, password_hash, role, created_at, last_login_at FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def update_last_login(user_id: int) -> None:
    conn = get_conn()
    try:
        conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (_now_iso(), user_id))
        conn.commit()
    finally:
        conn.close()


def create_session(token_hash: str, user_id: int, expires_at: str) -> None:
    conn = get_conn()
    now = _now_iso()
    try:
        conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (token_hash, user_id, now, expires_at),
        )
        conn.commit()
    finally:
        conn.close()


def get_session_user(token_hash: str) -> dict[str, Any] | None:
    conn = get_conn()
    now = _now_iso()
    try:
        row = conn.execute(
            """
            SELECT u.id, u.email, u.full_name, u.role, u.created_at, s.expires_at
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ?
            """,
            (token_hash,),
        ).fetchone()
        if not row:
            return None
        if row["expires_at"] <= now:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
            conn.commit()
            return None
        return dict(row)
    finally:
        conn.close()


def delete_session(token_hash: str) -> None:
    conn = get_conn()
    try:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
        conn.commit()
    finally:
        conn.close()


# ---- Owner-scoped Projects & Reviews ----

def list_projects(owner_user_id: int) -> list[dict[str, Any]]:
    conn = get_conn()
    try:
        rows = conn.execute(
            """
            SELECT id, name, mode, primary_code, load_code, status, max_dc, total_steel_mt, created_at, updated_at
            FROM projects
            WHERE owner_user_id = ?
            ORDER BY updated_at DESC
            """,
            (owner_user_id,),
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
    owner_user_id: int,
    project_id: int | None = None,
) -> dict[str, Any]:
    conn = get_conn()
    now = _now_iso()
    raw = json.dumps(model_dict)
    try:
        if project_id is not None:
            existing = conn.execute(
                "SELECT id FROM projects WHERE id = ? AND owner_user_id = ?",
                (project_id, owner_user_id),
            ).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE projects
                    SET name = ?, mode = ?, primary_code = ?, load_code = ?, status = ?,
                        max_dc = ?, total_steel_mt = ?, model_json = ?, updated_at = ?
                    WHERE id = ? AND owner_user_id = ?
                    """,
                    (name, mode, primary_code, load_code, status, max_dc, total_steel_mt, raw, now, project_id, owner_user_id),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT id, name, mode, primary_code, load_code, status, max_dc, total_steel_mt, created_at, updated_at FROM projects WHERE id = ? AND owner_user_id = ?",
                    (project_id, owner_user_id),
                ).fetchone()
                return dict(row)

        cur = conn.execute(
            """
            INSERT INTO projects (owner_user_id, name, mode, primary_code, load_code, status, max_dc, total_steel_mt, model_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (owner_user_id, name, mode, primary_code, load_code, status, max_dc, total_steel_mt, raw, now, now),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, name, mode, primary_code, load_code, status, max_dc, total_steel_mt, created_at, updated_at FROM projects WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


def get_project_detail(project_id: int, owner_user_id: int) -> dict[str, Any] | None:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM projects WHERE id = ? AND owner_user_id = ?",
            (project_id, owner_user_id),
        ).fetchone()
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


def delete_project(project_id: int, owner_user_id: int) -> bool:
    conn = get_conn()
    try:
        cur = conn.execute(
            "DELETE FROM projects WHERE id = ? AND owner_user_id = ?",
            (project_id, owner_user_id),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def add_review_log(
    project_id: int,
    owner_user_id: int,
    action: str,
    note: str,
    reviewer_name: str = "Engineer",
) -> dict[str, Any] | None:
    conn = get_conn()
    now = _now_iso()
    try:
        row = conn.execute(
            "SELECT id FROM projects WHERE id = ? AND owner_user_id = ?",
            (project_id, owner_user_id),
        ).fetchone()
        if not row:
            return None
        new_status = "APPROVED" if action == "APPROVED" else "REVISE"
        conn.execute(
            "UPDATE projects SET status = ?, updated_at = ? WHERE id = ? AND owner_user_id = ?",
            (new_status, now, project_id, owner_user_id),
        )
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
