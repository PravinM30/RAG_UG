"""Retrieval-augmented chat: retrieve chunks, then stream an answer with citations as SSE.

Providers: DeepInfra (open models, inline [n] citations, see app/deepinfra.py) or Claude
(chunks sent as `search_result` blocks for native citations, figures sent as images)."""
import asyncio
import base64
import json
import logging
from collections.abc import AsyncIterator
from pathlib import Path

import anthropic
from pydantic import BaseModel, Field

from app import deepinfra
from app.config import get_settings
from app.ingestion.captioner import MEDIA_TYPES
from app.store.vectorstore import get_store

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You answer questions about documents the user uploaded. The relevant excerpts
are provided as search results; some figures are also attached as images.

- Answer only from the search results and attached images. If they don't contain the answer,
  say so plainly and suggest what the user could ask instead. Never invent facts or numbers.
- Cite the search results you rely on. Numbers should come from tables or figures when available.
- When sources disagree, say so and cite both.
- Cited figures are displayed to the user below your answer, so when asked to show an image, cite it and explain it briefly.
- Use short paragraphs, bullet lists, or a markdown table when comparing values. No preamble."""

MAX_IMAGE_BYTES = 3_500_000


class Turn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    history: list[Turn] = Field(default_factory=list, max_length=20)
    doc_ids: list[str] | None = None
    k: int | None = Field(default=None, ge=1, le=20)
    provider: str | None = Field(default=None, pattern="^(deepinfra|claude)$")   # override LLM_PROVIDER


def retrieval_query(req: ChatRequest) -> str:
    """Follow-ups like "and in Europe?" need the previous question for retrieval."""
    prev = [t.content for t in req.history if t.role == "user"][-1:]
    if prev and len(req.question.split()) < 12:
        return f"{prev[0]}\n{req.question}"
    return req.question


def source_card(n: int, hit: dict) -> dict:
    body = hit["text"].split("\n", 1)[-1]   # drop the "[file | p.N | heading]" prefix
    return {"n": n, "id": hit["id"], "doc_id": hit["doc_id"], "filename": hit["filename"], "page": hit["page"],
            "type": hit["type"], "heading": hit.get("heading"), "asset_url": hit.get("asset_url"),
            "snippet": body[:2000], "score": hit["score"]}


def build_messages(req: ChatRequest, hits: list[dict]) -> list[dict]:
    s = get_settings()
    content: list[dict] = []

    images = 0
    for n, h in enumerate(hits):
        if h["type"] != "image" or images >= s.max_images_per_answer or not h.get("asset_url"):
            continue
        path = s.data_dir / h["asset_url"].removeprefix("/")
        if not path.exists() or path.stat().st_size > MAX_IMAGE_BYTES:
            continue
        content.append({"type": "text", "text": f"Image for search result {n + 1} "
                                                f"({h['filename']}, page {h['page']}):"})
        content.append({"type": "image", "source": {
            "type": "base64", "media_type": MEDIA_TYPES.get(path.suffix.lower(), "image/png"),
            "data": base64.standard_b64encode(path.read_bytes()).decode()}})
        images += 1

    for h in hits:
        label = {"text": "text", "table": "table", "image": "figure"}[h["type"]]
        content.append({
            "type": "search_result",
            "source": f"{h['filename']}#page={h['page']}",
            "title": f"{h['filename']}, page {h['page']} ({label})" + (f" - {h['heading']}" if h.get("heading") else ""),
            "content": [{"type": "text", "text": h["text"]}],
            "citations": {"enabled": True},
        })
    content.append({"type": "text", "text": req.question})

    history = [{"role": t.role, "content": t.content} for t in req.history]
    return history + [{"role": "user", "content": content}]


def _sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def get_client() -> anthropic.AsyncAnthropic:
    key = get_settings().anthropic_api_key
    return anthropic.AsyncAnthropic(api_key=key) if key else anthropic.AsyncAnthropic()


async def stream_answer(req: ChatRequest) -> AsyncIterator[str]:
    s = get_settings()
    # doc_ids is always the caller's own ready documents (set by the API); empty means none
    hits = await asyncio.to_thread(get_store().search, retrieval_query(req), req.k or s.retrieval_k,
                                   req.doc_ids) if req.doc_ids else []
    sources = [source_card(n + 1, h) for n, h in enumerate(hits)]
    yield _sse("sources", sources)

    if not hits:
        yield _sse("text", {"text": "I couldn't find anything relevant in your documents. "
                                    "Try uploading a document or rephrasing the question."})
        yield _sse("done", {"stop_reason": "no_results"})
        return

    provider = (req.provider or s.llm_provider).lower()
    if provider == "deepinfra":
        history = [{"role": t.role, "content": t.content} for t in req.history]
        async for ev in deepinfra.stream(req.question, history, hits, _sse):
            yield ev
        return

    try:
        client = get_client()
        async with client.beta.messages.stream(
            model=s.claude_model,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": s.chat_effort},
            system=SYSTEM_PROMPT,
            messages=build_messages(req, hits),
        ) as stream:
            async for event in stream:
                if event.type != "content_block_delta":
                    continue
                d = event.delta
                if d.type == "text_delta":
                    yield _sse("text", {"text": d.text})
                elif d.type == "citations_delta" and d.citation.type == "search_result_location":
                    n = d.citation.search_result_index + 1
                    yield _sse("citation", {"n": n, "cited_text": d.citation.cited_text[:500]})
            final = await stream.get_final_message()
        if final.stop_reason == "refusal":
            yield _sse("text", {"text": "\n\nSorry, I can't help with that request."})
        yield _sse("done", {"stop_reason": final.stop_reason, "model": final.model, "provider": "claude",
                            "usage": {"input_tokens": final.usage.input_tokens,
                                      "output_tokens": final.usage.output_tokens}})
    except anthropic.AuthenticationError:
        yield _sse("error", {"message": "Claude credentials are missing or invalid. Set ANTHROPIC_API_KEY."})
    except anthropic.RateLimitError:
        yield _sse("error", {"message": "Rate limited by the Claude API. Try again in a moment."})
    except anthropic.APIStatusError as exc:
        log.exception("Claude API error")
        yield _sse("error", {"message": f"Claude API error ({exc.status_code})."})
    except anthropic.APIConnectionError:
        yield _sse("error", {"message": "Couldn't reach the Claude API."})
    except TypeError as exc:   # SDK raises this when no credentials are configured at all
        yield _sse("error", {"message": f"Claude is not configured: {exc}"})
