"""Opaque, revocable sessions; raw tokens and passwords never enter logs."""
import hashlib
import secrets
from collections import defaultdict, deque
from threading import Lock
from time import monotonic
from fastapi import HTTPException, Request

COOKIE_NAME = 'loopmate_session'
SESSION_SECONDS = 7 * 24 * 3600


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**17, r=8, p=1, maxmem=256*1024*1024)
    return f'scrypt${salt.hex()}${digest.hex()}'


def verify_password(password: str, stored: str) -> bool:
    _, salt, expected = stored.split('$')
    actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**17, r=8, p=1, maxmem=256*1024*1024)
    return secrets.compare_digest(actual.hex(), expected)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def check_csrf(request: Request):
    if request.method in {'GET', 'HEAD', 'OPTIONS'}:
        return
    origins = request.headers.getlist('origin')
    if (len(origins) != 1 or origins[0] not in request.app.state.cors_origins
            or request.headers.getlist('x-loopmate-request') != ['1']):
        raise HTTPException(403, '请求来源验证失败，请刷新页面后重试')


_attempts: dict[str, deque] = defaultdict(deque)
_lock = Lock()


def limit_auth(request: Request):
    """Single-process local deployment limiter. Use a shared store before scaling."""
    key = request.client.host if request.client else 'unknown'
    now = monotonic()
    with _lock:
        for old in list(_attempts):
            if not _attempts[old] or _attempts[old][-1] < now - 60:
                del _attempts[old]
        bucket = _attempts[key]
        while bucket and bucket[0] < now - 60:
            bucket.popleft()
        if len(bucket) >= 15:
            raise HTTPException(429, '尝试过于频繁，请一分钟后重试', headers={'Retry-After': '60'})
        bucket.append(now)
