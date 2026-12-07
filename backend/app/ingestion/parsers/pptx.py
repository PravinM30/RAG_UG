from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from app.models import Element


def parse_pptx(path: Path, asset_dir: Path, url_prefix: str) -> list[Element]:
    prs = Presentation(str(path))
    elements: list[Element] = []
    for sno, slide in enumerate(prs.slides, start=1):
        title = slide.shapes.title.text.strip() if slide.shapes.title is not None else None
        for i, shape in enumerate(slide.shapes):
            if shape.has_text_frame and shape.text_frame.text.strip():
                elements.append(Element("text", sno, shape.text_frame.text.strip(), heading=title))
            elif shape.has_table:
                rows = [[c.text.strip() for c in r.cells] for r in shape.table.rows]
                md = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * len(rows[0])]
                md += ["| " + " | ".join(r) + " |" for r in rows[1:]]
                elements.append(Element("table", sno, "\n".join(md), heading=title))
            elif shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                img = shape.image
                if len(img.blob) < 4_000:
                    continue
                name = f"s{sno}_{i}.{img.ext}"
                (asset_dir / name).write_bytes(img.blob)
                elements.append(Element("image", sno, "", asset_path=str(asset_dir / name), heading=title,
                                        meta={"asset_url": f"{url_prefix}/{name}"}))
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
            elements.append(Element("text", sno, "Speaker notes: " + slide.notes_slide.notes_text_frame.text.strip(),
                                    heading=title))
    return elements
