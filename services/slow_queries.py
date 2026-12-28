"""
Query-builder queries that outrun the request (27 Dec 2026: every ball of every format, 25 s limit).

When one hits the statement timeout, it is run again on a background thread with a longer limit and its answer saved in
query_cache; whoever asks again gets the saved answer. The website asks again by itself (the API answers 503 with
Retry-After), the connector tells its reader to. "It is being worked out" is a row in query_cache under run:<key>, so
every web process sees it and a second visitor doesn't start the same scan. One at a time per process.
"""
from __future__ import annotations

import json
import logging
import threading
from typing import Any, Callable, Dict, Optional

from fastapi import HTTPException
from sqlalchemy import text

from services import error_log

logger = logging.getLogger(__name__)

LIMIT_MS = 120_000
STALE_SECONDS = 300  # a marker older than this was left by a process that died
MAX_WAITING = 3
MAX_RESULT_BYTES = 6_000_000  # rows a page of 1,000 can reach; anything the request path stores stays under 1 MB

_SLOT = threading.BoundedSemaphore(1)
_LOCK = threading.Lock()
_waiting = 0

BUILDING = "This one reads millions of balls. It's being worked out now; ask again in a minute."
TOO_BIG = "That query is too big to run. Narrow it (a player, team, season or competition) and try again."


class QueryBuilding(HTTPException):
    """Being worked out in the background: ask again."""

    def __init__(self):
        super().__init__(status_code=503, detail=BUILDING, headers={"Retry-After": "5"})


class QueryTooBig(HTTPException):
    def __init__(self):
        super().__init__(status_code=422, detail=TOO_BIG)


def timed_out(exc: BaseException) -> bool:
    return "statement timeout" in f"{exc} {getattr(exc, 'detail', '')}".lower()


def _marker(db, key: str) -> Optional[str]:
    row = db.execute(text("""SELECT result->>'state' FROM query_cache
                             WHERE key = :k AND created_at > now() - make_interval(secs => :s)"""),
                     {"k": f"run:{key}", "s": STALE_SECONDS}).first()
    return row[0] if row else None


def check(db, key: str) -> None:
    """Raise if this query is already being worked out, or proved too big a few minutes ago."""
    state = _marker(db, key)
    if state == "running":
        raise QueryBuilding()
    if state == "failed":
        raise QueryTooBig()


def _mark(key: str, version: str, state: Optional[str]) -> None:
    from services.query_cache import _write

    if state is None:
        _write("DELETE FROM query_cache WHERE key = :k", {"k": f"run:{key}"})
        return
    _write("""INSERT INTO query_cache (key, params, result, data_version)
              VALUES (:k, '{}'::jsonb, CAST(:r AS json), :v)
              ON CONFLICT (key) DO UPDATE SET result = EXCLUDED.result, created_at = now()""",
           {"k": f"run:{key}", "r": json.dumps({"state": state}), "v": version})


def finish_later(key: str, version: str, params: Dict[str, Any], build: Callable[[Any], Any]) -> None:
    """Start the background run. False start (too many waiting) raises QueryTooBig's advice rather than piling up."""
    global _waiting
    with _LOCK:
        if _waiting >= MAX_WAITING:
            raise QueryTooBig()
        _waiting += 1
    _mark(key, version, "running")
    threading.Thread(target=_run, args=(key, version, params, build), daemon=True).start()


def _run(key: str, version: str, params: Dict[str, Any], build: Callable[[Any], Any]) -> None:
    global _waiting
    from database import SessionLocal
    from services.query_cache import store

    db = SessionLocal()
    state: Optional[str] = "failed"
    try:
        with _SLOT:
            db.execute(text(f"SET LOCAL statement_timeout = {LIMIT_MS}"))
            if store(key, params, build(db), version, MAX_RESULT_BYTES):
                state = None
    except Exception as exc:
        logger.warning("background query failed: %r", exc)
        error_log.record("query", "query builder", exc, detail=params)
    finally:
        db.rollback()
        db.close()
        _mark(key, version, state)
        with _LOCK:
            _waiting -= 1
