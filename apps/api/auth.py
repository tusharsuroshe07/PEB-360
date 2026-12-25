"""Secure password hashing and server-side opaque session auth (stdlib-only)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import os
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, HTTPException, Request, Response, status

from apps.api import db

SESSION_COOKIE_NAME = "peb360_session"
SESSION_TTL_DAYS = int(os.getenv("SESSION_TTL_DAYS", "7"))
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").strip().lower() == "true"

_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_email(email: str) -> str:
    return email.strip().lower()


def validate_email(email: str) -> str:
    norm = normalize_email(email)
    if len(norm) > 254 or not _EMAIL_RE.match(norm):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please enter a valid email address.",
        )
    return norm


def validate_password(password: str) -> None:
    if len(password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 8 characters long.",
        )
    if len(password) > 128:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be 128 characters or fewer.",
        )


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    salt_b64 = base64.b64encode(salt).decode("ascii")
    hash_b64 = base64.b64encode(digest).decode("ascii")
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt_b64}${hash_b64}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, n_s, r_s, p_s, salt_b64, expected_b64 = stored_hash.split("$", 5)
        if scheme != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(expected_b64)
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def generate_session_token() -> tuple[str, str, str]:
    """Return ``(raw_token, token_sha256_hex, expires_at_iso)``."""
    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_token(raw_token)
    expires_at = (datetime.now(timezone.utc) + timedelta(days=SESSION_TTL_DAYS)).isoformat(timespec="seconds")
    return raw_token, token_hash, expires_at


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def extract_session_token(request: Request) -> str | None:
    cookie_tok = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_tok:
        return cookie_tok
    auth_hdr = request.headers.get("authorization", "")
    if auth_hdr.lower().startswith("bearer "):
        tok = auth_hdr[7:].strip()
        if tok:
            return tok
    return None


def set_session_cookie(response: Response, raw_token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        max_age=SESSION_TTL_DAYS * 86400,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
    )


_MAX_LOGO_BYTES = 512 * 1024  # 512 KB raw decoded limit
_ALLOWED_LOGO_PREFIXES = (
    "data:image/png;base64,",
    "data:image/jpeg;base64,",
    "data:image/jpg;base64,",
    "data:image/webp;base64,",
)


def validate_and_normalize_logo(data_url: str) -> str:
    """Validate an uploaded raster logo data URL and normalize it to a compact PNG data URL."""
    raw = (data_url or "").strip()
    if not raw:
        return ""
    lower = raw.lower()
    if not any(lower.startswith(p) for p in _ALLOWED_LOGO_PREFIXES):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Logo must be a PNG, JPG, or WebP image.",
        )
    b64_part = raw.split(",", 1)[1]
    try:
        img_bytes = base64.b64decode(b64_part, validate=True)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image encoding.",
        )
    if len(img_bytes) == 0 or len(img_bytes) > _MAX_LOGO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Logo image must be 512 KB or smaller.",
        )
    try:
        from PIL import Image as PILImage

        pil_img = PILImage.open(io.BytesIO(img_bytes))
        if pil_img.format not in ("PNG", "JPEG", "WEBP"):
            raise ValueError("Unsupported image format")
        pil_img.load()
        if pil_img.mode not in ("RGB", "RGBA"):
            pil_img = pil_img.convert("RGBA" if "A" in pil_img.mode else "RGB")
        pil_img.thumbnail((480, 180))
        out = io.BytesIO()
        pil_img.save(out, format="PNG", optimize=True)
        norm_b64 = base64.b64encode(out.getvalue()).decode("ascii")
        return f"data:image/png;base64,{norm_b64}"
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not read logo image. Please upload a valid PNG, JPG, or WebP file.",
        )


def branding_dict_from_user(user: dict[str, Any] | None) -> dict[str, str] | None:
    if not user:
        return None
    b = {
        "company_name": str(user.get("company_name") or "").strip(),
        "company_address": str(user.get("company_address") or "").strip(),
        "company_contact": str(user.get("company_contact") or "").strip(),
        "company_footer": str(user.get("company_footer") or "").strip(),
        "company_logo_data_url": str(user.get("company_logo_data_url") or "").strip(),
    }
    return b if any(b.values()) else None


def public_user_dict(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "email": row["email"],
        "full_name": row["full_name"],
        "role": row["role"],
        "company_name": row.get("company_name") or "",
        "company_address": row.get("company_address") or "",
        "company_contact": row.get("company_contact") or "",
        "company_footer": row.get("company_footer") or "",
        "company_logo_data_url": row.get("company_logo_data_url") or "",
        "created_at": row["created_at"],
    }


def is_admin(user: dict[str, Any] | None) -> bool:
    return bool(user and str(user.get("role") or "").strip().lower() == "admin")


def get_optional_user(request: Request) -> dict[str, Any] | None:
    raw_token = extract_session_token(request)
    if not raw_token:
        return None
    return db.get_session_user(hash_token(raw_token))


def get_current_user(request: Request) -> dict[str, Any]:
    raw_token = extract_session_token(request)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    user = db.get_session_user(hash_token(raw_token))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or invalid. Please sign in again.",
        )
    return user


def require_admin(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if not is_admin(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required.",
        )
    return current_user


class SlidingWindowRateLimiter:
    """Thread-safe in-memory limiter for auth endpoints."""

    def __init__(self, max_attempts: int = 15, window_seconds: int = 300) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._hits: dict[str, list[float]] = {}

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            recent = [t for t in self._hits.get(key, []) if t > cutoff]
            if len(recent) >= self.max_attempts:
                self._hits[key] = recent
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many authentication attempts. Please wait a few minutes and try again.",
                )
            recent.append(now)
            self._hits[key] = recent

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)


auth_rate_limiter = SlidingWindowRateLimiter(max_attempts=15, window_seconds=300)
