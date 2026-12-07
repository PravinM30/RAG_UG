import logging
import shutil
import uuid
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.chat import ChatRequest, stream_answer
from app.config import get_settings
from app.ingestion.parsers import SUPPORTED_EXTENSIONS
from app.ingestion.pipeline import ingest_document
from app.store import registry
from app.store.vectorstore import get_store

logging.basicConfig(level=logging.INFO)
settings = get_settings()

app = FastAPI(title="Multimodal RAG API", version="0.2.0")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins.split(","),
                   allow_methods=["*"], allow_headers=["*"])
app.mount("/assets", StaticFiles(directory=settings.assets_dir), name="assets")


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/formats")
def formats():
    return {"extensions": SUPPORTED_EXTENSIONS, "max_upload_mb": settings.max_upload_mb}


@app.post("/api/documents", status_code=202)
async def upload(background: BackgroundTasks, files: list[UploadFile] = File(...)):
    created = []
    for f in files:
        ext = Path(f.filename or "").suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            raise HTTPException(415, f"{f.filename}: unsupported type. Supported: {', '.join(SUPPORTED_EXTENSIONS)}")
        doc_id = uuid.uuid4().hex[:12]
        dest = settings.uploads_dir / f"{doc_id}{ext}"
        with dest.open("wb") as out:
            shutil.copyfileobj(f.file, out)
        size = dest.stat().st_size
        if size > settings.max_upload_mb * 1024 * 1024:
            dest.unlink()
            raise HTTPException(413, f"{f.filename}: larger than {settings.max_upload_mb} MB")
        created.append(registry.create(doc_id, f.filename, size))
        background.add_task(ingest_document, doc_id, dest, f.filename)
    return {"documents": created}


@app.get("/api/documents")
def list_documents():
    return {"documents": registry.list_all()}


@app.get("/api/documents/{doc_id}")
def get_document(doc_id: str):
    rec = registry.get(doc_id)
    if not rec:
        raise HTTPException(404, "Document not found")
    return rec


@app.get("/api/documents/{doc_id}/chunks")
def get_chunks(doc_id: str, type: str | None = Query(None, pattern="^(text|table|image)$")):
    if not registry.get(doc_id):
        raise HTTPException(404, "Document not found")
    return {"chunks": get_store().chunks_for(doc_id, type)}


@app.delete("/api/documents/{doc_id}", status_code=204)
def delete_document(doc_id: str):
    get_store().delete_doc(doc_id)
    shutil.rmtree(settings.assets_dir / doc_id, ignore_errors=True)
    for p in settings.uploads_dir.glob(f"{doc_id}.*"):
        p.unlink()
    registry.delete(doc_id)


@app.get("/api/search")
def search(q: str, k: int = 8, doc_id: list[str] | None = Query(None),
           mode: str = Query("hybrid", pattern="^(hybrid|dense|keyword)$")):
    """Raw retrieval, handy for debugging and for showing hybrid vs dense in a demo."""
    return {"results": get_store().search(q, limit=k, doc_ids=doc_id, mode=mode)}


@app.post("/api/chat")
async def chat(req: ChatRequest):
    """Server-sent events: `sources`, then `text` / `citation` deltas, then `done` (or `error`)."""
    return StreamingResponse(stream_answer(req), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
