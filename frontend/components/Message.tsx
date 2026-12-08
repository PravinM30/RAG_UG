"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { assetUrl, type Source } from "@/lib/api";

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
  streaming?: boolean;
  error?: string;
  meta?: string;
}

/** Turn [1] / [2][3] markers into links the renderer swaps for citation chips. */
const linkCitations = (text: string, max: number) =>
  text.replace(/\[(\d{1,2})\](?!\()/g, (m, n) => (+n >= 1 && +n <= max ? `[${n}](#cite-${n})` : m));

export default function Message({ msg, onCite }: { msg: ChatMessage; onCite: (s: Source) => void }) {
  if (msg.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-2xl rounded-br-md bg-indigo-600 px-4 py-2.5 text-sm text-white">{msg.content}</div>
      </div>
    );
  }

  const sources = msg.sources ?? [];
  const cited = new Set(Array.from(msg.content.matchAll(/\[(\d{1,2})\]/g), (m) => +m[1]));

  return (
    <div className="flex gap-3">
      <div className="mt-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-sm">🤖</div>
      <div className="min-w-0 flex-1">
        <div className="prose prose-sm max-w-none prose-p:my-2 prose-table:text-xs">
          <ReactMarkdown
            remarkPlugins={[remarkGfm]}
            components={{
              a: ({ href, children }) => {
                const m = href?.match(/^#cite-(\d+)$/);
                if (m) {
                  const s = sources[+m[1] - 1];
                  return (
                    <button
                      type="button"
                      className="cite-chip"
                      onClick={() => s && onCite(s)}
                      title={s ? `${s.filename}, page ${s.page}` : undefined}
                    >
                      {m[1]}
                    </button>
                  );
                }
                return (
                  <a href={href} target="_blank" rel="noreferrer">
                    {children}
                  </a>
                );
              },
            }}
          >
            {linkCitations(msg.content, sources.length) + (msg.streaming ? " ▍" : "")}
          </ReactMarkdown>
        </div>

        {!msg.streaming && (() => {
          // show cited figures as images right in the answer (click to open the source panel)
          const figs = sources.filter((s) => s.type === "image" && s.asset_url && (cited.size === 0 || cited.has(s.n)));
          if (!figs.length) return null;
          return (
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              {figs.slice(0, 4).map((s) => (
                <button
                  key={s.n}
                  onClick={() => onCite(s)}
                  className="group overflow-hidden rounded-xl border border-slate-200 bg-white text-left transition hover:border-indigo-300 hover:shadow-sm"
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={assetUrl(s.asset_url)}
                    alt={`Figure from ${s.filename}, page ${s.page}`}
                    loading="lazy"
                    className="max-h-80 w-full bg-white object-contain p-2"
                  />
                  <p className="border-t border-slate-100 px-3 py-1.5 text-[11px] text-slate-500">
                    <span className="font-semibold text-indigo-600">[{s.n}]</span> {s.filename} · page {s.page}
                  </p>
                </button>
              ))}
            </div>
          );
        })()}

        {msg.error && <p className="mt-2 rounded-lg bg-rose-50 p-2 text-xs text-rose-700">{msg.error}</p>}

        {!msg.streaming && sources.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {sources
              .filter((s) => cited.size === 0 || cited.has(s.n))
              .map((s) => (
                <button
                  key={s.n}
                  onClick={() => onCite(s)}
                  className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2 py-1 text-[11px] text-slate-600 transition hover:border-indigo-300 hover:text-indigo-700"
                >
                  <span className="font-semibold text-indigo-600">[{s.n}]</span>
                  {s.type === "image" ? "🖼️" : s.type === "table" ? "📊" : "📝"}
                  <span className="max-w-40 truncate">{s.filename}</span>
                  <span className="text-slate-400">p.{s.page}</span>
                </button>
              ))}
          </div>
        )}
        {msg.meta && !msg.streaming && <p className="mt-2 text-[10px] text-slate-400">{msg.meta}</p>}
      </div>
    </div>
  );
}
