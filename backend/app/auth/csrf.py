"""CSRF protection for cookie sessions (phase-5 spec).

The token is derived from the session token, so nothing extra is stored and a token from one
session never fits another. The session cookie is httpOnly; the derived token is readable by
the page and sent back in a header, which a cross-site form or image cannot do.
"""

import hashlib
import hmac

from fastapi import HTTPException, Request, status

from app.auth.deps import SESSION_COOKIE

CSRF_COOKIE = "portal_csrf"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
# Reachable before a session exists, so there is nothing to protect yet.
EXEMPT = frozenset({("POST", "/api/v1/auth/login"), ("POST", "/api/v1/auth/password/reset")})


def csrf_token_for(session_token: str) -> str:
    return hashlib.sha256(b"csrf:" + session_token.encode()).hexdigest()


async def csrf_protect(request: Request) -> None:
    """App-wide guard. No session cookie: skipped, so the endpoint still answers 401.

    The cookie is read from the request, not declared as a parameter, so it stays out of the
    OpenAPI schema of every endpoint."""
    session = request.cookies.get(SESSION_COOKIE)
    if request.method in SAFE_METHODS or (request.method, request.url.path) in EXEMPT:
        return
    if not session:
        return
    given = request.headers.get(CSRF_HEADER, "")
    if not hmac.compare_digest(given, csrf_token_for(session)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing or wrong CSRF token")
