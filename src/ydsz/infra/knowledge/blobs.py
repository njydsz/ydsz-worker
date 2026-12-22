"""Knowledge-base original files stored in the local data directory."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ydsz.infra.knowledge.files import (
    delete_document_file,
    delete_knowledge_base_files,
    document_path,
    write_document,
)


class KnowledgeBlobs:
    """Read and write one document's original bytes."""

    @classmethod
    def from_services(cls, services: Any) -> KnowledgeBlobs:
        _ = services
        return cls()

    def write(self, kb_id: str, doc_id: str, filename: str, content: bytes) -> Path:
        return write_document(kb_id, doc_id, filename, content)

    def ensure_local(self, kb_id: str, doc_id: str, filename: str) -> Path:
        """Return a local path whose bytes match the stored original."""
        return document_path(kb_id, doc_id, filename)

    def exists(self, kb_id: str, doc_id: str, filename: str) -> bool:
        return document_path(kb_id, doc_id, filename).is_file()

    def read_bytes(self, kb_id: str, doc_id: str, filename: str) -> bytes:
        return document_path(kb_id, doc_id, filename).read_bytes()

    def delete(self, kb_id: str, doc_id: str, filename: str) -> None:
        delete_document_file(kb_id, doc_id, filename)

    def delete_base(self, kb_id: str) -> None:
        delete_knowledge_base_files(kb_id)
