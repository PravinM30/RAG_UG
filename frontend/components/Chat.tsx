"use client";

import { useEffect, useRef, useState } from "react";
import { api, type Provider, type Source } from "@/lib/api";
import Message, { type ChatMessage } from "./Message";

const SUGGESTIONS = [
  "Summarise this document in 5 bullet points",
  "What are the key numbers in the tables?",
  "Explain the main chart or figure",
  "What conclusions or recommendations does it make?",
];

interface Props {
  provider: Provider;
  docIds: string[];
  hasReadyDocs: boolean;
  onCite: (s: Source) => void;
}

export default function Chat({ provider, docIds, hasReadyDocs, onCite }: Props) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const abort = useRef<AbortController | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const patchLast = (fn: (m: ChatMessage) => ChatMessage) =>
    setMessages((ms) => [...ms.slice(0, -1), fn(ms[ms.length - 1])]);

  async function send(question: string) {
    question = question.trim();
    if (!question || busy) return;
    const history = messages
      .filter((m) => !m.error)
      .slice(-8)
      .map((m) => ({ role: m.role, content: m.content.replace(/\[\d{1,2}\]/g, "") }));
    setMessages((ms) => [...ms, { role: "user", content: question }, { role: "assistant", content: "", streaming: true }]);
    setInput("");
    setBusy(true);
    abort.current = new AbortController();
    const t0 = performance.now();

    try {
      await api.chat(
        { question, history, doc_ids: docIds, provider },
        (event, data) => {
          if (event === "sources") patchLast((m) => ({ ...m, sources: data }));
          else if (event === "text") patchLast((m) => ({ ...m, content: m.content + data.text }));
          else if (event === "citation" && provider === "claude")
            // Claude returns citations as separate events; DeepInfra writes [n] into the text itself
            patchLast((m) => (m.content.trimEnd().endsWith(`[${data.n}]`) ? m : { ...m, content: m.content + `[${data.n}]` }));
          else if (event === "error") patchLast((m) => ({ ...m, error: data.message }));
          else if (event === "done") {
            const secs = ((performance.now() - t0) / 1000).toFixed(1);
            const tokens = data.usage ? ` · ${data.usage.input_tokens} in / ${data.usage.output_tokens} out tokens` : "";
            patchLast((m) => ({ ...m, meta: data.model ? `${data.model} · ${secs}s${tokens}` : undefined }));
          }
        },
        abort.current.signal,
      );
    } catch (e) {
      if ((e as Error).name !== "AbortError") patchLast((m) => ({ ...m, error: (e as Error).message }));
    } finally {
      patchLast((m) => ({ ...m, streaming: false }));
      setBusy(false);
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-1 flex-col">
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-6">
          {messages.length === 0 && (
            <div className="mt-10 text-center">
              <h2 className="text-2xl font-semibold">Chat with your documents</h2>
              <p className="mx-auto mt-2 max-w-md text-sm text-slate-500">
                Text, tables and images are all indexed, including charts and scanned pages. Every answer cites the page it came
                from. Click a citation to see the source.
              </p>
              {hasReadyDocs ? (
                <div className="mx-auto mt-6 grid max-w-xl gap-2 sm:grid-cols-2">
                  {SUGGESTIONS.map((s) => (
                    <button
                      key={s}
                      onClick={() => send(s)}
                      className="rounded-xl border border-slate-200 bg-white p-3 text-left text-sm text-slate-700 transition hover:border-indigo-300 hover:shadow-sm"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              ) : (
                <p className="mt-6 text-sm text-indigo-600">← Upload a PDF to get started</p>
              )}
            </div>
          )}
          {messages.map((m, i) => (
            <Message key={i} msg={m} onCite={onCite} />
          ))}
          <div ref={bottom} />
        </div>
      </div>

      <form
        onSubmit={(e) => (e.preventDefault(), send(input))}
        className="border-t border-slate-200 bg-white/80 p-4 backdrop-blur"
      >
        <div className="mx-auto flex max-w-3xl items-end gap-2">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send(input);
              }
            }}
            rows={1}
            placeholder={hasReadyDocs ? "Ask anything about your documents…" : "Upload a document first"}
            disabled={!hasReadyDocs}
            className="max-h-40 min-h-11 flex-1 resize-none rounded-xl border border-slate-300 px-4 py-2.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 disabled:bg-slate-100"
          />
          {busy ? (
            <button type="button" onClick={() => abort.current?.abort()} className="h-11 rounded-xl bg-slate-200 px-4 text-sm font-medium">
              Stop
            </button>
          ) : (
            <button
              type="submit"
              disabled={!input.trim() || !hasReadyDocs}
              className="h-11 rounded-xl bg-indigo-600 px-5 text-sm font-medium text-white transition hover:bg-indigo-700 disabled:opacity-40"
            >
              Send
            </button>
          )}
        </div>
        {messages.length > 0 && (
          <div className="mx-auto mt-2 max-w-3xl text-right">
            <button type="button" onClick={() => setMessages([])} className="text-[11px] text-slate-400 hover:text-slate-600">
              Clear chat
            </button>
          </div>
        )}
      </form>
    </div>
  );
}
