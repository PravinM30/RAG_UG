"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { assetUrl, type Source } from "@/lib/api";

const KIND = { text: "Text", table: "Table", image: "Figure" } as const;

export default function SourcePanel({ source, onClose }: { source: Source | null; onClose: () => void }) {
  if (!source) return null;
  return (
    <div className="fixed inset-0 z-30 flex justify-end bg-slate-900/20 lg:static lg:z-auto lg:bg-transparent" onClick={onClose}>
      <aside
        onClick={(e) => e.stopPropagation()}
        className="flex h-full w-full max-w-md flex-col overflow-y-auto border-l border-slate-200 bg-white p-5 shadow-xl lg:w-96 lg:shadow-none"
      >
        <div className="mb-4 flex items-start justify-between gap-3">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-indigo-600">
              Source [{source.n}] · {KIND[source.type]}
            </p>
            <h3 className="mt-1 text-sm font-semibold">{source.filename}</h3>
            <p className="text-xs text-slate-500">
              Page {source.page}
              {source.heading ? ` · ${source.heading}` : ""}
            </p>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-700">
            ✕
          </button>
        </div>
        {source.type === "image" && source.asset_url && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={assetUrl(source.asset_url)} alt={`Figure on page ${source.page}`} className="mb-4 rounded-lg border border-slate-200" />
        )}
        <div className="prose prose-sm max-w-none prose-table:text-xs">
          <ReactMarkdown remarkPlugins={[remarkGfm]}>
            {source.snippet.replace(/^[\s\S]*?(?:Table|Figure description):\n/, "")}
          </ReactMarkdown>
        </div>
        <p className="mt-4 text-[11px] text-slate-400">Relevance score {source.score}</p>
      </aside>
    </div>
  );
}
