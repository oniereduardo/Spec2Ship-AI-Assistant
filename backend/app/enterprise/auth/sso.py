# Copyright (c) 2026 Onier Eduardo Dip Fajardo. All rights reserved. Commercial Enterprise License required.
"""Enterprise Auth: configuración OIDC/SSO, sesiones JWT HS256 y proveedor multi-tenant (S2S-082)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets as py_secrets
import time
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.core import settings as app_settings
from app.core.config import DEFAULT_USER_ID, DEFAULT_WORKSPACE_ID

_VALID_ROLES = {"architect", "pm", "backend_dev", "frontend_dev", "mobile_dev", "qa_engineer", "devops"}
from app.core.context import WorkspaceContext
from app.db import get_conn, now, row

_EPHEMERAL_SECRET = py_secrets.token_urlsafe(32)

# Fase 0 de la propuesta multi-tenant (S2S-082): mientras no haya validación OIDC real del ID token ni aislamiento
# de datos por workspace, Enterprise falla en cerrado. Emitir sesiones a petición y aceptar las cabeceras
# X-Orchestrator-Workspace/User/Role sin firmar solo se permite con ORCH_ENTERPRISE_PREVIEW=1 (pruebas y demos).
PREVIEW_ENV = "ORCH_ENTERPRISE_PREVIEW"
SESSION_DISABLED = (
    "Emisión de sesiones desactivada: Enterprise está en vista previa sin validación OIDC del proveedor de "
    "identidad (ORCH_ENTERPRISE_PREVIEW=1 solo para pruebas)"
)


def insecure_preview_enabled() -> bool:
    return os.environ.get(PREVIEW_ENV, "").strip() == "1"


def _jwt_secret() -> bytes:
    """Obtiene la clave de firma JWT desde variable de entorno o secreto local (nunca desde PostgreSQL)."""
    env_key = os.environ.get("ORCH_JWT_SECRET", "").strip()
    if env_key:
        return env_key.encode("utf-8")
    cfg = app_settings.load()
    tok = str(cfg.get("token") or "").strip()
    if tok:
        return hashlib.sha256(f"spec2ship-jwt:{tok}".encode("utf-8")).digest()
    return _EPHEMERAL_SECRET.encode("utf-8")


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(text: str) -> bytes:
    pad = "=" * ((4 - len(text) % 4) % 4)
    return base64.urlsafe_b64decode(text + pad)


def sign_jwt(claims: dict[str, Any], *, ttl_seconds: int = 3600) -> tuple[str, int]:
    """Firma un token JWT HS256 estándar (RFC 7519) sin dependencias externas."""
    iat = int(time.time())
    exp = iat + max(60, min(86400 * 7, int(ttl_seconds)))
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {**claims, "iat": iat, "exp": exp}
    h_seg = _b64u_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_seg = _b64u_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_seg}.{p_seg}".encode("ascii")
    sig = hmac.new(_jwt_secret(), signing_input, hashlib.sha256).digest()
    return f"{h_seg}.{p_seg}.{_b64u_encode(sig)}", exp


def verify_jwt(token: str) -> dict[str, Any]:
    """Valida firma HS256 y expiración de un JWT emitido por Enterprise Auth."""
    parts = token.strip().split(".")
    if len(parts) != 3:
        raise HTTPException(401, "Token SSO/JWT malformado")
    h_seg, p_seg, s_seg = parts
    signing_input = f"{h_seg}.{p_seg}".encode("ascii")
    expected = hmac.new(_jwt_secret(), signing_input, hashlib.sha256).digest()
    try:
        actual = _b64u_decode(s_seg)
        payload = json.loads(_b64u_decode(p_seg).decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(401, "Token SSO/JWT inválido") from exc
    if not hmac.compare_digest(expected, actual):
        raise HTTPException(401, "Firma JWT inválida")
    if int(payload.get("exp") or 0) < int(time.time()):
        raise HTTPException(401, "Sesión SSO/JWT expirada")
    return payload


class SSOConfigIn(BaseModel):
    enabled: bool = False
    provider: Literal["oidc", "saml"] = "oidc"
    issuer: str = ""
    client_id: str = ""
    jwks_uri: str = ""
    allowed_domains: list[str] = Field(default_factory=list)
    default_workspace_id: str = DEFAULT_WORKSPACE_ID
    default_role: str = "architect"


class SessionIssueIn(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=128)
    name: str = ""
    email: str = ""
    workspace_id: str = DEFAULT_WORKSPACE_ID
    role: str = "architect"
    ttl_seconds: int = Field(default=3600, ge=60, le=604800)


DEFAULT_SSO_CONFIG: dict[str, Any] = {
    "enabled": False,
    "provider": "oidc",
    "issuer": "",
    "client_id": "",
    "jwks_uri": "",
    "allowed_domains": [],
    "default_workspace_id": DEFAULT_WORKSPACE_ID,
    "default_role": "architect",
}


def get_sso_config() -> dict[str, Any]:
    cfg = app_settings.load()
    saved = cfg.get("enterprise_sso")
    if isinstance(saved, dict):
        return {**DEFAULT_SSO_CONFIG, **saved}
    return dict(DEFAULT_SSO_CONFIG)


def update_sso_config(body: SSOConfigIn) -> dict[str, Any]:
    if body.default_role not in _VALID_ROLES:
        raise HTTPException(400, f"Rol no válido: {body.default_role}")
    clean = body.model_dump()
    clean["allowed_domains"] = [d.strip().lower() for d in body.allowed_domains if d.strip()]
    app_settings.update({"enterprise_sso": clean})
    return clean


def issue_sso_session(body: SessionIssueIn) -> dict[str, Any]:
    """Emite una sesión JWT multi-tenant validando dominio permitido y sincronizando el usuario en BD.

    Desactivada salvo ORCH_ENTERPRISE_PREVIEW=1: hoy no valida ningún ID token del IdP, así que cualquiera podría
    pedir un token para cualquier usuario, workspace y rol."""
    if not insecure_preview_enabled():
        raise HTTPException(503, SESSION_DISABLED)
    if body.role not in _VALID_ROLES:
        raise HTTPException(400, f"Rol no válido: {body.role}")
    sso_cfg = get_sso_config()
    allowed = sso_cfg.get("allowed_domains") or []
    if allowed:
        email = body.email.strip().lower()
        domain = email.split("@", 1)[1] if "@" in email else ""
        if domain not in allowed:
            raise HTTPException(403, f"Dominio de correo no autorizado por la política SSO: {domain or 'vacío'}")

    ts = now()
    with get_conn() as conn:
        existing = row(conn.execute("SELECT id FROM users WHERE id=?", (body.user_id,)).fetchone())
        if not existing:
            conn.execute(
                "INSERT INTO users(id,name,email,created_at,updated_at) VALUES(?,?,?,?,?)",
                (body.user_id, body.name or body.user_id, body.email.strip(), ts, ts),
            )

    claims = {
        "sub": body.user_id,
        "email": body.email.strip(),
        "workspace_id": body.workspace_id,
        "role": body.role,
    }
    token, exp = sign_jwt(claims, ttl_seconds=body.ttl_seconds)
    return {
        "token": token,
        "token_type": "Bearer",
        "expires_at": datetime.fromtimestamp(exp, tz=timezone.utc).isoformat(),
        "context": {
            "workspace_id": body.workspace_id,
            "user_id": body.user_id,
            "role": body.role,
        },
    }


class EnterpriseWorkspaceContextProvider:
    """Resolutor de contexto autenticado multi-tenant (JWT Bearer o cabeceras Enterprise)."""

    def resolve(self, request: Any | None = None) -> WorkspaceContext:
        if request is not None and hasattr(request, "headers"):
            auth_hdr = request.headers.get("authorization") or ""
            if auth_hdr.lower().startswith("bearer "):
                raw_tok = auth_hdr.split(" ", 1)[1].strip()
                if raw_tok.count(".") == 2:
                    payload = verify_jwt(raw_tok)
                    return WorkspaceContext(
                        workspace_id=str(payload.get("workspace_id") or DEFAULT_WORKSPACE_ID),
                        user_id=str(payload.get("sub") or DEFAULT_USER_ID),
                        role=payload.get("role"),
                    )
            if insecure_preview_enabled():  # cabeceras sin firmar: solo en vista previa explícita
                ws = request.headers.get("x-orchestrator-workspace") or DEFAULT_WORKSPACE_ID
                uid = request.headers.get("x-orchestrator-user") or DEFAULT_USER_ID
                role = request.headers.get("x-orchestrator-role") or None
                return WorkspaceContext(workspace_id=ws, user_id=uid, role=role)
        return WorkspaceContext(workspace_id=DEFAULT_WORKSPACE_ID, user_id=DEFAULT_USER_ID, role=None)


router = APIRouter(prefix="/api/enterprise/auth", tags=["enterprise"])


@router.get("/sso")
def api_get_sso() -> dict[str, Any]:
    return get_sso_config()


@router.put("/sso")
def api_put_sso(body: SSOConfigIn) -> dict[str, Any]:
    return update_sso_config(body)


@router.post("/session")
def api_issue_session(body: SessionIssueIn) -> dict[str, Any]:
    return issue_sso_session(body)


@router.get("/me")
def api_me(request: Request) -> dict[str, Any]:
    ctx = EnterpriseWorkspaceContextProvider().resolve(request)
    return {
        "workspace_id": ctx.workspace_id,
        "user_id": ctx.user_id,
        "role": ctx.role,
        "edition": "enterprise",
    }
