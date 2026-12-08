# Multimodal RAG: chat with heavy PDFs (text, tables, images)

Upload large PDFs (and DOCX, PPTX, XLSX, CSV, TXT/MD, images) and ask questions about them.
Answers cite the exact page, table or figure they came from.

![DocChat screenshot](docs/screenshot.png)

## Architecture

```
Upload ─▶ Parse ─────────────▶ Caption images ─▶ Chunk ──────────▶ Embed ─▶ Qdrant
          PyMuPDF: text,        DeepInfra vision   element-aware      FastEmbed
          tables→markdown,      (charts, diagrams, text windows,      (local, free)
          images, scanned       scanned pages)     1 chunk per table
          pages→PNG                                or figure
                                                                        │
Question ─▶ Retrieve (hybrid) ─▶ DeepInfra or Claude (streamed, with citations) ─▶ UI
```

| Layer | Choice | Why |
|---|---|---|
| Backend | FastAPI (Python) | Best PDF/ML ecosystem, async background ingestion |
| PDF parsing | PyMuPDF | Fast on 500+ page PDFs, built-in table detection, image extraction |
| Image understanding | DeepInfra vision model (`Qwen/Qwen3-VL-235B-A22B-Instruct`), or Claude | Turns charts, diagrams and scanned pages into searchable text |
| Embeddings | FastEmbed `bge-small-en-v1.5` | Runs on CPU, no API key or per-token cost |
| Vector DB | Qdrant (embedded locally, Qdrant Cloud free tier in prod) | Filters by document, hybrid search later |
| Answers | DeepInfra (default, `deepseek-ai/DeepSeek-V4-Flash-0731`, any DeepInfra chat model via `DEEPINFRA_MODEL`) or Claude `claude-opus-5-5` | Switch with `LLM_PROVIDER` or per request with `provider`. DeepInfra cites inline as [n]. Claude returns native citations and also looks at retrieved chart images |
| Frontend | Next.js + Tailwind | Vercel-native, streaming UI |
| Hosting | One VPS with Docker Compose + Caddy ([guide](deploy/HOSTINGER_VPS.md)), or Vercel + Render + Qdrant Cloud | Everything on one box with automatic HTTPS, or managed free tiers |

## Roadmap

1. **Scaffold + ingestion pipeline** ✅
2. **Retrieval + chat API** ✅ hybrid search (dense + BM25 with RRF fusion), `/api/chat` streaming Claude answers with native citations, retrieved charts sent to Claude as real images, follow-up questions
3. **Frontend** ✅ Next.js app: private per-browser sessions, upload with live status, streamed chat, citation chips that open the source table or figure, DeepInfra/Claude switch, optional access code
4. **Deploy** ✅ single-VPS stack (`docker-compose.prod.yml`: Caddy auto-HTTPS + frontend + backend + Qdrant), see [deploy/HOSTINGER_VPS.md](deploy/HOSTINGER_VPS.md). Vercel + Render + Qdrant Cloud also works
5. **Polish for the portfolio**: eval set with answer accuracy numbers, architecture diagram, demo video

## Deploy to a VPS

```bash
cp .env.example .env && cp backend/.env.example backend/.env   # set DOMAIN and API keys
docker compose -f docker-compose.prod.yml --env-file .env up -d --build
```

Full step-by-step guide (DNS, firewall, swap, updates, backups): [deploy/HOSTINGER_VPS.md](deploy/HOSTINGER_VPS.md).

## Run locally

Backend on :8000, frontend on :3000 (`cd frontend && npm install && npm run dev`, see [frontend/README.md](frontend/README.md)).

### Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # add DEEPINFRA_API_KEY (answers + image descriptions); ANTHROPIC_API_KEY optional
uvicorn app.main:app --reload   # http://localhost:8000/docs
```

DeepInfra is the only key needed. Without it, uploads still work, but images are indexed by their
surrounding text instead of a description, and chat can't answer. Or run everything with Docker: `docker compose up --build`, then open http://localhost:3000.

### Sharing with testers

Each browser gets a private session (testers never see each other's files), capped at `MAX_DOCS_PER_SESSION`. Set `ACCESS_CODE` on the backend to make testers enter a code first, which keeps strangers from spending your API credits.

### Try it

```bash
python scripts/make_sample_pdf.py sample.pdf
curl -F "files=@sample.pdf" localhost:8000/api/documents          # → {"documents":[{"id":"..."}]}
curl localhost:8000/api/documents/<id>                            # status: parsing → captioning → embedding → ready
curl "localhost:8000/api/documents/<id>/chunks?type=table"
curl "localhost:8000/api/search?q=which+region+grew+fastest"
curl -N localhost:8000/api/chat -H "content-type: application/json" \
     -d '{"question":"Which region grew fastest, and what does the chart show?"}'
```

### Tests

```bash
pytest -q                       # offline: stub embedder, fake Claude stream
REAL_EMBEDDINGS=1 pytest -q     # with the real FastEmbed model
```

## API

| Method | Path | |
|---|---|---|
| POST | `/api/documents` | Upload one or more files (multipart `files`), ingestion runs in background |
| GET | `/api/documents` | List documents with status and stats |
| GET | `/api/documents/{id}` | Status: `queued → parsing → captioning → embedding → ready / failed` |
| GET | `/api/documents/{id}/chunks?type=text\|table\|image` | Inspect extracted chunks |
| DELETE | `/api/documents/{id}` | Remove the document, its vectors and images |
| GET | `/api/search?q=&mode=hybrid\|dense\|keyword` | Raw retrieval (debug, demo hybrid vs dense) |
| POST | `/api/chat` | `{question, history?, doc_ids?, k?, provider?: "deepinfra"\|"claude"}` → SSE stream: `sources`, `text`, `citation`, `done` / `error` |
| GET | `/assets/{doc}/{file}` | Extracted images, used for figure citations |

## Notes

- PyMuPDF is AGPL-licensed, fine for an open-source portfolio project. For closed-source use, swap in `pypdfium2` + `pdfplumber`.
- Captioning cost scales with image count. Pick a smaller `DEEPINFRA_VISION_MODEL` to cut cost, or set `CAPTION_IMAGES=false` to skip it. `CAPTION_PROVIDER=claude` switches captioning to Claude.
