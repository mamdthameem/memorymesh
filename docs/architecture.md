# MemoryMesh architecture

![MemoryMesh architecture](architecture.svg)

MemoryMesh is a memory layer for AI agents. Each new piece of information goes through a **write
path**, where it is compared with what is already known and given a decision. Each question goes
through a **read path**, which uses only the facts that were valid at the asked time and in the
asked context. Both paths work on a **memory graph** of facts, sources and the links between them.

## The six required components, and where they live

| Component (SNH-AI-03) | What it does here | Code |
|---|---|---|
| Memory graph | Entities, facts, sources, conflicts and decisions as nodes; SUPERSEDES, REFINES, DUPLICATE_OF, CONFLICTS_WITH, DEPENDS_ON, FROM_SOURCE, HAS_FACT as edges | `backend/app/store/` (`neo4j_store.py`, `memory_store.py`, `base.py`) |
| Contradiction engine | Decides DUPLICATE, SUPERSEDE, REFINE, COEXIST, CONFLICT, REJECT or HISTORICAL for every new fact, with a written reason | `backend/app/resolution.py`, `pipeline.py`, `judge.py` |
| Temporal reasoning | Bi-temporal validity windows; "as of" filtering; late-arriving history placed in the past | `backend/app/temporal.py`, `pipeline.py` (`_place_in_history`) |
| Provenance tracker | Every fact keeps its sources (type, trust, raw text, date) and every decision is logged | `backend/app/provenance.py`, `ResolutionLog` in `models.py` |
| Context-aware retrieval | Parses time and context from the question, filters, ranks, answers with citations and warnings | `backend/app/retrieval.py` |
| Demo with conflicting information | Six scripted scenarios plus a 44-case eval set | `demo/scenarios/`, `eval/` |

Plus **dependency propagation** (`backend/app/dependencies.py`). When a fact changes, the facts that
depend on it are flagged `needs_review`.

## Write path (`POST /ingest`)

1. **Extract** (`extraction.py`). The LLM turns free text into strict JSON facts:
   subject, predicate, value, context, date and dependencies. Pydantic validates the result. The
   demo loader and the eval send ready-made facts and skip this step, so they need no LLM.
2. **Normalize** (`normalize.py`). Entity names and aliases are canonicalised
   (`Prod Server 01` → `prod-server-01`). Predicates are mapped to a registry entry with a
   **cardinality**: `single` means one value at a time (a Python version), `multi` means several
   at once (installed packages). Context keys are snake_cased and values normalised, e.g.
   `{"Env": "Prod"}` → `{"env": "prod"}`.
3. **Find candidates**. These are the existing facts with the same subject and predicate, an
   indexed lookup in Neo4j.
4. **Resolve** (`resolution.py`). Deterministic rules run first, in this order:

```mermaid
flowchart TD
  N["New fact N vs live candidate C (same subject + predicate)"] --> A{"Same value, overlapping context?"}
  A -->|"yes"| DUP["DUPLICATE: merge sources, raise confidence"]
  A -->|"no"| B{"Contexts overlap?"}
  B -->|"no (prod vs staging)"| CO1["COEXIST"]
  B -->|"yes"| M{"Predicate allows several values?"}
  M -->|"yes"| CO2["COEXIST"]
  M -->|"no"| S{"One value a more specific form of the other?"}
  S -->|"N more specific (3 → 3.12)"| REF["REFINE"]
  S -->|"C more specific"| DUP2["DUPLICATE (agreement)"]
  S -->|"no"| R{"Low-trust N against a well-established C?"}
  R -->|"yes"| REJ["REJECT: stored with its reason, never deleted"]
  R -->|"no"| T{"Both facts dated?"}
  T -->|"N is later"| SUP["SUPERSEDE: C gets valid_to"]
  T -->|"N is earlier"| HIS["HISTORICAL: N placed in the past"]
  T -->|"same date"| J["LLM judge (ambiguous)"]
  T -->|"a date is missing"| K{"Both credible?"}
  K -->|"yes"| CON["CONFLICT: both kept, Conflict Inbox"]
  K -->|"no"| J
  J -->|"valid verdict"| V["judge's action, logged as decided_by=llm"]
  J -->|"timeout / bad output / no key"| CON
```

   - REFINE and REJECT come **before** the time rules on purpose. A more precise value is not a
     contradiction, and a newer but untrustworthy claim must not win just because it is newer.
   - REJECT needs all three of: new source trust < 0.5, candidate confidence ≥ 0.8, and a gap of
     at least 0.3.
   - A superseded candidate is history, not a rival. A new fact can only corroborate it (same
     value, date inside its window). Rejected facts are never candidates.
   - Every threshold lives in `backend/app/config.py` (`Thresholds`).

5. **Write and log**. A new fact starts with its source's trust as confidence. Confidence then
   changes by these rules (`provenance.py`):
   - corroboration: `c = 1 - (1 - c_old) × (1 - trust_new)`, so two sources at 0.9 and 0.8 give 0.98;
   - conflict: both sides × 0.6, never below 0.05;
   - user resolution in the Conflict Inbox: the winner goes to 0.95, logged as `decided_by=user`.

   Each decision is stored as a `ResolutionLog` with the action, the reason and who decided
   (rule, llm or user). This is the decision trace shown in the UI.
6. **Propagate** (`dependencies.py`). When a fact stops being current (it is superseded, or
   it loses a conflict in the Conflict Inbox), MemoryMesh walks
   `DEPENDS_ON` edges breadth-first, up to 3 hops. Each dependent becomes `needs_review`, and its
   confidence is multiplied by 0.8 per hop. The reason chain is kept, so the UI can show *why*
   "billing-lib v2 works on prod-server-01" is now in doubt.

## Read path (`POST /query`)

1. **Parse** with rules, no LLM. The parser finds the entities named in the question, a time
   ("in March" = mid-March of the most recent past March, "on 2026-06-20", "2 months ago",
   "before June", "last year") and a context ("in staging", "production" → `prod`).
2. **Filter**. It keeps only facts valid at that moment (`valid_from ≤ t < valid_to`, not rejected)
   and in an overlapping context. "Now" questions also exclude facts that were refined or
   superseded.
3. **Rank**. Score = cosine similarity (all-MiniLM-L6-v2) × confidence × recency weight
   (half-life 180 days, floor 0.5). Facts one graph hop away count × 0.7. The top 8 are kept.
4. **Answer**. The LLM answers **only from those facts** and cites them as `[F12]`. Any cited id
   that was not retrieved is removed. If the LLM fails, a template answer lists the facts instead.
5. **Warn**. The answer is flagged when a fact it used is `conflicted`, `needs_review`,
   low-confidence, or no longer current (for "as of" answers).

The naive-RAG baseline (`backend/app/baseline.py`) is the comparison point. It stores every raw
input as a chunk with its date and source, retrieves the top 5 by similarity, and asks the same LLM.

## Data model

| Node | Key fields |
|---|---|
| `Entity` | `id`, `name`, `type`, `aliases[]` |
| `Fact` | `subject_id`, `predicate`, `object`, `context`, **`valid_from` / `valid_to`** (world time: when it was true), **`recorded_at` / `retracted_at`** (system time: when we believed it), `status`, `confidence`, `source_ids[]`, short id `F12` |
| `Source` | `type` (chat, document, system_log, api, user), `name`, `trust` 0–1, `observed_at`, `raw_snippet` |
| `Conflict` | the two facts, open / resolved, resolution |
| `ResolutionLog` | `new_fact_id`, `candidate_fact_id`, `action`, `reason`, `decided_by`, `confidence`, timestamp |

Fact status is one of `active`, `superseded`, `conflicted`, `needs_review` or `rejected`. Nothing
is ever deleted. A replaced fact gets a `valid_to`, and a rejected one keeps its reason.

## LLM use and safety

- Groq `openai/gpt-oss-120b`, JSON mode, temperature 0, with a timeout on every call.
- Each call is cached on disk, keyed by model and prompt. Repeated questions cost nothing, and
  eval runs are reproducible.
- The LLM is used in three places only: extraction, the judge for ambiguous cases, and answer
  wording. Each one has a fallback that keeps the system working:

  | LLM use | Fallback |
  |---|---|
  | Extraction | Clear error (structured facts still work) |
  | Judge | CONFLICT, for a human to settle |
  | Answer | Template answer |

- Without a `GROQ_API_KEY`, the whole system still runs on rules.

## Storage, performance and scaling path

What exists today:

- **Storage behind an interface.** `MemoryStore` has two implementations. `Neo4jStore` is used in
  production on Aura. `InMemoryStore` is used for local dev, tests and the eval. The same engine
  code runs on both, and every demo scenario is tested on both.
- **Indexes.** Neo4j has uniqueness constraints on all ids, plus indexes on
  `(namespace, subject, predicate)` for candidate lookup and on short ids and entity names.
  Namespaces keep separate memories (demo, tests) apart inside one database.
- **Rules first.** In the eval, every one of the 110 facts was decided by rules, and the LLM judge
  was never called: 0.0 LLM calls per ingest in
  [`eval/results/20261205T054227Z.json`](../eval/results/20261205T054227Z.json). Writes cost
  database queries, not LLM tokens.

Known limits, and how to remove them:

| Today | Fine for | Scaling path |
|---|---|---|
| A query loads the namespace's facts, then filters time and context in Python | Demo scale (hundreds to a few thousand facts) | Push the validity and context filter into Cypher, and keep fact embeddings in a Neo4j vector index for top-k search |
| Embeddings are computed in the API process (cached in memory) | One instance | Store embeddings on `Fact` nodes at write time |
| One write lock serialises ingests | A single API instance | Per-entity locking, or Neo4j transactions with retry |
