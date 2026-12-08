"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Chat from "@/components/Chat";
import Sidebar from "@/components/Sidebar";
import SourcePanel from "@/components/SourcePanel";
import { accessCode, api, type Doc, type Provider, type PublicConfig, type Source } from "@/lib/api";

export default function Home() {
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [backendDown, setBackendDown] = useState(false);
  const [needCode, setNeedCode] = useState(false);
  const [code, setCode] = useState("");
  const [docs, setDocs] = useState<Doc[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [provider, setProvider] = useState<Provider>("deepinfra");
  const [source, setSource] = useState<Source | null>(null);
  const [showDocs, setShowDocs] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const list = await api.listDocs();
      setDocs(list);
      setNeedCode(false);
      // auto-select newly ready documents
      setSelected((sel) => {
        const next = new Set(sel);
        list.forEach((d) => d.status === "ready" && !sel.has(`seen:${d.id}`) && (next.add(d.id), next.add(`seen:${d.id}`)));
        return next;
      });
    } catch (e) {
      if ((e as { status?: number }).status === 401) setNeedCode(true);
    }
  }, []);

  useEffect(() => {
    api
      .config()
      .then((c) => {
        setConfig(c);
        setProvider(c.default_provider);
        setNeedCode(c.access_code_required && !accessCode.get());
        refresh();
      })
      .catch(() => setBackendDown(true));
  }, [refresh]);

  // poll while anything is still processing
  const processing = docs.some((d) => d.status !== "ready" && d.status !== "failed");
  useEffect(() => {
    if (!processing) return;
    const t = setInterval(refresh, 2000);
    return () => clearInterval(t);
  }, [processing, refresh]);

  const ready = useMemo(() => docs.filter((d) => d.status === "ready"), [docs]);
  const docIds = ready.filter((d) => selected.has(d.id)).map((d) => d.id);

  const toggle = (id: string) =>
    setSelected((s) => {
      const n = new Set(s);
      n.has(id) ? n.delete(id) : n.add(id);
      return n;
    });

  if (backendDown) {
    return (
      <main className="flex h-screen items-center justify-center p-6 text-center">
        <div>
          <h1 className="text-xl font-semibold">Can&apos;t reach the backend</h1>
          <p className="mt-2 text-sm text-slate-500">
            Check that the API is running and <code>NEXT_PUBLIC_API_URL</code> points to it.
          </p>
        </div>
      </main>
    );
  }

  if (needCode) {
    return (
      <main className="flex h-screen items-center justify-center p-6">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            accessCode.set(code.trim());
            refresh();
          }}
          className="w-full max-w-sm rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
        >
          <h1 className="text-lg font-semibold">Enter access code</h1>
          <p className="mt-1 text-sm text-slate-500">This demo is invite-only to keep API costs in check.</p>
          <input
            value={code}
            onChange={(e) => setCode(e.target.value)}
            className="mt-4 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-indigo-500"
            placeholder="Access code"
            autoFocus
          />
          <button className="mt-3 w-full rounded-lg bg-indigo-600 py-2 text-sm font-medium text-white hover:bg-indigo-700">
            Continue
          </button>
        </form>
      </main>
    );
  }

  return (
    <main className="flex h-screen flex-col">
      <header className="flex items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-3">
        <div className="flex items-center gap-3">
          <button onClick={() => setShowDocs((v) => !v)} className="rounded-lg border border-slate-200 px-2 py-1 text-sm md:hidden">
            ☰
          </button>
          <div>
            <h1 className="text-base font-semibold">
              DocChat <span className="font-normal text-slate-400">· Multimodal RAG</span>
            </h1>
            <p className="hidden text-xs text-slate-500 sm:block">Text, tables and images · hybrid search · cited answers</p>
          </div>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <span className="hidden text-slate-500 sm:inline">Answer model</span>
          <div className="flex rounded-lg border border-slate-200 p-0.5">
            {(["deepinfra", "claude"] as Provider[]).filter((p) => config?.providers[p]).map((p) => (
              <button
                key={p}
                onClick={() => setProvider(p)}
                title={config?.providers[p]}
                className={`rounded-md px-3 py-1 font-medium transition ${
                  provider === p ? "bg-indigo-600 text-white" : "text-slate-600 hover:bg-slate-100"
                }`}
              >
                {p === "deepinfra" ? "DeepInfra" : "Claude"}
              </button>
            ))}
          </div>
        </div>
      </header>

      <div className="relative flex min-h-0 flex-1">
        <div className={`${showDocs ? "absolute inset-0 z-20 flex" : "hidden"} md:static md:flex`}>
          <Sidebar config={config} docs={docs} selected={selected} onToggle={toggle} onChanged={refresh} />
        </div>
        <Chat provider={provider} docIds={docIds} hasReadyDocs={docIds.length > 0} onCite={setSource} />
        <SourcePanel source={source} onClose={() => setSource(null)} />
      </div>
    </main>
  );
}
