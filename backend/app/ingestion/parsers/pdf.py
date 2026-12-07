"""PDF parsing with PyMuPDF: text blocks, tables (as markdown) and embedded images.

Scanned pages (little or no text layer) are rendered to a PNG and handed to the
captioner, which transcribes them, so image-only PDFs still become searchable.
"""
import hashlib
from pathlib import Path

import pymupdf

from app.config import get_settings
from app.models import Element

SCANNED_PAGE_MIN_CHARS = 40


def _inside(rect: pymupdf.Rect, boxes: list[pymupdf.Rect]) -> bool:
    return any(rect.intersects(b) and (rect & b).get_area() > 0.5 * rect.get_area() for b in boxes)


def _heading_size(doc: pymupdf.Document) -> float:
    """Estimate body font size; anything clearly larger is treated as a heading."""
    sizes: dict[float, int] = {}
    for page in doc.pages(0, min(5, doc.page_count)):
        for b in page.get_text("dict")["blocks"]:
            for line in b.get("lines", []):
                for span in line["spans"]:
                    s = round(span["size"], 1)
                    sizes[s] = sizes.get(s, 0) + len(span["text"])
    body = max(sizes, key=sizes.get) if sizes else 11.0
    return body * 1.2


def parse_pdf(path: Path, asset_dir: Path, url_prefix: str) -> list[Element]:
    settings = get_settings()
    doc = pymupdf.open(path)
    heading_min = _heading_size(doc)
    elements: list[Element] = []
    seen_images: set[str] = set()
    heading: str | None = None

    for page in doc:
        pno = page.number + 1
        page_items: list[tuple[float, Element]] = []   # (y position, element) for reading order

        # Tables
        table_boxes: list[pymupdf.Rect] = []
        try:
            tables = page.find_tables().tables
        except Exception:
            tables = []
        for t in tables:
            md = t.to_markdown().strip()
            if md and t.row_count >= 2:
                rect = pymupdf.Rect(t.bbox)
                table_boxes.append(rect)
                page_items.append((rect.y0, Element("table", pno, md, meta={"rows": t.row_count, "cols": t.col_count})))

        # Text blocks (skip text that sits inside a table)
        page_text_len = 0
        for b in page.get_text("dict", sort=True)["blocks"]:
            if b["type"] != 0:
                continue
            rect = pymupdf.Rect(b["bbox"])
            if _inside(rect, table_boxes):
                continue
            spans = [s for line in b["lines"] for s in line["spans"]]
            text = " ".join(" ".join(s["text"] for s in line["spans"]) for line in b["lines"]).strip()
            if not text:
                continue
            page_text_len += len(text)
            max_size = max(s["size"] for s in spans)
            is_heading = max_size >= heading_min and len(text) < 150
            page_items.append((rect.y0, Element("text", pno, text, meta={"is_heading": is_heading})))

        # Embedded images
        for img in page.get_images(full=True):
            xref = img[0]
            try:
                info = doc.extract_image(xref)
            except Exception:
                continue
            data, w, h = info["image"], info["width"], info["height"]
            if w < settings.min_image_px or h < settings.min_image_px or len(data) < settings.min_image_bytes:
                continue
            digest = hashlib.sha1(data).hexdigest()[:16]
            if digest in seen_images:          # logos repeated on every page
                continue
            seen_images.add(digest)
            ext = info["ext"] if info["ext"] in ("png", "jpeg", "jpg", "webp", "gif") else None
            if ext is None:                    # normalise odd formats (jbig2, jpx, ...) to PNG
                pix = pymupdf.Pixmap(doc, xref)
                if pix.n - pix.alpha >= 4:
                    pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                data, ext = pix.tobytes("png"), "png"
            name = f"p{pno}_{digest}.{ext}"
            (asset_dir / name).write_bytes(data)
            rects = page.get_image_rects(xref)
            y = rects[0].y0 if rects else page.rect.height
            page_items.append((y, Element("image", pno, "", asset_path=str(asset_dir / name),
                                          meta={"asset_url": f"{url_prefix}/{name}", "width": w, "height": h})))

        # Scanned page: no usable text layer -> render whole page for the vision model
        if page_text_len < SCANNED_PAGE_MIN_CHARS and not tables:
            name = f"page{pno}.png"
            page.get_pixmap(dpi=150).save(asset_dir / name)
            page_items = [(0, Element("image", pno, "", asset_path=str(asset_dir / name),
                                      meta={"asset_url": f"{url_prefix}/{name}", "scanned_page": True}))]

        page_items.sort(key=lambda it: it[0])
        for _, el in page_items:
            if el.type == "text" and el.meta.get("is_heading"):
                heading = el.content
            el.heading = heading
            elements.append(el)

    doc.close()
    return elements
