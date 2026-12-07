from fastapi.testclient import TestClient


def test_sessions_are_isolated(ingested, sample_pdf):
    from app.main import app
    c = TestClient(app)
    alice = {"X-Session-Id": "alice-123456"}
    with open(sample_pdf, "rb") as f:
        r = c.post("/api/documents", files=[("files", ("a.pdf", f, "application/pdf"))], headers=alice)
    assert r.status_code == 202
    doc = r.json()["documents"][0]["id"]
    assert c.get(f"/api/documents/{doc}", headers=alice).json()["status"] == "ready"

    bob = {"X-Session-Id": "bob-1234567"}
    assert c.get("/api/documents", headers=bob).json()["documents"] == []
    assert c.get(f"/api/documents/{doc}", headers=bob).status_code == 404
    assert c.delete(f"/api/documents/{doc}", headers=bob).status_code == 404
    assert c.get("/api/search", params={"q": "Europe"}, headers=bob).json()["results"] == []
    hits = c.get("/api/search", params={"q": "Europe"}, headers=alice).json()["results"]
    assert hits and {h["doc_id"] for h in hits} == {doc}


def test_access_code(ingested, monkeypatch):
    from app.main import app, settings
    monkeypatch.setattr(settings, "access_code", "letmein")
    c = TestClient(app)
    assert c.get("/api/documents").status_code == 401
    assert c.get("/api/documents", headers={"X-Access-Code": "letmein"}).status_code == 200
    assert c.get("/api/config").json()["access_code_required"] is True
