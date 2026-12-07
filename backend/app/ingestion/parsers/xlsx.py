from pathlib import Path

from openpyxl import load_workbook

from app.models import Element

ROWS_PER_TABLE = 50


def parse_xlsx(path: Path, asset_dir: Path, url_prefix: str) -> list[Element]:
    wb = load_workbook(str(path), read_only=True, data_only=True)
    elements: list[Element] = []
    for sno, ws in enumerate(wb.worksheets, start=1):
        rows = [["" if v is None else str(v) for v in r] for r in ws.iter_rows(values_only=True)]
        rows = [r for r in rows if any(c.strip() for c in r)]
        if not rows:
            continue
        header, body = rows[0], rows[1:]
        for start in range(0, max(len(body), 1), ROWS_PER_TABLE):
            part = body[start:start + ROWS_PER_TABLE]
            md = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
            md += ["| " + " | ".join(r) + " |" for r in part]
            elements.append(Element("table", sno, "\n".join(md), heading=f"Sheet: {ws.title}"))
    return elements
