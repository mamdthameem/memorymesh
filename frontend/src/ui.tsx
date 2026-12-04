// Small shared pieces: colors per status/action, date formatting, badges, citation rendering.
import type { ReactNode } from "react";
import type { Action, FactStatus } from "./types";

export const STATUS_COLORS: Record<FactStatus, string> = {
  active: "#059669",
  superseded: "#94a3b8",
  conflicted: "#e11d48",
  needs_review: "#d97706",
  rejected: "#52525b",
};

export const STATUS_LABEL: Record<FactStatus, string> = {
  active: "active",
  superseded: "superseded",
  conflicted: "conflicted",
  needs_review: "needs review",
  rejected: "rejected",
};

const ACTION_CLASSES: Record<Action, string> = {
  NEW: "bg-sky-100 text-sky-800",
  DUPLICATE: "bg-teal-100 text-teal-800",
  SUPERSEDE: "bg-indigo-100 text-indigo-800",
  REFINE: "bg-cyan-100 text-cyan-800",
  COEXIST: "bg-emerald-100 text-emerald-800",
  CONFLICT: "bg-rose-100 text-rose-800",
  REJECT: "bg-zinc-200 text-zinc-800",
  HISTORICAL: "bg-violet-100 text-violet-800",
};

export function day(iso: string | null | undefined): string {
  return iso ? iso.slice(0, 10) : "?";
}

export function window_(from: string | null, to: string | null): string {
  return `${from ? day(from) : "unknown start"} → ${to ? day(to) : "now"}`;
}

export function StatusBadge({ status }: { status: FactStatus }) {
  return (
    <span
      className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium text-white"
      style={{ background: STATUS_COLORS[status] }}
    >
      {STATUS_LABEL[status]}
    </span>
  );
}

export function ActionBadge({ action }: { action: string }) {
  const cls = ACTION_CLASSES[action as Action] ?? "bg-slate-100 text-slate-700";
  return (
    <span className={`rounded px-1.5 py-0.5 font-mono text-[11px] font-semibold ${cls}`}>
      {action}
    </span>
  );
}

export function FactChip({ id, onClick }: { id: string; onClick: (id: string) => void }) {
  return (
    <button
      type="button"
      onClick={() => onClick(id)}
      className="mx-0.5 rounded bg-indigo-50 px-1 font-mono text-[11px] font-semibold text-indigo-700 ring-1 ring-indigo-200 hover:bg-indigo-100"
      title={`Open fact ${id}`}
    >
      {id}
    </button>
  );
}

/** Turn "runs 3.12 [F2]" into text with a clickable F2 chip. */
export function withCitations(text: string, onFact: (id: string) => void): ReactNode[] {
  return text.split(/(\[F\d+\])/g).map((part, i) => {
    const m = part.match(/^\[(F\d+)\]$/);
    return m ? <FactChip key={i} id={m[1]} onClick={onFact} /> : <span key={i}>{part}</span>;
  });
}

/** For reasons like "Superseded by F6 ('3.12')": every bare fact id becomes a chip. */
export function withFactLinks(text: string, onFact: (id: string) => void): ReactNode[] {
  return text.split(/\b(F\d+)\b/g).map((part, i) =>
    /^F\d+$/.test(part) ? <FactChip key={i} id={part} onClick={onFact} /> : <span key={i}>{part}</span>,
  );
}

export function ConfidenceBar({ value }: { value: number }) {
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-24 overflow-hidden rounded bg-slate-200">
        <div className="h-full bg-indigo-500" style={{ width: `${Math.round(value * 100)}%` }} />
      </div>
      <span className="font-mono text-xs text-slate-600">{value.toFixed(2)}</span>
    </div>
  );
}

export function Spinner() {
  return (
    <span className="inline-block h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-r-transparent align-[-2px]" />
  );
}
