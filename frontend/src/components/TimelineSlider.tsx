// "As of" slider: drag through time and watch facts fade in and out of validity.
// The ticks mark the moments something changed (a fact started or ended).
import { useEffect, useMemo, useRef, useState } from "react";
import type { GraphResponse } from "../types";
import { Icon, niceDate } from "../ui";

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

  return (
    <div className="flex items-center gap-4 px-5 py-3">
      <button
        type="button"
        onClick={() => setPlaying((p) => !p)}
        className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-accent text-white shadow-[0_0_0_4px_rgb(107_108_240/0.15)] transition hover:bg-accent-hover"
        title={playing ? "Pause" : "Play the memory's history"}
        aria-label={playing ? "Pause" : "Play the memory's history"}
      >
        <Icon name={playing ? "pause" : "play"} className="h-3.5 w-3.5" />
      </button>
      <div className="w-32 shrink-0">
        <div className="text-[11px] text-fg-subtle">Memory as of</div>
        <div className={`text-sm font-semibold ${asOf ? "text-accent-text" : "text-fg"}`}>
          {asOf ? niceDate(asOf) : "Now"}
        </div>
      </div>
      <div className="relative flex-1 pt-1">
        <div className="pointer-events-none absolute -top-0.5 left-0 right-0 h-2">
          {ticks.map((t) => (
            <span
              key={t}
              className="absolute h-2 w-px bg-white/25"
              style={{ left: `${pct(t)}%` }}
              title={niceDate(new Date(t))}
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
          className="w-full"
          aria-label="Memory as of date"
        />
        <div className="flex justify-between text-[11px] text-fg-subtle">
          <span>{niceDate(new Date(min))}</span>
          <span>Today</span>
        </div>
      </div>
      <button
        type="button"
        disabled={!asOf}
        onClick={() => {
          setPlaying(false);
          onChange(null);
        }}
        className="h-8 shrink-0 rounded-lg px-3 text-xs font-medium text-fg-muted ring-1 ring-line-strong transition hover:bg-ink-800 hover:text-fg disabled:opacity-40 disabled:hover:bg-transparent"
      >
        Back to now
      </button>
    </div>
  );
}
