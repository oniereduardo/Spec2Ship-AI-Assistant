"""Proveedor inyectable de contexto de workspace/usuario (Community local-first -> Enterprise multi-tenant).

En modo "community" devuelve siempre `workspace_id='default'` y `user_id='default'`
sin consultar SSO ni tokens. En modo "enterprise", `app.enterprise` puede registrar un
resolutor autenticado mediante `set_workspace_context_provider(...)` sin acoplar
los módulos Community a código Enterprise.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from .config import DEFAULT_USER_ID, DEFAULT_WORKSPACE_ID


@dataclass(frozen=True)
class WorkspaceContext:
    workspace_id: str = DEFAULT_WORKSPACE_ID
    user_id: str = DEFAULT_USER_ID
    role: str | None = None


@runtime_checkable
class WorkspaceContextProvider(Protocol):
    def resolve(self, request: Any | None = None) -> WorkspaceContext: ...


class CommunityWorkspaceContextProvider:
    """Proveedor por defecto para edición Community: siempre local ('default')."""

    def resolve(self, request: Any | None = None) -> WorkspaceContext:  # noqa: ARG002
        return WorkspaceContext(workspace_id=DEFAULT_WORKSPACE_ID, user_id=DEFAULT_USER_ID, role=None)


_default_provider: WorkspaceContextProvider = CommunityWorkspaceContextProvider()
_active_provider: WorkspaceContextProvider = _default_provider


def get_workspace_context_provider() -> WorkspaceContextProvider:
    return _active_provider


def set_workspace_context_provider(provider: WorkspaceContextProvider) -> None:
    global _active_provider
    _active_provider = provider


def reset_workspace_context_provider() -> None:
    global _active_provider
    _active_provider = _default_provider


def current_workspace_context(request: Any | None = None) -> WorkspaceContext:
    return _active_provider.resolve(request)


def current_workspace_id(request: Any | None = None) -> str:
    return _active_provider.resolve(request).workspace_id


def current_user_id(request: Any | None = None) -> str:
    return _active_provider.resolve(request).user_id


__all__ = [
    "WorkspaceContext",
    "WorkspaceContextProvider",
    "CommunityWorkspaceContextProvider",
    "get_workspace_context_provider",
    "set_workspace_context_provider",
    "reset_workspace_context_provider",
    "current_workspace_context",
    "current_workspace_id",
    "current_user_id",
]
