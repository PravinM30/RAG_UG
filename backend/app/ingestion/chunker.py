"""Element-aware chunking: text is packed into overlapping windows that never cross
a page or section; tables and images each become their own chunk."""
import uuid

from app.config import get_settings
from app.models import Chunk, Element


def _split_table(md: str, max_chars: int) -> list[str]:
    lines = md.splitlines()
    if len(md) <= max_chars or len(lines) < 4:
        return [md]
    header, rows, parts, cur = lines[:2], lines[2:], [], []
    for row in rows:
        if cur and len("\n".join(header + cur + [row])) > max_chars:
            parts.append("\n".join(header + cur))
            cur = []
        cur.append(row)
    if cur:
        parts.append("\n".join(header + cur))
    return parts


def chunk_elements(doc_id: str, filename: str, elements: list[Element]) -> list[Chunk]:
    s = get_settings()
    chunks: list[Chunk] = []

    def add(type_, page, body, heading, asset_url=None, meta=None):
        prefix = f"[{filename} | p.{page}" + (f" | {heading}" if heading else "") + "]\n"
        chunks.append(Chunk(id=str(uuid.uuid4()), doc_id=doc_id, type=type_, page=page,
                            text=prefix + body, asset_url=asset_url, heading=heading, meta=meta or {}))

    buf: list[str] = []
    buf_page, buf_heading = None, None
    headings_only = False          # buffer holds nothing but a section title

    def take_lead() -> str:
        """If the buffer is only a heading, hand it to the next table/image chunk."""
        nonlocal buf
        if buf and headings_only:
            lead, buf = "\n".join(buf) + "\n", []
            return lead
        flush()
        return ""

    def flush():
        nonlocal buf
        if buf:
            add("text", buf_page, "\n".join(buf), buf_heading)
        buf = []

    for el in elements:
        if el.type == "text":
            if buf and (el.page != buf_page or el.heading != buf_heading):
                flush()
            is_heading = bool(el.meta.get("is_heading"))
            headings_only = is_heading if not buf else (headings_only and is_heading)
            buf_page, buf_heading = el.page, el.heading
            if buf and len("\n".join(buf)) + len(el.content) > s.chunk_chars:
                tail = "\n".join(buf)[-s.chunk_overlap:]
                flush()
                buf = [tail]
            # hard-split very long paragraphs
            text = el.content
            while len(text) > s.chunk_chars:
                buf.append(text[: s.chunk_chars])
                flush()
                text = text[s.chunk_chars - s.chunk_overlap:]
            buf.append(text)
        elif el.type == "table":
            lead = take_lead()
            for part in _split_table(el.content, s.chunk_chars * 2):
                add("table", el.page, lead + "Table:\n" + part, el.heading, meta=el.meta)
        elif el.type == "image":
            lead = take_lead()
            add("image", el.page, lead + "Figure description:\n" + el.content, el.heading,
                asset_url=el.meta.get("asset_url"),
                meta={k: v for k, v in el.meta.items() if k != "asset_url"})
    flush()
    return chunks
