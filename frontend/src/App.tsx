// Layout: header with demo controls · graph + timeline on the left · tabs on the right
// (Chat, Ingest, Conflict Inbox, Decision log) · fact drawer sliding over the right side.
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, API_URL, ApiError } from "./api";
import { ChatPanel } from "./components/ChatPanel";
import { ConflictsPanel } from "./components/ConflictsPanel";
import { FactDrawer } from "./components/FactDrawer";
import { GraphView } from "./components/GraphView";
import { IngestPanel } from "./components/IngestPanel";
import { LogPanel } from "./components/LogPanel";
import { TimelineSlider } from "./components/TimelineSlider";
import { summarizeMemory, type MemorySummary } from "./memorySummary";
import type { GraphResponse, Health, LoadReport, ScenarioInfo } from "./types";
import { Spinner } from "./ui";

type Tab = "chat" | "ingest" | "conflicts" | "log";

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [apiError, setApiError] = useState("");
  const [waking, setWaking] = useState(false); // the API is still starting up
  const [graph, setGraph] = useState<GraphResponse | null>(null);
  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([]);
  const [openConflicts, setOpenConflicts] = useState(0);
  const [version, setVersion] = useState(0); // bump to make every panel refetch
  const [asOf, setAsOf] = useState<Date | null>(null);
  const [tab, setTab] = useState<Tab>("chat");
  const [selectedFact, setSelectedFact] = useState<string | null>(null);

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
        .then((h) => {
          if (cancelled) return;
          clearTimeout(timer);
          setHealth(h);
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

  const suggestions = useMemo(() => [...new Set(scenarios.flatMap((s) => s.questions))], [scenarios]);
  const memory = useMemo(() => summarizeMemory(graph, scenarios), [graph, scenarios]);

  const tabs: { id: Tab; label: string; badge?: number }[] = [
    { id: "chat", label: "Ask" },
    { id: "ingest", label: "Ingest" },
    { id: "conflicts", label: "Conflict Inbox", badge: openConflicts },
    { id: "log", label: "Decision log" },
  ];

  return (
    <div className="flex h-screen flex-col bg-slate-100 text-slate-900">
      <Header
        health={health}
        scenarios={scenarios}
        memory={memory}
        onChanged={refresh}
        onLoaded={() => setAsOf(null)}
      />
      {waking ? (
        <div className="flex items-center justify-center gap-2 bg-amber-100 px-4 py-1.5 text-center text-xs text-amber-900">
          <Spinner />
          Waking up the API. The free hosting tier sleeps when idle, so the first load can take up to a minute.
        </div>
      ) : (
        apiError && (
          <div className="bg-rose-600 px-4 py-1.5 text-center text-xs text-white">
            {apiError} (API: {API_URL})
          </div>
        )
      )}
      <main className="relative grid min-h-0 flex-1 grid-cols-[1fr_460px]">
        <section className="flex min-h-0 flex-col">
          <div className="relative min-h-0 flex-1 bg-[radial-gradient(#e2e8f0_1px,transparent_1px)] [background-size:18px_18px]">
            <GraphView graph={graph} asOf={asOf} selectedFactId={selectedGraphId} onSelectFact={setSelectedFact} />
            {asOf && (
              <div className="absolute left-1/2 top-3 -translate-x-1/2 rounded-full bg-indigo-600 px-3 py-1 text-xs font-medium text-white shadow">
                Time travel: showing what was true on {asOf.toISOString().slice(0, 10)}
              </div>
            )}
          </div>
          <TimelineSlider graph={graph} asOf={asOf} onChange={setAsOf} />
        </section>

        <section className="flex min-h-0 flex-col border-l border-slate-200 bg-slate-50">
          <nav className="flex border-b border-slate-200 bg-white">
            {tabs.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`flex flex-1 items-center justify-center gap-1.5 border-b-2 px-2 py-2.5 text-sm font-medium ${
                  tab === t.id ? "border-indigo-600 text-indigo-700" : "border-transparent text-slate-500 hover:text-slate-800"
                }`}
              >
                {t.label}
                {t.badge ? (
                  <span className="rounded-full bg-rose-600 px-1.5 text-[10px] font-bold text-white">{t.badge}</span>
                ) : null}
              </button>
            ))}
          </nav>
          <div className="min-h-0 flex-1">
            {/* Chat stays mounted so the conversation survives tab switches */}
            <div className={tab === "chat" ? "h-full" : "hidden"}>
              <ChatPanel asOf={asOf} suggestions={suggestions} memoryLabel={memory?.label} onSelectFact={setSelectedFact} />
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
  health,
  scenarios,
  memory,
  onChanged,
  onLoaded,
}: {
  health: Health | null;
  scenarios: ScenarioInfo[];
  memory: MemorySummary | null;
  onChanged: () => void;
  onLoaded: () => void;
}) {
  const [choice, setChoice] = useState("all");
  const [busy, setBusy] = useState<"" | "load" | "reset">("");
  const [report, setReport] = useState<LoadReport | null>(null);
  const [error, setError] = useState("");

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
  const selected = scenarios.find((s) => s.id === choice);

  return (
    <header className="relative z-30 flex items-center gap-4 border-b border-slate-200 bg-white px-4 py-2.5">
      <div className="flex items-center gap-2.5">
        <img src="/favicon.svg" alt="" className="h-8 w-8" />
        <div>
          <div className="text-base font-bold leading-tight">MemoryMesh</div>
          <div className="text-[11px] leading-tight text-slate-500">Conflict-aware long-term memory for AI agents</div>
        </div>
      </div>
      {health && (
        <div className="hidden gap-1.5 text-[11px] xl:flex">
          <Pill label="graph" value={health.store === "Neo4jStore" ? "Neo4j" : "in-memory"} />
          <Pill label="LLM" value={health.llm ?? "off (rules only)"} />
          <Pill label="embeddings" value={health.embedder.split(" ")[0].replace("sentence-transformers/", "")} />
        </div>
      )}
      <div className="ml-auto flex items-center gap-2">
        {memory && (
          <span
            className="max-w-[300px] truncate rounded-full bg-indigo-50 px-2.5 py-1 text-xs text-indigo-900 ring-1 ring-indigo-200"
            title={memory.title}
          >
            <span className="text-indigo-500">In memory:</span> {memory.label}
          </span>
        )}
        <select
          value={choice}
          onChange={(e) => setChoice(e.target.value)}
          className="max-w-[260px] rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm"
          title={selected?.description}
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
          className="rounded-md bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          {busy === "load" ? <Spinner /> : "Load demo"}
        </button>
        <button
          type="button"
          onClick={() => run("reset")}
          disabled={busy !== ""}
          className="rounded-md px-3 py-1.5 text-sm font-medium text-slate-600 ring-1 ring-slate-300 hover:bg-slate-50 disabled:opacity-50"
        >
          {busy === "reset" ? <Spinner /> : "Reset"}
        </button>
      </div>
      {(report || error) && (
        <div className="absolute right-4 top-full mt-2 w-[440px] rounded-lg bg-white p-3 text-xs shadow-xl ring-1 ring-slate-200">
          <div className="mb-2 flex items-center justify-between">
            <span className="font-semibold text-slate-700">
              {error ? "Load failed" : `Loaded ${report!.loaded.length} scenario${report!.loaded.length > 1 ? "s" : ""}: ${steps.length} inputs`}
            </span>
            <button type="button" className="text-slate-400 hover:text-slate-700" onClick={() => { setReport(null); setError(""); }}>
              ×
            </button>
          </div>
          {error && <div className="text-rose-700">{error}</div>}
          <ul className="max-h-72 space-y-1 overflow-y-auto">
            {steps.map((s, i) => (
              <li key={i} className="flex gap-2">
                <span className={s.ok ? "text-emerald-600" : "text-rose-600"}>{s.ok ? "✓" : "✗"}</span>
                <span className="w-36 shrink-0 font-mono text-[10px] text-slate-500">{s.actions.join(", ")}</span>
                <span className="text-slate-700">{s.note}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </header>
  );
}

function Pill({ label, value }: { label: string; value: string }) {
  return (
    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-slate-600">
      <span className="text-slate-400">{label}</span> {value}
    </span>
  );
}
