from pathlib import Path

from app.models import Element

from .docx import parse_docx
from .image import parse_image
from .pdf import parse_pdf
from .pptx import parse_pptx
from .text import parse_text
from .xlsx import parse_xlsx

PARSERS = {
    ".pdf": parse_pdf,
    ".docx": parse_docx,
    ".pptx": parse_pptx,
    ".xlsx": parse_xlsx,
    ".txt": parse_text,
    ".md": parse_text,
    ".csv": parse_text,
    ".png": parse_image,
    ".jpg": parse_image,
    ".jpeg": parse_image,
    ".webp": parse_image,
}

SUPPORTED_EXTENSIONS = sorted(PARSERS)


def parse_file(path: Path, asset_dir: Path, asset_url_prefix: str) -> list[Element]:
    parser = PARSERS.get(path.suffix.lower())
    if parser is None:
        raise ValueError(f"Unsupported file type: {path.suffix}")
    asset_dir.mkdir(parents=True, exist_ok=True)
    return parser(path, asset_dir, asset_url_prefix)
