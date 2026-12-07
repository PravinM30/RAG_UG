import json
from types import SimpleNamespace as NS

from fastapi.testclient import TestClient


class FakeStream:
    """Mimics client.beta.messages.stream(): a text delta, a citation, more text."""
    def __init__(self, captured, **kwargs):
        captured.update(kwargs)
        cit = NS(type="search_result_location", search_result_index=0, cited_text="|Europe|$24M|64%|")
        self.events = [
            NS(type="content_block_delta", delta=NS(type="text_delta", text="Europe grew fastest at 64%.")),
            NS(type="content_block_delta", delta=NS(type="citations_delta", citation=cit)),
            NS(type="message_stop"),
        ]

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    def __aiter__(self):
        async def gen():
            for e in self.events:
                yield e
        return gen()

    async def get_final_message(self):
        return NS(stop_reason="end_turn", model="claude-opus-5-5", usage=NS(input_tokens=10, output_tokens=5))


def parse_sse(body: str):
    out = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def test_chat_streams_sources_text_citations(ingested, monkeypatch):
    import app.chat as chat
    captured = {}
    fake = NS(beta=NS(messages=NS(stream=lambda **kw: FakeStream(captured, **kw))))
    monkeypatch.setattr(chat, "get_client", lambda: fake)

    from app.main import app
    r = TestClient(app).post("/api/chat", json={"question": "Which region grew fastest?"})
    events = parse_sse(r.text)
    kinds = [e for e, _ in events]
    assert kinds[0] == "sources" and kinds[-1] == "done"
    assert ("citation", {"n": 1, "cited_text": "|Europe|$24M|64%|"}) in events
    assert any(e == "text" and "64%" in d["text"] for e, d in events)

    # Request sent to Claude: model, citations-enabled search results, chart attached as image
    assert captured["model"] == "claude-opus-5-5"
    content = captured["messages"][-1]["content"]
    srs = [b for b in content if b["type"] == "search_result"]
    assert srs and all(b["citations"] == {"enabled": True} for b in srs)
    assert any(b["type"] == "image" for b in content)
    assert content[-1] == {"type": "text", "text": "Which region grew fastest?"}


def test_follow_up_uses_previous_question():
    from app.chat import ChatRequest, retrieval_query
    req = ChatRequest(question="and in Europe?", history=[
        {"role": "user", "content": "What was revenue growth?"}, {"role": "assistant", "content": "..."}])
    assert retrieval_query(req) == "What was revenue growth?\nand in Europe?"
