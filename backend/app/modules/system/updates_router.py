"""API de verificación, descarga y aplicación de actualizaciones del orquestador."""
from fastapi import APIRouter, HTTPException

from app.modules.system import updater
router = APIRouter(prefix="/api/updates", tags=["updates"])


@router.get("/status")
def update_status():
    return updater.get_status()


@router.post("/check")
def check_updates():
    return updater.check_updates(auto=False)


@router.post("/download")
def download_update():
    try:
        return updater.start_download()
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/apply")
def apply_update():
    try:
        return updater.start_apply()
    except ValueError as e:
        raise HTTPException(400, str(e))
