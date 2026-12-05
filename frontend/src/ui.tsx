// Small shared pieces: colors per status/action, date formatting, badges, citation chips,
// a toggle switch and a few line icons. Everything is styled for the dark theme in index.css.
import type { ReactNode } from "react";
import type { Action, FactStatus } from "./types";

/** Fill/outline color of each fact status (graph nodes, dots, badges). */
export const STATUS_COLORS: Record<FactStatus, string> = {
  active: "#10b981",
  superseded: "#64748b",
  conflicted: "#f43f5e",
  needs_review: "#f59e0b",
  rejected: "#52525b",
};

/** Lighter shade of the same hue, readable as text on the dark background. */
export const STATUS_TEXT: Record<FactStatus, string> = {
  active: "#6ee7b7",
  superseded: "#aab4c5",
  conflicted: "#fda4af",
  needs_review: "#fcd34d",
  rejected: "#a1a1aa",
};

export const STATUS_LABEL: Record<FactStatus, string> = {
  active: "active",
  superseded: "superseded",
  conflicted: "conflicted",
  needs_review: "needs review",
  rejected: "rejected",
};

const ACTION_CLASSES: Record<Action, string> = {
  NEW: "bg-sky-500/10 text-sky-300 ring-sky-400/20",
  DUPLICATE: "bg-teal-500/10 text-teal-300 ring-teal-400/20",
  SUPERSEDE: "bg-indigo-500/15 text-indigo-200 ring-indigo-400/25",
  REFINE: "bg-cyan-500/10 text-cyan-300 ring-cyan-400/20",
  COEXIST: "bg-emerald-500/10 text-emerald-300 ring-emerald-400/20",
  CONFLICT: "bg-rose-500/10 text-rose-300 ring-rose-400/25",
  REJECT: "bg-zinc-500/15 text-zinc-300 ring-zinc-400/20",
  HISTORICAL: "bg-violet-500/10 text-violet-300 ring-violet-400/20",
};

/** Who made a resolution decision, as shown in the log and the drawer. */
export const DECIDER: Record<string, string> = { rule: "rule", llm: "LLM judge", user: "user" };

/** Shared class for text inputs and selects on the dark panels. */
export const FIELD =
  "w-full rounded-lg border border-line-strong bg-ink-850 px-2.5 py-1.5 text-[13px] text-fg outline-none transition placeholder:text-fg-subtle focus:border-accent/70";

export function day(iso: string | null | undefined): string {
  return iso ? iso.slice(0, 10) : "?";
}

/** "Jun 15, 2026" */
export function niceDate(value: string | Date): string {
  const d = typeof value === "string" ? new Date(value) : value;
  return d.toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric", timeZone: "UTC" });
}

export function window_(from: string | null, to: string | null): string {
  return `${from ? day(from) : "unknown start"} → ${to ? day(to) : "now"}`;
}

export function StatusBadge({ status }: { status: FactStatus }) {
  return (
    <span
      className="inline-flex shrink-0 items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-medium"
      style={{
        background: `${STATUS_COLORS[status]}1f`,
        color: STATUS_TEXT[status],
        boxShadow: `inset 0 0 0 1px ${STATUS_COLORS[status]}40`,
      }}
    >
      <span className="h-1.5 w-1.5 rounded-full" style={{ background: STATUS_COLORS[status] }} />
      {STATUS_LABEL[status]}
    </span>
  );
}

export function ActionBadge({ action }: { action: string }) {
  const cls = ACTION_CLASSES[action as Action] ?? "bg-white/5 text-fg-muted ring-white/10";
  return (
    <span className={`shrink-0 rounded-md px-1.5 py-0.5 text-[10.5px] font-semibold tracking-wide ring-1 ${cls}`}>
      {action}
    </span>
  );
}

export function FactChip({ id, onClick }: { id: string; onClick: (id: string) => void }) {
  return (
    <button
      type="button"
      onClick={() => onClick(id)}
      className="mx-0.5 rounded-md bg-accent-soft px-1.5 py-px align-[1px] font-mono text-[11px] font-medium text-accent-text ring-1 ring-accent/30 transition hover:bg-accent/25"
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
      <div className="h-1 w-24 overflow-hidden rounded-full bg-white/10">
        <div className="h-full rounded-full bg-accent" style={{ width: `${Math.round(value * 100)}%` }} />
      </div>
      <span className="font-mono text-xs text-fg-muted">{value.toFixed(2)}</span>
    </div>
  );
}

export function Spinner() {
  return (
    <span className="inline-block h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-r-transparent align-[-2px]" />
  );
}

/** A labelled on/off switch (a styled checkbox, so it stays keyboard accessible). */
export function Toggle({
  checked,
  onChange,
  children,
  title,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  children: ReactNode;
  title?: string;
}) {
  return (
    <label className="flex cursor-pointer items-center gap-2 text-xs text-fg-muted select-none" title={title}>
      <input type="checkbox" className="peer sr-only" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span
        className={`relative h-4 w-7 rounded-full transition peer-focus-visible:ring-2 peer-focus-visible:ring-accent ${
          checked ? "bg-accent" : "bg-ink-700"
        }`}
      >
        <span
          className={`absolute top-0.5 h-3 w-3 rounded-full bg-white shadow transition-all ${checked ? "left-3.5" : "left-0.5"}`}
        />
      </span>
      {children}
    </label>
  );
}

/** Thin line icons (24px grid, stroke = currentColor). */
const ICONS = {
  send: "M5 12h13M13 6l6 6-6 6",
  play: "M8 5.5v13l10.5-6.5z",
  pause: "M8.5 5.5v13M15.5 5.5v13",
  close: "M6 6l12 12M18 6L6 18",
  chevron: "M9 6l6 6-6 6",
  alert: "M12 8v5M12 16.5v.01M10.3 3.9L2.6 17.5A2 2 0 004.3 20.5h15.4a2 2 0 001.7-3L13.7 3.9a2 2 0 00-3.4 0z",
  info: "M12 11v5M12 8v.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z",
  clock: "M12 7v5l3 2M21 12a9 9 0 11-18 0 9 9 0 0118 0z",
} as const;

export function Icon({ name, className = "h-4 w-4" }: { name: keyof typeof ICONS; className?: string }) {
  const filled = name === "play";
  return (
    <svg
      viewBox="0 0 24 24"
      className={className}
      fill={filled ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth={filled ? 0 : 1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={ICONS[name]} />
    </svg>
  );
}
