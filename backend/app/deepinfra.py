"""DeepInfra answer provider (OpenAI-compatible API).

Open models don't return structured citations, so the model is asked to cite sources
inline as [1], [2] and those markers are turned into `citation` events as they stream.
"""
import logging
import re
from collections.abc import AsyncIterator

import openai

from app.config import get_settings

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You answer questions about documents the user uploaded, using only the numbered
sources provided in the user's message.

- Summarise what the sources say that answers the question. Never invent facts or numbers.
- Cite every claim with the source number in square brackets right after it, like [1] or [2][3].
- If the sources don't contain the answer, say so plainly and suggest what to ask instead.
- When sources disagree, say so and cite both.
- Sources of kind "figure description" are images. The app displays every cited figure below your answer,
  so when the user asks to see or show an image, cite that figure and briefly explain it. Never say you can't show images.
- Sources of kind "figure description" are images. The app displays every cited figure below your answer,
  so when the user asks to see or show an image, cite that figure and briefly explain it. Never say you can't show images.
- Use short paragraphs, bullet lists, or a markdown table when comparing values. No preamble."""

CITE = re.compile(r"\[(\d{1,2})\]")


def build_prompt(question: str, hits: list[dict]) -> str:
    parts = []
    for n, h in enumerate(hits, start=1):
        label = {"text": "text", "table": "table", "image": "figure description"}[h["type"]]
        parts.append(f'<source n="{n}" file="{h["filename"]}" page="{h["page"]}" kind="{label}">\n'
                     f'{h["text"]}\n</source>')
    return "\n\n".join(parts) + f"\n\nQuestion: {question}"


def get_client() -> openai.AsyncOpenAI:
    s = get_settings()
    if not s.deepinfra_api_key:
        raise RuntimeError("DEEPINFRA_API_KEY is not set")
    return openai.AsyncOpenAI(api_key=s.deepinfra_api_key, base_url=s.deepinfra_base_url)


class CitationScanner:
    """Finds [n] markers in streamed text, even when a marker is split across chunks."""
    def __init__(self, n_sources: int):
        self.text, self.pos, self.n_sources = "", 0, n_sources

    def feed(self, delta: str) -> list[int]:
        self.text += delta
        found = []
        for m in CITE.finditer(self.text, self.pos):
            n = int(m.group(1))
            if 1 <= n <= self.n_sources:
                found.append(n)
            self.pos = m.end()
        # hold back a possibly unfinished marker like "[1" until the next chunk
        safe = len(self.text)
        last_open = self.text.rfind("[", self.pos)
        if last_open != -1 and "]" not in self.text[last_open:] and len(self.text) - last_open <= 3:
            safe = last_open
        self.pos = max(self.pos, safe)
        return found


async def stream(question: str, history: list[dict], hits: list[dict], sse) -> AsyncIterator[str]:
    s = get_settings()
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, *history,
                {"role": "user", "content": build_prompt(question, hits)}]
    scanner = CitationScanner(len(hits))
    try:
        client = get_client()
        resp = await client.chat.completions.create(
            model=s.deepinfra_model, messages=messages, stream=True,
            max_tokens=s.deepinfra_max_tokens, stream_options={"include_usage": True},
        )
        finish, usage = None, None
        async for chunk in resp:
            if chunk.usage:
                usage = {"input_tokens": chunk.usage.prompt_tokens, "output_tokens": chunk.usage.completion_tokens}
            if not chunk.choices:
                continue
            choice = chunk.choices[0]
            finish = choice.finish_reason or finish
            text = choice.delta.content if choice.delta else None
            if text:
                yield sse("text", {"text": text})
                for n in scanner.feed(text):
                    yield sse("citation", {"n": n, "cited_text": hits[n - 1]["text"].split("\n", 1)[-1][:500]})
        yield sse("done", {"stop_reason": finish, "model": s.deepinfra_model, "provider": "deepinfra",
                           "usage": usage})
    except RuntimeError as exc:
        yield sse("error", {"message": str(exc)})
    except openai.AuthenticationError:
        yield sse("error", {"message": "DeepInfra API key is invalid. Check DEEPINFRA_API_KEY."})
    except openai.RateLimitError:
        yield sse("error", {"message": "Rate limited by DeepInfra. Try again in a moment."})
    except openai.APIStatusError as exc:
        log.exception("DeepInfra API error")
        yield sse("error", {"message": f"DeepInfra API error ({exc.status_code})."})
    except openai.APIConnectionError:
        yield sse("error", {"message": "Couldn't reach DeepInfra."})
