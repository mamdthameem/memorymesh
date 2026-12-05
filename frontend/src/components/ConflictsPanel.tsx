// Conflict Inbox: pairs of credible facts that cannot both be true and that no rule could
// settle. A human picks the winner (the loser is rejected, never deleted) or says both are true.
import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import type { Conflict, Fact } from "../types";
import { ConfidenceBar, FactChip, Spinner, StatusBadge, Toggle, niceDate, window_ } from "../ui";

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
    <div className="h-full space-y-4 overflow-y-auto px-5 py-5">
      <div>
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-base font-semibold tracking-tight text-fg">Conflict Inbox</h2>
          <Toggle checked={showResolved} onChange={setShowResolved}>
            Show resolved
          </Toggle>
        </div>
        <p className="mt-1.5 text-[13px] leading-relaxed text-fg-muted">
          Credible sources disagree and no rule can decide. You pick what is true; the losing fact is kept as
          rejected and the decision is logged.
        </p>
      </div>
      {error && <div className="rounded-xl bg-rose-500/10 px-3.5 py-2.5 text-sm text-rose-200 ring-1 ring-rose-400/20">{error}</div>}
      {conflicts?.length === 0 && (
        <div className="rounded-xl border border-dashed border-line-strong p-8 text-center">
          <div className="text-sm font-medium text-fg">No open conflicts</div>
          <p className="mt-1 text-xs text-fg-subtle">Every disagreement has been settled by a rule or by you.</p>
        </div>
      )}
      {conflicts?.map((c) => (
        <div
          key={c.id}
          className={`space-y-3 rounded-xl border p-4 ${
            c.resolved_at ? "border-line bg-ink-850/50 opacity-75" : "border-rose-400/25 bg-ink-850"
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-2 text-xs font-medium text-rose-300">
              <span className={`h-1.5 w-1.5 rounded-full ${c.resolved_at ? "bg-fg-subtle" : "bg-rose-400"}`} />
              Conflict {c.short_id}
            </span>
            <span className="text-[11px] text-fg-subtle">
              {c.resolved_at ? `Resolved ${niceDate(c.resolved_at)}: ${c.resolution}` : `Opened ${niceDate(c.created_at)}`}
            </span>
          </div>
          <p className="text-xs leading-relaxed text-fg-muted">{c.reason}</p>
          <div className="grid grid-cols-2 gap-2.5">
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
                      className="h-8 w-full rounded-lg bg-accent text-xs font-medium text-white transition hover:bg-accent-hover disabled:opacity-50"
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
              className="h-8 w-full rounded-lg text-xs font-medium text-fg-muted ring-1 ring-line-strong transition hover:bg-ink-800 hover:text-fg disabled:opacity-50"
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
    <div className="flex flex-col gap-2 rounded-lg border border-line bg-ink-900 p-3">
      <div className="flex items-center justify-between gap-2">
        <FactChip id={fact.short_id} onClick={onOpen} />
        <StatusBadge status={fact.status} />
      </div>
      <div className="text-[15px] font-semibold text-fg">{fact.object}</div>
      <div className="text-[11px] text-fg-subtle">
        {fact.subject} · {fact.predicate.replaceAll("_", " ")}
      </div>
      <div className="text-[11px] text-fg-subtle">{window_(fact.valid_from, fact.valid_to)}</div>
      <ConfidenceBar value={fact.confidence} />
      <div className="space-y-0.5 text-[11px] text-fg-muted">
        {fact.sources.map((s) => (
          <div key={s.id}>
            {s.name} <span className="text-fg-subtle">({s.type}, trust {s.trust.toFixed(2)})</span>
          </div>
        ))}
      </div>
      <div className="mt-auto pt-1">{action}</div>
    </div>
  );
}
