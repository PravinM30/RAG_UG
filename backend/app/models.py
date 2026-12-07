from dataclasses import dataclass, field
from typing import Literal

ElementType = Literal["text", "table", "image"]


@dataclass
class Element:
    """A piece of a parsed document, in reading order."""
    type: ElementType
    page: int                       # 1-based page / slide / sheet index
    content: str                    # text, markdown table, or image caption
    asset_path: str | None = None   # saved image file (images only)
    heading: str | None = None      # nearest section heading, if known
    meta: dict = field(default_factory=dict)


@dataclass
class Chunk:
    id: str
    doc_id: str
    type: ElementType
    page: int
    text: str                       # what gets embedded
    asset_url: str | None = None
    heading: str | None = None
    meta: dict = field(default_factory=dict)
