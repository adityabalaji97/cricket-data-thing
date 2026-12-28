"""
What failed on the API and why (error_log, migration 052), written off the request path by services/usage_log.py.

Kept: server errors (5xx), answers slower than Heroku waits for (the visitor got an error whatever we answered), pages and
queries that failed on a background thread. Not kept: "being built, ask again" (a 503 with Retry-After), 4xx, anything about
the visitor. Messages lose addresses, links and keys first: the nightly job prints them in a public repo.
"""
from __future__ import annotations

import json
import re
import threading
import time
from typing import Any, Dict, Optional

from services.usage_log import enqueue

GAVE_UP_MS = 30_000  # Heroku answers for us at 30 s
PER_HOUR = 30        # rows of one fault an hour, per process: a crawler meeting it 10,000 times says no more

#: Never keep what was asked for here: people's leagues and accounts, the connector's owner key, admin.
_NO_DETAIL = re.compile(r"^/(account|fantasy|mcp|admin|events)(/|$)")
_SECRET = re.compile(r"key|token|secret|code|email|password|^k$", re.I)
_SCRUB = (
    (re.compile(r"\w+://\S+"), "<link>"),
    (re.compile(r"[\w.+-]+@[\w-]+\.\w[\w.]*"), "<email>"),
    (re.compile(r"\b[\w-]+(\.[\w-]+)*\.(amazonaws|herokuapp|heroku|openai|anthropic)\.\w+"), "<host>"),
    (re.compile(r"\b\d{1,3}(\.\d{1,3}){3}\b"), "<address>"),
    (re.compile(r"\b(sk|pk|ghp|gho|AKIA)[-_A-Za-z0-9]{12,}"), "<key>"),
    (re.compile(r"\b[A-Fa-f0-9]{24,}\b"), "<id>"),
)

_seen: Dict[tuple, list] = {}
_lock = threading.Lock()


def describe(error: Any) -> str:
    """The first line of what went wrong, without the SQL, its values, or anything private."""
    if isinstance(error, BaseException):
        cause = getattr(error, "orig", None) or error  # SQLAlchemy's own text carries the whole query
        detail = getattr(cause, "detail", None)
        said = detail if isinstance(detail, str) else str(cause)
        said = said if isinstance(detail, str) else f"{type(cause).__name__}: {said}"
    else:
        said = str(error or "")
    line = next((x.strip() for x in said.splitlines() if x.strip()), "")
    for pattern, stand_in in _SCRUB:
        line = pattern.sub(stand_in, line)
    return line[:300]


def _too_many(fault: tuple) -> bool:
    hour = int(time.time() // 3600)
    with _lock:
        if len(_seen) > 500:
            _seen.clear()
        count = _seen.setdefault(fault, [hour, 0])
        if count[0] != hour:
            count[:] = [hour, 0]
        count[1] += 1
        return count[1] > PER_HOUR


def record(source: str, place: str, error: Any, status: Optional[int] = None, ms: Optional[int] = None,
           detail: Optional[Dict[str, Any]] = None) -> None:
    """Never raises: recording a failure must not cause another."""
    try:
        said = describe(error)
        if _too_many((source, place, said)):
            return
        kept = json.dumps({k: str(v)[:200] for k, v in (detail or {}).items() if v not in (None, "") and not _SECRET.search(k)})
        enqueue("error", {"source": source[:16], "place": place[:200], "status": status, "error": said or None, "ms": ms,
                          "detail": kept if len(kept) <= 2000 else "{}"})
    except Exception:  # pragma: no cover
        pass


def record_response(request, response, ms: int) -> None:
    """One finished request, kept only if the visitor didn't get an answer."""
    try:
        status, path = response.status_code, request.url.path
        building = status == 503 and "retry-after" in response.headers
        # The connector streams, and logs its own calls; admin jobs may take minutes.
        slow = ms >= GAVE_UP_MS and not re.match(r"^/(mcp|admin)(/|$)", path)
        if not slow and (status < 500 or building):
            return
        route = getattr(request.scope.get("route"), "path", None)
        # Without a route the path itself could hold a code: its first part is enough.
        place = route or "/" + path.strip("/").split("/")[0]
        asked = {} if _NO_DETAIL.match(path) else {**request.query_params, **request.path_params}
        error = getattr(request.state, "error", None) or (f"answered after {ms // 1000} s" if slow else f"HTTP {status}")
        record("api", f"{request.method} {place}", error, status, ms, asked)
    except Exception:  # pragma: no cover
        pass
