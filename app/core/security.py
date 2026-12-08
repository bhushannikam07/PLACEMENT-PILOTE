"""Security primitives: password hashing, signed sessions, CSRF, rate limiting, and sanitization."""

import hashlib
import secrets
import threading
import time
from collections import defaultdict, deque

import bcrypt
from fastapi import HTTPException, Request, Response, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.core.config import get_settings


def hash_password(plain_password: str) -> str:
    """Hash a plain-text password using bcrypt with a fresh salt."""
    salt = bcrypt.gensalt(rounds=12)
    hashed = bcrypt.hashpw(plain_password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plain-text password against a stored bcrypt hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def _get_serializer(purpose: str) -> URLSafeTimedSerializer:
    settings = get_settings()
    return URLSafeTimedSerializer(settings.SECRET_KEY, salt=f"pp-{purpose}-v1")


def create_session_token(user_id: int, role: str) -> str:
    """Sign a session payload containing user_id, role, and a random nonce."""
    serializer = _get_serializer("session")
    return serializer.dumps({"uid": user_id, "role": role, "nonce": secrets.token_hex(8)})


def verify_session_token(token: str) -> dict | None:
    """Verify a signed session token and return payload or None."""
    if not token:
        return None
    settings = get_settings()
    serializer = _get_serializer("session")
    try:
        data = serializer.loads(token, max_age=settings.SESSION_MAX_AGE_SECONDS)
        if not isinstance(data, dict) or "uid" not in data or "role" not in data:
            return None
        return data
    except (BadSignature, SignatureExpired):
        return None


def create_csrf_token(seed: str | None = None) -> str:
    """Generate a signed CSRF token bound to a random or session seed."""
    serializer = _get_serializer("csrf")
    nonce = secrets.token_hex(16)
    digest = hashlib.sha256((seed or nonce).encode("utf-8")).hexdigest()[:16]
    return serializer.dumps({"n": nonce, "d": digest})


def verify_csrf_token(cookie_token: str | None, header_or_form_token: str | None) -> bool:
    """Verify signed double-submit CSRF token match and cryptographic validity."""
    if not cookie_token or not header_or_form_token:
        return False
    if not secrets.compare_digest(cookie_token, header_or_form_token):
        return False
    settings = get_settings()
    serializer = _get_serializer("csrf")
    try:
        serializer.loads(cookie_token, max_age=settings.SESSION_MAX_AGE_SECONDS)
        return True
    except (BadSignature, SignatureExpired):
        return False


def is_https_request(request: Request) -> bool:
    """Detect whether the incoming request arrived over HTTPS (directly or via proxy)."""
    proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    return proto == "https" or request.url.scheme == "https"


def set_auth_cookies(
    response: Response,
    request: Request,
    session_token: str,
    csrf_token: str,
) -> None:
    """Attach HttpOnly session cookie and CSRF cookie with environment-appropriate flags."""
    settings = get_settings()
    secure = is_https_request(request) or settings.ENVIRONMENT == "production"
    samesite = "none" if secure else "lax"

    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=session_token,
        max_age=settings.SESSION_MAX_AGE_SECONDS,
        httponly=True,
        secure=secure,
        samesite=samesite,
        path="/",
    )
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=settings.SESSION_MAX_AGE_SECONDS,
        httponly=False,
        secure=secure,
        samesite=samesite,
        path="/",
    )


def clear_auth_cookies(response: Response, request: Request) -> None:
    """Expire authentication and CSRF cookies on logout."""
    settings = get_settings()
    secure = is_https_request(request) or settings.ENVIRONMENT == "production"
    samesite = "none" if secure else "lax"
    response.delete_cookie(
        key=settings.SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=secure,
        samesite=samesite,
    )
    response.delete_cookie(
        key=settings.CSRF_COOKIE_NAME,
        path="/",
        secure=secure,
        samesite=samesite,
    )


def sanitize_plain_text(value: str, max_length: int = 5000) -> str:
    """Strip control characters and clamp length on untrusted text inputs."""
    cleaned = "".join(ch for ch in value if ch == "\n" or ch == "\t" or ord(ch) >= 32)
    return cleaned.strip()[:max_length]


def safe_csv_cell(value: object) -> str:
    """Neutralize spreadsheet formula injection in exported CSV cells."""
    text = str(value if value is not None else "")
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by client + endpoint."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_seconds: int) -> None:
        """Raise HTTP 429 if request count in window exceeds limit."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please wait a moment and try again.",
                )
            bucket.append(now)

    def reset(self) -> None:
        """Clear all rate-limit buckets (useful in test suites)."""
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()
