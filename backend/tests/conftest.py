import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class HashEmbedder:
    """Offline stand-in for FastEmbed: bag-of-words hashed into 256 dims."""
    dim = 256

    def _vec(self, text):
        v = [0.0] * self.dim
        for w in re.findall(r"[a-z0-9%$]+", text.lower()):
            v[hash(w) % self.dim] += 1.0
        n = sum(x * x for x in v) ** 0.5 or 1.0
        return [x / n for x in v]

    def embed(self, texts):
        return [self._vec(t) for t in texts]

    def embed_query(self, text):
        return self._vec(text)


@pytest.fixture(scope="session")
def sample_pdf(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("rag")
    os.environ.update(DATA_DIR=str(tmp / "data"), CAPTION_IMAGES="false", ANTHROPIC_API_KEY="test")
    from scripts.make_sample_pdf import main as make_pdf
    pdf = tmp / "sample.pdf"
    make_pdf(str(pdf))
    if os.environ.get("REAL_EMBEDDINGS") != "1":   # default: no model download needed
        import app.ingestion.pipeline as pl
        import app.store.vectorstore as vs
        from app.store import embeddings
        fake = HashEmbedder()
        embeddings.get_embedder = vs.get_embedder = pl.get_embedder = lambda: fake
    return pdf


@pytest.fixture(scope="session")
def ingested(sample_pdf):
    import asyncio

    from app.ingestion.pipeline import ingest_document
    from app.store import registry
    registry.create("doc1", "sample.pdf", sample_pdf.stat().st_size)
    asyncio.run(ingest_document("doc1", sample_pdf, "sample.pdf"))
    return registry.get("doc1")
