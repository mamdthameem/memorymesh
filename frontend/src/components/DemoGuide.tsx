// The demo guide: a first-time visitor's way in. Each of the six fictional stories says what was
// fed into the memory (each input with its source and trust), what to look for, and which
// questions to ask. Opening a story highlights its part of the graph (App passes the focus on).
import type { ReactNode } from "react";
import type { ScenarioInfo } from "../types";
import { Icon } from "../ui";

interface Props {
  scenarios: ScenarioInfo[];
  focused: string | null; // id of the open story
  onFocus: (id: string | null) => void;
  onAsk: (question: string) => void;
  compact?: boolean; // after a conversation: skip the introduction
}

export function DemoGuide({ scenarios, focused, onFocus, onAsk, compact = false }: Props) {
  const number = (id: string) => scenarios.findIndex((s) => s.id === id) + 1;

  return (
    <div>
      {!compact && (
        <div className="space-y-2">
          <h2 className="text-base font-semibold tracking-tight text-fg">How to use this demo</h2>
          <p className="text-[13px] leading-relaxed text-fg-muted">
            MemoryMesh is long-term memory for AI agents. When new information arrives, it decides whether it replaces,
            refines, sits next to, or loses against what is already stored, and it keeps the history.
          </p>
          <p className="text-[13px] leading-relaxed text-fg-muted">
            The memory holds six short, fictional stories about servers and teams. Open one to see what was fed in, what
            to look for on the graph, and questions to ask. You can also type your own question; time words like{" "}
            <span className="text-fg">"in March"</span> or <span className="text-fg">"on 2026-06-20"</span> work.
          </p>
        </div>
      )}

      <ol className={`space-y-2 ${compact ? "" : "mt-4"}`}>
        {scenarios.map((s, i) => {
          const open = focused === s.id;
          return (
            <li
              key={s.id}
              className={`overflow-hidden rounded-xl border transition ${
                open ? "border-accent/40 bg-ink-850" : "border-line bg-ink-850/50 hover:border-line-strong"
              }`}
            >
              <button
                type="button"
                onClick={() => onFocus(open ? null : s.id)}
                className="flex w-full items-center gap-3 px-3.5 py-3 text-left"
                aria-expanded={open}
                title={open ? "Close this story" : "Open this story and highlight it on the graph"}
              >
                <span
                  className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold ${
                    open ? "bg-accent text-white" : "bg-ink-800 text-fg-muted ring-1 ring-line-strong"
                  }`}
                >
                  {i + 1}
                </span>
                <span className="flex-1 text-[13px] font-medium text-fg">{s.title}</span>
                <Icon name="chevron" className={`h-3.5 w-3.5 shrink-0 text-fg-subtle transition ${open ? "rotate-90" : ""}`} />
              </button>

              {open && (
                <div className="space-y-4 border-t border-line px-3.5 pb-4 pt-3.5">
                  <p className="text-[13px] leading-relaxed text-fg-muted">{s.description}</p>

                  <div>
                    <Label>What was fed in</Label>
                    {s.steps.length > 0 ? (
                      <ol className="space-y-2">
                        {s.steps.map((st, j) => (
                          <li key={j} className="flex gap-2.5" title={st.text}>
                            <span className="mt-[7px] h-1.5 w-1.5 shrink-0 rounded-full bg-fg-subtle" />
                            <div>
                              <div className="text-xs leading-relaxed text-fg-muted">{st.note}</div>
                              <div className="mt-0.5 font-mono text-[10.5px] text-fg-subtle">
                                {st.source}
                                {st.trust !== undefined ? ` · trust ${st.trust.toFixed(2)}` : ""}
                              </div>
                            </div>
                          </li>
                        ))}
                      </ol>
                    ) : (
                      <p className="text-xs leading-relaxed text-fg-muted">
                        Nothing new: it reuses the data of{" "}
                        {s.requires.map((r) => `story ${number(r)}`).join(", ") || "another story"}.
                      </p>
                    )}
                  </div>

                  {s.look_for && (
                    <div className="rounded-lg bg-accent-soft/60 px-3 py-2.5 ring-1 ring-accent/20">
                      <Label accent>What to look for</Label>
                      <p className="text-xs leading-relaxed text-fg">{s.look_for}</p>
                    </div>
                  )}

                  {s.questions.length > 0 && (
                    <div>
                      <Label>Ask</Label>
                      <ul className="overflow-hidden rounded-lg border border-line">
                        {s.questions.map((q) => (
                          <li key={q} className="border-t border-line first:border-t-0">
                            <button
                              type="button"
                              onClick={() => onAsk(q)}
                              className="group flex w-full items-center gap-3 px-3 py-2 text-left text-[13px] text-fg-muted transition hover:bg-ink-800 hover:text-fg"
                            >
                              <span className="flex-1">{q}</span>
                              <Icon
                                name="send"
                                className="h-3.5 w-3.5 shrink-0 text-fg-subtle transition group-hover:translate-x-0.5 group-hover:text-accent-text"
                              />
                            </button>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
}

function Label({ children, accent = false }: { children: ReactNode; accent?: boolean }) {
  return (
    <div className={`mb-1.5 text-[11px] font-semibold ${accent ? "text-accent-text" : "text-fg-subtle"}`}>{children}</div>
  );
}
