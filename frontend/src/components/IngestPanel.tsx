// Feed new information in. The text goes through LLM extraction, then the rule-based
// contradiction engine; the panel shows what was decided for every extracted fact, and why.
import { useState } from "react";
import { api, ApiError } from "../api";
import type { IngestResponse, SourceType } from "../types";
import { ActionBadge, DECIDER, FactChip, FIELD, Icon, Spinner, StatusBadge, withFactLinks } from "../ui";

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
    <div className="h-full space-y-5 overflow-y-auto px-5 py-5">
      <div>
        <h2 className="text-base font-semibold tracking-tight text-fg">Add information</h2>
        <p className="mt-1.5 text-[13px] leading-relaxed text-fg-muted">
          Paste a message, log line or document snippet. Facts are extracted, compared with what the memory already
          holds, and each one gets a decision with its reason.
        </p>
      </div>

      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-[11px] text-fg-subtle">Try</span>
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
              className="rounded-full px-2.5 py-1 text-[11px] text-fg-muted ring-1 ring-line-strong transition hover:bg-ink-800 hover:text-fg"
            >
              {ex.label}
            </button>
          ))}
        </div>
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={4}
          placeholder="e.g. Ops chat: prod-server-01 now runs Python 3.12."
          className={`${FIELD} resize-none py-2.5 leading-relaxed`}
        />
        <div className="grid grid-cols-2 gap-3 text-xs">
          <label className="space-y-1.5">
            <span className="text-fg-subtle">Source type</span>
            <select value={type} onChange={(e) => setType(e.target.value as SourceType)} className={FIELD}>
              {["chat", "document", "system_log", "api", "user"].map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
          </label>
          <label className="space-y-1.5">
            <span className="text-fg-subtle">Source name</span>
            <input value={name} onChange={(e) => setName(e.target.value)} className={FIELD} />
          </label>
          <label className="space-y-1.5">
            <span className="flex justify-between text-fg-subtle">
              Trust <span className="font-mono text-fg-muted">{trust.toFixed(2)}</span>
            </span>
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={trust}
              onChange={(e) => setTrust(Number(e.target.value))}
              className="w-full"
            />
          </label>
          <label className="space-y-1.5">
            <span className="text-fg-subtle">Observed on (optional)</span>
            <input type="date" value={date} onChange={(e) => setDate(e.target.value)} className={FIELD} />
          </label>
        </div>
        <button
          type="button"
          onClick={submit}
          disabled={busy || !text.trim()}
          className="flex h-9 w-full items-center justify-center gap-2 rounded-lg bg-accent text-sm font-medium text-white transition hover:bg-accent-hover disabled:opacity-50"
        >
          {busy ? (
            <>
              <Spinner /> Extracting and resolving…
            </>
          ) : (
            "Extract and add to memory"
          )}
        </button>
      </div>

      {error && <div className="rounded-xl bg-rose-500/10 px-3.5 py-2.5 text-sm text-rose-200 ring-1 ring-rose-400/20">{error}</div>}

      {result && (
        <div className="space-y-3 border-t border-line pt-5">
          <div className="text-xs text-fg-subtle">
            Stored as source <span className="font-mono text-fg-muted">{result.source.short_id}</span> ·{" "}
            {result.results.length} fact{result.results.length === 1 ? "" : "s"} extracted
          </div>
          {result.results.length === 0 && <div className="text-sm text-fg-muted">No facts found in this text.</div>}
          {result.results.map((r, i) => (
            <div key={i} className="space-y-2 rounded-xl border border-line bg-ink-850 p-3.5">
              <div className="flex items-center gap-2">
                <FactChip id={r.fact.short_id} onClick={onSelectFact} />
                <span className="flex-1 text-sm text-fg">{r.fact.label}</span>
                <StatusBadge status={r.fact.status} />
              </div>
              {r.log.map((entry) => (
                <div key={entry.id} className="flex items-start gap-2 text-xs leading-relaxed text-fg-muted">
                  <ActionBadge action={entry.action} />
                  <span className="flex-1">{withFactLinks(entry.reason, onSelectFact)}</span>
                  <span className="shrink-0 text-[11px] text-fg-subtle">{DECIDER[entry.decided_by] ?? entry.decided_by}</span>
                </div>
              ))}
            </div>
          ))}
          {result.flagged.length > 0 && (
            <div className="rounded-xl bg-amber-500/10 p-3.5 text-xs text-amber-100 ring-1 ring-amber-400/20">
              <div className="mb-1.5 flex items-center gap-2 font-semibold">
                <Icon name="alert" className="h-3.5 w-3.5" />
                Dependency propagation: these facts now need review
              </div>
              {result.flagged.map((f) => (
                <div key={f.id} className="mt-1">
                  <FactChip id={f.short_id} onClick={onSelectFact} /> {f.label}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
