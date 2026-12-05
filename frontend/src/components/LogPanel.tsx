// The decision trace: every resolution the engine (or a user) made, newest first, with reasons.
import { useEffect, useState } from "react";
import { api } from "../api";
import type { LogEntry } from "../types";
import { ActionBadge, DECIDER, FactChip, niceDate, withFactLinks } from "../ui";

interface Props {
  version: number;
  onSelectFact: (id: string) => void;
}

const DECIDER_STYLE: Record<string, string> = {
  rule: "text-fg-subtle",
  llm: "text-fuchsia-300",
  user: "text-emerald-300",
};

export function LogPanel({ version, onSelectFact }: Props) {
  const [entries, setEntries] = useState<LogEntry[] | null>(null);
  const [filter, setFilter] = useState("ALL");

  useEffect(() => {
    api.log().then(setEntries).catch(() => setEntries([]));
  }, [version]);

  const actions = ["ALL", ...new Set(entries?.map((e) => e.action) ?? [])];
  const shown = entries?.filter((e) => filter === "ALL" || e.action === filter) ?? [];

  return (
    <div className="flex h-full flex-col">
      <div className="border-b border-line px-5 pb-3 pt-5">
        <h2 className="text-base font-semibold tracking-tight text-fg">Decision log</h2>
        <p className="mt-1.5 text-[13px] leading-relaxed text-fg-muted">
          Every decision the engine or a user made, newest first, with its reason.
        </p>
        <div className="mt-3 flex flex-wrap gap-1">
          {actions.map((a) => (
            <button
              key={a}
              type="button"
              onClick={() => setFilter(a)}
              className={`rounded-md px-2 py-1 text-[11px] font-medium transition ${
                filter === a ? "bg-accent-soft text-accent-text ring-1 ring-accent/30" : "text-fg-subtle hover:bg-ink-800 hover:text-fg"
              }`}
            >
              {a === "ALL" ? "All" : a}
            </button>
          ))}
        </div>
      </div>
      <ol className="flex-1 divide-y divide-line overflow-y-auto">
        {entries?.length === 0 && <li className="px-5 py-4 text-sm text-fg-subtle">No decisions yet.</li>}
        {shown.map((e) => (
          <li key={e.id} className="space-y-1.5 px-5 py-3.5 text-xs">
            <div className="flex items-center gap-1.5">
              <ActionBadge action={e.action} />
              {e.new_fact_short_id && <FactChip id={e.new_fact_short_id} onClick={onSelectFact} />}
              {e.candidate_fact_short_id && (
                <>
                  <span className="text-fg-subtle">vs</span>
                  <FactChip id={e.candidate_fact_short_id} onClick={onSelectFact} />
                </>
              )}
              <span className="ml-auto truncate text-[11px] text-fg-subtle">
                <span className={`font-medium ${DECIDER_STYLE[e.decided_by]}`}>{DECIDER[e.decided_by] ?? e.decided_by}</span>
                {e.source_name ? ` · ${e.source_name}` : ""} · {niceDate(e.timestamp)}
              </span>
            </div>
            <div className="text-fg-muted">{e.new_fact_summary}</div>
            <div className="leading-relaxed text-fg">{withFactLinks(e.reason, onSelectFact)}</div>
          </li>
        ))}
      </ol>
    </div>
  );
}
