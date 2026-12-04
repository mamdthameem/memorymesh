// Thin typed client for the MemoryMesh API. The base URL comes from VITE_API_URL at build time.
import type {
  Conflict,
  FactDetail,
  GraphResponse,
  Health,
  IngestResponse,
  LoadReport,
  LogEntry,
  QueryResponse,
  ScenarioInfo,
  SourceType,
} from "./types";

export const API_URL = (import.meta.env.VITE_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError(`Cannot reach the API at ${API_URL}. Is it running?`, 0);
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* keep statusText */
    }
    throw new ApiError(detail, res.status);
  }
  return res.json() as Promise<T>;
}

const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export const api = {
  health: () => request<Health>("/health"),
  graph: () => request<GraphResponse>("/graph"),
  fact: (id: string) => request<FactDetail>(`/facts/${encodeURIComponent(id)}`),
  conflicts: (includeResolved = false) =>
    request<Conflict[]>(`/conflicts?include_resolved=${includeResolved}`),
  resolveConflict: (id: string, winnerFactId: string | null) =>
    post<unknown>(`/conflicts/${encodeURIComponent(id)}/resolve`, { winner_fact_id: winnerFactId }),
  log: (limit = 300) => request<LogEntry[]>(`/log?limit=${limit}`),
  query: (body: {
    question: string;
    as_of?: string | null;
    context?: Record<string, string> | null;
    compare?: boolean;
  }) => post<QueryResponse>("/query", body),
  ingest: (body: {
    text: string;
    source: { type: SourceType; name: string; trust: number };
    observed_at?: string | null;
  }) => post<IngestResponse>("/ingest", body),
  scenarios: () => request<ScenarioInfo[]>("/demo/scenarios"),
  loadScenario: (id: string) => post<LoadReport>(`/demo/load/${encodeURIComponent(id)}`),
  reset: () => post<{ status: string }>("/demo/reset"),
};
