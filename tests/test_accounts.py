"""Accounts (services/accounts.py, routers/accounts.py). Google is faked at its token endpoint; the rest is the real app
against the local database, inside a transaction that is rolled back."""
import base64
import json
import os
import re
import time
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from services import accounts as svc

LOCAL_DB = "localhost" in os.environ.get("DATABASE_URL", "")
SITE = "https://hindsightcricket.com"
OURS = {"X-Browser-Origin": SITE}


@pytest.mark.parametrize("path", ["/account", "/query?a=1&b=2", "/games/19-0#x"])
def test_next_keeps_our_paths(path):
    assert svc.safe_next(path) == path


@pytest.mark.parametrize("path", [None, "", "https://evil.com", "//evil.com", "/\\evil.com", "\\\\evil.com", "javascript:alert(1)",
                                  "/a\\b", "/a\r\nSet-Cookie: x=1", "evil", "/" + "a" * 600, "/\t/evil.com"])
def test_next_never_leaves_the_site(path):
    assert svc.safe_next(path) == "/account"


@pytest.fixture
def google(monkeypatch):
    """Google's token endpoint: `google.person` is who signs in; `google.claims` overrides any claim."""
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "client-1")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "shh")
    monkeypatch.delenv("ACCOUNT_SITE_URL", raising=False)
    monkeypatch.delenv("ACCOUNT_API_URL", raising=False)

    class Google:
        person, claims, status, asked, nonce = {"sub": "g-1", "email": "a@example.com", "name": "Asha"}, {}, 200, None, None

        def post(self, url, data, timeout):
            assert url == svc.TOKEN_URL
            self.asked = data
            claims = {"iss": "https://accounts.google.com", "aud": "client-1", "exp": time.time() + 600, "nonce": self.nonce,
                      "email_verified": True, **self.person, **self.claims}
            body = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
            return type("R", (), {"status_code": self.status, "json": lambda _s: {"id_token": f"h.{body}.s"}})()

    fake = Google()
    monkeypatch.setattr(svc.httpx, "post", fake.post)
    return fake


@pytest.fixture
def db():
    if not LOCAL_DB:
        pytest.skip("needs the local database")
    from sqlalchemy.orm import Session

    from database import engine

    connection = engine.connect()
    outer = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    if session.execute(text("SELECT to_regclass('sessions')")).scalar() is None:
        session.close(), outer.rollback(), connection.close()
        pytest.skip("needs migration 043")
    yield session
    session.close()
    outer.rollback()
    connection.close()


@pytest.fixture
def browser(db, google):
    """browser() is a fresh browser on the app."""
    from database import get_session
    from main import app

    app.dependency_overrides[get_session] = lambda: db
    yield lambda: TestClient(app, base_url=SITE, follow_redirects=False)
    app.dependency_overrides.clear()


def start(client, next="/account"):
    r = client.get("/account/google/start", params={"next": next})
    return r, {k: v[0] for k, v in parse_qs(urlparse(r.headers["location"]).query).items()}


def sign_in(client, google, next="/account", **callback):
    _, asked = start(client, next)
    google.nonce = asked["nonce"]
    return client.get("/account/google/callback", params={"code": "c", "state": asked["state"], **callback})


def test_no_account_answer_can_be_cached(browser, google):
    """The one that matters most: whatever the path, status or method."""
    client = browser()
    google.nonce = "wrong"
    answers = [client.get("/account/me"), start(client)[0], client.get("/account/google/callback"), client.post("/account/sign-out"),
               client.post("/account/delete", json={"confirm": "delete"}), client.get("/account/nothing-here"), client.get("/fantasy/my-team")]
    sign_in(client, google)
    answers += [client.get("/account/me"), client.post("/account/sign-out", headers=OURS)]
    for r in answers:
        assert r.headers["cache-control"] == "private, no-store", (r.request.url, r.status_code)
    assert "s-maxage" in __import__("main").cache_policy("/venues")
    assert not re.search("private", client.get("/fantasy-planner/none").headers.get("cache-control", ""))


def test_a_route_elsewhere_that_asks_who_you_are_is_private_too(browser, google):
    from fastapi import Depends

    from main import app
    from routers.accounts import current_user

    @app.get("/matches/{match_id}/scorecard/mine-test")
    def mine(match_id: str, user=Depends(current_user)):
        return user["name"]

    client = browser()
    assert client.get("/matches/1/scorecard/mine-test").headers["cache-control"] == "private, no-store"  # the 401
    sign_in(client, google)
    r = client.get("/matches/1/scorecard/mine-test")
    assert r.json() == "Asha" and r.headers["cache-control"] == "private, no-store"
    app.router.routes[:] = [x for x in app.router.routes if getattr(x, "path", "") != "/matches/{match_id}/scorecard/mine-test"]


def test_sign_in_out_and_back(browser, google, db):
    client = browser()
    assert client.get("/account/me").json() == {"open": True, "user": None}
    r, asked = start(client, "/query?a=1")
    assert r.headers["location"].startswith(svc.AUTH_URL) and asked["code_challenge_method"] == "S256"
    assert asked["scope"] == "openid email profile" and asked["redirect_uri"] == SITE + "/api/account/google/callback"
    google.nonce = asked["nonce"]
    r = client.get("/account/google/callback", params={"code": "c", "state": asked["state"]})
    assert r.headers["location"] == SITE + "/query?a=1"
    cookie = next(c for c in r.headers.get_list("set-cookie") if "hs_session" in c)
    assert cookie.startswith("__Host-hs_session=") and all(x in cookie for x in ("HttpOnly", "Secure", "SameSite=lax", "Path=/")) and "Domain" not in cookie
    # PKCE: the verifier sent to Google is the one the challenge was made from.
    import hashlib
    assert svc._b64(hashlib.sha256(google.asked["code_verifier"].encode()).digest()) == asked["code_challenge"]
    assert client.get("/account/me").json()["user"] == {"name": "Asha", "email": "a@example.com"}
    token = client.cookies["__Host-hs_session"]
    assert db.execute(text("SELECT COUNT(*) FROM sessions WHERE token_hash = :t"), {"t": token}).scalar() == 0  # only its hash
    assert client.post("/account/sign-out", headers=OURS).status_code == 200
    assert client.get("/account/me").json()["user"] is None
    # The old cookie is dead on the server, not just gone from this browser.
    assert browser().get("/account/me", headers={"Cookie": f"__Host-hs_session={token}"}).json()["user"] is None


def test_one_person_one_account_even_with_a_new_email(browser, google, db):
    before = db.execute(text("SELECT COUNT(*) FROM users")).scalar()
    sign_in(browser(), google)
    google.person = {**google.person, "email": "new@example.com"}
    other = browser()
    sign_in(other, google)
    assert db.execute(text("SELECT COUNT(*) FROM users")).scalar() == before + 1
    assert other.get("/account/me").json()["user"]["email"] == "new@example.com"


def test_same_email_from_another_google_account_is_somebody_else(browser, google, db):
    before = db.execute(text("SELECT COUNT(*) FROM users")).scalar()
    sign_in(browser(), google)
    google.person = {**google.person, "sub": "g-2"}
    sign_in(browser(), google)
    assert db.execute(text("SELECT COUNT(*) FROM users")).scalar() == before + 2


def test_two_browsers_see_only_themselves(browser, google):
    a, b = browser(), browser()
    sign_in(a, google)
    google.person = {"sub": "g-2", "email": "b@example.com", "name": "Bilal"}
    sign_in(b, google)
    assert a.get("/account/me").json()["user"]["name"] == "Asha" and b.get("/account/me").json()["user"]["name"] == "Bilal"


def test_delete_removes_everything_everywhere(browser, google, db):
    phone, laptop = browser(), browser()
    sign_in(phone, google)
    sign_in(laptop, google)
    assert laptop.post("/account/delete", json={}, headers=OURS).status_code == 422  # not without saying so
    assert laptop.post("/account/delete", json={"confirm": "delete"}, headers=OURS).status_code == 200
    assert phone.get("/account/me").json()["user"] is None and laptop.get("/account/me").json()["user"] is None
    for table in ("users WHERE email = 'a@example.com'", "user_identities WHERE subject = 'g-1'"):
        assert db.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar() == 0


@pytest.mark.parametrize("headers", [{"X-Browser-Origin": "https://evil.example"}, {"X-Browser-Origin": ""}, {}, {"Origin": "null"},
                                     {"X-Browser-Origin": "https://evil.example", "Origin": SITE}])
def test_other_sites_cannot_change_anything(browser, google, headers):
    client = browser()
    sign_in(client, google)
    assert client.post("/account/sign-out", headers=headers).status_code == 403
    assert client.post("/account/delete", json={"confirm": "delete"}, headers=headers).status_code == 403
    assert client.get("/account/me").json()["user"]["name"] == "Asha"


@pytest.mark.parametrize("claims", [{"aud": "someone-else"}, {"iss": "https://evil.example"}, {"exp": 1}, {"nonce": "x"},
                                    {"email_verified": False}, {"sub": None}])
def test_a_token_that_is_not_for_us_signs_nobody_in(browser, google, claims):
    google.claims = claims
    client = browser()
    r = sign_in(client, google)
    assert r.headers["location"] == SITE + "/account?signin=failed" and client.get("/account/me").json()["user"] is None


def test_the_callback_needs_this_browsers_own_state(browser, google):
    client = browser()
    assert sign_in(client, google, state="forged").headers["location"].endswith("signin=failed")
    _, asked = start(client)
    google.nonce = asked["nonce"]
    victim = browser()  # an attacker's finished link opened by somebody else
    r = victim.get("/account/google/callback", params={"code": "c", "state": asked["state"]})
    assert r.headers["location"].endswith("signin=failed") and victim.get("/account/me").json()["user"] is None


def test_a_tampered_next_and_refusals(browser, google):
    client = browser()
    _, asked = start(client)
    pending = {**svc.read_pending(client.cookies["__Host-hs_signin"].strip('"')), "next": "//evil.com"}
    google.nonce = asked["nonce"]
    r = browser().get("/account/google/callback", params={"code": "c", "state": asked["state"]},
                      headers={"Cookie": f"__Host-hs_signin={svc._b64(json.dumps(pending).encode())}"})
    assert r.headers["location"] == SITE + "/account"
    r = client.get("/account/google/callback", params={"error": "access_denied", "state": asked["state"]})
    assert r.headers["location"].endswith("signin=cancelled")
    google.status = 400
    assert sign_in(client, google).headers["location"].endswith("signin=failed")


def test_expired_sessions_end(browser, google, db):
    client = browser()
    sign_in(client, google)
    db.execute(text("UPDATE sessions SET expires_at = now() - interval '1 minute' WHERE user_id IN (SELECT id FROM users WHERE email = 'a@example.com')"))
    assert client.get("/account/me").json()["user"] is None


def test_without_a_google_client_sign_in_is_closed(browser, google, monkeypatch):
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET")
    client = browser()
    assert client.get("/account/me").json() == {"open": False, "user": None}
    assert start(client)[0].headers["location"] == SITE + "/account?signin=closed"
