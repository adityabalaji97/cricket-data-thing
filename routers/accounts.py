"""
Account endpoints (services/accounts.py). A browser reaches them through the site's /api proxy.

    GET  /account/me                 {"open": bool, "user": {"name", "email"} | null}; never an error for signed-out people
    GET  /account/google/start?next= to Google, and back to `next` (a path on this site)
    GET  /account/google/callback    Google sends people here
    POST /account/sign-out
    POST /account/delete             body {"confirm": "delete"}

For signed-in routes elsewhere: Depends(current_user) for reads, Depends(signed_in_writer) for anything that changes
something. Both mark the response private, and main.py then never lets it be cached.
"""
import logging
from typing import Any, Dict, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import get_session
from services import accounts as svc

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/account", tags=["account"])


def _set(response: Response, kind: str, value: str, seconds: int) -> None:
    response.set_cookie(svc.cookie_name(kind), value, max_age=seconds, path="/", httponly=True, secure=svc.secure(), samesite="lax")


def _clear(response: Response, kind: str) -> None:
    response.delete_cookie(svc.cookie_name(kind), path="/", httponly=True, secure=svc.secure(), samesite="lax")


def check_origin(request: Request) -> None:
    """Changes only from our own pages. The proxy replaces Origin with the site's own, and passes what the browser really
    sent as X-Browser-Origin (always set by the proxy, so a page can't choose it)."""
    origin = request.headers.get("x-browser-origin", request.headers.get("origin"))
    if origin != svc.site_url():
        raise HTTPException(status_code=403, detail="This has to be done from Hindsight's own pages.")


def session_token(request: Request) -> Optional[str]:
    return request.cookies.get(svc.cookie_name("session"))


def current_user(request: Request, db: Session = Depends(get_session)) -> Dict[str, Any]:
    request.state.private = True
    user = svc.user_for_session(db, session_token(request))
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to do this.")
    return user


def signed_in_writer(request: Request, user: Dict[str, Any] = Depends(current_user)) -> Dict[str, Any]:
    check_origin(request)
    return user


@router.get("/me")
def me(request: Request, db: Session = Depends(get_session)):
    user = svc.user_for_session(db, session_token(request)) if session_token(request) else None
    return {"open": svc.configured(), "user": user and {"name": user["name"], "email": user["email"]}}


@router.get("/google/start")
def google_start(next: Optional[str] = None):
    if not svc.configured():
        return RedirectResponse(f"{svc.site_url()}/account?signin=closed", status_code=302)
    url, pending = svc.begin(next)
    response = RedirectResponse(url, status_code=302)
    _set(response, "signin", pending, svc.SIGNIN_SECONDS)
    return response


@router.get("/google/callback")
def google_callback(request: Request, code: Optional[str] = None, state: str = "", error: Optional[str] = None,
                    db: Session = Depends(get_session)):
    pending = svc.read_pending(request.cookies.get(svc.cookie_name("signin")))
    token, outcome = None, "failed"
    if error:
        outcome = "cancelled" if error == "access_denied" else "failed"
    elif code and svc.configured():
        try:
            token = svc.finish(db, code, state, pending)
            svc.end_session(db, session_token(request))  # the one this browser had, if any
            db.commit()
        except svc.SignInError as e:
            db.rollback()
            logger.warning("sign-in failed: %s", e)
    # `next` is checked again: it has been in the browser since we set it.
    target = svc.safe_next(pending.get("next")) if token else f"/account?signin={outcome}"
    response = RedirectResponse(svc.site_url() + target, status_code=302)
    _clear(response, "signin")
    if token:
        _set(response, "session", token, svc.SESSION_DAYS * 86400)
    return response


@router.post("/sign-out")
def sign_out(request: Request, response: Response, db: Session = Depends(get_session)):
    check_origin(request)
    svc.end_session(db, session_token(request))
    db.commit()
    _clear(response, "session")
    return {"ok": True}


class DeleteBody(BaseModel):
    confirm: Literal["delete"]


@router.post("/delete")
def delete(body: DeleteBody, response: Response, user: Dict[str, Any] = Depends(signed_in_writer),
           db: Session = Depends(get_session)):
    svc.delete_user(db, user["id"])
    db.commit()
    _clear(response, "session")
    return {"ok": True}
