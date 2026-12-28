"""What failed for a visitor is kept, with the reason and without anything private (services/error_log.py)."""
import json
import time
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from services import error_log


@pytest.fixture
def kept(monkeypatch):
    rows = []
    error_log._seen.clear()
    monkeypatch.setattr(error_log, "enqueue", lambda kind, row: rows.append({**row, "kind": kind}))
    return rows


def _failing(monkeypatch, raises):
    def boom(*a, **k):
        raise raises
    monkeypatch.setattr("services.team_page.get_page", boom)


def test_a_server_error_keeps_the_route_the_reason_and_what_was_asked(client, kept, monkeypatch):
    _failing(monkeypatch, HTTPException(500, "Database query failed: canceling statement due to statement timeout\n[SQL: SELECT secret]"))
    r = client.get("/team-page?team=Surrey")
    assert r.status_code == 500
    assert r.json()["detail"] == "Database query failed: canceling statement due to statement timeout"  # not the query itself
    (row,) = kept
    assert (row["kind"], row["source"], row["place"], row["status"]) == ("error", "api", "GET /team-page", 500)
    assert row["error"] == "Database query failed: canceling statement due to statement timeout"
    assert json.loads(row["detail"]) == {"team": "Surrey"}


def test_an_unexpected_crash_is_kept_too(client, kept, monkeypatch):
    _failing(monkeypatch, KeyError("elo"))
    assert client.get("/team-page?team=Surrey").status_code == 500
    assert [r["error"] for r in kept] == ["KeyError: 'elo'"]


def test_a_page_still_being_built_and_a_missing_one_are_not_failures(client, kept, monkeypatch):
    from services.page_builds import PageBuilding

    _failing(monkeypatch, PageBuilding("x"))
    assert client.get("/team-page?team=Surrey").status_code == 503
    assert client.get("/no-such-page").status_code == 404
    assert kept == []


def test_a_page_that_fails_in_the_background_is_kept(kept, monkeypatch):
    from services import page_builds

    monkeypatch.setattr("database.SessionLocal", lambda: SimpleNamespace(close=lambda: None))
    monkeypatch.setattr("services.query_cache.cached_run", lambda db, key, build: build())

    def slow(db):
        raise RuntimeError("canceling statement due to statement timeout")

    page_builds._build({"kind": "team_page", "team": "Surrey"}, slow)
    (row,) = kept
    assert (row["source"], row["place"], row["error"]) == ("page", "team_page", "RuntimeError: canceling statement due to statement timeout")
    assert "Surrey" in row["detail"]


def _request(path, **query):
    return SimpleNamespace(method="GET", url=SimpleNamespace(path=path), scope={}, query_params=query, path_params={}, state=SimpleNamespace())


def test_an_answer_after_heroku_gave_up_counts(kept):
    ok = SimpleNamespace(status_code=200, headers={})
    error_log.record_response(_request("/rankings"), ok, 31_000)
    error_log.record_response(_request("/rankings"), ok, 2_000)
    error_log.record_response(_request("/mcp"), ok, 60_000)
    assert [r["error"] for r in kept] == ["answered after 31 s"]


def test_nothing_private_is_kept(kept):
    bad = SimpleNamespace(status_code=500, headers={})
    error_log.record_response(_request("/fantasy/join/AB12CD", x="y"), bad, 5)
    error_log.record_response(_request("/mcp", k="owner"), bad, 5)
    error_log.record_response(_request("/search", q="kohli", token="abc"), bad, 5)
    assert [r["place"] for r in kept] == ["GET /fantasy", "GET /mcp", "GET /search"]
    assert [json.loads(r["detail"]) for r in kept] == [{}, {}, {"q": "kohli"}]
    said = error_log.describe('connection to server at "x.y.us-east-1.rds.amazonaws.com" (10.1.2.3) failed for postgres://u:p@h/db me@x.com sk-abcdefghijklmnop')
    assert not any(s in said for s in ("amazonaws", "10.1.2.3", "u:p", "me@x", "abcdefgh"))


def test_one_fault_repeated_stops_at_the_hourly_limit(kept):
    for _ in range(error_log.PER_HOUR + 20):
        error_log.record("api", "GET /x", "same")
    error_log.record("api", "GET /y", "same")
    assert len(kept) == error_log.PER_HOUR + 1


def test_the_connector_keeps_why_a_call_failed(monkeypatch):
    from mcp_server import server

    calls = []
    monkeypatch.setattr("services.usage_log.enqueue", lambda kind, row: calls.append(row))
    server._log_call("query_cricket_data", None, {"group_by": ["phase"], "venue": None}, time.monotonic(), "invalid",
                     ValueError("Invalid group_by columns for batting_stats: ['phase']"))
    server._log_call("find_entities", None, {}, time.monotonic(), "ok")
    assert calls[0]["error"] == "ValueError: Invalid group_by columns for batting_stats: ['phase']"
    assert json.loads(calls[0]["args"]) == {"group_by": ["phase"]} and calls[1]["error"] is None
