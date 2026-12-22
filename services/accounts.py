"""
Accounts (FANTASY_PLAN.md F3): sign in with Google, sessions, and deleting an account. Routes: routers/accounts.py.

Google's authorization-code flow with PKCE, `state` and a nonce, all on the server. We ask for name and email only and keep
none of Google's tokens. A session is a random token in an HttpOnly cookie; the database has its SHA-256.

Config (environment; never committed):
    GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET   the OAuth client. Unset: sign-in is off and the rest still answers.
    ACCOUNT_SITE_URL                         where the site is (default https://hindsightcricket.com)
    ACCOUNT_API_URL                          where a browser reaches this API (default <site>/api, the Vercel proxy)
Google must list <ACCOUNT_API_URL>/account/google/callback as an authorized redirect URI. Local: ACCOUNT_SITE_URL=
http://localhost:3000, ACCOUNT_API_URL=http://localhost:8000.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from typing import Any, Dict, Optional
from urllib.parse import urlencode

import httpx
from sqlalchemy import text

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")
SESSION_DAYS = 90
SIGNIN_SECONDS = 600  # to finish on Google's page


class SignInError(Exception):
    """Sign-in can't go on; the message is for the log, never the page."""


def site_url() -> str:
    return os.environ.get("ACCOUNT_SITE_URL", "https://hindsightcricket.com").rstrip("/")


def api_url() -> str:
    return os.environ.get("ACCOUNT_API_URL", f"{site_url()}/api").rstrip("/")


def secure() -> bool:
    return api_url().startswith("https://")


def cookie_name(kind: str) -> str:
    """`__Host-` makes the browser refuse the cookie unless it is Secure and from this exact host, so a subdomain can't
    plant one. It needs https, so not on localhost. api/proxy.js forwards only names with `hs_`."""
    return f"__Host-hs_{kind}" if secure() else f"hs_{kind}"


def redirect_uri() -> str:
    return f"{api_url()}/account/google/callback"


def configured() -> bool:
    return bool(os.environ.get("GOOGLE_CLIENT_ID") and os.environ.get("GOOGLE_CLIENT_SECRET"))


def safe_next(path: Optional[str]) -> str:
    """Where to go after signing in: a path on this site, or the account page. "//evil.com", "/\\evil.com" and anything
    with a scheme or control character would leave the site."""
    if path and len(path) <= 500 and re.fullmatch(r"/(?![/\\])[^\\\x00-\x20\x7f]*", path):
        return path
    return "/account"


# ---- signing in ----------------------------------------------------------------------------------------------------------

def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def begin(next_path: Optional[str]) -> tuple:
    """(Google URL, value of the sign-in cookie): the cookie holds what the callback must match."""
    pending = {"state": secrets.token_urlsafe(32), "verifier": secrets.token_urlsafe(48), "nonce": secrets.token_urlsafe(24),
               "next": safe_next(next_path)}
    url = f"{AUTH_URL}?" + urlencode({
        "client_id": os.environ["GOOGLE_CLIENT_ID"], "redirect_uri": redirect_uri(), "response_type": "code",
        "scope": "openid email profile", "state": pending["state"], "nonce": pending["nonce"],
        "code_challenge": _b64(hashlib.sha256(pending["verifier"].encode()).digest()), "code_challenge_method": "S256",
        "prompt": "select_account"})
    return url, _b64(json.dumps(pending).encode())


def read_pending(cookie: Optional[str]) -> Dict[str, str]:
    try:
        pending = json.loads(base64.urlsafe_b64decode(cookie + "=" * (-len(cookie) % 4)))
        return pending if all(isinstance(pending.get(k), str) for k in ("state", "verifier", "nonce", "next")) else {}
    except Exception:
        return {}


def _claims(id_token: str, nonce: str) -> Dict[str, Any]:
    """The id token's claims. It came straight from Google over TLS in answer to our secret, so the signature needs no
    separate check (OpenID Connect Core 3.1.3.7); who it is for, who issued it, when and why still do."""
    try:
        body = id_token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except Exception as e:
        raise SignInError(f"unreadable id token: {type(e).__name__}")
    if claims.get("iss") not in ISSUERS:
        raise SignInError("id token from another issuer")
    if claims.get("aud") != os.environ["GOOGLE_CLIENT_ID"]:
        raise SignInError("id token for another client")
    if float(claims.get("exp") or 0) < time.time() - 60:
        raise SignInError("id token expired")
    if not hmac.compare_digest(str(claims.get("nonce") or ""), nonce):
        raise SignInError("nonce doesn't match")
    if not claims.get("sub") or not claims.get("email") or claims.get("email_verified") not in (True, "true"):
        raise SignInError("no verified email")
    return claims


def finish(db, code: str, state: str, pending: Dict[str, str]) -> str:
    """A new session's token for whoever Google says this is, making the account the first time."""
    if not pending or not hmac.compare_digest(pending["state"], state or ""):
        raise SignInError("state doesn't match")
    try:
        answer = httpx.post(TOKEN_URL, timeout=10, data={
            "code": code, "client_id": os.environ["GOOGLE_CLIENT_ID"], "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
            "redirect_uri": redirect_uri(), "grant_type": "authorization_code", "code_verifier": pending["verifier"]})
    except httpx.HTTPError as e:
        raise SignInError(f"Google didn't answer: {type(e).__name__}")
    if answer.status_code != 200:
        raise SignInError(f"Google refused the code: {answer.status_code}")
    claims = _claims(answer.json().get("id_token") or "", pending["nonce"])
    return start_session(db, _user_for(db, claims))


def _user_for(db, claims: Dict[str, Any]) -> int:
    who = {"sub": claims["sub"], "email": claims["email"], "name": (claims.get("name") or "")[:200] or None}
    # Two tabs signing in for the first time together: the lock makes the second find the first's account.
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext('google:' || :sub))"), who)
    user = db.execute(text("SELECT user_id FROM user_identities WHERE provider = 'google' AND subject = :sub"), who).scalar()
    if user:
        db.execute(text("UPDATE users SET email = :email, name = :name WHERE id = :id"), {**who, "id": user})
        return user
    user = db.execute(text("INSERT INTO users (email, name) VALUES (:email, :name) RETURNING id"), who).scalar()
    db.execute(text("INSERT INTO user_identities (provider, subject, user_id) VALUES ('google', :sub, :id)"), {**who, "id": user})
    return user


# ---- sessions ------------------------------------------------------------------------------------------------------------

def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    db.execute(text("DELETE FROM sessions WHERE expires_at < now()"))
    db.execute(text("""INSERT INTO sessions (token_hash, user_id, expires_at)
        VALUES (:h, :u, now() + make_interval(days => :d))"""), {"h": _hash(token), "u": user_id, "d": SESSION_DAYS})
    return token


def user_for_session(db, token: Optional[str]) -> Optional[Dict[str, Any]]:
    if not token:
        return None
    row = db.execute(text("""SELECT u.id, u.name, u.email FROM sessions s JOIN users u ON u.id = s.user_id
        WHERE s.token_hash = :h AND s.expires_at > now()"""), {"h": _hash(token)}).mappings().first()
    return dict(row) if row else None


def end_session(db, token: Optional[str]) -> None:
    if token:
        db.execute(text("DELETE FROM sessions WHERE token_hash = :h"), {"h": _hash(token)})


def delete_user(db, user_id: int) -> None:
    """The person and everything that hangs off them, sessions on other devices included (ON DELETE CASCADE)."""
    db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})
