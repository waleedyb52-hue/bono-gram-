"""Passwords, sessions and rate limits."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import threading
import time
from collections import defaultdict, deque

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_ph = PasswordHasher(time_cost=3, memory_cost=64 * 1024, parallelism=2)
_DUMMY = _ph.hash("not a real password, used to keep timing equal")
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,189}\.[^@\s.]{2,}$")
COMMON = {"password", "password1", "12345678", "123456789", "1234567890", "qwerty123", "11111111", "iloveyou",
          "aa123456", "abc12345", "00000000", "88888888", "password123", "qwertyuiop", "1q2w3e4r", "bnogram123"}


def norm_email(e: str) -> str:
    return e.strip().lower()


def password_problem(pw: str, email: str = "") -> str | None:
    if len(pw) < 10:
        return "short"
    if len(pw) > 200:
        return "long"
    if pw.lower() in COMMON or len(set(pw)) < 4 or (email and email.split("@")[0].lower() in pw.lower() and len(email.split("@")[0]) > 3):
        return "weak"
    return None


def hash_pw(pw: str) -> str:
    return _ph.hash(pw)


def check_pw(stored: str | None, pw: str) -> tuple[bool, str | None]:
    """(ok, new hash if the stored one should be upgraded). Takes the same time when the user does not exist."""
    try:
        _ph.verify(stored or _DUMMY, pw)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False, None
    if stored is None:
        return False, None
    return True, (_ph.hash(pw) if _ph.check_needs_rehash(stored) else None)


def new_token() -> tuple[str, str]:
    t = secrets.token_urlsafe(32)
    return t, token_hash(t)


def token_hash(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


def same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


class Limiter:
    """Sliding-window limits kept in memory. One server process; behind several processes use a shared store."""

    def __init__(self):
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window: float) -> float:
        """Count one hit. Returns 0 when allowed, else seconds to wait."""
        t = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= t - window:
                q.popleft()
            if len(q) >= limit:
                return q[0] + window - t
            q.append(t)
            if len(self._hits) > 200_000:            # forget idle keys rather than grow without end
                for k in [k for k, v in self._hits.items() if not v or v[-1] <= t - 3600][:50_000]:
                    del self._hits[k]
            return 0.0

    def clear(self):
        with self._lock:
            self._hits.clear()
