"""Emparejamiento del navegador con el panel (services/panel_session.py)."""
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from app.core.events import publish
from app.core import panel_session as ps

router = APIRouter(prefix="/api/panel", tags=["panel"])


def is_panel(request: Request) -> bool:
    return ps.valid(request.cookies.get(ps.COOKIE))


@router.get("/session")
def session(request: Request):
    return {"paired": is_panel(request), "sessions": ps.active_count(), "session_days": ps.SESSION_DAYS}


@router.post("/pair/start")
def pair_start():
    try:
        return ps.start()
    except ps.PairingError as e:
        raise HTTPException(e.status, e.detail)


class CodeIn(BaseModel):
    code: str


@router.post("/pair/complete")
def pair_complete(body: CodeIn, response: Response):
    try:
        token = ps.complete(body.code)
    except ps.PairingError as e:
        raise HTTPException(e.status, e.detail)
    response.set_cookie(ps.COOKIE, token, max_age=ps.SESSION_DAYS * 86400, httponly=True, samesite="strict", path="/api")
    publish("panel.paired", {"sessions": ps.active_count()})
    return {"paired": True, "session_days": ps.SESSION_DAYS}


@router.delete("/session")
def unpair(request: Request, response: Response):
    ps.end(request.cookies.get(ps.COOKIE))
    response.delete_cookie(ps.COOKIE, path="/api")
    return {"paired": False}


@router.post("/sessions/revoke")
def revoke(response: Response):
    n = ps.revoke_all()
    response.delete_cookie(ps.COOKIE, path="/api")
    publish("panel.revoked", {"sessions": n})
    return {"revoked": n}
