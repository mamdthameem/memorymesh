// "As of" slider: drag through time and watch facts fade in and out of validity.
// The ticks mark the moments something changed (a fact started or ended).
import { useEffect, useMemo, useRef, useState } from "react";
import type { GraphResponse } from "../types";

const DAY = 86_400_000;

interface Props {
  graph: GraphResponse | null;
  asOf: Date | null;
  onChange: (value: Date | null) => void;
}

export function TimelineSlider({ graph, asOf, onChange }: Props) {
  const [playing, setPlaying] = useState(false);
  const timer = useRef<number | null>(null);

  const { min, max, ticks } = useMemo(() => {
    const now = Date.now();
    if (!graph?.range) return { min: now - 365 * DAY, max: now, ticks: [] as number[] };
    const start = Date.parse(graph.range.min) - 20 * DAY;
    const moments = new Set<number>();
    for (const { data } of graph.nodes) {
      if (data.kind !== "fact" || data.status === "rejected") continue;
      if (data.valid_from) moments.add(Date.parse(data.valid_from));
      if (data.valid_to) moments.add(Date.parse(data.valid_to));
    }
    return { min: start, max: now, ticks: [...moments].sort((a, b) => a - b) };
  }, [graph]);

  const value = asOf ? asOf.getTime() : max;
  const pct = (t: number) => ((t - min) / (max - min || 1)) * 100;

  useEffect(() => {
    if (!playing) return;
    const steps = 120; // about 6 seconds from start to now
    const stepSize = (max - min) / steps;
    let t = asOf && asOf.getTime() < max - stepSize ? asOf.getTime() : min;
    onChange(new Date(t));
    timer.current = window.setInterval(() => {
      t += stepSize;
      if (t >= max) {
        onChange(null);
        setPlaying(false);
      } else {
        onChange(new Date(t));
      }
    }, 50);
    return () => {
      if (timer.current) window.clearInterval(timer.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, min, max]);

  const label = asOf
    ? asOf.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" })
    : "now";

  return (
    <div className="flex items-center gap-3 border-t border-slate-200 bg-white px-4 py-2.5">
      <button
        type="button"
        onClick={() => setPlaying((p) => !p)}
        className="flex h-7 w-7 items-center justify-center rounded-full bg-indigo-600 text-xs text-white hover:bg-indigo-700"
        title={playing ? "Pause" : "Play the memory's history"}
      >
        {playing ? "❚❚" : "▶"}
      </button>
      <div className="w-28 shrink-0">
        <div className="text-[10px] uppercase tracking-wide text-slate-400">memory as of</div>
        <div className={`text-sm font-semibold ${asOf ? "text-indigo-700" : "text-slate-800"}`}>
          {label}
        </div>
      </div>
      <div className="relative flex-1">
        <div className="pointer-events-none absolute -top-1.5 left-0 right-0 h-2">
          {ticks.map((t) => (
            <span
              key={t}
              className="absolute h-2 w-px bg-slate-400"
              style={{ left: `${pct(t)}%` }}
              title={new Date(t).toISOString().slice(0, 10)}
            />
          ))}
        </div>
        <input
          type="range"
          min={min}
          max={max}
          step={DAY}
          value={value}
          onChange={(e) => {
            setPlaying(false);
            const t = Number(e.target.value);
            onChange(t >= max - DAY / 2 ? null : new Date(t));
          }}
          className="w-full accent-indigo-600"
          aria-label="Memory as of date"
        />
        <div className="flex justify-between text-[10px] text-slate-400">
          <span>{new Date(min).toISOString().slice(0, 10)}</span>
          <span>today</span>
        </div>
      </div>
      <button
        type="button"
        disabled={!asOf}
        onClick={() => {
          setPlaying(false);
          onChange(null);
        }}
        className="rounded-md px-2.5 py-1 text-xs font-medium text-indigo-700 ring-1 ring-indigo-200 hover:bg-indigo-50 disabled:opacity-40"
      >
        Now
      </button>
    </div>
  );
}
