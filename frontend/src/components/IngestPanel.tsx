// Feed new information in. The text goes through LLM extraction, then the rule-based
// contradiction engine; the panel shows what was decided for every extracted fact, and why.
import { useState } from "react";
import { api, ApiError } from "../api";
import type { IngestResponse, SourceType } from "../types";
import { ActionBadge, Spinner, StatusBadge, withFactLinks } from "../ui";

interface Props {
  onChanged: () => void;
  onSelectFact: (id: string) => void;
}

// Fictional examples that interact with the demo scenarios
const EXAMPLES: { label: string; text: string; type: SourceType; name: string; trust: number; date: string }[] = [
  {
    label: "Rollback to 3.11",
    text: "Ops chat: prod-server-01 was rolled back to Python 3.11 after a failing release.",
    type: "chat",
    name: "ops-chat",
    trust: 0.8,
    date: "2026-07-02",
  },
  {
    label: "Second rumor",
    text: "Someone in the lunch channel says Ravi took over as Team Lead of the Payments team.",
    type: "chat",
    name: "lunch-channel",
    trust: 0.25,
    date: "2026-09-10",
  },
  {
    label: "Staging upgrade",
    text: "Deploy log: staging-server-01 upgraded to Python 3.12.",
    type: "system_log",
    name: "deploy-log",
    trust: 0.9,
    date: "2026-08-20",
  },
];

export function IngestPanel({ onChanged, onSelectFact }: Props) {
  const [text, setText] = useState("");
  const [type, setType] = useState<SourceType>("chat");
  const [name, setName] = useState("ops-chat");
  const [trust, setTrust] = useState(0.8);
  const [date, setDate] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<IngestResponse | null>(null);
  const [error, setError] = useState("");

  async function submit() {
    if (!text.trim() || busy) return;
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const res = await api.ingest({
        text,
        source: { type, name: name.trim() || type, trust },
        observed_at: date ? `${date}T12:00:00Z` : null,
      });
      setResult(res);
      onChanged();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="h-full space-y-4 overflow-y-auto p-4">
      <div className="space-y-2">
        <div className="flex flex-wrap gap-1.5">
          {EXAMPLES.map((ex) => (
            <button
              key={ex.label}
              type="button"
              onClick={() => {
                setText(ex.text);
                setType(ex.type);
                setName(ex.name);
                setTrust(ex.trust);
                setDate(ex.date);
              }}
              className="rounded-full bg-white px-2.5 py-0.5 text-[11px] text-slate-600 ring-1 ring-slate-200 hover:bg-indigo-50"
            >
              {ex.label}
            </button>
          ))}
        </div>
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={4}
          placeholder="Paste a message, log line or document snippet…"
          className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
        />
        <div className="grid grid-cols-2 gap-2 text-xs">
          <label className="space-y-1">
            <span className="text-slate-500">Source type</span>
            <select
              value={type}
              onChange={(e) => setType(e.target.value as SourceType)}
              className="w-full rounded-md border border-slate-300 px-2 py-1.5"
            >
              {["chat", "document", "system_log", "api", "user"].map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-slate-500">Source name</span>
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-2 py-1.5"
            />
          </label>
          <label className="space-y-1">
            <span className="text-slate-500">
              Trust <span className="font-mono">{trust.toFixed(2)}</span>
            </span>
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={trust}
              onChange={(e) => setTrust(Number(e.target.value))}
              className="w-full accent-indigo-600"
            />
          </label>
          <label className="space-y-1">
            <span className="text-slate-500">Observed on (optional)</span>
            <input
              type="date"
              value={date}
              onChange={(e) => setDate(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-2 py-1"
            />
          </label>
        </div>
        <button
          type="button"
          onClick={submit}
          disabled={busy || !text.trim()}
          className="w-full rounded-md bg-indigo-600 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          {busy ? (
            <>
              <Spinner /> extracting and resolving…
            </>
          ) : (
            "Extract & ingest"
          )}
        </button>
      </div>

      {error && <div className="rounded-md bg-rose-50 px-3 py-2 text-sm text-rose-800">{error}</div>}

      {result && (
        <div className="space-y-3">
          <div className="text-xs text-slate-500">
            Stored as source <span className="font-mono">{result.source.short_id}</span> ·{" "}
            {result.results.length} fact{result.results.length === 1 ? "" : "s"} extracted
          </div>
          {result.results.length === 0 && (
            <div className="text-sm text-slate-500">No facts found in this text.</div>
          )}
          {result.results.map((r, i) => (
            <div key={i} className="space-y-1.5 rounded-lg bg-white p-3 shadow-sm ring-1 ring-slate-200">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => onSelectFact(r.fact.short_id)}
                  className="font-mono text-xs font-semibold text-indigo-700 hover:underline"
                >
                  {r.fact.short_id}
                </button>
                <span className="flex-1 text-sm text-slate-800">{r.fact.label}</span>
                <StatusBadge status={r.fact.status} />
              </div>
              {r.log.map((entry) => (
                <div key={entry.id} className="flex gap-2 text-xs text-slate-600">
                  <ActionBadge action={entry.action} />
                  <span className="flex-1">{withFactLinks(entry.reason, onSelectFact)}</span>
                  <span className="text-[10px] uppercase text-slate-400">{entry.decided_by}</span>
                </div>
              ))}
            </div>
          ))}
          {result.flagged.length > 0 && (
            <div className="rounded-lg bg-amber-50 p-3 text-xs text-amber-900 ring-1 ring-amber-200">
              <div className="mb-1 font-semibold">Dependency propagation: now needs review</div>
              {result.flagged.map((f) => (
                <div key={f.id}>
                  <button type="button" className="font-mono underline" onClick={() => onSelectFact(f.short_id)}>
                    {f.short_id}
                  </button>{" "}
                  {f.label}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
