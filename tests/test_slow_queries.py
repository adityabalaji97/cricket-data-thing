"""A query that outlasts the request is finished in the background (services/slow_queries.py). In-memory cache table."""
import pytest
from fastapi import HTTPException

from services import query_cache, slow_queries




@pytest.fixture
def table(monkeypatch):
    """query_cache as a dict, and background threads run on the spot."""
    rows = {}

    class Db:
        def execute(self, stmt, params=None):
            sql, params = str(stmt), params or {}
            row = None
            if sql.startswith("SELECT result FROM query_cache"):
                row = (rows[params["k"]],) if params["k"] in rows else None
            elif "result->>'state'" in sql:
                row = (rows[params["k"]]["state"],) if params["k"] in rows else None
            return type("R", (), {"first": lambda self: row, "scalar": lambda self: "v1"})()

        def rollback(self): pass
        def close(self): pass

    def write(sql, params):
        import json
        if sql.startswith("DELETE"):
            rows.pop(params["k"], None)
        elif "INSERT" in sql:
            rows[params["k"]] = json.loads(params["r"])

    started = []

    class Thread:
        def __init__(self, target, args, daemon): self.go = lambda: target(*args)
        def start(self): started.append(self.go)

    monkeypatch.setenv("QUERY_CACHE", "1")
    monkeypatch.setattr(query_cache, "_write", write)
    monkeypatch.setattr(query_cache, "data_version", lambda db: "v1")
    monkeypatch.setattr(slow_queries.threading, "Thread", Thread)
    monkeypatch.setattr("database.SessionLocal", Db)
    monkeypatch.setattr(slow_queries, "_waiting", 0)
    return Db(), rows, started


def timeout():
    raise HTTPException(status_code=500, detail="Database query failed: canceling statement due to statement timeout")


def test_a_timed_out_query_is_finished_and_then_served(table):
    db, rows, started = table
    ask = lambda: query_cache.cached_run(db, {"a": 1}, timeout, later=lambda s: {"data": [1]})
    for _ in range(2):  # the second visitor waits for the same run rather than starting another
        with pytest.raises(slow_queries.QueryBuilding) as e:
            ask()
        assert e.value.status_code == 503 and e.value.headers["Retry-After"]
    assert len(started) == 1
    started[0]()
    assert ask() == {"data": [1]}
    assert not [k for k in rows if k.startswith("run:")] and slow_queries._waiting == 0


def test_one_that_fails_there_too_says_to_narrow_it(table):
    db, _, started = table
    ask = lambda: query_cache.cached_run(db, {"a": 1}, timeout, later=lambda s: timeout())
    with pytest.raises(slow_queries.QueryBuilding):
        ask()
    started[0]()
    with pytest.raises(slow_queries.QueryTooBig):
        ask()
    assert len(started) == 1 and slow_queries._waiting == 0


def test_other_errors_and_other_callers_are_untouched(table):
    db, _, started = table

    def broken():
        raise ValueError("no")
    with pytest.raises(ValueError):
        query_cache.cached_run(db, {"a": 1}, broken, later=lambda s: {})
    with pytest.raises(HTTPException) as e:  # a caller without a background plan sees the timeout, as before
        query_cache.cached_run(db, {"a": 1}, timeout)
    assert e.value.status_code == 500 and not started


def test_only_a_few_wait_at_once(table, monkeypatch):
    db, _, started = table
    monkeypatch.setattr(slow_queries, "MAX_WAITING", 1)
    with pytest.raises(slow_queries.QueryBuilding):
        query_cache.cached_run(db, {"a": 1}, timeout, later=lambda s: {})
    with pytest.raises(slow_queries.QueryTooBig):
        query_cache.cached_run(db, {"a": 2}, timeout, later=lambda s: {})
    assert len(started) == 1
