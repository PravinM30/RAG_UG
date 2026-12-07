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
