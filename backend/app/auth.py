"""Simple stdlib-only auth: scrypt password hashing + HMAC-signed tokens (no extra deps)."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, field_validator

from app.db import get_connection

router = APIRouter(prefix="/auth", tags=["auth"])

TOKEN_TTL_SECONDS = 7 * 24 * 3600
_FALLBACK_SECRET = secrets.token_hex(32)  # per-process; set AUTH_SECRET in prod so tokens survive restarts


def _secret() -> bytes:
    return (os.getenv("AUTH_SECRET") or _FALLBACK_SECRET).encode()


def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    salt = salt or os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, dk_hex = stored.split("$", 1)
        dk = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1)
        return hmac.compare_digest(dk.hex(), dk_hex)
    except Exception:
        return False


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def make_token(user_id: int, role: str) -> str:
    payload = _b64(json.dumps({"uid": user_id, "role": role, "exp": int(time.time()) + TOKEN_TTL_SECONDS}).encode())
    sig = _b64(hmac.new(_secret(), payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{sig}"


def read_token(token: str) -> Optional[dict]:
    try:
        payload, sig = token.split(".", 1)
        expected = _b64(hmac.new(_secret(), payload.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            return None
        data = json.loads(_unb64(payload))
        if data["exp"] < time.time():
            return None
        return data
    except Exception:
        return None


def seed_demo_users() -> None:
    """Demo accounts so judges can log in immediately (SQLite on free hosts can reset)."""
    demo = [
        ("Admin", "admin@dropfix.demo", "admin123", "admin"),
        ("Demo Citizen", "citizen@dropfix.demo", "citizen123", "citizen"),
    ]
    with get_connection() as conn:
        for name, email, pw, role in demo:
            if not conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
                conn.execute(
                    "INSERT INTO users (name, email, password_hash, role, created_at) VALUES (?, ?, ?, ?, ?)",
                    (name, email, hash_password(pw), role, datetime.now(timezone.utc).isoformat()),
                )


class RegisterBody(BaseModel):
    name: str
    email: str
    password: str

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name must not be blank")
        return v

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if "@" not in v or "." not in v.split("@")[-1] or len(v) > 254:
            raise ValueError("invalid email address")
        return v

    @field_validator("password")
    @classmethod
    def _pw(cls, v: str) -> str:
        if len(v) < 6:
            raise ValueError("password must be at least 6 characters")
        return v


class LoginBody(BaseModel):
    email: str
    password: str


def _user_out(row) -> dict:
    return {"id": row["id"], "name": row["name"], "email": row["email"], "role": row["role"]}


@router.post("/register", status_code=201)
def register(body: RegisterBody):
    with get_connection() as conn:
        if conn.execute("SELECT 1 FROM users WHERE email = ?", (body.email,)).fetchone():
            raise HTTPException(409, "An account with this email already exists")
        cur = conn.execute(
            "INSERT INTO users (name, email, password_hash, role, created_at) VALUES (?, ?, ?, 'citizen', ?)",
            (body.name, body.email, hash_password(body.password), datetime.now(timezone.utc).isoformat()),
        )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
    return {"token": make_token(row["id"], row["role"]), "user": _user_out(row)}


@router.post("/login")
def login(body: LoginBody):
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (body.email.strip().lower(),)).fetchone()
    if not row or not verify_password(body.password, row["password_hash"]):
        raise HTTPException(401, "Invalid email or password")
    return {"token": make_token(row["id"], row["role"]), "user": _user_out(row)}


def current_user(authorization: Optional[str] = Header(default=None)) -> dict:
    token = (authorization or "").removeprefix("Bearer ").strip()
    data = read_token(token) if token else None
    if not data:
        raise HTTPException(401, "Not authenticated")
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (data["uid"],)).fetchone()
    if not row:
        raise HTTPException(401, "Not authenticated")
    return _user_out(row)


def require_admin(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(403, "Admin role required")
    return user


@router.get("/me")
def me(user: dict = Depends(current_user)):
    return user
