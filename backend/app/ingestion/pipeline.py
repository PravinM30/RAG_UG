import asyncio
import logging
import time
from pathlib import Path

from app.config import get_settings
from app.store import registry
from app.store.embeddings import get_embedder
from app.store.vectorstore import get_store

from .captioner import caption_images
from .chunker import chunk_elements
from .parsers import parse_file

log = logging.getLogger(__name__)


_slots: asyncio.Semaphore | None = None


def _embed_and_store(doc_id, filename, elements):
    chunks = chunk_elements(doc_id, filename, elements)
    vectors = get_embedder().embed([c.text for c in chunks])
    get_store().upsert(chunks, vectors, filename)
    return chunks


async def ingest_document(doc_id: str, path: Path, filename: str) -> None:
    """Heavy CPU steps run in worker threads so chat stays responsive, and at most
    INGEST_CONCURRENCY documents are processed at once to bound memory on small servers."""
    global _slots
    s = get_settings()
    if _slots is None:
        _slots = asyncio.Semaphore(s.ingest_concurrency)
    async with _slots:
        await _ingest(doc_id, path, filename)


async def _ingest(doc_id: str, path: Path, filename: str) -> None:
    s = get_settings()
    t0 = time.time()
    try:
        registry.update(doc_id, status="parsing")
        elements = await asyncio.to_thread(parse_file, path, s.assets_dir / doc_id, f"/assets/{doc_id}")

        n_img = sum(e.type == "image" for e in elements)
        registry.update(doc_id, status="captioning", images=n_img)
        await caption_images(elements)

        registry.update(doc_id, status="embedding")
        chunks = await asyncio.to_thread(_embed_and_store, doc_id, filename, elements)

        pages = max((e.page for e in elements), default=0)
        registry.update(
            doc_id, status="ready", pages=pages, chunks=len(chunks),
            text_chunks=sum(c.type == "text" for c in chunks),
            tables=sum(c.type == "table" for c in chunks),
            images=n_img,
            captions_skipped=sum(e.meta.get("caption_status") in ("skipped", "error") for e in elements),
            seconds=round(time.time() - t0, 1),
        )
    except Exception as exc:
        log.exception("Ingestion failed for %s", filename)
        registry.update(doc_id, status="failed", error=str(exc))
