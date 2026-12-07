"use client";

import { useRef, useState } from "react";
import { api, type Doc, type PublicConfig } from "@/lib/api";

const STATUS: Record<Doc["status"], { label: string; cls: string; busy: boolean }> = {
  queued: { label: "Queued", cls: "bg-slate-100 text-slate-600", busy: true },
  parsing: { label: "Reading pages", cls: "bg-amber-100 text-amber-700", busy: true },
  captioning: { label: "Describing images", cls: "bg-amber-100 text-amber-700", busy: true },
  embedding: { label: "Indexing", cls: "bg-amber-100 text-amber-700", busy: true },
  ready: { label: "Ready", cls: "bg-emerald-100 text-emerald-700", busy: false },
  failed: { label: "Failed", cls: "bg-rose-100 text-rose-700", busy: false },
};

const mb = (b: number) => (b / 1024 / 1024).toFixed(1) + " MB";

interface Props {
  config: PublicConfig | null;
  docs: Doc[];
  selected: Set<string>;
  onToggle: (id: string) => void;
  onChanged: () => void;
}

export default function Sidebar({ config, docs, selected, onToggle, onChanged }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const accept = config?.extensions.join(",") ?? ".pdf";
  const limit = config?.max_docs_per_session ?? 5;

  async function upload(list: FileList | null) {
    if (!list?.length) return;
    setError(null);
    const files = Array.from(list);
    const tooBig = files.find((f) => config && f.size > config.max_upload_mb * 1024 * 1024);
    if (tooBig) return setError(`${tooBig.name} is larger than ${config!.max_upload_mb} MB.`);
    setUploading(true);
    try {
      await api.upload(files);
      onChanged();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setUploading(false);
      if (input.current) input.current.value = "";
    }
  }

  async function remove(id: string) {
    try {
      await api.deleteDoc(id);
      onChanged();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <aside className="flex h-full w-full flex-col gap-4 overflow-y-auto border-r border-slate-200 bg-white p-4 md:w-80">
      <div
        onDragOver={(e) => (e.preventDefault(), setDrag(true))}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => (e.preventDefault(), setDrag(false), upload(e.dataTransfer.files))}
        onClick={() => input.current?.click()}
        className={`cursor-pointer rounded-xl border-2 border-dashed p-5 text-center transition ${
          drag ? "border-indigo-500 bg-indigo-50" : "border-slate-300 hover:border-indigo-400 hover:bg-slate-50"
        }`}
      >
        <input ref={input} type="file" multiple accept={accept} className="hidden" onChange={(e) => upload(e.target.files)} />
        <div className="text-2xl">📄</div>
        <p className="mt-1 text-sm font-medium">{uploading ? "Uploading…" : "Drop your PDFs here"}</p>
        <p className="mt-1 text-xs text-slate-500">
          or click to browse · up to {config?.max_upload_mb ?? 100} MB · {limit} files
        </p>
        <p className="mt-1 text-[11px] text-slate-400">PDF, DOCX, PPTX, XLSX, CSV, TXT, images</p>
      </div>

      {error && <p className="rounded-lg bg-rose-50 p-2 text-xs text-rose-700">{error}</p>}

      <div>
        <div className="mb-2 flex items-center justify-between">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Your documents</h2>
          <span className="text-xs text-slate-400">
            {docs.length}/{limit}
          </span>
        </div>
        {docs.length === 0 && (
          <p className="text-sm text-slate-500">
            Nothing yet. Upload a PDF to start. Your files are private to this browser.
          </p>
        )}
        <ul className="flex flex-col gap-2">
          {docs.map((d) => {
            const st = STATUS[d.status] ?? STATUS.queued;
            const ready = d.status === "ready";
            return (
              <li key={d.id} className="group rounded-lg border border-slate-200 p-3">
                <div className="flex items-start gap-2">
                  <input
                    type="checkbox"
                    disabled={!ready}
                    checked={ready && selected.has(d.id)}
                    onChange={() => onToggle(d.id)}
                    className="mt-1 accent-indigo-600"
                    title="Include in answers"
                  />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium" title={d.filename}>
                      {d.filename}
                    </p>
                    <div className="mt-1 flex flex-wrap items-center gap-1.5">
                      <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ${st.cls}`}>
                        {st.busy && <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-current" />}
                        {st.label}
                      </span>
                      <span className="text-[11px] text-slate-400">{mb(d.size)}</span>
                    </div>
                    {ready && (
                      <p className="mt-1 text-[11px] text-slate-500">
                        {d.pages} pages · {d.tables} tables · {d.images} images · {d.seconds}s
                      </p>
                    )}
                    {d.status === "failed" && <p className="mt-1 text-[11px] text-rose-600">{d.error}</p>}
                  </div>
                  <button
                    onClick={() => remove(d.id)}
                    className="text-slate-300 opacity-0 transition hover:text-rose-600 group-hover:opacity-100"
                    title="Delete"
                  >
                    ✕
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      </div>
    </aside>
  );
}
