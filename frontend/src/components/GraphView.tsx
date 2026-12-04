// The memory graph (Cytoscape.js). Entities are indigo boxes; facts are colored by status.
// Moving the timeline slider does not refetch anything: every fact node carries its validity
// window, so we just fade the facts that were not true at the chosen moment.
import cytoscape, { type Core, type ElementDefinition } from "cytoscape";
import { useEffect, useRef } from "react";
import type { GraphNodeData, GraphResponse } from "../types";
import { STATUS_COLORS } from "../ui";

interface Props {
  graph: GraphResponse | null;
  asOf: Date | null; // null = now
  selectedFactId: string | null;
  onSelectFact: (id: string) => void;
}

export function isValidAt(
  data: { status?: string; valid_from?: string | null; valid_to?: string | null },
  at: Date,
  isNow: boolean,
): boolean {
  if (data.status === "rejected") return false;
  if (isNow && data.status === "superseded") return false;
  const t = at.getTime();
  const from = data.valid_from ? Date.parse(data.valid_from) : null;
  const to = data.valid_to ? Date.parse(data.valid_to) : null;
  return (from === null || from <= t) && (to === null || t < to);
}

const STYLE: cytoscape.StylesheetJson = [
  {
    selector: "node",
    style: {
      label: "data(label)",
      "text-wrap": "wrap",
      "text-valign": "center",
      "text-halign": "center",
      "font-family": "ui-sans-serif, system-ui, sans-serif",
      shape: "round-rectangle",
      width: "data(w)",
      height: "data(h)",
    },
  },
  {
    selector: 'node[kind = "entity"]',
    style: {
      "background-color": "#eef2ff",
      "border-color": "#4f46e5",
      "border-width": 2,
      color: "#312e81",
      "font-size": 12,
      "font-weight": "bold",
    },
  },
  {
    selector: 'node[kind = "fact"]',
    style: {
      "background-color": "data(color)",
      color: "#ffffff",
      "font-size": 10,
      "border-width": 0,
    },
  },
  {
    selector: 'node[status = "rejected"]',
    // kept for the record, never deleted: always visible, dimmed and dashed
    style: { "border-width": 2, "border-style": "dashed", "border-color": "#18181b", opacity: 0.55 },
  },
  { selector: ".faded", style: { opacity: 0.22 } },
  // Time travel: a fact that is superseded today but was current on the chosen date is shown
  // the way it looked then, as active
  { selector: ".current-then", style: { "background-color": STATUS_COLORS.active } },
  {
    selector: "node:selected, .picked",
    style: { "border-width": 3, "border-color": "#0f172a", "border-style": "solid" },
  },
  {
    selector: "edge",
    style: {
      width: 1.5,
      "curve-style": "bezier",
      "line-color": "#cbd5e1",
      "target-arrow-color": "#cbd5e1",
      "font-size": 8,
      color: "#475569",
      "text-background-color": "#ffffff",
      "text-background-opacity": 0.85,
      "text-background-padding": "1px",
    },
  },
  { selector: 'edge[type = "HAS_OBJECT"]', style: { "line-style": "dotted", "target-arrow-shape": "triangle" } },
  {
    selector: 'edge[type = "SUPERSEDES"]',
    style: {
      "line-color": "#64748b",
      "target-arrow-color": "#64748b",
      "target-arrow-shape": "triangle",
      label: "supersedes",
    },
  },
  {
    selector: 'edge[type = "REFINES"]',
    style: {
      "line-color": "#0891b2",
      "target-arrow-color": "#0891b2",
      "target-arrow-shape": "triangle",
      label: "refines",
    },
  },
  {
    selector: 'edge[type = "CONFLICTS_WITH"]',
    style: { "line-color": "#e11d48", "line-style": "dashed", width: 2, label: "conflicts" },
  },
  {
    selector: 'edge[type = "DEPENDS_ON"]',
    style: {
      "line-color": "#d97706",
      "target-arrow-color": "#d97706",
      "target-arrow-shape": "triangle",
      "line-style": "dashed",
      label: "depends on",
    },
  },
  { selector: "edge.faded", style: { opacity: 0.1 } },
];

function toElements(graph: GraphResponse): ElementDefinition[] {
  const nodes = graph.nodes.map(({ data }) => {
    const lines = data.label.split("\n");
    const longest = Math.max(...lines.map((l) => l.length));
    const charWidth = data.kind === "entity" ? 7.4 : 6.2;
    return {
      group: "nodes" as const,
      data: {
        ...data,
        color: data.status ? STATUS_COLORS[data.status] : undefined,
        w: Math.max(56, longest * charWidth + 20),
        h: lines.length * 14 + 14,
      },
    };
  });
  const edges = graph.edges.map(({ data }) => ({ group: "edges" as const, data }));
  return [...nodes, ...edges];
}

// Layout: one cluster per entity. Each property gets a row, and its versions run left to
// right in time order, so a chain like 3.10 -> 3.12 reads as a little timeline. Entities that
// only appear as values (e.g. "meera") sit under the first fact that points to them.
const COL = 175;
const ROW = 58;

function factOrder(a: GraphNodeData, b: GraphNodeData): number {
  const ta = a.valid_from ? Date.parse(a.valid_from) : -Infinity;
  const tb = b.valid_from ? Date.parse(b.valid_from) : -Infinity;
  if (ta !== tb) return ta - tb;
  return Number(a.short_id?.slice(1)) - Number(b.short_id?.slice(1));
}

function clusterLayout(graph: GraphResponse, aspect: number): Map<string, { x: number; y: number }> {
  const pos = new Map<string, { x: number; y: number }>();
  const entities = graph.nodes.filter((n) => n.data.kind === "entity").map((n) => n.data);
  const facts = graph.nodes.filter((n) => n.data.kind === "fact").map((n) => n.data);
  const objectOf = new Map<string, string>(); // fact id -> entity id it points to
  for (const { data } of graph.edges) if (data.type === "HAS_OBJECT") objectOf.set(data.source, data.target);

  const subjects = entities.filter((e) => facts.some((f) => f.subject_id === e.id));
  const placedAsObject = new Set<string>();
  const clusters = subjects.map((entity) => {
    const rows = new Map<string, GraphNodeData[]>();
    for (const f of facts.filter((f) => f.subject_id === entity.id)) {
      rows.set(f.predicate!, [...(rows.get(f.predicate!) ?? []), f]);
    }
    const items: { id: string; x: number; y: number }[] = [{ id: entity.id, x: 0, y: 0 }];
    let y = 0;
    let width = COL;
    for (const predicate of [...rows.keys()].sort()) {
      const row = rows.get(predicate)!.sort(factOrder);
      let extra = 0;
      row.forEach((f, j) => {
        const x = COL * (j + 1);
        items.push({ id: f.id, x, y });
        const target = objectOf.get(f.id);
        const isSubject = target && subjects.some((s) => s.id === target);
        if (target && !isSubject && !placedAsObject.has(target)) {
          placedAsObject.add(target);
          items.push({ id: target, x, y: y + 44 });
          extra = 44;
        }
      });
      width = Math.max(width, COL * (row.length + 1));
      y += ROW + extra;
    }
    return { items, width, height: Math.max(y, ROW) };
  });

  // Pack clusters into rows (like words in a paragraph), with a row width chosen so the
  // whole drawing has roughly the panel's aspect ratio
  const area = clusters.reduce((sum, c) => sum + (c.width + 50) * (c.height + 40), 0);
  const maxWidth = Math.max(3 * COL, ...clusters.map((c) => c.width), Math.sqrt(area * aspect));
  let x0 = 0;
  let y0 = 0;
  let rowHeight = 0;
  for (const c of clusters) {
    if (x0 > 0 && x0 + c.width > maxWidth) {
      x0 = 0;
      y0 += rowHeight + 40;
      rowHeight = 0;
    }
    for (const item of c.items) pos.set(item.id, { x: x0 + item.x, y: y0 + item.y });
    x0 += c.width + 50;
    rowHeight = Math.max(rowHeight, c.height);
  }
  // Anything left (an entity with no facts at all): a final row
  let lx = 0;
  for (const e of entities) {
    if (!pos.has(e.id)) {
      pos.set(e.id, { x: lx, y: y0 + rowHeight + 40 });
      lx += COL;
    }
  }
  return pos;
}

export function GraphView({ graph, asOf, selectedFactId, onSelectFact }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);
  const onSelectRef = useRef(onSelectFact);
  onSelectRef.current = onSelectFact;

  // Create the Cytoscape instance once
  useEffect(() => {
    const cy = cytoscape({
      container: containerRef.current,
      style: STYLE,
      minZoom: 0.2,
      maxZoom: 2.5,
    });
    cy.on("tap", 'node[kind = "fact"]', (evt) => onSelectRef.current(evt.target.id()));
    cyRef.current = cy;
    if (import.meta.env.DEV) (window as unknown as { cy: Core }).cy = cy; // for debugging
    // Keep the canvas in sync with the panel size (window resize, drawer, devtools...)
    const observer = new ResizeObserver(() => cy.resize());
    if (containerRef.current) observer.observe(containerRef.current);
    return () => {
      observer.disconnect();
      cy.destroy();
    };
  }, []);

  // New data: swap the elements and place them with the cluster layout below
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy || !graph) return;
    const elements = toElements(graph);
    const aspect = Math.max(cy.width(), 1) / Math.max(cy.height(), 1);
    const positions = clusterLayout(graph, Math.min(Math.max(aspect, 0.6), 2.5));
    cy.batch(() => {
      cy.elements().remove();
      cy.add(
        elements.map((e) =>
          e.group === "nodes" ? { ...e, position: positions.get(e.data.id!) ?? { x: 0, y: 0 } } : e,
        ),
      );
    });
    cy.fit(undefined, 44); // room for the legend
  }, [graph]);

  // Timeline: fade facts (and their edges) that were not valid at the chosen moment
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    const at = asOf ?? new Date();
    cy.batch(() => {
      cy.nodes('[kind = "fact"]').forEach((n) => {
        const valid = isValidAt(n.data(), at, asOf === null);
        n.toggleClass("faded", !valid && n.data("status") !== "rejected");
        n.toggleClass("current-then", valid && asOf !== null && n.data("status") === "superseded");
      });
      cy.edges().forEach((e) => {
        e.toggleClass("faded", e.source().hasClass("faded") || e.target().hasClass("faded"));
      });
    });
  }, [graph, asOf]);

  // Highlight the fact open in the drawer
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.nodes().removeClass("picked");
    if (selectedFactId) cy.getElementById(selectedFactId).addClass("picked");
  }, [selectedFactId, graph]);

  const empty = graph !== null && graph.nodes.length === 0;
  return (
    <div className="absolute inset-0">
      {/* Cytoscape forces position:relative on its container, so size it explicitly */}
      <div ref={containerRef} style={{ width: "100%", height: "100%" }} />
      {empty && (
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
          <div className="rounded-lg bg-white/90 px-5 py-4 text-center text-sm text-slate-500 shadow-sm ring-1 ring-slate-200">
            Memory is empty. Load a demo scenario above, or ingest something.
          </div>
        </div>
      )}
      <Legend />
    </div>
  );
}

function Legend() {
  const items: [string, string][] = [
    ["active", STATUS_COLORS.active],
    ["superseded", STATUS_COLORS.superseded],
    ["conflicted", STATUS_COLORS.conflicted],
    ["needs review", STATUS_COLORS.needs_review],
    ["rejected", STATUS_COLORS.rejected],
  ];
  return (
    <div className="absolute bottom-2 left-2 flex flex-wrap gap-x-3 gap-y-1 rounded-md bg-white/90 px-2.5 py-1.5 text-[11px] text-slate-600 shadow-sm ring-1 ring-slate-200">
      <span className="flex items-center gap-1">
        <span className="h-2.5 w-3.5 rounded-sm border-2 border-indigo-600 bg-indigo-50" /> entity
      </span>
      {items.map(([label, color]) => (
        <span key={label} className="flex items-center gap-1">
          <span className="h-2.5 w-3.5 rounded-sm" style={{ background: color }} /> {label}
        </span>
      ))}
      <span className="flex items-center gap-1">
        <span className="w-4 border-t-2 border-dashed border-amber-600" /> depends on
      </span>
      <span className="flex items-center gap-1">
        <span className="w-4 border-t-2 border-dashed border-rose-600" /> conflicts
      </span>
    </div>
  );
}
