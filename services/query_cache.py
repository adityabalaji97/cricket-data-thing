"""
Persistent cache for query-builder results (table query_cache, migration 009).

Keyed by sha256(normalized query params + data_version + LOGIC_VERSION). The nightly load bumps
app_meta.data_version, so new data invalidates every cached result without a sweep; old versions
are pruned by prune(). Shared by the website, the connector and embeds, and it survives restarts.

LOGIC_VERSION covers the other way a cached result goes stale: a deploy that changes what a query
*means* (a filter or metric fix). Bump it in the same commit as any such change, or production keeps
serving the pre-fix numbers until the next nightly load.

The cache must never break a query: any error reading or writing it falls through to running the
query. Results are stored exactly as FastAPI would serialize them (jsonable_encoder), so a cache
hit returns the same JSON a fresh run would.
"""
import hashlib
import json
import logging
import os
import time
from datetime import date, datetime
from typing import Any, Callable, Dict, Optional

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import text

logger = logging.getLogger(__name__)

MAX_RESULT_BYTES = 1_000_000
# Bump whenever query-builder semantics change (see module docstring). Format: date + letter.
LOGIC_VERSION = "2026-12-31a"  # 2026-12-31a: a ranking against one named player has a minimum, and Impact's minimums count balls with Impact; 2026-12-27a: a Test-phase filter counts dismissals at the non-striker's end, and T20I as a competition reaches before 2015; 2026-12-22b: a bowling view's Impact and WPA include wides (sql_defs.impact_wpa_ball); 2026-11-05a: batter dismissals include the non-striker's end (services/nonstriker_outs.py); 2026-10-05c: no 2005 floor for ODI / cross-format without start_date; b: partnerships from partnership_stands (feed non_striker wrong at wickets); a: control % over legal balls, <tag>_coverage_pct, shot_family, partnership_players; 2026-10-03b: BBL/CPL season names
_VERSION_TTL_SECONDS = 300
_version_cache: Dict[str, Any] = {"value": None, "at": 0.0}


def enabled() -> bool:
    return os.getenv("QUERY_CACHE", "1") != "0"


def data_version(db) -> str:
    now = time.time()
    if _version_cache["value"] and now - _version_cache["at"] < _VERSION_TTL_SECONDS:
        return _version_cache["value"]
    try:
        value = db.execute(text("SELECT value FROM app_meta WHERE key = 'data_version'")).scalar() or "0"
    except Exception:
        db.rollback()
        value = "0"
    _version_cache.update(value=value, at=now)
    return value


def normalize(params: Dict[str, Any]) -> Dict[str, Any]:
    """Drop empty values, sort lists, stringify dates: equal queries get equal keys."""
    out = {}
    for key, value in params.items():
        if value is None or value == [] or value == "":
            continue
        if isinstance(value, (date, datetime)):
            value = value.isoformat()
        elif isinstance(value, (list, tuple)):
            value = sorted(str(v) for v in value) if key != "group_by" else [str(v) for v in value]
        out[key] = value
    return out


def cache_key(params: Dict[str, Any], version: str) -> str:
    payload = json.dumps(
        {"v": version, "l": LOGIC_VERSION, "p": normalize(params)}, sort_keys=True, default=str
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def cached_get(db, params: Dict[str, Any]) -> Any:
    """The cached result for these params under the current data version, or None (no computing)."""
    if not enabled():
        return None
    try:
        row = db.execute(text("SELECT result FROM query_cache WHERE key = :k"),
                         {"k": cache_key(params, data_version(db))}).first()
        return row[0] if row is not None and isinstance(row[0], dict) else None
    except Exception:
        db.rollback()
        return None


def cached_run(db, params: Dict[str, Any], run: Callable[[], Any], later: Optional[Callable[[Any], Any]] = None) -> Any:
    """The cached result, or run it and keep it. `later(db)`: how to run it in the background if it outlasts the
    request's statement timeout (services/slow_queries.py)."""
    if not enabled():
        return run()
    from services import slow_queries

    try:
        version = data_version(db)
        key = cache_key(params, version)
        row = db.execute(text("SELECT result FROM query_cache WHERE key = :k"), {"k": key}).first()
        if row is not None and isinstance(row[0], dict):
            _write("UPDATE query_cache SET hits = hits + 1 WHERE key = :k", {"k": key})
            return row[0]
        if later is not None:
            slow_queries.check(db, key)
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("query cache read failed: %r", exc)
        try:
            db.rollback()
        except Exception:
            pass
        return run()

    try:
        result = run()
    except Exception as exc:
        if later is None or not slow_queries.timed_out(exc):
            raise
        db.rollback()  # give the connection back while the query runs elsewhere
        slow_queries.finish_later(key, version, params, later)
        raise slow_queries.QueryBuilding() from exc
    encoded = _encode(result)
    if encoded is None:
        return result
    store(key, params, encoded, version)
    return encoded


def _encode(result: Any) -> Any:
    try:
        return jsonable_encoder(result)
    except Exception as exc:
        logger.warning("query cache encode failed: %r", exc)
        return None


def store(key: str, params: Dict[str, Any], result: Any, version: str, max_bytes: int = MAX_RESULT_BYTES) -> bool:
    """Keep a result under its key; False when it is too big to keep."""
    try:
        blob = json.dumps(jsonable_encoder(result))
        if len(blob) > max_bytes:
            return False
        _write("""
            INSERT INTO query_cache (key, params, result, data_version)
            VALUES (:k, CAST(:p AS jsonb), CAST(:r AS json), :v)
            ON CONFLICT (key) DO NOTHING
        """, {"k": key, "p": json.dumps(normalize(params), default=str), "r": blob, "v": version})
        return True
    except Exception as exc:
        logger.warning("query cache encode failed: %r", exc)
        return False


def _write(sql: str, params: Dict[str, Any]) -> None:
    """Cache writes use their own short transaction: callers may hold a read-only session (the
    connector does), and a failed write must never disturb the caller's transaction."""
    try:
        from database import engine

        with engine.begin() as conn:
            conn.execute(text(sql), params)
    except Exception as exc:
        logger.warning("query cache write failed: %r", exc)


def bump_data_version(db) -> str:
    """Called after the nightly load: every cached result is stale from here on."""
    value = datetime.utcnow().strftime("%Y-%m-%dT%H:%M")
    db.execute(text("""
        INSERT INTO app_meta (key, value, updated_at) VALUES ('data_version', :v, now())
        ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()
    """), {"v": value})
    db.commit()
    _version_cache.update(value=None, at=0.0)
    return value


def prune(db, keep_versions: int = 1) -> int:
    """Delete cached results from older data versions."""
    current = data_version(db)
    result = db.execute(text("DELETE FROM query_cache WHERE data_version <> :v"), {"v": current})
    db.commit()
    return result.rowcount or 0
