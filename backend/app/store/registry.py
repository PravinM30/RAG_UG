"""Tiny JSON-file registry of uploaded documents and their ingestion status."""
import json
import threading
from datetime import datetime, timezone

from app.config import get_settings

_lock = threading.Lock()


def _path(doc_id: str):
    return get_settings().docs_dir / f"{doc_id}.json"


def create(doc_id: str, filename: str, size: int, session: str = "public") -> dict:
    rec = {"id": doc_id, "filename": filename, "size": size, "status": "queued", "session": session,
           "created_at": datetime.now(timezone.utc).isoformat()}
    _path(doc_id).write_text(json.dumps(rec))
    return rec


def get(doc_id: str) -> dict | None:
    p = _path(doc_id)
    return json.loads(p.read_text()) if p.exists() else None


def update(doc_id: str, **fields) -> dict:
    with _lock:
        rec = get(doc_id) or {"id": doc_id}
        rec.update(fields)
        _path(doc_id).write_text(json.dumps(rec))
        return rec


def list_all() -> list[dict]:
    recs = [json.loads(p.read_text()) for p in get_settings().docs_dir.glob("*.json")]
    return sorted(recs, key=lambda r: r.get("created_at", ""), reverse=True)


def delete(doc_id: str) -> None:
    _path(doc_id).unlink(missing_ok=True)
