// Shapes of the MemoryMesh API responses (backend/app/views.py and app/routes/*).

export type FactStatus = "active" | "superseded" | "conflicted" | "rejected" | "needs_review";

export type Action =
  | "NEW"
  | "DUPLICATE"
  | "SUPERSEDE"
  | "REFINE"
  | "COEXIST"
  | "CONFLICT"
  | "REJECT"
  | "HISTORICAL";

export type SourceType = "chat" | "document" | "system_log" | "api" | "user";

export interface SourceRef {
  id: string;
  short_id: string;
  name: string;
  type: SourceType;
  trust: number;
}

export interface Source extends SourceRef {
  created_at: string;
  observed_at: string | null;
  raw_snippet: string;
}

export interface Fact {
  id: string;
  short_id: string;
  subject_id: string;
  subject: string;
  predicate: string;
  object: string;
  object_type: "value" | "entity";
  object_entity_id: string | null;
  context: Record<string, string>;
  valid_from: string | null;
  valid_to: string | null;
  recorded_at: string;
  retracted_at: string | null;
  status: FactStatus;
  status_reason: string;
  confidence: number;
  source_ids: string[];
  label: string;
  sources: SourceRef[];
}

export interface LogEntry {
  id: string;
  timestamp: string;
  action: Action;
  reason: string;
  decided_by: "rule" | "llm" | "user";
  confidence: number;
  new_fact_id: string | null;
  new_fact_summary: string;
  candidate_fact_id: string | null;
  source_id: string | null;
  new_fact_short_id: string | null;
  candidate_fact_short_id: string | null;
  source_name: string | null;
}

export interface Conflict {
  id: string;
  short_id: string;
  fact_ids: string[];
  reason: string;
  created_at: string;
  resolved_at: string | null;
  resolution: string;
  facts: Fact[];
}

export interface Relation {
  type: string;
  label: string;
  fact: Fact | null;
}

export interface FactDetail {
  fact: Fact;
  sources: Source[];
  history: Fact[];
  relations: Relation[];
  log: LogEntry[];
  conflicts: Conflict[];
}

export interface GraphNodeData {
  id: string;
  kind: "entity" | "fact";
  label: string;
  entity_type?: string;
  short_id?: string;
  predicate?: string;
  object?: string;
  context?: Record<string, string>; // e.g. {"env": "prod"} (missing from older API versions)
  status?: FactStatus;
  confidence?: number;
  valid_at?: boolean;
  valid_from?: string | null;
  valid_to?: string | null;
  subject_id?: string;
}

export interface GraphEdgeData {
  id: string;
  source: string;
  target: string;
  type: string;
}

export interface GraphResponse {
  as_of: string;
  range: { min: string; max: string } | null;
  nodes: { data: GraphNodeData }[];
  edges: { data: GraphEdgeData }[];
}

export interface AnswerWarning {
  fact_id: string;
  short_id: string;
  kind: "conflicted" | "needs_review" | "low_confidence" | "no_longer_current";
  message: string;
}

export interface QueryFact extends Fact {
  score: number;
  similarity: number;
  hop: number;
  cited: boolean;
}

export interface BaselineAnswer {
  answer: string;
  answered_by: string;
  llm_error: string | null;
  cited: string[];
  chunks: { id: string; source_id: string; text: string; score: number }[];
  seconds: number;
}

export interface QueryResponse {
  question: string;
  answer: string;
  answered_by: "llm" | "template" | "none";
  llm_error: string | null;
  as_of: string;
  asked_about_now: boolean;
  time_phrase: string;
  context: Record<string, string> | null;
  entities: string[];
  cited: string[];
  facts: QueryFact[];
  warnings: AnswerWarning[];
  seconds: number;
  baseline?: BaselineAnswer;
}

export interface IngestResponse {
  source: Source;
  results: { fact: Fact; actions: Action[]; log: LogEntry[] }[];
  flagged: Fact[];
}

export interface Health {
  status: string;
  store: string;
  namespace: string | null;
  llm: string | null;
  llm_judge: boolean;
  embedder: string;
}

export interface ScenarioInfo {
  id: string;
  title: string;
  description: string;
  look_for?: string; // what a first-time visitor should notice (missing from older API versions)
  requires: string[];
  entities: string[]; // what its facts are about, as the memory names them
  steps: { note: string; text: string; source: string; source_type?: string; trust?: number }[];
  questions: string[];
}

export interface LoadReport {
  loaded: string[];
  report: {
    id: string;
    title: string;
    steps: {
      note: string;
      source: string;
      actions: string[];
      expected: string[];
      ok: boolean;
      facts: string[];
      flagged: string[];
    }[];
  }[];
}
