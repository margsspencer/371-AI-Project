"""Accounts for Deacon Desktop: sign up with a WFU email, sign in, and keep a saved profile.

Stored in a small SQLite file (data/users.db, not committed). Passwords are never stored,
only a salted scrypt hash. Guests have no account and nothing is saved for them.

Limitation: the email address is not verified (no confirmation email is sent), so this proves
the address *looks* like a WFU one, not that the person owns it.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from gradplanner import config

DB_PATH = config.DATA_DIR / "users.db"
WFU_EMAIL = re.compile(r"^[a-z0-9._%+\-]+@([a-z0-9\-]+\.)*wfu\.edu$")
MIN_PASSWORD = 8
MAX_FAILS, LOCK_SECONDS = 5, 300
SESSION_DAYS = 30


class AuthError(ValueError):
    """A problem the person can fix (shown on screen as-is)."""


def _connect(path: Path | None = None) -> sqlite3.Connection:
    path = path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.execute("""CREATE TABLE IF NOT EXISTS users (
        email TEXT PRIMARY KEY, salt BLOB NOT NULL, hash BLOB NOT NULL, profile TEXT,
        fails INTEGER NOT NULL DEFAULT 0, locked_until REAL NOT NULL DEFAULT 0, created REAL NOT NULL)""")
    con.execute("""CREATE TABLE IF NOT EXISTS sessions (
        token_hash TEXT PRIMARY KEY, email TEXT NOT NULL, expires REAL NOT NULL)""")
    return con


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def normalize_email(email: str) -> str:
    email = (email or "").strip().lower()
    if not WFU_EMAIL.match(email):
        raise AuthError("Please use your Wake Forest email address (it ends in @wfu.edu).")
    return email


def create_account(email: str, password: str, path: Path | None = None) -> str:
    email = normalize_email(email)
    if len(password) < MIN_PASSWORD:
        raise AuthError(f"Choose a password of at least {MIN_PASSWORD} characters.")
    salt = os.urandom(16)
    with closing(_connect(path)) as con, con:
        try:
            con.execute("INSERT INTO users (email, salt, hash, created) VALUES (?,?,?,?)",
                        (email, salt, _hash(password, salt), time.time()))
        except sqlite3.IntegrityError:
            raise AuthError("An account with that email already exists. Try signing in.") from None
    return email


def sign_in(email: str, password: str, path: Path | None = None) -> str:
    email = normalize_email(email)
    wrong = AuthError("That email and password don't match.")
    with closing(_connect(path)) as con, con:
        row = con.execute("SELECT salt, hash, fails, locked_until FROM users WHERE email=?", (email,)).fetchone()
        if row is None:
            _hash(password, b"\0" * 16)                    # same work as a real check
            raise wrong
        salt, stored, fails, locked_until = row
        if locked_until > time.time():
            raise AuthError("Too many wrong passwords. Please wait a few minutes and try again.")
        if not hmac.compare_digest(_hash(password, salt), stored):
            fails += 1
            lock = time.time() + LOCK_SECONDS if fails >= MAX_FAILS else 0
            con.execute("UPDATE users SET fails=?, locked_until=? WHERE email=?",
                        (0 if lock else fails, lock, email))
            con.commit()                                   # keep the count even though we raise
            raise wrong
        con.execute("UPDATE users SET fails=0, locked_until=0 WHERE email=?", (email,))
    return email


def save_profile(email: str, form: dict, path: Path | None = None) -> None:
    with closing(_connect(path)) as con, con:
        con.execute("UPDATE users SET profile=? WHERE email=?", (json.dumps(form, default=str), email))


def load_saved_profile(email: str, path: Path | None = None) -> dict | None:
    with closing(_connect(path)) as con:
        row = con.execute("SELECT profile FROM users WHERE email=?", (email,)).fetchone()
    return json.loads(row[0]) if row and row[0] else None


# ---------------------------------------------------------------- "stay signed in" (cookie) sessions

def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(email: str, path: Path | None = None) -> str:
    """A random token for the browser cookie. Only its hash is stored, so a leaked database can't sign anyone in."""
    token = os.urandom(24).hex()
    with closing(_connect(path)) as con, con:
        con.execute("DELETE FROM sessions WHERE expires < ?", (time.time(),))
        con.execute("INSERT INTO sessions VALUES (?,?,?)",
                    (_token_hash(token), email, time.time() + SESSION_DAYS * 86400))
    return token


def user_for_token(token: str | None, path: Path | None = None) -> str | None:
    if not token:
        return None
    with closing(_connect(path)) as con:
        row = con.execute("SELECT email FROM sessions WHERE token_hash=? AND expires>?",
                          (_token_hash(token), time.time())).fetchone()
    return row[0] if row else None


def end_session(token: str | None, path: Path | None = None) -> None:
    if token:
        with closing(_connect(path)) as con, con:
            con.execute("DELETE FROM sessions WHERE token_hash=?", (_token_hash(token),))
