// Conflict Inbox: pairs of credible facts that cannot both be true and that no rule could
// settle. A human picks the winner (the loser is rejected, never deleted) or says both are true.
import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import type { Conflict, Fact } from "../types";
import { ConfidenceBar, Spinner, StatusBadge, day, window_ } from "../ui";

interface Props {
  version: number;
  onChanged: () => void;
  onSelectFact: (id: string) => void;
}

export function ConflictsPanel({ version, onChanged, onSelectFact }: Props) {
  const [conflicts, setConflicts] = useState<Conflict[] | null>(null);
  const [showResolved, setShowResolved] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .conflicts(showResolved)
      .then(setConflicts)
      .catch((e) => setError(String(e.message ?? e)));
  }, [version, showResolved]);

  async function resolve(conflict: Conflict, winner: string | null) {
    setBusy(conflict.id);
    setError("");
    try {
      await api.resolveConflict(conflict.id, winner);
      onChanged();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="h-full space-y-3 overflow-y-auto p-4">
      <div className="flex items-center justify-between">
        <p className="text-xs text-slate-500">
          Credible sources disagree and no rule can decide. You decide; the decision is logged.
        </p>
        <label className="flex shrink-0 items-center gap-1 text-[11px] text-slate-500">
          <input type="checkbox" checked={showResolved} onChange={(e) => setShowResolved(e.target.checked)} />
          resolved too
        </label>
      </div>
      {error && <div className="rounded-md bg-rose-50 px-3 py-2 text-sm text-rose-800">{error}</div>}
      {conflicts?.length === 0 && (
        <div className="rounded-lg bg-white p-6 text-center text-sm text-slate-500 ring-1 ring-slate-200">
          Inbox zero: no open conflicts.
        </div>
      )}
      {conflicts?.map((c) => (
        <div key={c.id} className={`space-y-2 rounded-lg bg-white p-3 shadow-sm ring-1 ${c.resolved_at ? "opacity-70 ring-slate-200" : "ring-rose-200"}`}>
          <div className="flex items-center justify-between">
            <span className="font-mono text-xs font-semibold text-rose-700">{c.short_id}</span>
            <span className="text-[11px] text-slate-400">
              {c.resolved_at ? `resolved ${day(c.resolved_at)}: ${c.resolution}` : `opened ${day(c.created_at)}`}
            </span>
          </div>
          <p className="text-xs text-slate-600">{c.reason}</p>
          <div className="grid grid-cols-2 gap-2">
            {c.facts.map((f) => (
              <FactCard
                key={f.id}
                fact={f}
                onOpen={() => onSelectFact(f.short_id)}
                action={
                  c.resolved_at ? null : (
                    <button
                      type="button"
                      disabled={busy !== null}
                      onClick={() => resolve(c, f.id)}
                      className="w-full rounded-md bg-indigo-600 py-1 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                    >
                      {busy === c.id ? <Spinner /> : `Keep ${f.short_id}`}
                    </button>
                  )
                }
              />
            ))}
          </div>
          {!c.resolved_at && (
            <button
              type="button"
              disabled={busy !== null}
              onClick={() => resolve(c, null)}
              className="w-full rounded-md py-1 text-xs font-medium text-slate-700 ring-1 ring-slate-300 hover:bg-slate-50 disabled:opacity-50"
            >
              Both are true (coexist)
            </button>
          )}
        </div>
      ))}
    </div>
  );
}

function FactCard({ fact, onOpen, action }: { fact: Fact; onOpen: () => void; action: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5 rounded-md bg-slate-50 p-2 ring-1 ring-slate-200">
      <div className="flex items-center justify-between">
        <button type="button" onClick={onOpen} className="font-mono text-xs font-semibold text-indigo-700 hover:underline">
          {fact.short_id}
        </button>
        <StatusBadge status={fact.status} />
      </div>
      <div className="text-sm font-semibold text-slate-800">{fact.object}</div>
      <div className="text-[11px] text-slate-500">
        {fact.subject} · {fact.predicate}
      </div>
      <div className="text-[11px] text-slate-500">{window_(fact.valid_from, fact.valid_to)}</div>
      <ConfidenceBar value={fact.confidence} />
      <div className="text-[11px] text-slate-600">
        {fact.sources.map((s) => (
          <div key={s.id}>
            {s.name} <span className="text-slate-400">({s.type}, trust {s.trust.toFixed(2)})</span>
          </div>
        ))}
      </div>
      <div className="mt-auto">{action}</div>
    </div>
  );
}
