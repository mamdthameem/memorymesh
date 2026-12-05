// Layout: top bar (brand, what the memory holds, demo controls) · the memory graph, with the
// timeline and a status strip under it · side panel with Ask, Ingest, Conflict Inbox and the
// Decision log · a fact drawer that slides over the side panel.
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, API_URL, ApiError } from "./api";
import { ChatPanel } from "./components/ChatPanel";
import { ConflictsPanel } from "./components/ConflictsPanel";
import { FactDrawer } from "./components/FactDrawer";
import { GraphView } from "./components/GraphView";
import { IngestPanel } from "./components/IngestPanel";
import { LogPanel } from "./components/LogPanel";
import { EdgeLegend, MemoryStats } from "./components/MemoryStats";
import { TimelineSlider } from "./components/TimelineSlider";
import { summarizeMemory, type MemorySummary } from "./memorySummary";
import type { GraphResponse, LoadReport, ScenarioInfo } from "./types";
import { Icon, Spinner, niceDate } from "./ui";

type Tab = "chat" | "ingest" | "conflicts" | "log";

export default function App() {
  const [apiError, setApiError] = useState("");
  const [waking, setWaking] = useState(false); // the API is still starting up
  const [graph, setGraph] = useState<GraphResponse | null>(null);
  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([]);
  const [openConflicts, setOpenConflicts] = useState(0);
  const [version, setVersion] = useState(0); // bump to make every panel refetch
  const [asOf, setAsOf] = useState<Date | null>(null);
  const [tab, setTab] = useState<Tab>("chat");
  const [selectedFact, setSelectedFact] = useState<string | null>(null);
  const [focusedStory, setFocusedStory] = useState<string | null>(null); // story open in the guide

  const refresh = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    // Free hosting puts the API to sleep when it is idle, and waking it takes up to a minute.
    // Say so instead of showing an empty page, keep retrying, and reload the panels once it is up.
    let cancelled = false;
    let slow = false;
    const timer = setTimeout(() => {
      slow = true;
      setWaking(true);
    }, 3000);
    const connect = (attempt: number) => {
      api
        .health()
        .then(() => {
          if (cancelled) return;
          clearTimeout(timer);
          setApiError("");
          setWaking(false);
          api.scenarios().then(setScenarios).catch(() => undefined);
          if (slow) refresh(); // the graph may have failed or loaded empty while the API slept
        })
        .catch((e) => {
          if (cancelled) return;
          if (attempt < 24) {
            slow = true;
            setWaking(true);
            setTimeout(() => connect(attempt + 1), 5000); // keep trying for about 2 minutes
          } else {
            clearTimeout(timer);
            setWaking(false);
            setApiError(e instanceof ApiError ? e.message : String(e));
          }
        });
    };
    connect(0);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [refresh]);

  useEffect(() => {
    api.graph().then(setGraph).catch((e) => setApiError(String(e.message ?? e)));
    api.conflicts().then((c) => setOpenConflicts(c.length)).catch(() => undefined);
  }, [version]);

  // The graph's Cytoscape ids are UUIDs; the drawer accepts either form
  const selectedGraphId = useMemo(() => {
    if (!selectedFact || !graph) return null;
    const node = graph.nodes.find((n) => n.data.id === selectedFact || n.data.short_id === selectedFact);
    return node?.data.id ?? null;
  }, [selectedFact, graph]);

  // The story open in the demo guide, and the entities the graph should highlight for it
  // (a story without data of its own, like time travel, highlights the story it builds on)
  const story = useMemo(() => {
    const index = scenarios.findIndex((s) => s.id === focusedStory);
    if (index < 0) return null;
    const s = scenarios[index];
    const names = new Set(s.entities ?? []);
    for (const r of s.requires) for (const e of scenarios.find((x) => x.id === r)?.entities ?? []) names.add(e);
    const inGraph = (graph?.nodes ?? []).some((n) => n.data.kind === "entity" && names.has(n.data.label));
    return { number: index + 1, title: s.title, entities: names, inGraph };
  }, [focusedStory, scenarios, graph]);

  const memory = useMemo(() => summarizeMemory(graph, scenarios), [graph, scenarios]);

  const tabs: { id: Tab; label: string; badge?: number }[] = [
    { id: "chat", label: "Ask" },
    { id: "ingest", label: "Ingest" },
    { id: "conflicts", label: "Conflict Inbox", badge: openConflicts },
    { id: "log", label: "Decision log" },
  ];

  return (
    <div className="flex h-screen flex-col bg-ink-950 text-fg">
      <Header
        scenarios={scenarios}
        memory={memory}
        onChanged={refresh}
        onLoaded={() => {
          setAsOf(null);
          setFocusedStory(null);
        }}
      />
      {waking ? (
        <div className="flex items-center justify-center gap-2 border-b border-amber-400/15 bg-amber-500/10 px-4 py-1.5 text-center text-xs text-amber-200">
          <Spinner />
          Waking up the API. The free hosting tier sleeps when idle, so the first load can take up to a minute.
        </div>
      ) : (
        apiError && (
          <div className="border-b border-rose-400/20 bg-rose-500/10 px-4 py-1.5 text-center text-xs text-rose-200">
            {apiError} (API: {API_URL})
          </div>
        )
      )}

      <main className="relative grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)_400px] 2xl:grid-cols-[minmax(0,1fr)_440px]">
        <section className="flex min-h-0 flex-col">
          <div className="relative min-h-0 flex-1 overflow-hidden bg-[radial-gradient(ellipse_65%_55%_at_50%_45%,rgb(107_108_240/0.10),transparent_70%)]">
            <div className="pointer-events-none absolute left-6 top-5 z-10 max-w-lg">
              <h1 className="text-[15px] font-semibold tracking-tight text-fg">Memory graph</h1>
              <p className="mt-0.5 text-xs leading-relaxed text-fg-subtle">
                Outlined boxes are things; coloured boxes are facts about them (F1, F2…). Versions of a property run
                left to right in time. Click a fact for its history and sources.
              </p>
            </div>
            <div className="absolute right-6 top-5 z-10 flex flex-col items-end gap-2">
              {story && (
                <div
                  className={`flex items-center gap-2 rounded-full py-1 pl-3 pr-1 text-xs font-medium ring-1 ${
                    story.inGraph
                      ? "bg-ink-850 text-fg ring-line-strong"
                      : "bg-amber-500/10 text-amber-200 ring-amber-400/25"
                  }`}
                >
                  {story.inGraph
                    ? `Story ${story.number}: ${story.title}`
                    : `Story ${story.number} is not in memory: press Load demo`}
                  <button
                    type="button"
                    onClick={() => setFocusedStory(null)}
                    className="flex items-center gap-1 rounded-full px-2 py-0.5 text-fg-subtle transition hover:bg-ink-800 hover:text-fg"
                    title="Show the whole memory again"
                  >
                    Show all
                    <Icon name="close" className="h-3 w-3" />
                  </button>
                </div>
              )}
              {asOf && (
                <div className="flex items-center gap-2 rounded-full bg-accent-soft px-3 py-1.5 text-xs font-medium text-accent-text ring-1 ring-accent/30">
                  <Icon name="clock" className="h-3.5 w-3.5" />
                  Showing what was true on {niceDate(asOf)}
                </div>
              )}
            </div>
            <GraphView
              graph={graph}
              asOf={asOf}
              focus={story?.inGraph ? story.entities : null}
              selectedFactId={selectedGraphId}
              onSelectFact={setSelectedFact}
            />
            {graph && graph.edges.length > 0 && (
              <div className="absolute bottom-3 right-4 z-10 hidden md:block">
                <EdgeLegend />
              </div>
            )}
          </div>
          <div className="border-t border-line bg-ink-900">
            <TimelineSlider graph={graph} asOf={asOf} onChange={setAsOf} />
            <MemoryStats graph={graph} asOf={asOf} />
          </div>
        </section>

        <section className="flex min-h-0 flex-col border-l border-line bg-ink-900">
          <nav className="flex gap-1 border-b border-line px-3">
            {tabs.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`relative flex items-center gap-1.5 px-3 py-3 text-[13px] font-medium transition ${
                  tab === t.id ? "text-fg" : "text-fg-subtle hover:text-fg-muted"
                }`}
              >
                {t.label}
                {t.badge ? (
                  <span className="rounded-full bg-rose-500/15 px-1.5 text-[10px] font-semibold text-rose-300 ring-1 ring-rose-400/30">
                    {t.badge}
                  </span>
                ) : null}
                {tab === t.id && <span className="absolute inset-x-3 -bottom-px h-0.5 rounded-full bg-accent" />}
              </button>
            ))}
          </nav>
          <div className="min-h-0 flex-1">
            {/* Chat stays mounted so the conversation survives tab switches */}
            <div className={tab === "chat" ? "h-full" : "hidden"}>
              <ChatPanel
                asOf={asOf}
                scenarios={scenarios}
                focusedStory={focusedStory}
                onFocusStory={setFocusedStory}
                memoryLabel={memory?.label}
                onSelectFact={setSelectedFact}
              />
            </div>
            {tab === "ingest" && <IngestPanel onChanged={refresh} onSelectFact={setSelectedFact} />}
            {tab === "conflicts" && <ConflictsPanel version={version} onChanged={refresh} onSelectFact={setSelectedFact} />}
            {tab === "log" && <LogPanel version={version} onSelectFact={setSelectedFact} />}
          </div>
        </section>

        {selectedFact && (
          <FactDrawer
            factId={selectedFact}
            version={version}
            onClose={() => setSelectedFact(null)}
            onSelectFact={setSelectedFact}
          />
        )}
      </main>
    </div>
  );
}

function Header({
  scenarios,
  memory,
  onChanged,
  onLoaded,
}: {
  scenarios: ScenarioInfo[];
  memory: MemorySummary | null;
  onChanged: () => void;
  onLoaded: () => void;
}) {
  const [choice, setChoice] = useState("all");
  const [busy, setBusy] = useState<"" | "load" | "reset">("");
  const [report, setReport] = useState<LoadReport | null>(null);
  const [error, setError] = useState("");
  const selected = scenarios.find((s) => s.id === choice);

  async function run(kind: "load" | "reset") {
    if (kind === "reset" && !window.confirm("Wipe the whole memory?")) return;
    // Loading one scenario wipes the others: say so before it happens
    if (
      kind === "load" &&
      choice !== "all" &&
      !window.confirm(
        `Load only "${selected?.title ?? choice}"?\n\nThis replaces the whole memory: the other demo scenarios ` +
          `and anything you ingested are removed. Choose "All demo scenarios" to load everything.`,
      )
    )
      return;
    setBusy(kind);
    setError("");
    setReport(null);
    try {
      if (kind === "load") setReport(await api.loadScenario(choice));
      else await api.reset();
      onLoaded();
      onChanged();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy("");
    }
  }

  const steps = report?.report.flatMap((s) => s.steps) ?? [];
  const empty = memory?.label === "empty";

  return (
    <header className="relative z-30 flex h-14 shrink-0 items-center gap-4 border-b border-line bg-ink-950 px-5">
      <div className="flex items-center gap-3">
        <img src="/favicon.svg" alt="" className="h-7 w-7" />
        <div className="leading-tight">
          <div className="text-[15px] font-semibold tracking-tight">MemoryMesh</div>
          <div className="text-[11px] text-fg-subtle">Conflict-aware long-term memory</div>
        </div>
      </div>

      <div className="ml-auto flex min-w-0 items-center gap-3">
        {memory && (
          <div className="hidden min-w-0 items-center gap-2 text-xs lg:flex" title={memory.title}>
            <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${empty ? "bg-fg-subtle" : "bg-emerald-400"}`} />
            <span className="shrink-0 text-fg-subtle">In memory</span>
            <span className="truncate text-fg-muted">{memory.label}</span>
          </div>
        )}
        <span className="hidden h-5 w-px bg-line lg:block" />
        <select
          value={choice}
          onChange={(e) => setChoice(e.target.value)}
          className="h-8 max-w-[240px] rounded-lg border border-line-strong bg-ink-850 px-2.5 text-[13px] text-fg outline-none focus:border-accent"
          title={selected?.description}
          aria-label="Demo scenario"
        >
          <option value="all">All demo scenarios</option>
          {scenarios.map((s, i) => (
            <option key={s.id} value={s.id}>
              {i + 1}. {s.title}
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={() => run("load")}
          disabled={busy !== ""}
          className="h-8 rounded-lg bg-accent px-3.5 text-[13px] font-medium text-white transition hover:bg-accent-hover disabled:opacity-50"
        >
          {busy === "load" ? <Spinner /> : "Load demo"}
        </button>
        <button
          type="button"
          onClick={() => run("reset")}
          disabled={busy !== ""}
          className="h-8 rounded-lg px-3 text-[13px] font-medium text-fg-muted ring-1 ring-line-strong transition hover:bg-ink-800 hover:text-fg disabled:opacity-50"
        >
          {busy === "reset" ? <Spinner /> : "Reset"}
        </button>
      </div>

      {(report || error) && (
        <div className="absolute right-5 top-full mt-2 w-[460px] rounded-xl bg-ink-850 p-4 text-xs shadow-2xl shadow-black/60 ring-1 ring-line-strong">
          <div className="mb-3 flex items-center justify-between">
            <span className="font-semibold text-fg">
              {error
                ? "Load failed"
                : `Loaded ${report!.loaded.length} scenario${report!.loaded.length > 1 ? "s" : ""} · ${steps.length} inputs`}
            </span>
            <button
              type="button"
              className="rounded p-0.5 text-fg-subtle hover:bg-ink-800 hover:text-fg"
              onClick={() => {
                setReport(null);
                setError("");
              }}
              aria-label="Close"
            >
              <Icon name="close" className="h-4 w-4" />
            </button>
          </div>
          {error && <div className="text-rose-300">{error}</div>}
          <ul className="max-h-72 space-y-1.5 overflow-y-auto">
            {steps.map((s, i) => (
              <li key={i} className="flex items-start gap-2.5">
                <span className={`mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full ${s.ok ? "bg-emerald-400" : "bg-rose-400"}`} />
                <span className="w-32 shrink-0 font-mono text-[10.5px] text-fg-subtle">{s.actions.join(", ")}</span>
                <span className="text-fg-muted">{s.note}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </header>
  );
}
