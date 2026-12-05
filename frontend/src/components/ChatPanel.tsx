// Ask the memory. Answers cite facts as clickable F12 chips and carry warnings for
// conflicted / needs-review / outdated facts. "Compare with naive RAG" also asks the baseline,
// so the two answers can be read side by side.
import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api";
import type { QueryResponse } from "../types";
import { FactChip, Icon, Spinner, StatusBadge, Toggle, niceDate, withCitations, withFactLinks } from "../ui";

interface Turn {
  question: string;
  memory?: string; // what the memory held when the question was asked
  response?: QueryResponse;
  error?: string;
}

export interface SuggestionGroup {
  title: string; // the demo scenario the questions belong to
  questions: string[];
}

interface Props {
  asOf: Date | null; // slider position; used when "use timeline date" is on
  groups: SuggestionGroup[];
  memoryLabel?: string; // e.g. "3. Low-trust rumor is rejected · 2 facts"
  onSelectFact: (id: string) => void;
}

const WARNING_STYLE: Record<string, string> = {
  conflicted: "bg-rose-500/10 text-rose-200 ring-rose-400/20",
  needs_review: "bg-amber-500/10 text-amber-100 ring-amber-400/20",
  low_confidence: "bg-white/[0.04] text-fg-muted ring-line-strong",
  no_longer_current: "bg-sky-500/10 text-sky-100 ring-sky-400/20",
};

const WARNING_TITLE: Record<string, string> = {
  conflicted: "Disputed",
  needs_review: "Needs review",
  low_confidence: "Low confidence",
  no_longer_current: "No longer current",
};

export function ChatPanel({ asOf, groups, memoryLabel, onSelectFact }: Props) {
  const [question, setQuestion] = useState("");
  const [compare, setCompare] = useState(true);
  const [useSlider, setUseSlider] = useState(false);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  const suggestionsRef = useRef<HTMLDivElement>(null);

  // Keep the newest question and answer in view
  useEffect(() => {
    const el = scrollRef.current;
    if (el && turns.length) el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [turns]);

  // Opening the suggestions after a conversation: bring the start of the list into view
  useEffect(() => {
    if (showSuggestions) suggestionsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [showSuggestions]);

  async function ask(q: string) {
    const text = q.trim();
    if (!text || busy) return;
    setBusy(true);
    setQuestion("");
    setShowSuggestions(false);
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
      <div ref={scrollRef} className="flex-1 space-y-6 overflow-y-auto px-5 py-5">
        {turns.length === 0 && (
          <div>
            <h2 className="text-base font-semibold tracking-tight text-fg">Ask the memory</h2>
            <p className="mt-1.5 text-[13px] leading-relaxed text-fg-muted">
              Answers use only the stored facts and cite each one, so you can open it and see where it came from.
              Time words work: <span className="text-fg">"in March"</span>, <span className="text-fg">"on 2026-06-20"</span>,{" "}
              <span className="text-fg">"now"</span>.
            </p>
            {groups.length > 0 && <SuggestionList groups={groups} onAsk={ask} />}
          </div>
        )}
        {turns.map((turn, i) => (
          <TurnView key={i} turn={turn} onSelectFact={onSelectFact} />
        ))}
        {turns.length > 0 && showSuggestions && groups.length > 0 && (
          <div ref={suggestionsRef} className="scroll-mt-2 border-t border-line pt-1">
            <SuggestionList groups={groups} onAsk={ask} />
          </div>
        )}
      </div>

      <form
        className="border-t border-line px-4 pb-3 pt-3"
        onSubmit={(e) => {
          e.preventDefault();
          ask(question);
        }}
      >
        <div className="flex items-center gap-2 rounded-xl border border-line-strong bg-ink-850 py-1.5 pl-3.5 pr-1.5 transition focus-within:border-accent/70 focus-within:shadow-[0_0_0_3px_rgb(107_108_240/0.15)]">
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask about anything in memory…"
            className="min-w-0 flex-1 bg-transparent text-sm text-fg outline-none placeholder:text-fg-subtle"
            aria-label="Question"
          />
          <button
            type="submit"
            disabled={busy || !question.trim()}
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-accent text-white transition hover:bg-accent-hover disabled:bg-ink-700 disabled:text-fg-subtle"
            aria-label="Ask"
            title="Ask"
          >
            {busy ? <Spinner /> : <Icon name="send" className="h-4 w-4" />}
          </button>
        </div>
        <div className="mt-2.5 flex flex-wrap items-center gap-x-4 gap-y-2 px-0.5">
          <Toggle
            checked={compare}
            onChange={setCompare}
            title="Also ask a plain append-only RAG over the raw notes, with the same language model"
          >
            Compare with naive RAG
          </Toggle>
          <Toggle
            checked={useSlider}
            onChange={setUseSlider}
            title="Ask about the date chosen on the timeline under the graph"
          >
            Use timeline date
            {useSlider && asOf ? <span className="text-accent-text"> · {niceDate(asOf)}</span> : null}
          </Toggle>
          {turns.length > 0 && (
            <div className="ml-auto flex items-center gap-1">
              {groups.length > 0 && (
                <button
                  type="button"
                  onClick={() => setShowSuggestions((s) => !s)}
                  className={`rounded-md px-2 py-1 text-xs transition hover:bg-ink-800 hover:text-fg ${
                    showSuggestions ? "text-accent-text" : "text-fg-subtle"
                  }`}
                >
                  Suggestions
                </button>
              )}
              <button
                type="button"
                onClick={() => setTurns([])}
                disabled={busy}
                className="rounded-md px-2 py-1 text-xs text-fg-subtle transition hover:bg-ink-800 hover:text-fg disabled:opacity-40"
              >
                Clear
              </button>
            </div>
          )}
        </div>
      </form>
    </div>
  );
}

/** Example questions, one short list per demo scenario. */
function SuggestionList({ groups, onAsk }: { groups: SuggestionGroup[]; onAsk: (q: string) => void }) {
  return (
    <div className="mt-5 space-y-4">
      {groups.map((g) => (
        <div key={g.title}>
          <div className="mb-1.5 text-[11px] font-medium text-fg-subtle">{g.title}</div>
          <ul className="overflow-hidden rounded-xl border border-line bg-ink-850/60">
            {g.questions.map((q) => (
              <li key={q} className="border-t border-line first:border-t-0">
                <button
                  type="button"
                  onClick={() => onAsk(q)}
                  className="group flex w-full items-center gap-3 px-3.5 py-2.5 text-left text-[13px] text-fg-muted transition hover:bg-ink-800 hover:text-fg"
                >
                  <span className="flex-1">{q}</span>
                  <Icon
                    name="chevron"
                    className="h-3.5 w-3.5 shrink-0 text-fg-subtle transition group-hover:translate-x-0.5 group-hover:text-accent-text"
                  />
                </button>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

function TurnView({ turn, onSelectFact }: { turn: Turn; onSelectFact: (id: string) => void }) {
  const r = turn.response;
  const [showFacts, setShowFacts] = useState(false);
  const [showNotes, setShowNotes] = useState(false);

  const when = r ? (r.asked_about_now ? "Now" : `As of ${niceDate(r.as_of)}`) : "";
  const phrase = r?.time_phrase && r.time_phrase !== "as_of parameter" ? ` ("${r.time_phrase}")` : "";
  const context = r?.context
    ? ` · ${Object.entries(r.context)
        .map(([k, v]) => `${k}=${v}`)
        .join(", ")}`
    : "";

  return (
    <div className="space-y-3">
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-2xl rounded-br-md bg-accent px-3.5 py-2 text-sm leading-relaxed text-white">
          {turn.question}
        </div>
      </div>

      {!r && !turn.error && (
        <div className="flex items-center gap-2 text-xs text-fg-subtle">
          <Spinner /> Searching memory…
        </div>
      )}
      {turn.error && (
        <div className="rounded-xl bg-rose-500/10 px-3.5 py-2.5 text-sm text-rose-200 ring-1 ring-rose-400/20">
          {turn.error}
        </div>
      )}

      {r && (
        <>
          <div className="rounded-2xl rounded-tl-md border border-line bg-ink-850 p-4">
            <div className="mb-2 flex items-center justify-between gap-3 text-[11px]">
              <span className="flex items-center gap-2 font-medium text-fg">
                <img src="/favicon.svg" alt="" className="h-4 w-4" />
                MemoryMesh
              </span>
              <span className="truncate text-fg-subtle" title={`${when}${phrase}${context}`}>
                {when}
                {phrase}
                {context} · {r.seconds.toFixed(1)}s
              </span>
            </div>
            <p className="text-sm leading-relaxed text-fg">{withCitations(r.answer, onSelectFact)}</p>

            {r.warnings.length > 0 && (
              <ul className="mt-3 space-y-1.5">
                {r.warnings.map((w, i) => (
                  <li key={i} className={`flex gap-2 rounded-lg px-3 py-2 text-xs leading-relaxed ring-1 ${WARNING_STYLE[w.kind]}`}>
                    <Icon name="alert" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    <span>
                      <span className="font-semibold">{WARNING_TITLE[w.kind]}</span>{" "}
                      {/* Most messages already name the fact; add a chip only when they don't */}
                      {!new RegExp(`\\b${w.short_id}\\b`).test(w.message) && (
                        <FactChip id={w.short_id} onClick={onSelectFact} />
                      )}
                      {withFactLinks(w.message, onSelectFact)}
                    </span>
                  </li>
                ))}
              </ul>
            )}

            {/* No fact used and no known name in the question: say why, so "I do not know" isn't a mystery */}
            {r.cited.length === 0 && r.entities.length === 0 && (
              <div className="mt-3 flex gap-2 rounded-lg bg-white/[0.03] px-3 py-2 text-xs leading-relaxed text-fg-muted ring-1 ring-line">
                <Icon name="info" className="mt-0.5 h-3.5 w-3.5 shrink-0 text-fg-subtle" />
                <span>
                  No stored fact is about the names in this question.
                  {turn.memory ? ` Memory held: ${turn.memory}.` : ""}
                </span>
              </div>
            )}

            {r.llm_error && (
              <div className="mt-3 text-[11px] text-fg-subtle">
                The language model did not answer ({r.llm_error}), so this answer was built from the facts directly.
              </div>
            )}

            {r.facts.length > 0 && (
              <div className="mt-3 border-t border-line pt-2.5">
                <button
                  type="button"
                  onClick={() => setShowFacts((s) => !s)}
                  className="flex items-center gap-1 text-[11px] text-fg-subtle transition hover:text-fg"
                >
                  <Icon name="chevron" className={`h-3 w-3 transition ${showFacts ? "rotate-90" : ""}`} />
                  {r.facts.length} retrieved fact{r.facts.length > 1 ? "s" : ""}
                </button>
                {showFacts && (
                  <ul className="mt-2 space-y-0.5">
                    {r.facts.map((f) => (
                      <li key={f.id}>
                        <button
                          type="button"
                          onClick={() => onSelectFact(f.short_id)}
                          className={`flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs transition hover:bg-ink-800 ${
                            f.cited ? "bg-accent-soft/60" : ""
                          }`}
                          title={f.cited ? "Cited in the answer" : "Retrieved, not cited"}
                        >
                          <span className="w-7 shrink-0 font-mono font-medium text-accent-text">{f.short_id}</span>
                          <span className="flex-1 truncate text-fg-muted">{f.label}</span>
                          <StatusBadge status={f.status} />
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </div>

          {r.baseline && (
            <div className="rounded-2xl border border-dashed border-line-strong p-4">
              <div className="mb-2 flex items-center justify-between gap-3 text-[11px]">
                <span className="font-medium text-fg-muted">Naive RAG baseline</span>
                <span className="text-fg-subtle">append-only notes, same model · {r.baseline.seconds.toFixed(1)}s</span>
              </div>
              <p className="text-sm leading-relaxed text-fg-muted">{r.baseline.answer}</p>
              {r.baseline.chunks.length > 0 && (
                <div className="mt-3 border-t border-line pt-2.5">
                  <button
                    type="button"
                    onClick={() => setShowNotes((s) => !s)}
                    className="flex items-center gap-1 text-[11px] text-fg-subtle transition hover:text-fg"
                  >
                    <Icon name="chevron" className={`h-3 w-3 transition ${showNotes ? "rotate-90" : ""}`} />
                    {r.baseline.chunks.length} retrieved note{r.baseline.chunks.length > 1 ? "s" : ""}
                  </button>
                  {showNotes && (
                    <ul className="mt-2 space-y-1.5">
                      {r.baseline.chunks.map((c) => (
                        <li key={c.id} className="text-[11px] leading-relaxed text-fg-subtle">
                          <span className="font-mono text-fg-muted">{c.id}</span> {c.text}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
