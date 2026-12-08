import logging
import shutil
import uuid
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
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

app = FastAPI(title="Multimodal RAG API", version="0.3.0")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins.split(","),
                   allow_methods=["*"], allow_headers=["*"])
app.mount("/assets", StaticFiles(directory=settings.assets_dir), name="assets")


def session(
    x_session_id: str = Header("public", pattern=r"^[A-Za-z0-9-]{6,64}$"),
    x_access_code: str | None = Header(None),
) -> str:
    """Every browser sends its own random session id, so testers only ever see their own
    documents. If ACCESS_CODE is set, callers must also send it (protects your API spend)."""
    if settings.access_code and x_access_code != settings.access_code:
        raise HTTPException(401, "Access code required")
    return x_session_id


def owned(doc_id: str, sid: str) -> dict:
    rec = registry.get(doc_id)
    if not rec or rec.get("session", "public") != sid:
        raise HTTPException(404, "Document not found")
    return rec


def session_doc_ids(sid: str, requested: list[str] | None = None) -> list[str]:
    mine = [r["id"] for r in registry.list_all() if r.get("session", "public") == sid and r["status"] == "ready"]
    return [d for d in requested if d in mine] if requested else mine


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/config")
def public_config():
    return {
        "extensions": SUPPORTED_EXTENSIONS,
        "max_upload_mb": settings.max_upload_mb,
        "max_docs_per_session": settings.max_docs_per_session,
        "access_code_required": bool(settings.access_code),
        "default_provider": settings.llm_provider,
        # only offer Claude in the UI when a key is configured
        "providers": {"deepinfra": settings.deepinfra_model,
                      **({"claude": settings.claude_model} if settings.anthropic_api_key else {})},
    }


@app.post("/api/documents", status_code=202)
async def upload(background: BackgroundTasks, files: list[UploadFile] = File(...), sid: str = Depends(session)):
    existing = sum(r.get("session", "public") == sid for r in registry.list_all())
    if existing + len(files) > settings.max_docs_per_session:
        raise HTTPException(429, f"Limit of {settings.max_docs_per_session} documents per session. Delete one first.")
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
        created.append(registry.create(doc_id, f.filename, size, session=sid))
        background.add_task(ingest_document, doc_id, dest, f.filename)
    return {"documents": created}


@app.get("/api/documents")
def list_documents(sid: str = Depends(session)):
    return {"documents": [r for r in registry.list_all() if r.get("session", "public") == sid]}


@app.get("/api/documents/{doc_id}")
def get_document(doc_id: str, sid: str = Depends(session)):
    return owned(doc_id, sid)


@app.get("/api/documents/{doc_id}/chunks")
def get_chunks(doc_id: str, type: str | None = Query(None, pattern="^(text|table|image)$"),
               sid: str = Depends(session)):
    owned(doc_id, sid)
    return {"chunks": get_store().chunks_for(doc_id, type)}


@app.delete("/api/documents/{doc_id}", status_code=204)
def delete_document(doc_id: str, sid: str = Depends(session)):
    owned(doc_id, sid)
    get_store().delete_doc(doc_id)
    shutil.rmtree(settings.assets_dir / doc_id, ignore_errors=True)
    for p in settings.uploads_dir.glob(f"{doc_id}.*"):
        p.unlink()
    registry.delete(doc_id)


@app.get("/api/search")
def search(q: str, k: int = 8, doc_id: list[str] | None = Query(None),
           mode: str = Query("hybrid", pattern="^(hybrid|dense|keyword)$"), sid: str = Depends(session)):
    """Raw retrieval, handy for debugging and for showing hybrid vs dense in a demo."""
    ids = session_doc_ids(sid, doc_id)
    return {"results": get_store().search(q, limit=k, doc_ids=ids, mode=mode) if ids else []}


@app.post("/api/chat")
async def chat(req: ChatRequest, sid: str = Depends(session)):
    """Server-sent events: `sources`, then `text` / `citation` deltas, then `done` (or `error`)."""
    req.doc_ids = session_doc_ids(sid, req.doc_ids)
    return StreamingResponse(stream_answer(req), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
