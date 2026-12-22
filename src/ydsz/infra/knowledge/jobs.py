"""In-process document indexing jobs."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from contextlib import suppress
from typing import Any, NamedTuple
from weakref import WeakValueDictionary

from ydsz.infra.knowledge.blobs import KnowledgeBlobs
from ydsz.infra.knowledge.chunk import units
from ydsz.infra.knowledge.embed import embed_knowledge_texts
from ydsz.infra.knowledge.gate import assert_knowledge_usable
from ydsz.infra.knowledge.graph import enqueue_document_graph, mark_document_reindexed
from ydsz.infra.knowledge.ocr import optional_ocr_extractor
from ydsz.infra.knowledge.params import resolve_kb_config
from ydsz.infra.knowledge.parse import parse_document
from ydsz.infra.knowledge.plane import open_knowledge_index
from ydsz.infra.knowledge.segments import group_metadata
from ydsz.infra.metrics import METRICS

logger = logging.getLogger(__name__)

# Parsing/OCR also consumes memory; index_concurrency defaults to 2
# (configurable via config.json: knowledge.index_concurrency).
_index_semaphore: asyncio.Semaphore | None = None
_index_concurrency: int = 0
_document_locks: WeakValueDictionary[tuple[asyncio.AbstractEventLoop, str, str], asyncio.Lock] = (
    WeakValueDictionary()
)


def reset_index_semaphore_for_tests() -> None:
    """Drop the cached semaphore so tests can change the concurrency."""
    global _index_semaphore, _index_concurrency
    _index_semaphore = None
    _index_concurrency = 0
    _document_locks.clear()


def reset_index_slots_for_tests() -> None:
    """Alias kept for tests ported from the upstream knowledge module."""
    reset_index_semaphore_for_tests()


def _get_index_semaphore(concurrency: int) -> asyncio.Semaphore:
    global _index_semaphore, _index_concurrency
    if _index_semaphore is None or _index_concurrency != concurrency:
        _index_semaphore = asyncio.Semaphore(max(1, concurrency))
        _index_concurrency = concurrency
    return _index_semaphore


def web_index_hash(services: Any, text: str, kb_config: Any = None) -> str:
    """A web snapshot can skip indexing only under the same embedding and chunk settings."""
    get = services.settings_repo.get
    resolved = resolve_kb_config(get, kb_config)
    recipe = (
        get("knowledge_embedding_backend"),
        get("knowledge_embedding_provider_id"),
        get("knowledge_embedding_model"),
        resolved.chunk_size,
        resolved.chunk_overlap,
    )
    digest = hashlib.sha256(json.dumps(recipe).encode())
    digest.update(text.encode())
    return digest.hexdigest()


class PreparedIndex(NamedTuple):
    """A fully embedded snapshot, ready for atomic publication."""

    chunks: list[str]
    embeddings: list[list[float]]
    metadata: list[dict[str, object]]

    @classmethod
    def from_text(cls, services: Any, text: str, kb_config: Any = None) -> PreparedIndex:
        resolved = resolve_kb_config(services.settings_repo.get, kb_config)
        parts = units(text, size=resolved.chunk_size, overlap=resolved.chunk_overlap)
        if not parts:
            raise ValueError("knowledge document has no extractable text")
        model = (services.settings_repo.get("knowledge_embedding_model") or "").strip()
        chunks = [part.text for part in parts]
        inputs = [part.embedding_text for part in parts]
        unique = list(dict.fromkeys(inputs))
        vectors = dict(zip(unique, embed_knowledge_texts(services, unique), strict=True))
        embeddings = [vectors[value] for value in inputs]
        metadata = group_metadata(text, parts, embeddings, model)
        return cls(chunks, embeddings, metadata)


def process_document(services: Any, kb_id: str, doc_id: str) -> None:
    """Synchronously parse, embed, and atomically replace one document's chunks."""
    repo = services.knowledge_repo
    assert_knowledge_usable(services.settings_repo.get, getattr(services, "provider_repo", None))
    document = repo.get_document(doc_id)
    base = repo.get_base(kb_id)
    if document is None or base is None:
        raise LookupError("knowledge document or base not found")
    if document.kb_id != kb_id or document.is_dir:
        return
    repo.update_document(doc_id, status="processing", error_message="")
    try:
        kb_config = getattr(base, "config_json", None)
        resolved = resolve_kb_config(services.settings_repo.get, kb_config)
        path = KnowledgeBlobs.from_services(services).ensure_local(kb_id, doc_id, document.filename)
        text = parse_document(
            path,
            ocr=optional_ocr_extractor(services),
            pdf_parse_mode=resolved.pdf_parse_mode,
        )
        fingerprint = web_index_hash(services, text, kb_config) if document.source_url else None
        prepared = PreparedIndex.from_text(services, text, kb_config)
        open_knowledge_index(services, kb_id).replace_doc_chunks(
            doc_id,
            prepared.chunks,
            prepared.embeddings,
            metadata=prepared.metadata,
        )
        dimension = len(prepared.embeddings[0]) if prepared.embeddings else 0
        repo.update_document(
            doc_id,
            status="ready",
            error_message="",
            chunk_count=len(prepared.chunks),
            content_hash=fingerprint,
        )
        if dimension and base.embedding_dim != dimension:
            repo.update_base(kb_id, embedding_dim=dimension)
        METRICS.inc("knowledge_docs_indexed_total")
    except Exception as exc:
        repo.update_document(doc_id, status="failed", error_message=str(exc), chunk_count=0)
        METRICS.inc("knowledge_index_errors_total")
        raise


def enqueue_index_document(services: Any, kb_id: str, doc_id: str) -> asyncio.Task[None]:
    """Schedule CPU- and I/O-bound indexing outside the event loop."""
    loop = asyncio.get_running_loop()
    config = getattr(services, "config", None)
    concurrency = 2
    timeout = 300
    if config is not None:
        knowledge_cfg = getattr(config, "knowledge", None)
        if knowledge_cfg is not None:
            concurrency = getattr(knowledge_cfg, "index_concurrency", concurrency)
            timeout = getattr(knowledge_cfg, "index_timeout_seconds", timeout)
    sem = _get_index_semaphore(concurrency)

    async def _run() -> None:
        lock = _document_locks.setdefault((loop, kb_id, doc_id), asyncio.Lock())
        async with lock, sem:
            try:
                await asyncio.wait_for(
                    loop.run_in_executor(None, process_document, services, kb_id, doc_id),
                    timeout=timeout,
                )
            except TimeoutError:
                logger.error(
                    "knowledge index timeout doc=%s kb=%s limit=%ss",
                    doc_id,
                    kb_id,
                    timeout,
                )
                with suppress(Exception):
                    services.knowledge_repo.update_document(
                        doc_id,
                        status="failed",
                        error_message=f"index timed out after {timeout}s",
                        chunk_count=0,
                    )
        await refresh_document_graph(services, kb_id, doc_id)

    return asyncio.create_task(_run())


async def refresh_document_graph(services: Any, kb_id: str, doc_id: str) -> None:
    loop = asyncio.get_running_loop()
    # The document is searchable now; its graph is refreshed outside the index slot.
    try:
        stale = await loop.run_in_executor(None, mark_document_reindexed, services, kb_id, doc_id)
    except Exception:
        logger.warning("knowledge graph refresh skipped for %s", doc_id, exc_info=True)
        return
    if stale:
        await enqueue_document_graph(services, kb_id, doc_id)


def reindex_all_documents(services: Any, embedding_model: str) -> None:
    """Reset every index to use ``embedding_model`` and schedule fresh work."""
    documents = services.knowledge_repo.reindex_all_documents(embedding_model)
    for document in documents:
        enqueue_index_document(services, document.kb_id, document.id)


def resume_pending_index_jobs(services: Any) -> None:
    """Resume pending work and jobs interrupted by a prior process shutdown."""
    documents = services.knowledge_repo.resume_pending_documents()
    for document in documents:
        enqueue_index_document(services, document.kb_id, document.id)
