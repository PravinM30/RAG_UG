# Frontend: DocChat

Next.js 16 + Tailwind 4 chat UI for the multimodal RAG backend.

- Drag-and-drop upload (PDF, DOCX, PPTX, XLSX, CSV, TXT, images) with live status: reading pages, describing images, indexing, ready
- Each browser gets its own private session, so testers only ever see their own files
- Streamed answers with clickable citation chips; the side panel shows the source text, table, or figure image
- Switch the answer model between DeepInfra and Claude; choose which documents to include
- Optional access-code screen when the backend sets `ACCESS_CODE`

## Run

```bash
cp .env.example .env.local     # NEXT_PUBLIC_API_URL=http://localhost:8000
npm install
npm run dev                    # http://localhost:3000
```

## Deploy to Vercel

Import the repo, set **Root Directory** to `frontend`, add `NEXT_PUBLIC_API_URL` (your backend URL),
and add the Vercel URL to the backend's `CORS_ORIGINS`.
