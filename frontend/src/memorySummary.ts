// What the shared memory holds right now, in words: "all 6 demo scenarios · 14 facts",
// "3. Low-trust rumor is rejected · 2 facts", "your own data · 4 facts", "empty".
// The scenario dropdown only shows what is *selected*; this shows what is actually *loaded*.
// It is worked out from the graph itself, so it stays right after a reset, an ingest, a load
// from another browser, or an API restart.
import type { GraphResponse, ScenarioInfo } from "./types";

export interface MemorySummary {
  label: string; // e.g. "3. Low-trust rumor is rejected · 2 facts"
  title: string; // tooltip: the loaded scenarios, one per line
}

export function summarizeMemory(graph: GraphResponse | null, scenarios: ScenarioInfo[]): MemorySummary | null {
  // An API older than this feature sends no `entities` (e.g. while a new deploy is rolling out)
  if (!graph || scenarios.length === 0 || scenarios.some((s) => !Array.isArray(s.entities))) return null;
  const facts = graph.nodes.filter((n) => n.data.kind === "fact").length;
  if (facts === 0) return { label: "empty", title: "Nothing is stored. Press Load demo." };

  const entities = new Set(graph.nodes.filter((n) => n.data.kind === "entity").map((n) => n.data.label));
  const loaded = new Set(
    scenarios.filter((s) => s.entities.length > 0 && s.entities.every((e) => entities.has(e))).map((s) => s.id),
  );
  // A scenario with no data of its own (time travel) is usable when the data it reuses is loaded
  for (const s of scenarios) {
    if (s.entities.length === 0 && s.requires.length > 0 && s.requires.every((r) => loaded.has(r))) loaded.add(s.id);
  }

  const present = scenarios.map((s, i) => ({ n: i + 1, title: s.title, id: s.id })).filter((s) => loaded.has(s.id));
  const what =
    present.length === scenarios.length
      ? `all ${scenarios.length} demo scenarios`
      : present.length === 1
        ? `${present[0].n}. ${present[0].title}`
        : present.length > 1
          ? `scenarios ${present.map((s) => s.n).join(", ")}`
          : "your own data";
  return {
    label: `${what} · ${facts} fact${facts === 1 ? "" : "s"}`,
    title: present.length ? present.map((s) => `${s.n}. ${s.title}`).join("\n") : "No demo scenario is loaded.",
  };
}
