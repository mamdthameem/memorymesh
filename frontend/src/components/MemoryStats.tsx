// The strip under the timeline: how much of the memory is true at the chosen moment and how the
// facts split by status (this doubles as the colour legend of the graph). EdgeLegend explains
// the edge styles in a corner of the graph, with a "What it means" panel for first-time visitors.
import { useMemo, useState } from "react";
import type { FactStatus, GraphResponse } from "../types";
import { Icon, STATUS_COLORS, STATUS_LABEL } from "../ui";
import { isValidAt } from "./GraphView";

const ORDER: FactStatus[] = ["active", "superseded", "needs_review", "conflicted", "rejected"];

/** One plain sentence per status, for tooltips and the "What it means" panel. */
const STATUS_MEANING: Record<FactStatus, string> = {
  active: "believed true now.",
  superseded: "was true until newer information replaced it; kept with its dates, never deleted.",
  needs_review: "something it depends on changed, so it may no longer hold.",
  conflicted: "credible sources disagree and no rule could decide; waiting in the Conflict Inbox.",
  rejected: "lost against a more trusted fact or a person's decision; kept for the record.",
};

const EDGES: { color: string; label: string; dashed?: boolean; meaning: string }[] = [
  { color: "#5a5a7a", label: "supersedes", meaning: "the newer fact replaced the older one." },
  { color: "#22b8cf", label: "refines", meaning: "a more precise version of an earlier fact." },
  { color: "#f59e0b", label: "depends on", dashed: true, meaning: "this fact only holds while the other one does." },
  { color: "#f43f5e", label: "conflicts", dashed: true, meaning: "these two facts cannot both be true." },
];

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

      <div className="flex flex-wrap items-center gap-x-3.5 gap-y-1.5">
        <span className="flex items-center gap-1.5 text-fg-muted" title="entity: a server, library, team or region the memory knows about.">
          <EntitySwatch />
          entity
        </span>
        {ORDER.map((s) => (
          <span key={s} className="flex items-center gap-1.5 text-fg-muted" title={`${STATUS_LABEL[s]}: ${STATUS_MEANING[s]}`}>
            <Swatch status={s} />
            {STATUS_LABEL[s]}
            <span className="font-medium text-fg">{stats.byStatus[s]}</span>
          </span>
        ))}
      </div>
    </div>
  );
}

/** What the edge styles mean, shown in a corner of the graph, plus the full explanation on demand. */
export function EdgeLegend() {
  const [open, setOpen] = useState(false);
  return (
    <div className="relative flex flex-col items-end">
      {open && <Meanings onClose={() => setOpen(false)} />}
      <div className="flex items-center gap-x-4 rounded-lg bg-ink-950/80 py-1 pl-3 pr-1 text-[11px] text-fg-subtle ring-1 ring-line backdrop-blur">
        {EDGES.map((e) => (
          <EdgeKey key={e.label} color={e.color} label={e.label} dashed={e.dashed} />
        ))}
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          className={`flex items-center gap-1 rounded-md px-2 py-1 font-medium transition hover:bg-ink-800 hover:text-fg ${
            open ? "bg-ink-800 text-fg" : "text-fg-muted"
          }`}
          aria-expanded={open}
        >
          <Icon name="info" className="h-3.5 w-3.5" />
          What it means
        </button>
      </div>
    </div>
  );
}

/** Everything a first-time visitor needs to read the graph, in one panel. */
function Meanings({ onClose }: { onClose: () => void }) {
  return (
    <div className="absolute bottom-full right-0 mb-2 w-[400px] rounded-xl bg-ink-850 p-4 text-xs shadow-2xl shadow-black/60 ring-1 ring-line-strong">
      <div className="mb-3 flex items-center justify-between">
        <span className="text-[13px] font-semibold text-fg">How to read the graph</span>
        <button
          type="button"
          onClick={onClose}
          className="rounded p-0.5 text-fg-subtle hover:bg-ink-800 hover:text-fg"
          aria-label="Close"
        >
          <Icon name="close" className="h-4 w-4" />
        </button>
      </div>
      <dl className="space-y-2 leading-relaxed text-fg-muted">
        <Row swatch={<EntitySwatch />} term="Thing">
          a server, library, team or region the memory knows about.
        </Row>
        <Row swatch={<Swatch status="active" />} term="Fact (F1, F2…)">
          one statement about a thing, e.g. "runs Python version 3.12". Versions of the same property run left to
          right in time; the colour is its status.
        </Row>
      </dl>
      <div className="mb-1.5 mt-4 text-[11px] font-semibold text-fg-subtle">Status of a fact</div>
      <dl className="space-y-1.5 leading-relaxed text-fg-muted">
        {ORDER.map((s) => (
          <Row key={s} swatch={<Swatch status={s} />} term={STATUS_LABEL[s]}>
            {STATUS_MEANING[s]}
          </Row>
        ))}
        <Row swatch={<span className="h-3 w-4 rounded-[3px] border border-white/30 opacity-30" />} term="faded">
          not true at the moment chosen on the timeline.
        </Row>
      </dl>
      <div className="mb-1.5 mt-4 text-[11px] font-semibold text-fg-subtle">Lines</div>
      <dl className="space-y-1.5 leading-relaxed text-fg-muted">
        {EDGES.map((e) => (
          <Row
            key={e.label}
            swatch={<span className="w-4" style={{ borderTop: `1.5px ${e.dashed ? "dashed" : "solid"} ${e.color}` }} />}
            term={e.label}
          >
            {e.meaning}
          </Row>
        ))}
      </dl>
    </div>
  );
}

function Row({ swatch, term, children }: { swatch: React.ReactNode; term: string; children: React.ReactNode }) {
  return (
    <div className="flex items-start gap-2.5">
      <span className="mt-[3px] flex w-4 shrink-0 justify-center">{swatch}</span>
      <div>
        <dt className="inline font-medium text-fg">{term}: </dt>
        <dd className="inline">{children}</dd>
      </div>
    </div>
  );
}

function Swatch({ status }: { status: FactStatus }) {
  return (
    <span
      className="h-3 w-4 shrink-0 rounded-[3px]"
      style={{
        background: `${STATUS_COLORS[status]}29`,
        border: `1px ${status === "rejected" ? "dashed" : "solid"} ${STATUS_COLORS[status]}`,
      }}
    />
  );
}

function EntitySwatch() {
  return <span className="h-3 w-4 shrink-0 rounded-[3px] border border-[#6b6cf0] bg-[#15152a]" />;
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
