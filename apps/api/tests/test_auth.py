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
    with pytest.raises(HTTPException) as exc_overwrite:
        api_main.save_project(
            api_main.SaveProjectRequest(
                project_id=saved["id"],
                name="Bob Overwrite",
                mode="build",
                model=preset_model,
            ),
            current_user=bob_user,
        )
    assert exc_overwrite.value.status_code == 404
    assert api_main.list_projects(current_user=bob_user) == []
    assert api_main.get_project(saved["id"], current_user=alice_user)["name"] == "Alice Warehouse"

    # 8. Logout revokes session row immediately & clears cookie
    r_logout = Response()
    api_main.logout(_make_request(cookie_token=tok_alice_2), r_logout)
    assert "max-age=0" in r_logout.headers["set-cookie"].lower()
    with pytest.raises(HTTPException) as exc_after_logout:
        auth.get_current_user(_make_request(cookie_token=tok_alice_2))
    assert exc_after_logout.value.status_code == 401


def test_profile_update_and_change_password_revokes_other_sessions(isolated_db: Path):
    # Register & login on two simulated devices
    api_main.register(
        api_main.RegisterRequest(email="carol@example.com", password="OldPassword123!", full_name="Carol"),
        _make_request(),
        Response(),
    )
    r_dev1, r_dev2 = Response(), Response()
    api_main.login(api_main.LoginRequest(email="carol@example.com", password="OldPassword123!"), _make_request(), r_dev1)
    api_main.login(api_main.LoginRequest(email="carol@example.com", password="OldPassword123!"), _make_request(), r_dev2)
    tok1 = _extract_cookie_token(r_dev1)
    tok2 = _extract_cookie_token(r_dev2)

    carol = auth.get_current_user(_make_request(cookie_token=tok1))
    # Update display name
    prof = api_main.update_profile(api_main.UpdateProfileRequest(full_name="Carol Structural"), current_user=carol)
    assert prof["user"]["full_name"] == "Carol Structural"

    # Wrong current password rejected
    with pytest.raises(HTTPException) as exc_wrong:
        api_main.change_password(
            api_main.ChangePasswordRequest(current_password="NopePassword!", new_password="NewPassword456!"),
            _make_request(cookie_token=tok1),
            Response(),
            current_user=carol,
        )
    assert exc_wrong.value.status_code == 401

    # Valid password change rotates dev1 cookie and immediately revokes dev2
    r_chg = Response()
    chg = api_main.change_password(
        api_main.ChangePasswordRequest(current_password="OldPassword123!", new_password="NewPassword456!"),
        _make_request(cookie_token=tok1),
        r_chg,
        current_user=carol,
    )
    assert chg["changed"] is True
    tok1_new = _extract_cookie_token(r_chg)
    assert tok1_new != tok1

    with pytest.raises(HTTPException) as exc_old1:
        auth.get_current_user(_make_request(cookie_token=tok1))
    assert exc_old1.value.status_code == 401
    with pytest.raises(HTTPException) as exc_dev2:
        auth.get_current_user(_make_request(cookie_token=tok2))
    assert exc_dev2.value.status_code == 401

    assert auth.get_current_user(_make_request(cookie_token=tok1_new))["full_name"] == "Carol Structural"

    # Old password no longer works; new password does
    with pytest.raises(HTTPException):
        api_main.login(api_main.LoginRequest(email="carol@example.com", password="OldPassword123!"), _make_request(), Response())
    r_new = Response()
    api_main.login(api_main.LoginRequest(email="carol@example.com", password="NewPassword456!"), _make_request(), r_new)
    assert _extract_cookie_token(r_new)


def test_company_branding_validation_persistence_and_removal(isolated_db: Path):
    import base64
    import io
    from PIL import Image

    api_main.register(
        api_main.RegisterRequest(email="brand@example.com", password="Password123!", full_name="Brand Lead"),
        _make_request(),
        Response(),
    )
    r_login = Response()
    api_main.login(api_main.LoginRequest(email="brand@example.com", password="Password123!"), _make_request(), r_login)
    tok = _extract_cookie_token(r_login)
    user = auth.get_current_user(_make_request(cookie_token=tok))

    # Build a valid small RGBA PNG logo
    buf = io.BytesIO()
    Image.new("RGBA", (240, 80), (14, 116, 144, 220)).save(buf, format="PNG")
    logo_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

    # SVG logo must be rejected
    with pytest.raises(HTTPException) as exc_svg:
        api_main.update_branding(
            api_main.UpdateBrandingRequest(company_logo_data_url="data:image/svg+xml;base64,PHN2Zz48L3N2Zz4="),
            current_user=user,
        )
    assert exc_svg.value.status_code == 400

    # Oversized payload (>512 KB decoded) must be rejected
    big_b64 = base64.b64encode(b"\x89PNG" + b"0" * (520 * 1024)).decode("ascii")
    with pytest.raises(HTTPException) as exc_big:
        api_main.update_branding(
            api_main.UpdateBrandingRequest(company_logo_data_url=f"data:image/png;base64,{big_b64}"),
            current_user=user,
        )
    assert exc_big.value.status_code == 400

    # Save valid company branding + logo
    saved = api_main.update_branding(
        api_main.UpdateBrandingRequest(
            company_name="Apex PEB Structures",
            company_address="Plot 12, MIDC Pune",
            company_contact="+91 98765 43210 | sales@apexpeb.com",
            company_footer="GSTIN: 27ABCDE1234F1Z5",
            company_logo_data_url=logo_url,
        ),
        current_user=user,
    )
    assert saved["user"]["company_name"] == "Apex PEB Structures"
    assert saved["user"]["company_logo_data_url"].startswith("data:image/png;base64,")

    # Persists in /auth/me
    me = api_main.get_me(current_user=auth.get_current_user(_make_request(cookie_token=tok)))
    assert me["user"]["company_footer"] == "GSTIN: 27ABCDE1234F1Z5"
    assert me["user"]["company_logo_data_url"].startswith("data:image/png;base64,")

    # Removing logo clears it cleanly while preserving text fields
    cleared = api_main.update_branding(
        api_main.UpdateBrandingRequest(
            company_name="Apex PEB Structures",
            company_address="Plot 12, MIDC Pune",
            company_contact="+91 98765 43210 | sales@apexpeb.com",
            company_footer="GSTIN: 27ABCDE1234F1Z5",
            company_logo_data_url="",
        ),
        current_user=user,
    )
    assert cleared["user"]["company_logo_data_url"] == ""
    assert cleared["user"]["company_name"] == "Apex PEB Structures"


def test_edit_project_details_and_owner_isolation(isolated_db: Path):
    # Register owner & another user
    api_main.register(
        api_main.RegisterRequest(email="owner@example.com", password="Password123!", full_name="Owner"),
        _make_request(),
        Response(),
    )
    api_main.register(
        api_main.RegisterRequest(email="other@example.com", password="Password123!", full_name="Other"),
        _make_request(),
        Response(),
    )
    r1, r2 = Response(), Response()
    api_main.login(api_main.LoginRequest(email="owner@example.com", password="Password123!"), _make_request(), r1)
    api_main.login(api_main.LoginRequest(email="other@example.com", password="Password123!"), _make_request(), r2)
    owner = auth.get_current_user(_make_request(cookie_token=_extract_cookie_token(r1)))
    other = auth.get_current_user(_make_request(cookie_token=_extract_cookie_token(r2)))

    saved = api_main.save_project(
        api_main.SaveProjectRequest(name="Old Name", mode="build", model=get_presets()["warehouse_18x36"]),
        current_user=owner,
    )

    # Empty/whitespace name rejected
    with pytest.raises(HTTPException) as exc_empty:
        api_main.update_project_details(
            saved["id"],
            api_main.UpdateProjectDetailsRequest(name="   ", client="Acme", location="Pune", engineer="Owner"),
            current_user=owner,
        )
    assert exc_empty.value.status_code == 400

    # Other user cannot edit owner's project
    with pytest.raises(HTTPException) as exc_iso:
        api_main.update_project_details(
            saved["id"],
            api_main.UpdateProjectDetailsRequest(name="Hijacked", client="X", location="Y", engineer="Z"),
            current_user=other,
        )
    assert exc_iso.value.status_code == 404

    # Owner updates details cleanly & persists into project row and model.meta
    updated = api_main.update_project_details(
        saved["id"],
        api_main.UpdateProjectDetailsRequest(
            name="Pune Logistics Hub 18x36",
            client="Acme Logistics Pvt. Ltd.",
            location="Chakan, Pune",
            engineer="Er. Tushar S.",
        ),
        current_user=owner,
    )
    assert updated["name"] == "Pune Logistics Hub 18x36"
    assert updated["model"]["meta"]["client"] == "Acme Logistics Pvt. Ltd."
    assert updated["model"]["meta"]["location"] == "Chakan, Pune"
    assert updated["model"]["meta"]["engineer"] == "Er. Tushar S."

    fetched = api_main.get_project(saved["id"], current_user=owner)
    assert fetched["name"] == "Pune Logistics Hub 18x36"
    assert fetched["model"]["meta"]["client"] == "Acme Logistics Pvt. Ltd."


def test_admin_can_view_and_edit_all_projects_while_engineers_stay_isolated(isolated_db: Path):
    # Register 1 admin (promoted server-side) and 2 regular engineers
    api_main.register(
        api_main.RegisterRequest(email="admin@example.com", password="Password123!", full_name="Chief Admin"),
        _make_request(),
        Response(),
    )
    api_main.register(
        api_main.RegisterRequest(email="eng1@example.com", password="Password123!", full_name="Eng One"),
        _make_request(),
        Response(),
    )
    api_main.register(
        api_main.RegisterRequest(email="eng2@example.com", password="Password123!", full_name="Eng Two"),
        _make_request(),
        Response(),
    )
    admin_row = db.get_user_by_email("admin@example.com")
    assert admin_row is not None and admin_row["role"] == "engineer"  # never auto-admin on register
    db.set_user_role(admin_row["id"], "admin")

    ra, r1, r2 = Response(), Response(), Response()
    api_main.login(api_main.LoginRequest(email="admin@example.com", password="Password123!"), _make_request(), ra)
    api_main.login(api_main.LoginRequest(email="eng1@example.com", password="Password123!"), _make_request(), r1)
    api_main.login(api_main.LoginRequest(email="eng2@example.com", password="Password123!"), _make_request(), r2)
    admin_user = auth.get_current_user(_make_request(cookie_token=_extract_cookie_token(ra)))
    eng1 = auth.get_current_user(_make_request(cookie_token=_extract_cookie_token(r1)))
    eng2 = auth.get_current_user(_make_request(cookie_token=_extract_cookie_token(r2)))

    preset = get_presets()["warehouse_18x36"]
    p1 = api_main.save_project(api_main.SaveProjectRequest(name="Eng1 Plant", mode="build", model=preset), current_user=eng1)
    p2 = api_main.save_project(api_main.SaveProjectRequest(name="Eng2 Depot", mode="build", model=preset), current_user=eng2)

    # Engineers MUST get 403 on all /admin endpoints (via dependency check)
    for eng in (eng1, eng2):
        with pytest.raises(HTTPException) as exc_adm:
            auth.require_admin(eng)
        assert exc_adm.value.status_code == 403

    # Engineers only see their own project
    assert [p["id"] for p in api_main.list_projects(current_user=eng1)] == [p1["id"]]
    assert [p["id"] for p in api_main.list_projects(current_user=eng2)] == [p2["id"]]

    # Admin sees ALL projects with owner metadata
    all_projs = api_main.admin_list_projects(owner_id=None, current_user=admin_user)
    assert {p["id"] for p in all_projs} == {p1["id"], p2["id"]}
    by_id = {p["id"]: p for p in all_projs}
    assert by_id[p1["id"]]["owner_email"] == "eng1@example.com"
    assert by_id[p2["id"]]["owner_email"] == "eng2@example.com"

    # Filter by owner_id
    only_e1 = api_main.admin_list_projects(owner_id=str(eng1["id"]), current_user=admin_user)
    assert [p["id"] for p in only_e1] == [p1["id"]]

    # Admin lists users (no password hashes leaked)
    users = api_main.admin_list_users(current_user=admin_user)
    assert len(users) == 3
    assert all("password_hash" not in u for u in users)

    # Admin cannot self-demote
    with pytest.raises(HTTPException) as exc_self:
        api_main.admin_update_user_role(
            admin_user["id"],
            api_main.UpdateUserRoleRequest(role="engineer"),
            current_user=admin_user,
        )
    assert exc_self.value.status_code == 400

    # Admin can open, edit details, save model (preserving original owner!), review & delete Eng1's project
    detail = api_main.get_project(p1["id"], current_user=admin_user)
    assert detail["owner_email"] == "eng1@example.com"

    edited = api_main.update_project_details(
        p1["id"],
        api_main.UpdateProjectDetailsRequest(name="Eng1 Plant Rev2", client="Client A", location="Pune", engineer="Chief Admin"),
        current_user=admin_user,
    )
    assert edited["name"] == "Eng1 Plant Rev2"
    assert edited["owner_user_id"] == eng1["id"]

    resaved = api_main.save_project(
        api_main.SaveProjectRequest(project_id=p1["id"], name="Eng1 Plant Rev3", mode="build", model=preset),
        current_user=admin_user,
    )
    assert resaved["owner_user_id"] == eng1["id"]  # ownership preserved!
    assert [p["name"] for p in api_main.list_projects(current_user=eng1)] == ["Eng1 Plant Rev3"]

    rev = api_main.submit_review(
        p2["id"],
        api_main.ReviewRequest(action="APPROVED", note="Admin signed off"),
        current_user=admin_user,
    )
    assert rev["action"] == "APPROVED"
    assert rev["reviewer_name"] == "Chief Admin"

    assert api_main.delete_project(p2["id"], current_user=admin_user) == {"deleted": True}
    assert api_main.list_projects(current_user=eng2) == []


def test_postgres_placeholder_translation(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://peb360:secret@localhost:5432/peb360")
    assert db.is_postgres() is True
    assert db._ph("SELECT * FROM users WHERE email = ? AND id = ?") == "SELECT * FROM users WHERE email = %s AND id = %s"
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert db.is_postgres() is False
