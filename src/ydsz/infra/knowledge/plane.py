"""Choose knowledge file and vector storage from the control-plane driver."""

from __future__ import annotations

from typing import Any

from ydsz.infra.knowledge.index import KnowledgeIndex


def postgres_database(source: Any) -> None:
    """Return ``None`` until the PostgreSQL control-plane storage port lands.

    Knowledge files and indexes stay in the local data directory for now.
    """
    _ = source
    return None


def open_knowledge_index(services: Any, kb_id: str) -> KnowledgeIndex:
    """Return the per-knowledge-base SQLite sidecar index."""
    _ = services
    return KnowledgeIndex(kb_id)
