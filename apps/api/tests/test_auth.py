"""Tests for password hashing, session lifecycle, logout revocation, and project ownership isolation."""

from __future__ import annotations

import asyncio
import importlib
from pathlib import Path

import pytest
from fastapi import HTTPException, Request, Response

from apps.api import auth, db
from apps.api import main as api_main
from peb_core.model.presets import get_presets


def _make_request(cookie_token: str | None = None, bearer_token: str | None = None) -> Request:
    headers: list[tuple[bytes, bytes]] = []
    if cookie_token:
        headers.append((b"cookie", f"{auth.SESSION_COOKIE_NAME}={cookie_token}".encode("latin-1")))
    if bearer_token:
        headers.append((b"authorization", f"Bearer {bearer_token}".encode("latin-1")))
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": headers,
        "client": ("127.0.0.1", 12345),
    }
    return Request(scope)


def _extract_cookie_token(resp: Response) -> str:
    hdr = resp.headers.get("set-cookie", "")
    prefix = f"{auth.SESSION_COOKIE_NAME}="
    assert prefix in hdr
    val = hdr.split(prefix, 1)[1].split(";", 1)[0]
    assert val
    return val


@pytest.fixture()
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    test_db = tmp_path / "test_auth.db"
    monkeypatch.setattr(db, "DB_PATH", test_db)
    auth.auth_rate_limiter._hits.clear()
    db.init_db()
    yield test_db


def test_scrypt_password_hashing_and_verification():
    h1 = auth.hash_password("StrongPass!123")
    h2 = auth.hash_password("StrongPass!123")
    assert h1 != h2  # unique random salt per hash
    assert auth.verify_password("StrongPass!123", h1)
    assert not auth.verify_password("WrongPass!123", h1)
    assert not auth.verify_password("StrongPass!123", "malformed")


def test_register_login_session_regeneration_logout_and_isolation(isolated_db: Path):
    # 1. Unauthenticated /auth/me and /projects fail with 401
    with pytest.raises(HTTPException) as exc:
        auth.get_current_user(_make_request())
    assert exc.value.status_code == 401

    # 2. Register Alice — MUST NOT auto-login or issue a session cookie
    r_reg = Response()
    alice_res = api_main.register(
        api_main.RegisterRequest(email="Alice@Example.com", password="Password123!", full_name="Alice Eng"),
        _make_request(),
        r_reg,
    )
    set_cookie_hdr = r_reg.headers.get("set-cookie", "").lower()
    assert f"{auth.SESSION_COOKIE_NAME}=\"\"" in set_cookie_hdr or "max-age=0" in set_cookie_hdr
    assert alice_res["user"]["email"] == "alice@example.com"
    assert "message" in alice_res
    assert "password" not in alice_res["user"]
    assert "password_hash" not in alice_res["user"]

    # Still unauthenticated until explicit login
    with pytest.raises(HTTPException) as exc_unauth:
        auth.get_current_user(_make_request())
    assert exc_unauth.value.status_code == 401

    # 3. Duplicate email rejected with 409
    with pytest.raises(HTTPException) as exc_dup:
        api_main.register(
            api_main.RegisterRequest(email="alice@example.com", password="Password123!"),
            _make_request(),
            Response(),
        )
    assert exc_dup.value.status_code == 409

    # 4. Weak password rejected with 400
    with pytest.raises(HTTPException) as exc_pw:
        api_main.register(
            api_main.RegisterRequest(email="weak@example.com", password="short"),
            _make_request(),
            Response(),
        )
    assert exc_pw.value.status_code == 400

    # 5. Wrong password fails with 401 and generic message
    with pytest.raises(HTTPException) as exc_bad:
        api_main.login(
            api_main.LoginRequest(email="alice@example.com", password="WrongPassword!"),
            _make_request(),
            Response(),
        )
    assert exc_bad.value.status_code == 401
    assert exc_bad.value.detail == "Invalid email or password."

    # 6. Explicit login issues a fresh session ID; a second login regenerates & invalidates the first
    r_login_1 = Response()
    api_main.login(
        api_main.LoginRequest(email="alice@example.com", password="Password123!"),
        _make_request(),
        r_login_1,
    )
    tok_alice_1 = _extract_cookie_token(r_login_1)
    assert "httponly" in r_login_1.headers["set-cookie"].lower()

    r_login = Response()
    api_main.login(
        api_main.LoginRequest(email="alice@example.com", password="Password123!"),
        _make_request(cookie_token=tok_alice_1),
        r_login,
    )
    tok_alice_2 = _extract_cookie_token(r_login)
    assert tok_alice_2 != tok_alice_1

    with pytest.raises(HTTPException) as exc_old:
        auth.get_current_user(_make_request(cookie_token=tok_alice_1))
    assert exc_old.value.status_code == 401

    alice_user = auth.get_current_user(_make_request(cookie_token=tok_alice_2))
    assert alice_user["email"] == "alice@example.com"

    # 7. Alice saves a project; Bob registers, logs in explicitly, and CANNOT read/review/delete Alice's project
    preset_model = get_presets()["warehouse_18x36"]
    saved = api_main.save_project(
        api_main.SaveProjectRequest(name="Alice Warehouse", mode="build", model=preset_model),
        current_user=alice_user,
    )
    assert saved["name"] == "Alice Warehouse"
    assert len(api_main.list_projects(current_user=alice_user)) == 1

    r_bob_reg = Response()
    api_main.register(
        api_main.RegisterRequest(email="bob@example.com", password="BobPassword123!", full_name="Bob Eng"),
        _make_request(),
        r_bob_reg,
    )
    assert "max-age=0" in r_bob_reg.headers.get("set-cookie", "").lower()

    r_bob = Response()
    api_main.login(
        api_main.LoginRequest(email="bob@example.com", password="BobPassword123!"),
        _make_request(),
        r_bob,
    )
    tok_bob = _extract_cookie_token(r_bob)
    bob_user = auth.get_current_user(_make_request(cookie_token=tok_bob))

    assert api_main.list_projects(current_user=bob_user) == []
    with pytest.raises(HTTPException) as exc_read:
        api_main.get_project(saved["id"], current_user=bob_user)
    assert exc_read.value.status_code == 404
    with pytest.raises(HTTPException) as exc_del:
        api_main.delete_project(saved["id"], current_user=bob_user)
    assert exc_del.value.status_code == 404
    with pytest.raises(HTTPException) as exc_rev:
        api_main.submit_review(
            saved["id"],
            api_main.ReviewRequest(action="APPROVED", note="hack"),
            current_user=bob_user,
        )
    assert exc_rev.value.status_code == 404

    # 8. Logout revokes session row immediately & clears cookie
    r_logout = Response()
    api_main.logout(_make_request(cookie_token=tok_alice_2), r_logout)
    assert "max-age=0" in r_logout.headers["set-cookie"].lower()
    with pytest.raises(HTTPException) as exc_after_logout:
        auth.get_current_user(_make_request(cookie_token=tok_alice_2))
    assert exc_after_logout.value.status_code == 401
