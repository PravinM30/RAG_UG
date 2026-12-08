def test_pdf_parser_finds_text_table_image(sample_pdf):
    from app.config import get_settings
    from app.ingestion.parsers import parse_file
    els = parse_file(sample_pdf, get_settings().assets_dir / "t", "/assets/t")
    assert {e.type for e in els} == {"text", "table", "image"}
    table = next(e for e in els if e.type == "table")
    assert "Europe" in table.content and "64%" in table.content
    assert "Revenue by region" in table.heading
    assert max(e.page for e in els) == 2


def test_pipeline_ready(ingested):
    assert ingested["status"] == "ready", ingested
    assert ingested["tables"] == 1 and ingested["images"] == 1 and ingested["pages"] == 2


def test_hybrid_search_finds_table(ingested):
    from app.store.vectorstore import get_store
    hits = get_store().search("revenue growth by region Europe", limit=3)
    assert hits[0]["type"] == "table"


def test_keyword_search_exact_term(ingested):
    from app.store.vectorstore import get_store
    hits = get_store().search("Singapore office", limit=1, mode="keyword")
    assert hits and hits[0]["page"] == 2


def test_doc_filter(ingested):
    from app.store.vectorstore import get_store
    assert get_store().search("revenue", doc_ids=["nope"]) == []


def test_deepinfra_captioning(sample_pdf, monkeypatch):
    import asyncio
    from types import SimpleNamespace as NS

    import app.ingestion.captioner as cap
    from app.config import get_settings
    from app.ingestion.parsers import parse_file

    s = get_settings()
    monkeypatch.setattr(s, "caption_images", True)
    monkeypatch.setattr(s, "caption_provider", "deepinfra")
    monkeypatch.setattr(s, "deepinfra_api_key", "test")
    sent = {}

    class FakeOpenAI:
        def __init__(self, **kw):
            async def create(**req):
                sent.update(req)
                return NS(choices=[NS(message=NS(content="Bar chart: quarterly revenue 12, 18, 25, 31 (USD M)."))])
            self.chat = NS(completions=NS(create=create))

    monkeypatch.setattr(cap.openai, "AsyncOpenAI", FakeOpenAI)
    els = parse_file(sample_pdf, s.assets_dir / "cap", "/assets/cap")
    asyncio.run(cap.caption_images(els))
    img = next(e for e in els if e.type == "image")
    assert img.meta["caption_status"] == "ok" and "quarterly revenue" in img.content
    assert sent["model"] == s.deepinfra_vision_model
    part = sent["messages"][0]["content"][0]
    assert part["type"] == "image_url" and part["image_url"]["url"].startswith("data:image/")
