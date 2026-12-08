// Empty string = same origin (production behind Caddy, which routes /api and /assets to the backend).
export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export type DocStatus = "queued" | "parsing" | "captioning" | "embedding" | "ready" | "failed";

export interface Doc {
  id: string;
  filename: string;
  size: number;
  status: DocStatus;
  pages?: number;
  chunks?: number;
  tables?: number;
  images?: number;
  seconds?: number;
  error?: string;
}

export interface Source {
  n: number;
  id: string;
  doc_id: string;
  filename: string;
  page: number;
  type: "text" | "table" | "image";
  heading?: string | null;
  asset_url?: string | null;
  snippet: string;
  score: number;
}

export interface PublicConfig {
  extensions: string[];
  max_upload_mb: number;
  max_docs_per_session: number;
  access_code_required: boolean;
  default_provider: Provider;
  providers: Partial<Record<Provider, string>>;
}

export type Provider = "deepinfra" | "claude";

export interface Turn {
  role: "user" | "assistant";
  content: string;
}

/** A random id per browser, so each tester only sees their own documents. */
export function sessionId(): string {
  let id = localStorage.getItem("rag_session");
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem("rag_session", id);
  }
  return id;
}

export const accessCode = {
  get: () => localStorage.getItem("rag_access_code") || "",
  set: (v: string) => localStorage.setItem("rag_access_code", v),
};

function headers(extra: Record<string, string> = {}): Record<string, string> {
  const h: Record<string, string> = { "X-Session-Id": sessionId(), ...extra };
  const code = accessCode.get();
  if (code) h["X-Access-Code"] = code;
  return h;
}

async function check(res: Response): Promise<Response> {
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body?.detail) msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {}
    const err = new Error(msg) as Error & { status?: number };
    err.status = res.status;
    throw err;
  }
  return res;
}

export const api = {
  config: async (): Promise<PublicConfig> => (await check(await fetch(`${API_URL}/api/config`))).json(),

  listDocs: async (): Promise<Doc[]> =>
    (await (await check(await fetch(`${API_URL}/api/documents`, { headers: headers() }))).json()).documents,

  upload: async (files: File[]): Promise<Doc[]> => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    const res = await fetch(`${API_URL}/api/documents`, { method: "POST", body: form, headers: headers() });
    return (await (await check(res)).json()).documents;
  },

  deleteDoc: async (id: string) => {
    await check(await fetch(`${API_URL}/api/documents/${id}`, { method: "DELETE", headers: headers() }));
  },

  /** Streams /api/chat (server-sent events) and calls onEvent for each event. */
  chat: async (
    body: { question: string; history: Turn[]; doc_ids?: string[]; provider: Provider },
    onEvent: (event: string, data: any) => void,
    signal?: AbortSignal,
  ) => {
    const res = await check(
      await fetch(`${API_URL}/api/chat`, {
        method: "POST",
        headers: headers({ "Content-Type": "application/json" }),
        body: JSON.stringify(body),
        signal,
      }),
    );
    const reader = res.body!.getReader();
    const decoder = new TextDecoder();
    let buf = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      let idx;
      while ((idx = buf.indexOf("\n\n")) !== -1) {
        const block = buf.slice(0, idx);
        buf = buf.slice(idx + 2);
        let event = "message";
        let data = "";
        for (const line of block.split("\n")) {
          if (line.startsWith("event: ")) event = line.slice(7);
          else if (line.startsWith("data: ")) data += line.slice(6);
        }
        if (data) onEvent(event, JSON.parse(data));
      }
    }
  },
};

export const assetUrl = (path?: string | null) => (path ? `${API_URL}${path}` : "");
