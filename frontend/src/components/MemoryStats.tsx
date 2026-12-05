// The strip under the timeline: how much of the memory is true at the chosen moment and how the
// facts split by status (this doubles as the colour legend of the graph). EdgeLegend explains
// the edge styles in a corner of the graph.
import { useMemo } from "react";
import type { FactStatus, GraphResponse } from "../types";
import { STATUS_COLORS, STATUS_LABEL } from "../ui";
import { isValidAt } from "./GraphView";

const ORDER: FactStatus[] = ["active", "superseded", "needs_review", "conflicted", "rejected"];

export function MemoryStats({ graph, asOf }: { graph: GraphResponse | null; asOf: Date | null }) {
  const stats = useMemo(() => {
    const facts = (graph?.nodes ?? []).map((n) => n.data).filter((d) => d.kind === "fact");
    const at = asOf ?? new Date();
    const byStatus = Object.fromEntries(ORDER.map((s) => [s, 0])) as Record<FactStatus, number>;
    for (const f of facts) if (f.status) byStatus[f.status] += 1;
    return {
      total: facts.length,
      trueThen: facts.filter((f) => isValidAt(f, at, asOf === null)).length,
      entities: new Set(facts.map((f) => f.subject_id)).size,
      byStatus,
    };
  }, [graph, asOf]);

  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-3 border-t border-line px-5 py-3 text-xs">
      <div className="flex items-baseline gap-5">
        <Stat value={`${stats.trueThen}`} suffix={`/ ${stats.total}`} label={asOf ? "facts true then" : "facts true now"} />
        <Stat value={`${stats.entities}`} label={stats.entities === 1 ? "entity" : "entities"} />
      </div>

      <span className="hidden h-8 w-px bg-line md:block" />

      <div className="flex flex-wrap items-center gap-x-3.5 gap-y-1.5" title="How the stored facts split by status today">
        <span className="flex items-center gap-1.5 text-fg-muted">
          <span className="h-3 w-4 rounded-[3px] border border-[#6b6cf0] bg-[#15152a]" />
          entity
        </span>
        {ORDER.map((s) => (
          <span key={s} className="flex items-center gap-1.5 text-fg-muted">
            <span
              className="h-3 w-4 rounded-[3px]"
              style={{
                background: `${STATUS_COLORS[s]}29`,
                border: `1px ${s === "rejected" ? "dashed" : "solid"} ${STATUS_COLORS[s]}`,
              }}
            />
            {STATUS_LABEL[s]}
            <span className="font-medium text-fg">{stats.byStatus[s]}</span>
          </span>
        ))}
      </div>
    </div>
  );
}

/** What the edge styles mean; shown in a corner of the graph. */
export function EdgeLegend() {
  return (
    <div className="pointer-events-none flex items-center gap-x-4 rounded-lg bg-ink-950/80 px-3 py-1.5 text-[11px] text-fg-subtle ring-1 ring-line backdrop-blur">
      <EdgeKey color="#5a5a7a" label="supersedes" />
      <EdgeKey color="#22b8cf" label="refines" />
      <EdgeKey color="#f59e0b" label="depends on" dashed />
      <EdgeKey color="#f43f5e" label="conflicts" dashed />
    </div>
  );
}

function Stat({ value, suffix, label }: { value: string; suffix?: string; label: string }) {
  return (
    <div>
      <div className="text-lg font-semibold leading-none tracking-tight text-fg tabular-nums">
        {value}
        {suffix && <span className="ml-1 text-sm font-normal text-fg-subtle">{suffix}</span>}
      </div>
      <div className="mt-1 text-[11px] text-fg-subtle">{label}</div>
    </div>
  );
}

function EdgeKey({ color, label, dashed = false }: { color: string; label: string; dashed?: boolean }) {
  return (
    <span className="flex items-center gap-1.5">
      <span className="w-5" style={{ borderTop: `1.5px ${dashed ? "dashed" : "solid"} ${color}` }} />
      {label}
    </span>
  );
}
