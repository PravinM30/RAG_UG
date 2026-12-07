import shutil
from pathlib import Path

from app.models import Element


def parse_image(path: Path, asset_dir: Path, url_prefix: str) -> list[Element]:
    name = "image" + path.suffix.lower()
    shutil.copy(path, asset_dir / name)
    return [Element("image", 1, "", asset_path=str(asset_dir / name), meta={"asset_url": f"{url_prefix}/{name}"})]
