"""Motor extensible de extracción políglota (Tree-sitter + Specs estándar + Manifiestos)."""
from __future__ import annotations

from pathlib import Path

from .base import BaseExtractor, BoundaryArtifact, TreeSitterEngine
from .spec_extractors import (
    ManifestExtractor,
    SpecExtractor,
    extract_asyncapi_artifacts,
    extract_openapi_artifacts,
    extract_protobuf_artifacts,
)
from .treesitter_extractors import TreeSitterPolyglotExtractor


class PolyglotExtractorEngine:
    """Orquesta todos los extractores registrados sobre un repositorio."""

    def __init__(self, extractors: list[BaseExtractor] | None = None) -> None:
        self.extractors: list[BaseExtractor] = extractors or [
            SpecExtractor(),
            ManifestExtractor(),
            TreeSitterPolyglotExtractor(),
        ]

    def register(self, extractor: BaseExtractor) -> None:
        self.extractors.append(extractor)

    def extract_repo(self, repo_path: Path) -> list[BoundaryArtifact]:
        artifacts: list[BoundaryArtifact] = []
        for ext in self.extractors:
            artifacts.extend(ext.extract(repo_path))
        return artifacts


default_engine = PolyglotExtractorEngine()

__all__ = [
    "BaseExtractor",
    "BoundaryArtifact",
    "ManifestExtractor",
    "PolyglotExtractorEngine",
    "SpecExtractor",
    "TreeSitterEngine",
    "TreeSitterPolyglotExtractor",
    "default_engine",
    "extract_asyncapi_artifacts",
    "extract_openapi_artifacts",
    "extract_protobuf_artifacts",
]
