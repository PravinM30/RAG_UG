from pathlib import Path

import docx
from docx.document import Document as _Doc
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.models import Element


def _table_md(table: Table) -> str:
    rows = [[c.text.strip().replace("|", "\\|") for c in r.cells] for r in table.rows]
    if not rows:
        return ""
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * len(rows[0])]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(out)


def parse_docx(path: Path, asset_dir: Path, url_prefix: str) -> list[Element]:
    d: _Doc = docx.Document(str(path))
    elements: list[Element] = []
    heading = None
    for block in d.element.body.iterchildren():
        tag = block.tag.split("}")[-1]
        if tag == "p":
            p = Paragraph(block, d)
            text = p.text.strip()
            if not text:
                continue
            if p.style is not None and p.style.name.lower().startswith(("heading", "title")):
                heading = text
            elements.append(Element("text", 1, text, heading=heading))
        elif tag == "tbl":
            md = _table_md(Table(block, d))
            if md:
                elements.append(Element("table", 1, md, heading=heading))

    for i, rel in enumerate(r for r in d.part.rels.values() if "image" in r.reltype):
        blob = rel.target_part.blob
        if len(blob) < 4_000:
            continue
        ext = Path(rel.target_part.partname).suffix or ".png"
        name = f"img{i}{ext}"
        (asset_dir / name).write_bytes(blob)
        elements.append(Element("image", 1, "", asset_path=str(asset_dir / name),
                                meta={"asset_url": f"{url_prefix}/{name}"}))
    return elements
