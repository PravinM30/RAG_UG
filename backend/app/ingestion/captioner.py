"""Turn images (figures, charts, scanned pages) into searchable text with Claude vision."""
import asyncio
import base64
import logging
from pathlib import Path

import anthropic

from app.config import get_settings
from app.models import Element

log = logging.getLogger(__name__)

MEDIA_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".webp": "image/webp", ".gif": "image/gif"}

PROMPT = """You are indexing a document for a retrieval system. Describe this image so that
someone searching the document can find it, and so an answer can be written from your text alone.

- Say what kind of visual it is (chart, diagram, photo, table, scanned page, screenshot...).
- Transcribe all legible text, labels, axis titles and legend entries.
- For charts and tables, list the key data points and the trend or takeaway.
- For diagrams, explain the components and how they connect.
Be factual and dense. No preamble.

Text near this image in the document, for context:
{context}"""


def _context(elements: list[Element], idx: int, chars: int = 800) -> str:
    near = [e.content for e in elements[max(0, idx - 3): idx + 3]
            if e.type == "text" and e.page == elements[idx].page]
    return ("\n".join(near))[:chars] or "(none)"


async def _caption_one(client: anthropic.AsyncAnthropic, model: str, el: Element, context: str) -> str:
    path = Path(el.asset_path)
    data = base64.standard_b64encode(path.read_bytes()).decode()
    resp = await client.beta.messages.create(
        model=model,
        max_tokens=4000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "low"},
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64",
                                         "media_type": MEDIA_TYPES.get(path.suffix.lower(), "image/png"),
                                         "data": data}},
            {"type": "text", "text": PROMPT.format(context=context)},
        ]}],
    )
    if resp.stop_reason == "refusal":
        return ""
    return "".join(b.text for b in resp.content if b.type == "text").strip()


def _fallback_caption(el: Element, context: str) -> str:
    kind = "Scanned page" if el.meta.get("scanned_page") else "Image"
    return f"{kind} on page {el.page}. Surrounding text: {context}"


async def caption_images(elements: list[Element]) -> None:
    """Fill in `content` for every image element, in place."""
    settings = get_settings()
    targets = [i for i, e in enumerate(elements) if e.type == "image"]
    if not targets:
        return

    client = None
    if settings.caption_images:
        try:
            client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key) if settings.anthropic_api_key \
                else anthropic.AsyncAnthropic()
        except Exception as exc:  # no credentials configured
            log.warning("Image captioning disabled: %s", exc)

    sem = asyncio.Semaphore(settings.caption_concurrency)

    async def run(i: int) -> None:
        el, ctx = elements[i], _context(elements, i)
        if client is None:
            el.content, el.meta["caption_status"] = _fallback_caption(el, ctx), "skipped"
            return
        async with sem:
            try:
                el.content = await _caption_one(client, settings.caption_model, el, ctx)
                el.meta["caption_status"] = "ok" if el.content else "refused"
            except anthropic.APIError as exc:
                log.warning("Caption failed for %s: %s", el.asset_path, exc)
                el.meta["caption_status"] = "error"
            if not el.content:
                el.content = _fallback_caption(el, ctx)

    await asyncio.gather(*(run(i) for i in targets))
