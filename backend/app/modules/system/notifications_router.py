"""API del centro de notificaciones locales."""
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.modules.system import notifications as notif_svc
router = APIRouter(prefix="/api/notifications", tags=["notifications"])


class NotificationIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=240)
    body: str = Field("", max_length=1000)
    kind: str = Field("web", max_length=40)
    agent: str = Field("", max_length=80)
    project_id: str = Field("", max_length=80)
    task_id: Optional[int] = None
    link: str = Field("", max_length=200)
    level: Literal["info", "success", "warn", "error"] = "info"


@router.get("")
def list_notifications(limit: int = 60, unread: bool = False):
    return notif_svc.list_all(limit=limit, unread_only=unread)


@router.post("", status_code=201)
def create_notification(body: NotificationIn):
    return notif_svc.create(
        body.title,
        body.body,
        kind=body.kind,
        agent=body.agent,
        project_id=body.project_id,
        task_id=body.task_id,
        link=body.link,
        level=body.level,
    )


@router.post("/read-all")
def mark_all_read():
    return {"marked": notif_svc.mark_all_read()}


@router.post("/{nid}/read")
def mark_read(nid: int):
    item = notif_svc.mark_read(nid)
    if not item:
        raise HTTPException(404, f"Notificación {nid} no existe")
    return item


@router.delete("/{nid}")
def delete_notification(nid: int):
    if not notif_svc.delete_one(nid):
        raise HTTPException(404, f"Notificación {nid} no existe")
    return {"deleted": nid}


@router.delete("")
def clear_notifications():
    return {"deleted": notif_svc.clear_all()}
