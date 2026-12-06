// The memory graph (Cytoscape.js). Entities are dark boxes with an indigo outline; facts are
// tinted by status. Moving the timeline slider does not refetch anything: every fact node carries
// its validity window, so we just fade the facts that were not true at the chosen moment.
// Opening a story in the demo guide highlights that story's entities and facts and zooms to them.
import cytoscape, { type CollectionReturnValue, type Core, type ElementDefinition } from "cytoscape";
import { useEffect, useRef, useState } from "react";
import type { GraphNodeData, GraphResponse } from "../types";
import { STATUS_COLORS } from "../ui";

interface Props {
  graph: GraphResponse | null;
  asOf: Date | null; // null = now
  focus: Set<string> | null; // entity names of the story open in the demo guide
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

const FONT = "Inter, ui-sans-serif, system-ui, sans-serif";

// Cytoscape measures a label once, when its element is added. If the graph arrives before the
// Inter web font has loaded, the labels are measured with the fallback font and the wider Inter
// text is clipped at both ends. So the graph is drawn only once Inter is in (or after 2 s, if the
// font cannot be fetched), and drawn again if the font arrives after that.
function useFontEpoch(): number {
  const [epoch, setEpoch] = useState(0);
  useEffect(() => {
    let alive = true;
    const bump = () => {
      if (alive) setEpoch((e) => e + 1);
    };
    const timer = setTimeout(bump, 2000);
    Promise.all(["600 12px Inter", "500 10px Inter", "8px Inter"].map((f) => document.fonts.load(f))).then(
      () => {
        clearTimeout(timer);
        bump();
      },
      () => {}, // no Inter: the 2 s timer draws with the fallback font
    );
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, []);
  return epoch;
}

const STYLE: cytoscape.StylesheetJson = [
  {
    selector: "node",
    style: {
      label: "data(label)",
      "text-wrap": "wrap",
      "text-valign": "center",
      "text-halign": "center",
      "font-family": FONT,
      shape: "round-rectangle",
      width: "data(w)",
      height: "data(h)",
    },
  },
  {
    selector: 'node[kind = "entity"]',
    style: {
      "background-color": "#15152a",
      "border-color": "#6b6cf0",
      "border-width": 1.5,
      color: "#ececf4",
      "font-size": 12,
      "font-weight": 600,
    },
  },
  {
    // A tinted fill with a solid outline in the status colour reads well on the dark canvas
    selector: 'node[kind = "fact"]',
    style: {
      "background-color": "data(color)",
      "background-opacity": 0.16,
      "border-color": "data(color)",
      "border-width": 1.25,
      color: "#e4e4ee",
      "font-size": 10,
      "font-weight": 500,
    },
  },
  {
    selector: 'node[status = "rejected"]',
    // kept for the record, never deleted: always visible, dimmed and dashed
    style: { "border-style": "dashed", opacity: 0.6 },
  },
  { selector: ".faded", style: { opacity: 0.3 } },
  // Time travel: a fact that is superseded today but was current on the chosen date is shown
  // the way it looked then, as active
  {
    selector: ".current-then",
    style: { "background-color": STATUS_COLORS.active, "border-color": STATUS_COLORS.active },
  },
  { selector: 'node[kind = "fact"].hover', style: { "border-width": 2, "background-opacity": 0.26 } },
  {
    selector: "node:selected, .picked",
    style: {
      "border-width": 2.5,
      "border-color": "#ffffff",
      "border-style": "solid",
      "underlay-color": "#6b6cf0",
      "underlay-opacity": 0.35,
      "underlay-padding": 6,
    },
  },
  {
    selector: "edge",
    style: {
      width: 1.25,
      "curve-style": "bezier",
      "line-color": "#34344d",
      "target-arrow-color": "#34344d",
      "arrow-scale": 0.8,
      "font-family": FONT,
      "font-size": 8,
      color: "#8a8aa3",
      "text-background-color": "#07070d",
      "text-background-opacity": 0.9,
      "text-background-padding": "2px",
      "text-background-shape": "roundrectangle",
    },
  },
  { selector: 'edge[type = "HAS_OBJECT"]', style: { "line-style": "dotted", "target-arrow-shape": "triangle" } },
  {
    selector: 'edge[type = "SUPERSEDES"]',
    style: {
      "line-color": "#5a5a7a",
      "target-arrow-color": "#5a5a7a",
      "target-arrow-shape": "triangle",
      label: "supersedes",
    },
  },
  {
    selector: 'edge[type = "REFINES"]',
    style: {
      "line-color": "#22b8cf",
      "target-arrow-color": "#22b8cf",
      "target-arrow-shape": "triangle",
      label: "refines",
    },
  },
  {
    selector: 'edge[type = "CONFLICTS_WITH"]',
    style: { "line-color": "#f43f5e", "line-style": "dashed", width: 1.75, label: "conflicts", color: "#fda4af" },
  },
  {
    selector: 'edge[type = "DEPENDS_ON"]',
    style: {
      "line-color": "#f59e0b",
      "target-arrow-color": "#f59e0b",
      "target-arrow-shape": "triangle",
      "line-style": "dashed",
      label: "depends on",
      color: "#fcd34d",
    },
  },
  { selector: "edge.faded", style: { opacity: 0.15 } },
  // Story focus: everything outside the open story steps back (wins over the timeline fading)
  { selector: "node.dim", style: { opacity: 0.08 } },
  { selector: "edge.dim", style: { opacity: 0.05 } },
];

// "F4 · runs Python version" / "3.11 (prod)": the property in words, the context in brackets
function factLabel(d: GraphNodeData): string {
  const words = (d.predicate ?? "")
    .replaceAll("_", " ")
    .replace(/\bpython\b/i, "Python")
    .replace(/\bos\b/i, "OS");
  const context = d.context && Object.keys(d.context).length ? ` (${Object.values(d.context).join(", ")})` : "";
  return `${d.short_id} · ${words}\n${d.object}${context}`;
}

function toElements(graph: GraphResponse): ElementDefinition[] {
  const nodes = graph.nodes.map(({ data: raw }) => {
    const data = raw.kind === "fact" && raw.predicate ? { ...raw, label: factLabel(raw) } : raw;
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

function clusterLayout(graph: GraphResponse, panelW: number, panelH: number): Map<string, Point> {
  const entities = graph.nodes.filter((n) => n.data.kind === "entity").map((n) => n.data);
  const facts = graph.nodes.filter((n) => n.data.kind === "fact").map((n) => n.data);
  const objectOf = new Map<string, string>(); // fact id -> entity id it points to
  for (const { data } of graph.edges) if (data.type === "HAS_OBJECT") objectOf.set(data.source, data.target);

  const subjects = entities.filter((e) => facts.some((f) => f.subject_id === e.id));
  const placedAsObject = new Set<string>();
  const clusters: Cluster[] = subjects.map((entity) => {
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

  // Pack clusters into rows (like words in a paragraph). Try a range of row widths and keep the
  // one that lets the drawing be shown largest in the panel, so it fills a wide panel instead of
  // turning into one tall column.
  const widest = Math.max(COL, ...clusters.map((c) => c.width));
  const total = clusters.reduce((sum, c) => sum + c.width + GAP_X, 0);
  let best = pack(clusters, widest);
  let bestScale = 0;
  for (let i = 0; i <= 40; i++) {
    const candidate = pack(clusters, widest + ((total - widest) * i) / 40);
    const scale = Math.min((panelW - 2 * FIT_PAD) / candidate.width, (panelH - TITLE_SPACE - FIT_PAD) / candidate.height);
    if (scale > bestScale + 1e-6) {
      best = candidate;
      bestScale = scale;
    }
  }
  const pos = best.pos;
  // Anything left (an entity with no facts at all): a final row
  let lx = 0;
  for (const e of entities) {
    if (!pos.has(e.id)) {
      pos.set(e.id, { x: lx, y: best.height + GAP_Y });
      lx += COL;
    }
  }
  return pos;
}

type Point = { x: number; y: number };
type Cluster = { items: { id: string; x: number; y: number }[]; width: number; height: number };
const GAP_X = 50; // between clusters in a row
const GAP_Y = 40; // between rows of clusters

function pack(clusters: Cluster[], maxWidth: number): { pos: Map<string, Point>; width: number; height: number } {
  const pos = new Map<string, Point>();
  let x0 = 0;
  let y0 = 0;
  let rowHeight = 0;
  let right = 0;
  for (const c of clusters) {
    if (x0 > 0 && x0 + c.width > maxWidth + 0.5) {
      x0 = 0;
      y0 += rowHeight + GAP_Y;
      rowHeight = 0;
    }
    for (const item of c.items) pos.set(item.id, { x: x0 + item.x, y: y0 + item.y });
    right = Math.max(right, x0 + c.width);
    x0 += c.width + GAP_X;
    rowHeight = Math.max(rowHeight, c.height);
  }
  return { pos, width: Math.max(right, 1), height: Math.max(y0 + rowHeight, 1) };
}

// Fit the drawing (or one story of it) into the panel, below the "Memory graph" title and the pills
// in the top corners, and never zoom a small memory up to giant boxes
const TITLE_SPACE = 64;
const FIT_PAD = 40;

function fitBelowTitle(cy: Core, eles: CollectionReturnValue = cy.elements(), animate = false) {
  if (eles.empty()) return;
  const bb = eles.boundingBox();
  const w = cy.width();
  const h = cy.height();
  const maxZoom = eles.same(cy.elements()) ? 1.35 : 1.6;
  const zoom = Math.max(
    cy.minZoom(),
    Math.min(maxZoom, (w - 2 * FIT_PAD) / bb.w, (h - TITLE_SPACE - FIT_PAD) / bb.h),
  );
  const pan = {
    x: (w - bb.w * zoom) / 2 - bb.x1 * zoom,
    y: TITLE_SPACE + (h - TITLE_SPACE - FIT_PAD - bb.h * zoom) / 2 - bb.y1 * zoom,
  };
  cy.stop(true); // drop an unfinished zoom animation
  if (animate) cy.animate({ zoom, pan, duration: 350, easing: "ease-in-out-cubic" });
  else cy.viewport({ zoom, pan });
}

export function GraphView({ graph, asOf, focus, selectedFactId, onSelectFact }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);
  const focusedRef = useRef<CollectionReturnValue | null>(null); // the open story's elements
  const fontEpoch = useFontEpoch(); // 0 until the label font is ready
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
    // Facts are clickable: show a pointer and lift the node under the mouse
    cy.on("mouseover", 'node[kind = "fact"]', (evt) => {
      evt.target.addClass("hover");
      if (containerRef.current) containerRef.current.style.cursor = "pointer";
    });
    cy.on("mouseout", 'node[kind = "fact"]', (evt) => {
      evt.target.removeClass("hover");
      if (containerRef.current) containerRef.current.style.cursor = "";
    });
    cyRef.current = cy;
    if (import.meta.env.DEV) (window as unknown as { cy: Core }).cy = cy; // for debugging
    // Keep the canvas in sync with the panel size (window resize, devtools...) and refit
    const observer = new ResizeObserver(() => {
      cy.resize();
      fitBelowTitle(cy, focusedRef.current ?? cy.elements());
    });
    if (containerRef.current) observer.observe(containerRef.current);
    return () => {
      observer.disconnect();
      cy.destroy();
    };
  }, []);

  // New data: swap the elements and place them with the cluster layout below
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy || !graph || fontEpoch === 0) return;
    const elements = toElements(graph);
    const positions = clusterLayout(graph, Math.max(cy.width(), 300), Math.max(cy.height(), 200));
    cy.batch(() => {
      cy.elements().remove();
      cy.add(
        elements.map((e) =>
          e.group === "nodes" ? { ...e, position: positions.get(e.data.id!) ?? { x: 0, y: 0 } } : e,
        ),
      );
    });
    fitBelowTitle(cy);
  }, [graph, fontEpoch]);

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
  }, [graph, asOf, fontEpoch]);

  // Story focus: keep the story's entities, their facts and the values they point to; dim the
  // rest and zoom to the story. Closing the story shows the whole memory again.
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    const hadFocus = focusedRef.current !== null;
    cy.batch(() => cy.elements().removeClass("dim"));
    focusedRef.current = null;
    if (focus && focus.size > 0) {
      const subjects = cy.nodes('[kind = "entity"]').filter((n) => focus.has(n.data("label")));
      const subjectIds = new Set(subjects.map((n) => n.id()));
      const facts = cy.nodes('[kind = "fact"]').filter((n) => subjectIds.has(n.data("subject_id")));
      const values = facts.outgoers('edge[type = "HAS_OBJECT"]').targets();
      const nodes = subjects.union(facts).union(values);
      if (!nodes.empty()) {
        const kept = nodes.union(nodes.edgesWith(nodes));
        cy.batch(() => cy.elements().not(kept).addClass("dim"));
        focusedRef.current = kept;
        fitBelowTitle(cy, kept, true);
        return;
      }
    }
    if (hadFocus) fitBelowTitle(cy, cy.elements(), true);
  }, [focus, graph, fontEpoch]);

  // Highlight the fact open in the drawer
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.nodes().removeClass("picked");
    if (selectedFactId) cy.getElementById(selectedFactId).addClass("picked");
  }, [selectedFactId, graph, fontEpoch]);

  const empty = graph !== null && graph.nodes.length === 0;
  return (
    <div className="absolute inset-0">
      {/* Cytoscape forces position:relative on its container, so size it explicitly */}
      <div ref={containerRef} style={{ width: "100%", height: "100%" }} />
      {empty && (
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
          <div className="max-w-xs rounded-2xl border border-line-strong bg-ink-850/90 px-6 py-5 text-center shadow-2xl shadow-black/40">
            <div className="text-sm font-medium text-fg">The memory is empty</div>
            <p className="mt-1.5 text-xs leading-relaxed text-fg-subtle">
              Load the stories from the top bar, or add your own text in the Ingest tab.
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
