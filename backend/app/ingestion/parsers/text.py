from pathlib import Path

from app.models import Element


def parse_text(path: Path, asset_dir: Path, url_prefix: str) -> list[Element]:
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() == ".csv":
        return [Element("table", 1, text)]
    elements, heading = [], None
    for para in text.split("\n\n"):
        para = para.strip()
        if not para:
            continue
        if para.startswith("#"):
            heading = para.lstrip("# ").splitlines()[0]
        elements.append(Element("text", 1, para, heading=heading))
    return elements
