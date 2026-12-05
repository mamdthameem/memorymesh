// Everything about one fact: why it has its status, where it came from (provenance), how it
// changed over time (history), what it is linked to, and every decision made about it.
import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import type { FactDetail } from "../types";
import {
  ActionBadge,
  ConfidenceBar,
  DECIDER,
  Icon,
  STATUS_COLORS,
  Spinner,
  StatusBadge,
  day,
  window_,
  withFactLinks,
} from "../ui";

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
    <aside className="absolute inset-y-0 right-0 z-20 flex w-[440px] max-w-full flex-col border-l border-line-strong bg-ink-900 shadow-[-24px_0_48px_rgb(0_0_0/0.45)]">
      <div className="flex items-center justify-between border-b border-line px-5 py-3">
        <div className="text-[13px] font-medium text-fg-muted">Fact details</div>
        <button
          type="button"
          onClick={onClose}
          className="rounded-md p-1 text-fg-subtle transition hover:bg-ink-800 hover:text-fg"
          aria-label="Close"
        >
          <Icon name="close" className="h-4 w-4" />
        </button>
      </div>
      <div className="flex-1 space-y-6 overflow-y-auto px-5 py-5 text-sm">
        {error && <div className="rounded-xl bg-rose-500/10 px-3.5 py-2.5 text-rose-200 ring-1 ring-rose-400/20">{error}</div>}
        {(!detail || stale) && !error && (
          <div className="flex items-center gap-2 text-xs text-fg-subtle">
            <Spinner /> Loading…
          </div>
        )}
        {f && !stale && detail && (
          <>
            <section className="space-y-3">
              <div className="flex items-center gap-2.5">
                <span className="font-mono text-base font-semibold text-accent-text">{f.short_id}</span>
                <StatusBadge status={f.status} />
              </div>
              <div className="text-lg font-semibold leading-snug tracking-tight text-fg">
                {f.subject} <span className="font-normal text-fg-muted">{f.predicate.replaceAll("_", " ")}</span>{" "}
                {f.object}
              </div>
              {Object.keys(f.context).length > 0 && (
                <div className="flex gap-1">
                  {Object.entries(f.context).map(([k, v]) => (
                    <span key={k} className="rounded-md bg-white/5 px-1.5 py-0.5 font-mono text-[11px] text-fg-muted ring-1 ring-line">
                      {k}={v}
                    </span>
                  ))}
                </div>
              )}
              {f.status_reason && (
                <div className="rounded-lg bg-white/[0.03] px-3 py-2 text-xs leading-relaxed text-fg-muted ring-1 ring-line">
                  {withFactLinks(f.status_reason, onSelectFact)}
                </div>
              )}
              <dl className="grid grid-cols-[120px_1fr] items-center gap-y-2 text-xs">
                <dt className="text-fg-subtle">Valid (world time)</dt>
                <dd className="text-fg">{window_(f.valid_from, f.valid_to)}</dd>
                <dt className="text-fg-subtle">Recorded (system)</dt>
                <dd className="text-fg">
                  {day(f.recorded_at)}
                  {f.retracted_at ? ` · retracted ${day(f.retracted_at)}` : ""}
                </dd>
                <dt className="text-fg-subtle">Confidence</dt>
                <dd>
                  <ConfidenceBar value={f.confidence} />
                </dd>
              </dl>
            </section>

            <Section title={`Provenance · ${detail.sources.length} source${detail.sources.length === 1 ? "" : "s"}`}>
              {detail.sources.map((s) => (
                <div key={s.id} className="space-y-2 rounded-xl border border-line bg-ink-850 p-3">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium text-fg">
                      {s.name} <span className="font-normal text-fg-subtle">· {s.type}</span>
                    </span>
                    <span className="font-mono text-fg-muted">trust {s.trust.toFixed(2)}</span>
                  </div>
                  {s.raw_snippet && (
                    <blockquote className="border-l-2 border-accent/50 pl-2.5 text-xs italic leading-relaxed text-fg-muted">
                      {s.raw_snippet}
                    </blockquote>
                  )}
                  <div className="text-[11px] text-fg-subtle">
                    {s.short_id} · observed {s.observed_at ? day(s.observed_at) : "date unknown"} · received {day(s.created_at)}
                  </div>
                </div>
              ))}
            </Section>

            <Section title="History of this property">
              <ol className="relative ml-1.5 space-y-1.5 border-l border-line-strong pl-4">
                {detail.history.map((h) => (
                  <li key={h.id} className="relative">
                    <span
                      className="absolute -left-[21px] top-2.5 h-2.5 w-2.5 rounded-full ring-[3px] ring-ink-900"
                      style={{ background: STATUS_COLORS[h.status] }}
                    />
                    <button
                      type="button"
                      onClick={() => onSelectFact(h.short_id)}
                      className={`w-full rounded-lg px-2.5 py-1.5 text-left text-xs transition hover:bg-ink-800 ${
                        h.id === f.id ? "bg-accent-soft ring-1 ring-accent/30" : ""
                      }`}
                    >
                      <span className="font-mono font-medium text-accent-text">{h.short_id}</span>{" "}
                      <span className={`font-semibold ${h.status === "rejected" ? "text-fg-subtle line-through" : "text-fg"}`}>
                        {h.object}
                      </span>
                      {Object.keys(h.context).length > 0 && (
                        <span className="text-fg-subtle"> {Object.entries(h.context).map(([k, v]) => `${k}=${v}`).join(" ")}</span>
                      )}
                      <div className="mt-0.5 text-[11px] text-fg-subtle">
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
                      className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs transition hover:bg-ink-800"
                    >
                      <span className="w-24 shrink-0 text-fg-subtle">{r.label}</span>
                      <span className="font-mono font-medium text-accent-text">{r.fact.short_id}</span>
                      <span className="flex-1 truncate text-fg-muted">{r.fact.label}</span>
                      <StatusBadge status={r.fact.status} />
                    </button>
                  ) : null,
                )}
              </Section>
            )}

            {detail.log.length > 0 && (
              <Section title="Decisions about this fact">
                <div className="space-y-3">
                  {detail.log.map((e) => (
                    <div key={e.id} className="space-y-1 text-xs">
                      <div className="flex items-center gap-2">
                        <ActionBadge action={e.action} />
                        <span className="text-[11px] text-fg-subtle">
                          by {DECIDER[e.decided_by] ?? e.decided_by} · {day(e.timestamp)}
                          {e.source_name ? ` · ${e.source_name}` : ""}
                        </span>
                      </div>
                      <div className="leading-relaxed text-fg-muted">{withFactLinks(e.reason, onSelectFact)}</div>
                    </div>
                  ))}
                </div>
              </Section>
            )}

            {detail.conflicts.length > 0 && (
              <Section title="Conflicts">
                {detail.conflicts.map((c) => (
                  <div key={c.id} className="text-xs text-fg-muted">
                    <span className="font-mono font-medium text-rose-300">{c.short_id}</span>{" "}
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
    <section className="space-y-2.5 border-t border-line pt-5">
      <h3 className="text-xs font-semibold text-fg-muted">{title}</h3>
      {children}
    </section>
  );
}
