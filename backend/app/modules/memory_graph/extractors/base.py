"""Base DTOs, interfaz extensible de extractores y motor Tree-sitter políglota."""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

log = logging.getLogger(__name__)

SKIP_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "dist",
    "build",
    "target",
    ".dart_tool",
    ".widget_preview",
    ".fvm",
    ".symlinks",
    ".pub-cache",
    ".gradle",
    ".idea",
    ".vscode",
    "ephemeral",
    "ios",
    "android",
    "macos",
    "windows",
    "linux",
    "web",
    "__pycache__",
    ".pytest_cache",
    "tests",
    "test",
    "__tests__",
    "fixtures",
}


def should_skip_path(path: Path, root: Path | None = None) -> bool:
    rel_parts: tuple[str, ...]
    if root is not None:
        try:
            rel_parts = path.relative_to(root).parts
        except ValueError:
            rel_parts = path.parts
        # Omite cualquier carpeta oculta interna del repositorio (.widget_preview, .fvm, etc.)
        if any(part.startswith(".") and part not in (".", "..") for part in rel_parts[:-1]):
            return True
    else:
        rel_parts = path.parts
    if any(part in SKIP_DIRS for part in rel_parts):
        return True
    name_l = path.name.lower()
    if name_l.startswith("test_") or ".test." in name_l or ".spec." in name_l or name_l.endswith("_test.dart") or name_l.endswith("_test.go"):
        return True
    return False


class BoundaryArtifact(BaseModel):
    """Artefacto de frontera normalizado y agnóstico al lenguaje."""

    canonical_key: str = ""
    artifact_kind: Literal["rest", "grpc", "graphql", "event", "package", "schema"] = "rest"
    node_kind: Literal["contract", "event", "package", "capability", "business_rule"] = "contract"
    direction: Literal["exposes", "consumes"] = "exposes"
    edge_type: Literal["EXPOSES", "CONSUMES"] = "EXPOSES"
    label: str
    description: str = ""
    protocol: str = ""
    method: str = ""
    path: str = ""
    topic: str = ""
    package_ecosystem: str = ""
    package_name: str = ""
    version: str = ""
    language: str = ""
    source_file: str = ""
    json_schema: dict[str, Any] = Field(default_factory=dict)
    examples: list[dict[str, Any]] = Field(default_factory=list)
    errors: list[dict[str, Any]] = Field(default_factory=list)
    business_rules: list[str] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)


class BaseExtractor(ABC):
    """Contrato base para cualquier extractor políglota (AST, spec o manifiesto)."""

    name: str = "base"

    @abstractmethod
    def extract(self, repo_path: Path) -> list[BoundaryArtifact]:
        """Extrae artefactos de frontera desde el repositorio indicado."""


class TreeSitterEngine:
    """Wrapper perezoso sobre tree-sitter + tree-sitter-language-pack con fallback seguro."""

    _parsers: dict[str, Any] = {}
    _unavailable: set[str] = set()

    @classmethod
    def get_parser(cls, lang_name: str) -> Any | None:
        if lang_name in cls._parsers:
            return cls._parsers[lang_name]
        if lang_name in cls._unavailable:
            return None
        try:
            import tree_sitter
            import tree_sitter_language_pack as tslp

            language = tslp.get_language(lang_name)
            parser = tree_sitter.Parser(language)
            cls._parsers[lang_name] = parser
            return parser
        except Exception as exc:  # noqa: BLE001
            log.debug("Tree-sitter grammar '%s' no disponible: %s", lang_name, exc)
            cls._unavailable.add(lang_name)
            return None

    @classmethod
    def parse(cls, lang_name: str, source_bytes: bytes) -> Any | None:
        parser = cls.get_parser(lang_name)
        if parser is None:
            return None
        try:
            return parser.parse(source_bytes)
        except Exception:  # noqa: BLE001
            return None

    @classmethod
    def is_available(cls, lang_name: str) -> bool:
        return cls.get_parser(lang_name) is not None
