// Ask the memory. Answers cite facts as clickable [F12] chips and carry warnings for
// conflicted / needs-review / outdated facts. "Compare" also asks the naive-RAG baseline.
import { useState } from "react";
import { api, ApiError } from "../api";
import type { QueryResponse } from "../types";
import { Spinner, StatusBadge, day, withCitations } from "../ui";

interface Turn {
  question: string;
  memory?: string; // what the memory held when the question was asked
  response?: QueryResponse;
  error?: string;
}

interface Props {
  asOf: Date | null; // slider position; used when "use timeline date" is on
  suggestions: string[];
  memoryLabel?: string; // e.g. "3. Low-trust rumor is rejected · 2 facts"
  onSelectFact: (id: string) => void;
}

const WARNING_STYLE: Record<string, string> = {
  conflicted: "bg-rose-50 text-rose-800 ring-rose-200",
  needs_review: "bg-amber-50 text-amber-900 ring-amber-200",
  low_confidence: "bg-slate-50 text-slate-700 ring-slate-200",
  no_longer_current: "bg-sky-50 text-sky-900 ring-sky-200",
};

const WARNING_TITLE: Record<string, string> = {
  conflicted: "Disputed",
  needs_review: "Needs review",
  low_confidence: "Low confidence",
  no_longer_current: "No longer current",
};

export function ChatPanel({ asOf, suggestions, memoryLabel, onSelectFact }: Props) {
  const [question, setQuestion] = useState("");
  const [compare, setCompare] = useState(true);
  const [useSlider, setUseSlider] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);

  async function ask(q: string) {
    const text = q.trim();
    if (!text || busy) return;
    setBusy(true);
    setQuestion("");
    setTurns((t) => [...t, { question: text, memory: memoryLabel }]);
    try {
      const response = await api.query({
        question: text,
        as_of: useSlider && asOf ? asOf.toISOString() : null,
        compare,
      });
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, response } : x)));
    } catch (e) {
      const error = e instanceof ApiError ? e.message : String(e);
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, error } : x)));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex h-full flex-col">
      <div className="flex-1 space-y-4 overflow-y-auto p-4">
        {turns.length === 0 && (
          <div className="space-y-3 text-sm text-slate-500">
            <p>
              Ask about anything in memory. Time words work: <em>"in March"</em>,{" "}
              <em>"on 2026-06-20"</em>, <em>"now"</em>.
            </p>
            {suggestions.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {suggestions.map((s) => (
                  <button
                    key={s}
                    type="button"
                    onClick={() => ask(s)}
                    className="rounded-full bg-white px-3 py-1 text-left text-xs text-slate-700 ring-1 ring-slate-200 hover:bg-indigo-50 hover:ring-indigo-200"
                  >
                    {s}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
        {turns.map((turn, i) => (
          <TurnView key={i} turn={turn} onSelectFact={onSelectFact} />
        ))}
        {turns.length > 0 && suggestions.length > 0 && !busy && (
          <div className="flex flex-wrap gap-1.5 pt-1">
            {suggestions.slice(0, 6).map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => ask(s)}
                className="rounded-full bg-white px-2.5 py-0.5 text-left text-[11px] text-slate-600 ring-1 ring-slate-200 hover:bg-indigo-50"
              >
                {s}
              </button>
            ))}
          </div>
        )}
      </div>
      <form
        className="space-y-2 border-t border-slate-200 bg-white p-3"
        onSubmit={(e) => {
          e.preventDefault();
          ask(question);
        }}
      >
        <div className="flex gap-2">
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="e.g. What Python version did prod-server-01 run in March?"
            className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={busy || !question.trim()}
            className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {busy ? <Spinner /> : "Ask"}
          </button>
        </div>
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={compare} onChange={(e) => setCompare(e.target.checked)} />
            Compare with naive RAG
          </label>
          <label className="flex items-center gap-1.5" title="Ask about the date chosen on the timeline">
            <input
              type="checkbox"
              checked={useSlider}
              onChange={(e) => setUseSlider(e.target.checked)}
            />
            Use timeline date{useSlider && asOf ? ` (${day(asOf.toISOString())})` : ""}
          </label>
        </div>
      </form>
    </div>
  );
}

function TurnView({ turn, onSelectFact }: { turn: Turn; onSelectFact: (id: string) => void }) {
  const r = turn.response;
  const [showFacts, setShowFacts] = useState(false);
  return (
    <div className="space-y-2">
      <div className="ml-8 rounded-lg bg-indigo-600 px-3 py-2 text-sm text-white">{turn.question}</div>
      {!r && !turn.error && (
        <div className="text-sm text-slate-400">
          <Spinner /> thinking…
        </div>
      )}
      {turn.error && (
        <div className="rounded-md bg-rose-50 px-3 py-2 text-sm text-rose-800">{turn.error}</div>
      )}
      {r && (
        <div className={r.baseline ? "grid grid-cols-1 gap-2" : ""}>
          <div className="rounded-lg bg-white p-3 shadow-sm ring-1 ring-slate-200">
            <div className="mb-1 flex items-center justify-between text-[10px] uppercase tracking-wide text-slate-400">
              <span className="font-semibold text-indigo-700">MemoryMesh</span>
              <span>
                as of {r.asked_about_now ? "now" : day(r.as_of)}
                {r.time_phrase && r.time_phrase !== "as_of parameter" ? ` ("${r.time_phrase}")` : ""}
                {r.context
                  ? ` · ${Object.entries(r.context)
                      .map(([k, v]) => `${k}=${v}`)
                      .join(", ")}`
                  : ""}
                {` · ${r.answered_by} · ${r.seconds.toFixed(1)}s`}
              </span>
            </div>
            <p className="text-sm leading-relaxed text-slate-800">{withCitations(r.answer, onSelectFact)}</p>
            {/* No fact used and no known name in the question: say why, so "I do not know" isn't a mystery */}
            {r.cited.length === 0 && r.entities.length === 0 && (
              <div className="mt-2 rounded bg-slate-50 px-2 py-1 text-xs text-slate-600 ring-1 ring-slate-200">
                No stored fact is about the names in this question.
                {turn.memory ? ` Memory held: ${turn.memory}.` : ""}
              </div>
            )}
            {r.warnings.length > 0 && (
              <ul className="mt-2 space-y-1">
                {r.warnings.map((w, i) => (
                  <li key={i} className={`rounded px-2 py-1 text-xs ring-1 ${WARNING_STYLE[w.kind]}`}>
                    <span className="font-semibold">⚠ {WARNING_TITLE[w.kind]}</span>{" "}
                    <button type="button" className="font-mono underline" onClick={() => onSelectFact(w.short_id)}>
                      {w.short_id}
                    </button>
                    : {w.message}
                  </li>
                ))}
              </ul>
            )}
            {r.llm_error && (
              <div className="mt-2 text-[11px] text-slate-500">
                LLM unavailable ({r.llm_error}); answered from the facts directly.
              </div>
            )}
            {r.facts.length > 0 && (
              <div className="mt-2">
                <button
                  type="button"
                  onClick={() => setShowFacts((s) => !s)}
                  className="text-[11px] text-slate-500 hover:text-slate-800"
                >
                  {showFacts ? "▾" : "▸"} {r.facts.length} retrieved fact{r.facts.length > 1 ? "s" : ""}
                </button>
                {showFacts && (
                  <ul className="mt-1 space-y-1">
                    {r.facts.map((f) => (
                      <li key={f.id}>
                        <button
                          type="button"
                          onClick={() => onSelectFact(f.short_id)}
                          className={`flex w-full items-center gap-2 rounded px-2 py-1 text-left text-xs hover:bg-slate-50 ${f.cited ? "bg-indigo-50/60" : ""}`}
                        >
                          <span className="font-mono font-semibold text-indigo-700">{f.short_id}</span>
                          <span className="flex-1 truncate text-slate-700">{f.label}</span>
                          <StatusBadge status={f.status} />
                          <span className="font-mono text-[10px] text-slate-400">{f.score.toFixed(2)}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </div>
          {r.baseline && (
            <div className="rounded-lg bg-slate-50 p-3 ring-1 ring-slate-200">
              <div className="mb-1 flex items-center justify-between text-[10px] uppercase tracking-wide text-slate-400">
                <span className="font-semibold text-slate-600">Naive RAG baseline (append-only)</span>
                <span>
                  {r.baseline.answered_by} · {r.baseline.seconds.toFixed(1)}s
                </span>
              </div>
              <p className="text-sm leading-relaxed text-slate-700">{r.baseline.answer}</p>
              <details className="mt-1">
                <summary className="cursor-pointer text-[11px] text-slate-500">
                  {r.baseline.chunks.length} retrieved notes
                </summary>
                <ul className="mt-1 space-y-1">
                  {r.baseline.chunks.map((c) => (
                    <li key={c.id} className="text-[11px] text-slate-600">
                      <span className="font-mono font-semibold">{c.id}</span> {c.text}
                    </li>
                  ))}
                </ul>
              </details>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
