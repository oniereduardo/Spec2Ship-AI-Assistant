"""Registro central de edición (Community vs Enterprise) y capacidades (feature flags).

Controlado por la variable de entorno `ORCH_EDITION` ("community" por defecto | "enterprise").
En modo "community" todas las capacidades empresariales devuelven False.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from . import config

EditionName = Literal["community", "enterprise"]


@dataclass(frozen=True)
class EditionCapabilities:
    edition: EditionName = "community"

    def is_enterprise(self) -> bool:
        return self.edition == "enterprise"

    def supports_multi_workspace(self) -> bool:
        return self.edition == "enterprise"

    def supports_remote_mcp(self) -> bool:
        return self.edition == "enterprise"

    def supports_sso(self) -> bool:
        return self.edition == "enterprise"

    def supports_webhooks(self) -> bool:
        return self.edition == "enterprise"

    def as_dict(self) -> dict[str, bool]:
        return {
            "enterprise": self.is_enterprise(),
            "multi_workspace": self.supports_multi_workspace(),
            "remote_mcp": self.supports_remote_mcp(),
            "sso": self.supports_sso(),
            "webhooks": self.supports_webhooks(),
        }


def get_edition() -> EditionName:
    return config.edition()


def capabilities() -> EditionCapabilities:
    return EditionCapabilities(edition=get_edition())


def is_enterprise() -> bool:
    return capabilities().is_enterprise()


def supports_multi_workspace() -> bool:
    return capabilities().supports_multi_workspace()


def supports_remote_mcp() -> bool:
    return capabilities().supports_remote_mcp()


def supports_sso() -> bool:
    return capabilities().supports_sso()


def supports_webhooks() -> bool:
    return capabilities().supports_webhooks()


__all__ = [
    "EditionName",
    "EditionCapabilities",
    "get_edition",
    "capabilities",
    "is_enterprise",
    "supports_multi_workspace",
    "supports_remote_mcp",
    "supports_sso",
    "supports_webhooks",
]
