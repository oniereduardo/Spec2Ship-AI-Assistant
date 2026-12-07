# Copyright (c) 2026 Onier Eduardo Dip Fajardo. All rights reserved. Commercial Enterprise License required.
"""Federación Enterprise: Gate Apache AGE + pgvector y consultas acotadas."""
from .extensions_gate import (
    BoundedGraphQuery,
    EMBEDDING_PROFILES,
    PLATFORM_MATRIX,
    evaluate_extensions_gate,
    router,
    run_bounded_query,
)

__all__ = [
    "BoundedGraphQuery",
    "EMBEDDING_PROFILES",
    "PLATFORM_MATRIX",
    "evaluate_extensions_gate",
    "router",
    "run_bounded_query",
]
