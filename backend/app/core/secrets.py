"""Secretos (tokens de integraciones) en el almacén del sistema: llavero de macOS, Secret Service o
Administrador de credenciales de Windows, mediante `keyring`. Si no hay almacén disponible —o con
ORCH_SECRETS=file— se guardan en config.json (permisos 600), como antes."""
import os

from . import settings

SERVICE = "ai-orchestrator"


def _keyring():
    if os.environ.get("ORCH_SECRETS") == "file":
        return None
    try:
        import keyring
        from keyring.backends import fail
        kr = keyring.get_keyring()
        if isinstance(kr, fail.Keyring) or "null" in type(kr).__module__:
            return None
        return keyring
    except Exception:  # noqa: BLE001 — sin almacén usable
        return None


def store() -> str:
    """Dónde se guardan los secretos ahora: 'keyring' o 'file'."""
    return "keyring" if _keyring() else "file"


def where(key: str) -> str | None:
    """Dónde está guardado el secreto: 'keyring', 'file' o None. Nunca devuelve el valor."""
    kr = _keyring()
    if kr:
        try:
            if kr.get_password(SERVICE, key):
                return "keyring"
        except Exception:  # noqa: BLE001
            pass
    return "file" if settings.load().get(key) else None


def get(key: str) -> str:
    kr = _keyring()
    if kr:
        try:
            v = kr.get_password(SERVICE, key)
            if v:
                return v
        except Exception:  # noqa: BLE001
            pass
    return settings.load().get(key, "") or ""


def put(key: str, value: str) -> str:
    """Guarda (o borra, con '') el secreto. Devuelve dónde quedó: 'keyring' o 'file'."""
    kr = _keyring()
    if kr:
        try:
            if value:
                kr.set_password(SERVICE, key, value)
            else:
                try:
                    kr.delete_password(SERVICE, key)
                except Exception:  # noqa: BLE001 — no existía
                    pass
            if settings.load().get(key):
                settings.update({key: ""})  # que no quede copia en el archivo
            return "keyring"
        except Exception:  # noqa: BLE001 — el almacén falló: se usa el archivo
            pass
    settings.update({key: value})
    return "file"


def migrate() -> list[str]:
    """Mueve al almacén del sistema los secretos que aún estén en config.json."""
    moved = []
    if not _keyring():
        return moved
    cfg = settings.load()
    for key in [k for k in cfg if settings.is_secret(k)]:
        if cfg.get(key) and put(key, cfg[key]) == "keyring":
            moved.append(key)
    return moved
