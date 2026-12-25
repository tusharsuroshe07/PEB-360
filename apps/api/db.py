"""Persistence layer supporting SQLite (local default) and PostgreSQL (via DATABASE_URL)."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parents[2] / "data" / "peb_designer.db"


class DuplicateEmailError(Exception):
    """Raised when registering an email address that already exists."""


class ProjectNotFoundError(Exception):
    """Raised when targeting a project_id that does not exist for the current owner."""


def _database_url() -> str:
    return os.getenv("DATABASE_URL", "").strip()


def is_postgres() -> bool:
    url = _database_url().lower()
    return url.startswith("postgresql://") or url.startswith("postgres://")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _ph(sql: str) -> str:
    """Translate SQLite '?' placeholders to PostgreSQL '%s' when using Postgres."""
    return sql.replace("?", "%s") if is_postgres() else sql


def get_conn():
    if is_postgres():
        import psycopg
        from psycopg.rows import dict_row

        return psycopg.connect(_database_url(), row_factory=dict_row)
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    conn = get_conn()
    try:
        if is_postgres():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        id SERIAL PRIMARY KEY,
                        email TEXT NOT NULL UNIQUE,
                        full_name TEXT NOT NULL DEFAULT '',
                        password_hash TEXT NOT NULL,
                        role TEXT NOT NULL DEFAULT 'engineer',
                        company_name TEXT NOT NULL DEFAULT '',
                        company_address TEXT NOT NULL DEFAULT '',
                        company_contact TEXT NOT NULL DEFAULT '',
                        company_footer TEXT NOT NULL DEFAULT '',
                        company_logo_data_url TEXT NOT NULL DEFAULT '',
                        created_at TEXT NOT NULL,
                        last_login_at TEXT
                    );
                    ALTER TABLE users ADD COLUMN IF NOT EXISTS company_name TEXT NOT NULL DEFAULT '';
                    ALTER TABLE users ADD COLUMN IF NOT EXISTS company_address TEXT NOT NULL DEFAULT '';
                    ALTER TABLE users ADD COLUMN IF NOT EXISTS company_contact TEXT NOT NULL DEFAULT '';
                    ALTER TABLE users ADD COLUMN IF NOT EXISTS company_footer TEXT NOT NULL DEFAULT '';
                    ALTER TABLE users ADD COLUMN IF NOT EXISTS company_logo_data_url TEXT NOT NULL DEFAULT '';
                    CREATE TABLE IF NOT EXISTS sessions (
                        token_hash TEXT PRIMARY KEY,
                        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                        created_at TEXT NOT NULL,
                        expires_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
                    CREATE TABLE IF NOT EXISTS projects (
                        id SERIAL PRIMARY KEY,
                        owner_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                        name TEXT NOT NULL,
                        mode TEXT NOT NULL DEFAULT 'build',
                        primary_code TEXT NOT NULL DEFAULT 'IS800',
                        load_code TEXT NOT NULL DEFAULT 'IS800',
                        status TEXT NOT NULL DEFAULT 'DRAFT',
                        max_dc DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                        total_steel_mt DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                        model_json TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_projects_owner ON projects(owner_user_id);
                    CREATE TABLE IF NOT EXISTS review_logs (
                        id SERIAL PRIMARY KEY,
                        project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                        reviewer_name TEXT NOT NULL DEFAULT 'Engineer',
                        action TEXT NOT NULL,
                        note TEXT NOT NULL DEFAULT '',
                        created_at TEXT NOT NULL
                    );
                    """
                )
            conn.commit()
            _promote_env_admins(conn)
            return

        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                full_name TEXT NOT NULL DEFAULT '',
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'engineer',
                company_name TEXT NOT NULL DEFAULT '',
                company_address TEXT NOT NULL DEFAULT '',
                company_contact TEXT NOT NULL DEFAULT '',
                company_footer TEXT NOT NULL DEFAULT '',
                company_logo_data_url TEXT NOT NULL DEFAULT '',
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
        user_cols = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
        for col in ("company_name", "company_address", "company_contact", "company_footer", "company_logo_data_url"):
            if col not in user_cols:
                conn.execute(f"ALTER TABLE users ADD COLUMN {col} TEXT NOT NULL DEFAULT '';")
        proj_cols = {r[1] for r in conn.execute("PRAGMA table_info(projects)").fetchall()}
        if "owner_user_id" not in proj_cols:
            conn.execute("ALTER TABLE projects ADD COLUMN owner_user_id INTEGER;")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_projects_owner ON projects(owner_user_id);")
        conn.commit()
        _promote_env_admins(conn)
    finally:
        conn.close()


def _promote_env_admins(conn) -> None:
    raw = os.getenv("ADMIN_EMAILS", "").strip()
    if not raw:
        return
    emails = [e.strip().lower() for e in raw.split(",") if e.strip()]
    for em in emails:
        conn.execute(_ph("UPDATE users SET role = 'admin' WHERE email = ?"), (em,))
    conn.commit()


# ---- Users & Sessions ----

_USER_PUBLIC_COLS = (
    "id, email, full_name, role, company_name, company_address, "
    "company_contact, company_footer, company_logo_data_url, created_at, last_login_at"
)


def create_user(email: str, full_name: str, password_hash: str, role: str = "engineer") -> dict[str, Any]:
    conn = get_conn()
    now = _now_iso()
    try:
        if is_postgres():
            try:
                row = conn.execute(
                    _ph(
                        f"""
                        INSERT INTO users (email, full_name, password_hash, role, created_at, last_login_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        RETURNING {_USER_PUBLIC_COLS}
                        """
                    ),
                    (email, full_name.strip(), password_hash, role, now, now),
                ).fetchone()
                conn.commit()
                return dict(row)
            except Exception as exc:
                conn.rollback()
                if exc.__class__.__name__ == "UniqueViolation":
                    raise DuplicateEmailError(email) from exc
                raise

        try:
            cur = conn.execute(
                """
                INSERT INTO users (email, full_name, password_hash, role, created_at, last_login_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (email, full_name.strip(), password_hash, role, now, now),
            )
            conn.commit()
        except sqlite3.IntegrityError as exc:
            raise DuplicateEmailError(email) from exc
        row = conn.execute(
            f"SELECT {_USER_PUBLIC_COLS} FROM users WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


def get_user_by_email(email: str) -> dict[str, Any] | None:
    conn = get_conn()
    try:
        row = conn.execute(
            _ph(f"SELECT {_USER_PUBLIC_COLS}, password_hash FROM users WHERE email = ?"),
            (email,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_user_by_id(user_id: int) -> dict[str, Any] | None:
    conn = get_conn()
    try:
        row = conn.execute(
            _ph(f"SELECT {_USER_PUBLIC_COLS}, password_hash FROM users WHERE id = ?"),
            (user_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def update_user_profile(user_id: int, full_name: str) -> dict[str, Any] | None:
    conn = get_conn()
    try:
        conn.execute(
            _ph("UPDATE users SET full_name = ? WHERE id = ?"),
            (full_name.strip(), user_id),
        )
        conn.commit()
        row = conn.execute(
            _ph(f"SELECT {_USER_PUBLIC_COLS} FROM users WHERE id = ?"),
            (user_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def update_user_branding(
    user_id: int,
    company_name: str,
    company_address: str,
    company_contact: str,
    company_footer: str,
    company_logo_data_url: str,
) -> dict[str, Any] | None:
    conn = get_conn()
    try:
        conn.execute(
            _ph(
                """
                UPDATE users
                SET company_name = ?, company_address = ?, company_contact = ?,
                    company_footer = ?, company_logo_data_url = ?
                WHERE id = ?
                """
            ),
            (
                company_name.strip(),
                company_address.strip(),
                company_contact.strip(),
                company_footer.strip(),
                company_logo_data_url,
                user_id,
            ),
        )
        conn.commit()
        row = conn.execute(
            _ph(f"SELECT {_USER_PUBLIC_COLS} FROM users WHERE id = ?"),
            (user_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def update_user_password(user_id: int, new_password_hash: str) -> None:
    conn = get_conn()
    try:
        conn.execute(
            _ph("UPDATE users SET password_hash = ? WHERE id = ?"),
            (new_password_hash, user_id),
        )
        conn.commit()
    finally:
        conn.close()


def update_last_login(user_id: int) -> None:
    conn = get_conn()
    try:
        conn.execute(_ph("UPDATE users SET last_login_at = ? WHERE id = ?"), (_now_iso(), user_id))
        conn.commit()
    finally:
        conn.close()


def create_session(token_hash: str, user_id: int, expires_at: str) -> None:
    conn = get_conn()
    now = _now_iso()
    try:
        conn.execute(_ph("DELETE FROM sessions WHERE expires_at <= ?"), (now,))
        conn.execute(
            _ph("INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)"),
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
            _ph(
                """
                SELECT u.id, u.email, u.full_name, u.role, u.company_name, u.company_address,
                       u.company_contact, u.company_footer, u.company_logo_data_url,
                       u.created_at, s.expires_at
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token_hash = ?
                """
            ),
            (token_hash,),
        ).fetchone()
        if not row:
            return None
        if row["expires_at"] <= now:
            conn.execute(_ph("DELETE FROM sessions WHERE token_hash = ?"), (token_hash,))
            conn.commit()
            _promote_env_admins(conn)
            return None
        return dict(row)
    finally:
        conn.close()


def delete_session(token_hash: str) -> None:
    conn = get_conn()
    try:
        conn.execute(_ph("DELETE FROM sessions WHERE token_hash = ?"), (token_hash,))
        conn.commit()
    finally:
        conn.close()


def delete_user_sessions(user_id: int, keep_token_hash: str | None = None) -> int:
    conn = get_conn()
    try:
        if keep_token_hash:
            cur = conn.execute(
                _ph("DELETE FROM sessions WHERE user_id = ? AND token_hash <> ?"),
                (user_id, keep_token_hash),
            )
        else:
            cur = conn.execute(_ph("DELETE FROM sessions WHERE user_id = ?"), (user_id,))
        conn.commit()
        return cur.rowcount or 0
    finally:
        conn.close()


# ---- Owner-scoped Projects & Reviews ----

def list_all_users() -> list[dict[str, Any]]:
    """Admin-only user directory with project counts (never includes password_hash)."""
    conn = get_conn()
    try:
        rows = conn.execute(
            """
            SELECT u.id, u.email, u.full_name, u.role, u.created_at, u.last_login_at,
                   COUNT(p.id) AS project_count
            FROM users u
            LEFT JOIN projects p ON p.owner_user_id = u.id
            GROUP BY u.id
            ORDER BY u.id ASC
            """
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def set_user_role(user_id: int, role: str) -> dict[str, Any] | None:
    conn = get_conn()
    try:
        conn.execute(_ph("UPDATE users SET role = ? WHERE id = ?"), (role, user_id))
        conn.commit()
        row = conn.execute(
            _ph(f"SELECT {_USER_PUBLIC_COLS} FROM users WHERE id = ?"),
            (user_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_all_projects(owner_user_id: int | None = None, unassigned_only: bool = False) -> list[dict[str, Any]]:
    """Admin-only listing of projects across all users with owner metadata."""
    conn = get_conn()
    try:
        base_sql = """
            SELECT p.id, p.owner_user_id, p.name, p.mode, p.primary_code, p.load_code,
                   p.status, p.max_dc, p.total_steel_mt, p.created_at, p.updated_at,
                   COALESCE(u.full_name, '') AS owner_name,
                   COALESCE(u.email, '') AS owner_email
            FROM projects p
            LEFT JOIN users u ON u.id = p.owner_user_id
        """
        if unassigned_only:
            rows = conn.execute(base_sql + " WHERE p.owner_user_id IS NULL ORDER BY p.updated_at DESC").fetchall()
        elif owner_user_id is not None:
            rows = conn.execute(
                _ph(base_sql + " WHERE p.owner_user_id = ? ORDER BY p.updated_at DESC"),
                (owner_user_id,),
            ).fetchall()
        else:
            rows = conn.execute(base_sql + " ORDER BY p.updated_at DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def list_projects(owner_user_id: int) -> list[dict[str, Any]]:
    conn = get_conn()
    try:
        rows = conn.execute(
            _ph(
                """
                SELECT id, name, mode, primary_code, load_code, status, max_dc, total_steel_mt, created_at, updated_at
                FROM projects
                WHERE owner_user_id = ?
                ORDER BY updated_at DESC
                """
            ),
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
    allow_all: bool = False,
) -> dict[str, Any]:
    conn = get_conn()
    now = _now_iso()
    raw = json.dumps(model_dict)
    try:
        if project_id is not None:
            if allow_all:
                existing = conn.execute(
                    _ph("SELECT id, owner_user_id FROM projects WHERE id = ?"),
                    (project_id,),
                ).fetchone()
            else:
                existing = conn.execute(
                    _ph("SELECT id, owner_user_id FROM projects WHERE id = ? AND owner_user_id = ?"),
                    (project_id, owner_user_id),
                ).fetchone()
            if not existing:
                raise ProjectNotFoundError(f"Project {project_id} not found for owner.")
            # Preserve original owner_user_id when an admin edits another user's project.
            conn.execute(
                _ph(
                    """
                    UPDATE projects
                    SET name = ?, mode = ?, primary_code = ?, load_code = ?, status = ?,
                        max_dc = ?, total_steel_mt = ?, model_json = ?, updated_at = ?
                    WHERE id = ?
                    """
                ),
                (name, mode, primary_code, load_code, status, max_dc, total_steel_mt, raw, now, project_id),
            )
            conn.commit()
            row = conn.execute(
                _ph(
                    """
                    SELECT p.id, p.owner_user_id, p.name, p.mode, p.primary_code, p.load_code,
                           p.status, p.max_dc, p.total_steel_mt, p.created_at, p.updated_at,
                           COALESCE(u.full_name, '') AS owner_name,
                           COALESCE(u.email, '') AS owner_email
                    FROM projects p
                    LEFT JOIN users u ON u.id = p.owner_user_id
                    WHERE p.id = ?
                    """
                ),
                (project_id,),
            ).fetchone()
            return dict(row)

        if is_postgres():
            row = conn.execute(
                _ph(
                    """
                    INSERT INTO projects (owner_user_id, name, mode, primary_code, load_code, status, max_dc, total_steel_mt, model_json, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    RETURNING id, name, mode, primary_code, load_code, status, max_dc, total_steel_mt, created_at, updated_at
                    """
                ),
                (owner_user_id, name, mode, primary_code, load_code, status, max_dc, total_steel_mt, raw, now, now),
            ).fetchone()
            conn.commit()
            _promote_env_admins(conn)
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


def get_project_detail(project_id: int, owner_user_id: int, allow_all: bool = False) -> dict[str, Any] | None:
    conn = get_conn()
    try:
        if allow_all:
            row = conn.execute(
                _ph(
                    """
                    SELECT p.*, COALESCE(u.full_name, '') AS owner_name, COALESCE(u.email, '') AS owner_email
                    FROM projects p
                    LEFT JOIN users u ON u.id = p.owner_user_id
                    WHERE p.id = ?
                    """
                ),
                (project_id,),
            ).fetchone()
        else:
            row = conn.execute(
                _ph(
                    """
                    SELECT p.*, COALESCE(u.full_name, '') AS owner_name, COALESCE(u.email, '') AS owner_email
                    FROM projects p
                    LEFT JOIN users u ON u.id = p.owner_user_id
                    WHERE p.id = ? AND p.owner_user_id = ?
                    """
                ),
                (project_id, owner_user_id),
            ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["model"] = json.loads(d.pop("model_json"))
        logs = conn.execute(
            _ph("SELECT id, reviewer_name, action, note, created_at FROM review_logs WHERE project_id = ? ORDER BY created_at DESC"),
            (project_id,),
        ).fetchall()
        d["review_logs"] = [dict(l) for l in logs]
        return d
    finally:
        conn.close()


def update_project_details(
    project_id: int,
    owner_user_id: int,
    name: str,
    client: str,
    location: str,
    engineer: str,
    allow_all: bool = False,
) -> dict[str, Any] | None:
    """Update project metadata (name, client, location, engineer) without re-running analysis."""
    conn = get_conn()
    now = _now_iso()
    clean_name = name.strip()
    try:
        if allow_all:
            row = conn.execute(
                _ph("SELECT id, model_json FROM projects WHERE id = ?"),
                (project_id,),
            ).fetchone()
        else:
            row = conn.execute(
                _ph("SELECT id, model_json FROM projects WHERE id = ? AND owner_user_id = ?"),
                (project_id, owner_user_id),
            ).fetchone()
        if not row:
            return None
        model_dict = json.loads(row["model_json"])
        meta = model_dict.setdefault("meta", {})
        meta["name"] = clean_name
        meta["client"] = client.strip()
        meta["location"] = location.strip()
        meta["engineer"] = engineer.strip()
        conn.execute(
            _ph(
                """
                UPDATE projects
                SET name = ?, model_json = ?, updated_at = ?
                WHERE id = ?
                """
            ),
            (clean_name, json.dumps(model_dict), now, project_id),
        )
        conn.commit()
        updated = conn.execute(
            _ph(
                """
                SELECT p.id, p.owner_user_id, p.name, p.mode, p.primary_code, p.load_code,
                       p.status, p.max_dc, p.total_steel_mt, p.created_at, p.updated_at,
                       COALESCE(u.full_name, '') AS owner_name,
                       COALESCE(u.email, '') AS owner_email
                FROM projects p
                LEFT JOIN users u ON u.id = p.owner_user_id
                WHERE p.id = ?
                """
            ),
            (project_id,),
        ).fetchone()
        if not updated:
            return None
        out = dict(updated)
        out["model"] = model_dict
        return out
    finally:
        conn.close()


def delete_project(project_id: int, owner_user_id: int, allow_all: bool = False) -> bool:
    conn = get_conn()
    try:
        if allow_all:
            cur = conn.execute(_ph("DELETE FROM projects WHERE id = ?"), (project_id,))
        else:
            cur = conn.execute(
                _ph("DELETE FROM projects WHERE id = ? AND owner_user_id = ?"),
                (project_id, owner_user_id),
            )
        conn.commit()
        return (cur.rowcount or 0) > 0
    finally:
        conn.close()


def add_review_log(
    project_id: int,
    owner_user_id: int,
    action: str,
    note: str,
    reviewer_name: str = "Engineer",
    allow_all: bool = False,
) -> dict[str, Any] | None:
    conn = get_conn()
    now = _now_iso()
    try:
        if allow_all:
            row = conn.execute(_ph("SELECT id FROM projects WHERE id = ?"), (project_id,)).fetchone()
        else:
            row = conn.execute(
                _ph("SELECT id FROM projects WHERE id = ? AND owner_user_id = ?"),
                (project_id, owner_user_id),
            ).fetchone()
        if not row:
            return None
        new_status = "APPROVED" if action == "APPROVED" else "REVISE"
        conn.execute(
            _ph("UPDATE projects SET status = ?, updated_at = ? WHERE id = ?"),
            (new_status, now, project_id),
        )
        if is_postgres():
            out = conn.execute(
                _ph(
                    """
                    INSERT INTO review_logs (project_id, reviewer_name, action, note, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    RETURNING id, reviewer_name, action, note, created_at
                    """
                ),
                (project_id, reviewer_name, action, note.strip(), now),
            ).fetchone()
            conn.commit()
            _promote_env_admins(conn)
            return dict(out)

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
