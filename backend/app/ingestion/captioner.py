"""Turn images (figures, charts, scanned pages) into searchable text with a vision model.

CAPTION_PROVIDER=deepinfra (default) uses a DeepInfra vision model through its
OpenAI-compatible API; CAPTION_PROVIDER=claude uses Claude."""
import asyncio
import base64
import logging
from pathlib import Path

import io

import anthropic
import openai
from PIL import Image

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


MAX_SIDE = 1600   # downscale big scans/photos: fewer tokens, same legibility


def _image_for_upload(path: Path) -> tuple[bytes, str]:
    """Return (bytes, media_type) as PNG/JPEG/WEBP, downscaled if very large."""
    data = path.read_bytes()
    media = MEDIA_TYPES.get(path.suffix.lower())
    with Image.open(io.BytesIO(data)) as im:
        if media in ("image/png", "image/jpeg", "image/webp") and max(im.size) <= MAX_SIDE:
            return data, media
        im = im.convert("RGB")
        im.thumbnail((MAX_SIDE, MAX_SIDE))
        buf = io.BytesIO()
        im.save(buf, "PNG")
        return buf.getvalue(), "image/png"


async def _caption_deepinfra(client: openai.AsyncOpenAI, model: str, el: Element, context: str) -> str:
    data, media = _image_for_upload(Path(el.asset_path))
    url = f"data:{media};base64," + base64.standard_b64encode(data).decode()
    resp = await client.chat.completions.create(
        model=model,
        max_tokens=1500,
        messages=[{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": url}},
            {"type": "text", "text": PROMPT.format(context=context)},
        ]}],
    )
    return (resp.choices[0].message.content or "").strip() if resp.choices else ""


def _fallback_caption(el: Element, context: str) -> str:
    kind = "Scanned page" if el.meta.get("scanned_page") else "Image"
    return f"{kind} on page {el.page}. Surrounding text: {context}"


async def caption_images(elements: list[Element]) -> None:
    """Fill in `content` for every image element, in place."""
    settings = get_settings()
    targets = [i for i, e in enumerate(elements) if e.type == "image"]
    if not targets:
        return

    provider = settings.caption_provider.lower()
    client = None
    if settings.caption_images:
        if provider == "deepinfra":
            if settings.deepinfra_api_key:
                client = openai.AsyncOpenAI(api_key=settings.deepinfra_api_key, base_url=settings.deepinfra_base_url)
            else:
                log.warning("Image captioning disabled: DEEPINFRA_API_KEY is not set")
        else:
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
                if provider == "deepinfra":
                    el.content = await _caption_deepinfra(client, settings.deepinfra_vision_model, el, ctx)
                else:
                    el.content = await _caption_one(client, settings.caption_model, el, ctx)
                el.meta["caption_status"] = "ok" if el.content else "refused"
            except (anthropic.APIError, openai.APIError, OSError) as exc:
                log.warning("Caption failed for %s: %s", el.asset_path, exc)
                el.meta["caption_status"] = "error"
            if not el.content:
                el.content = _fallback_caption(el, ctx)

    await asyncio.gather(*(run(i) for i in targets))
