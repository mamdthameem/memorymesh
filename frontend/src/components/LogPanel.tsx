// The decision trace: every resolution the engine (or a user) made, newest first, with reasons.
import { useEffect, useState } from "react";
import { api } from "../api";
import type { LogEntry } from "../types";
import { ActionBadge, FactChip, withFactLinks } from "../ui";

interface Props {
  version: number;
  onSelectFact: (id: string) => void;
}

const DECIDER_STYLE: Record<string, string> = {
  rule: "text-slate-500",
  llm: "text-fuchsia-700",
  user: "text-emerald-700",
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
      <div className="flex flex-wrap gap-1 border-b border-slate-200 bg-white px-4 py-2">
        {actions.map((a) => (
          <button
            key={a}
            type="button"
            onClick={() => setFilter(a)}
            className={`rounded px-2 py-0.5 font-mono text-[11px] ${filter === a ? "bg-slate-800 text-white" : "text-slate-600 hover:bg-slate-100"}`}
          >
            {a}
          </button>
        ))}
      </div>
      <ol className="flex-1 space-y-2 overflow-y-auto p-4">
        {entries?.length === 0 && <li className="text-sm text-slate-500">No decisions yet.</li>}
        {shown.map((e) => (
          <li key={e.id} className="rounded-lg bg-white p-2.5 text-xs shadow-sm ring-1 ring-slate-200">
            <div className="mb-1 flex items-center gap-2">
              <ActionBadge action={e.action} />
              {e.new_fact_short_id && <FactChip id={e.new_fact_short_id} onClick={onSelectFact} />}
              {e.candidate_fact_short_id && (
                <>
                  <span className="text-slate-400">vs</span>
                  <FactChip id={e.candidate_fact_short_id} onClick={onSelectFact} />
                </>
              )}
              <span className="ml-auto text-[10px] text-slate-400">
                <span className={`font-semibold uppercase ${DECIDER_STYLE[e.decided_by]}`}>{e.decided_by}</span>
                {e.source_name ? ` · ${e.source_name}` : ""} · {e.timestamp.slice(0, 16).replace("T", " ")}
              </span>
            </div>
            <div className="text-slate-500">{e.new_fact_summary}</div>
            <div className="text-slate-700">{withFactLinks(e.reason, onSelectFact)}</div>
          </li>
        ))}
      </ol>
    </div>
  );
}
