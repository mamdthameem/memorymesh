// Everything about one fact: why it has its status, where it came from (provenance), how it
// changed over time (history), what it is linked to, and every decision made about it.
import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import type { FactDetail } from "../types";
import { ActionBadge, ConfidenceBar, STATUS_COLORS, Spinner, StatusBadge, day, window_, withFactLinks } from "../ui";

interface Props {
  factId: string;
  version: number;
  onClose: () => void;
  onSelectFact: (id: string) => void;
}

export function FactDrawer({ factId, version, onClose, onSelectFact }: Props) {
  const [detail, setDetail] = useState<FactDetail | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    setError("");
    api
      .fact(factId)
      .then((d) => live && setDetail(d))
      .catch((e) => live && setError(e instanceof ApiError ? e.message : String(e)));
    return () => {
      live = false;
    };
  }, [factId, version]);

  const f = detail?.fact;
  const stale = detail && f && f.id !== factId && f.short_id !== factId;

  return (
    <aside className="absolute inset-y-0 right-0 z-20 flex w-[440px] max-w-full flex-col border-l border-slate-200 bg-white shadow-2xl">
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
        <div className="text-xs uppercase tracking-wide text-slate-400">Fact</div>
        <button type="button" onClick={onClose} className="rounded px-2 text-lg leading-none text-slate-400 hover:bg-slate-100 hover:text-slate-700" aria-label="Close">
          ×
        </button>
      </div>
      <div className="flex-1 space-y-5 overflow-y-auto px-4 py-4 text-sm">
        {error && <div className="rounded-md bg-rose-50 px-3 py-2 text-rose-800">{error}</div>}
        {(!detail || stale) && !error && (
          <div className="text-slate-400">
            <Spinner /> loading…
          </div>
        )}
        {f && !stale && detail && (
          <>
            <section className="space-y-2">
              <div className="flex items-center gap-2">
                <span className="font-mono text-base font-bold text-indigo-700">{f.short_id}</span>
                <StatusBadge status={f.status} />
              </div>
              <div className="text-base font-semibold text-slate-900">
                {f.subject} <span className="font-normal text-slate-500">{f.predicate.replaceAll("_", " ")}</span>{" "}
                {f.object}
              </div>
              {Object.keys(f.context).length > 0 && (
                <div className="flex gap-1">
                  {Object.entries(f.context).map(([k, v]) => (
                    <span key={k} className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600">
                      {k}={v}
                    </span>
                  ))}
                </div>
              )}
              {f.status_reason && (
                <div className="rounded-md bg-slate-50 px-3 py-2 text-xs text-slate-700 ring-1 ring-slate-200">
                  {withFactLinks(f.status_reason, onSelectFact)}
                </div>
              )}
              <dl className="grid grid-cols-[110px_1fr] gap-y-1 text-xs">
                <dt className="text-slate-400">Valid (world)</dt>
                <dd className="text-slate-700">{window_(f.valid_from, f.valid_to)}</dd>
                <dt className="text-slate-400">Recorded (system)</dt>
                <dd className="text-slate-700">
                  {day(f.recorded_at)}
                  {f.retracted_at ? ` · retracted ${day(f.retracted_at)}` : ""}
                </dd>
                <dt className="text-slate-400">Confidence</dt>
                <dd>
                  <ConfidenceBar value={f.confidence} />
                </dd>
              </dl>
            </section>

            <Section title={`Provenance (${detail.sources.length} source${detail.sources.length === 1 ? "" : "s"})`}>
              {detail.sources.map((s) => (
                <div key={s.id} className="space-y-1 rounded-md bg-slate-50 p-2 ring-1 ring-slate-200">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-slate-800">
                      {s.name} <span className="font-normal text-slate-400">· {s.type}</span>
                    </span>
                    <span className="font-mono text-slate-500">trust {s.trust.toFixed(2)}</span>
                  </div>
                  {s.raw_snippet && (
                    <blockquote className="border-l-2 border-slate-300 pl-2 text-xs italic text-slate-600">
                      {s.raw_snippet}
                    </blockquote>
                  )}
                  <div className="text-[10px] text-slate-400">
                    {s.short_id} · observed {s.observed_at ? day(s.observed_at) : "date unknown"} · received {day(s.created_at)}
                  </div>
                </div>
              ))}
            </Section>

            <Section title="History of this property">
              <ol className="relative ml-1.5 space-y-2 border-l border-slate-200 pl-4">
                {detail.history.map((h) => (
                  <li key={h.id} className="relative">
                    <span
                      className="absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full ring-2 ring-white"
                      style={{ background: STATUS_COLORS[h.status] }}
                    />
                    <button
                      type="button"
                      onClick={() => onSelectFact(h.short_id)}
                      className={`w-full rounded px-2 py-1 text-left text-xs hover:bg-slate-50 ${h.id === f.id ? "bg-indigo-50 ring-1 ring-indigo-200" : ""}`}
                    >
                      <span className="font-mono font-semibold text-indigo-700">{h.short_id}</span>{" "}
                      <span className={`font-semibold ${h.status === "rejected" ? "text-slate-400 line-through" : "text-slate-800"}`}>
                        {h.object}
                      </span>
                      {Object.keys(h.context).length > 0 && (
                        <span className="text-slate-400"> {Object.entries(h.context).map(([k, v]) => `${k}=${v}`).join(" ")}</span>
                      )}
                      <div className="text-[11px] text-slate-500">
                        {window_(h.valid_from, h.valid_to)} · {h.status.replace("_", " ")}
                      </div>
                    </button>
                  </li>
                ))}
              </ol>
            </Section>

            {detail.relations.length > 0 && (
              <Section title="Linked facts">
                {detail.relations.map((r, i) =>
                  r.fact ? (
                    <button
                      key={i}
                      type="button"
                      onClick={() => onSelectFact(r.fact!.short_id)}
                      className="flex w-full items-center gap-2 rounded px-2 py-1 text-left text-xs hover:bg-slate-50"
                    >
                      <span className="w-24 shrink-0 text-slate-400">{r.label}</span>
                      <span className="font-mono font-semibold text-indigo-700">{r.fact.short_id}</span>
                      <span className="flex-1 truncate text-slate-700">{r.fact.label}</span>
                      <StatusBadge status={r.fact.status} />
                    </button>
                  ) : null,
                )}
              </Section>
            )}

            {detail.log.length > 0 && (
              <Section title="Decisions about this fact">
                {detail.log.map((e) => (
                  <div key={e.id} className="space-y-0.5 text-xs">
                    <div className="flex items-center gap-2">
                      <ActionBadge action={e.action} />
                      <span className="text-[10px] uppercase text-slate-400">
                        by {e.decided_by} · {day(e.timestamp)}
                        {e.source_name ? ` · ${e.source_name}` : ""}
                      </span>
                    </div>
                    <div className="text-slate-700">{withFactLinks(e.reason, onSelectFact)}</div>
                  </div>
                ))}
              </Section>
            )}

            {detail.conflicts.length > 0 && (
              <Section title="Conflicts">
                {detail.conflicts.map((c) => (
                  <div key={c.id} className="text-xs text-slate-700">
                    <span className="font-mono font-semibold text-rose-700">{c.short_id}</span>{" "}
                    {c.facts.map((x) => x.short_id).join(" vs ")} ·{" "}
                    {c.resolved_at ? `resolved: ${c.resolution}` : "open in the Conflict Inbox"}
                  </div>
                ))}
              </Section>
            )}
          </>
        )}
      </div>
    </aside>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-2">
      <h3 className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">{title}</h3>
      {children}
    </section>
  );
}
