# CLAUDE.md — MemoryMesh (SNH'26 AI Track)

> **Read this first, every session.** This file is the single source of truth for what we are
> building, why, under which rules, and how. If something here conflicts with a casual request,
> ask before breaking a rule in Section 2.

Developer: **Thameem** (solo, final-year B.E. AI & ML student). Claude Code assists; Thameem owns,
understands and presents every line.

---

## 1. The hackathon

| Item | Detail |
|---|---|
| Name | Specto National Hackathon 2026 (SNH'26) |
| Organizer | SpectoV — https://snh.hiringspectov.com |
| Track | **AI** (other tracks: App Dev, Web Dev — not ours) |
| Problem statement | **SNH-AI-03 — MemoryMesh: Conflict-Aware Long-Term AI Memory** |
| Participation | **Individual only.** No teams, no joint submissions |
| Repo created | Dec 1, 2026 (fresh repo, nothing pre-built) |
| Build phase | Dec 1 – Dec 6, 2026 (real coding days: **Dec 2 – Dec 6**) |
| Submission deadline | **Dec 6, 2026** via the official SNH'26 platform. Exact cut-off time is not published → our target is **Dec 5 night**, Dec 6 is buffer only |
| Evaluation | Dec 7 – 13, 2026 |
| Results | Dec 14, 2026 |
| Prizes | Winner ₹2,00,000 · 1st Runner-Up ₹1,00,000 · 2nd Runner-Up ₹50,000 · Top 10 per track ₹10,000 each. Top performers may get a 6-month paid internship (not guaranteed) |

### 1.1 Judging criteria and what each means for us

| Criterion | Weight | How we score on it |
|---|---|---|
| Technical Implementation | 25% | Every required component actually works end-to-end; clean, tested code; real graph + temporal logic, not a prompt wrapper |
| Innovation & Originality | 20% | Our own resolution engine (not a wrapped library) + **dependency propagation** ("this fact changed, so these other facts may now be wrong") + bi-temporal "as of" queries |
| Problem Solving & Impact | 20% | Measured improvement over a naive append-only RAG baseline on a conflict test set; clear real-world use cases (agent memory, IT ops, customer support) |
| User Experience | 15% | A clean UI: live graph, timeline slider, Conflict Inbox, chat answers with citations |
| Scalability & Feasibility | 10% | Neo4j-backed graph with indexes, storage behind an interface, rules-first design so LLM calls are minimal; documented scaling path |
| Presentation & Demo | 10% | Tight 3–4 min demo video, strong README with architecture diagram, live deployed demo |

---

## 2. Rules — NON-NEGOTIABLE (breaking any of these risks disqualification)

Source: https://snh.hiringspectov.com/rules/

1. **Originality.** The project must be original and be Thameem's own work. Prohibited: plagiarism,
   copying another entry, resubmitting old work without meaningful changes/disclosure,
   misrepresenting others' work, unauthorized copyrighted material, **fabricated results**,
   manipulating evaluation. Organizers may run code and documentation checks.
   - → Do **not** copy code from existing memory projects (mem0, Zep, Graphiti, Letta, LangMem, etc.).
     Learning from their ideas is fine; their code is not ours. We build our own engine.
2. **Individual.** Sharing substantial code or deliverables with another participant → disqualification.
3. **Third-party tools are allowed** (public APIs, SDKs, open-source libraries, frameworks, cloud
   services, AI/ML models, dev tools) **but significant ones must be disclosed.**
   - → Every library, model, API, dataset and service goes into `docs/DISCLOSURES.md` the moment it is added.
   - → Only use libraries whose licenses allow this use (MIT / Apache-2.0 / BSD preferred). Note the license in DISCLOSURES.
4. **AI-assisted development is allowed**, but the participant must understand and be able to explain
   the implementation.
   - → Claude Code must keep code readable, comment non-obvious logic, and after each feature give
     Thameem a short plain-English explanation of what was built and why.
   - → Disclose AI assistance (Claude Code) in DISCLOSURES and README. Commit trailers that credit Claude are fine and support this.
5. **No fabricated results.** Every number in the README, slides or video must come from an actual
   run of `eval/run_eval.py`, saved in `eval/results/`. Never hardcode or "estimate" metrics.
6. **Track fit.** Submission must clearly be an AI-track project solving SNH-AI-03.
7. **Working implementation required.** Ideas without a working implementation get limited consideration.
8. **Accessibility of submission.** Repo must be **public** and demo links must work for evaluators.
   Organizers are not responsible for broken links. Test every link in an incognito window before submitting.
9. **No changes after the deadline** (unless SpectoV announces otherwise). Do not push "fixes" after submission
   unless allowed — tag the submitted commit (`v1.0-submission`).
10. **IP & data.** Thameem keeps ownership. SpectoV may use public project info for promotion.
    Do not include confidential information. Use only fictional/synthetic demo data (no real people, no
    company data from past internships).
11. **Code of conduct / fair play.** No attacks on the platform, no manipulation, no malicious code.
12. **Communication.** Official announcements come by email and announced channels — check spam too.

### Unknowns (verify, don't assume)
- Exact submission time on Dec 6 — not published.
- Demo video length/format — not specified. We plan 3–4 min, MP4, uploaded to YouTube (unlisted) or Drive with public access.
- If any rule question comes up, Thameem emails **support@spectov.in**.

---

## 3. Submission requirements (the platform may ask for all of these)

- [ ] Participant name + Registration ID, track (AI), project title
- [ ] Problem statement (SNH-AI-03) and solution overview
- [ ] Key features list
- [ ] Technology stack
- [ ] Technical architecture / workflow (diagram in `docs/`)
- [ ] GitHub repository link (public)
- [ ] Live demo link (deployed)
- [ ] Demo video link
- [ ] Project documentation (README + `docs/`)
- [ ] AI / model / dataset details (from `docs/DISCLOSURES.md`)

---

## 4. The problem (SNH-AI-03) in plain words

Typical AI agent memory just stores text, retrieves it and generates. But real-world facts **change,
contradict each other, duplicate, depend on context, and expire**. Appending everything into a vector
store means the agent happily answers with stale or contradictory facts.

**Goal:** a memory system that, for every new piece of information, decides whether it should
**replace, modify, coexist with, or be rejected against** existing memories — and keeps the history.

Canonical example from the problem statement: a server was recorded running **Python 3.10**, later
recorded running **Python 3.12**. Don't store a flat duplicate — keep **both**, each with its time validity.

### Required components (all must exist and be demoable)
1. **Memory graph**
2. **Contradiction engine**
3. **Temporal reasoning system**
4. **Provenance tracker**
5. **Context-aware retrieval**
6. **Demo using intentionally conflicting information**

### Properties every memory must maintain
Temporal validity · source provenance · confidence · contradictions · context · dependency relationships.

---

## 5. Solution design

### 5.1 Pipeline

```
Input text (+ source info, observed_at)
   │
   ▼
[1] Fact extraction (LLM → strict JSON, validated by Pydantic)
   │
   ▼
[2] Normalization (entity aliases, canonical predicates, context)
   │
   ▼
[3] Candidate matching (same subject+predicate in graph; embedding similarity as backup)
   │
   ▼
[4] Resolution engine (rules first, LLM judge only when ambiguous)
   │   → DUPLICATE | SUPERSEDE | REFINE | COEXIST | CONFLICT | REJECT | HISTORICAL
   ▼
[5] Write to graph + confidence update + resolution log (decision trace)
   │
   ▼
[6] Dependency propagation (flag dependents "needs_review")
```

Query path: question → parse (entities, as-of time, context) → filter valid facts → vector + graph
search → rank → LLM answer **with citations to fact IDs and sources** + warnings for conflicts/stale facts.

### 5.2 Data model

**Entity**: `id, name, type, aliases[]`

**Source**: `id, type (chat|document|system_log|api|user), name, trust (0–1), created_at, raw_snippet`

**Fact**
| Field | Meaning |
|---|---|
| `id` | uuid, displayed short as `F12` style |
| `subject_id` | Entity |
| `predicate` | canonical snake_case, e.g. `runs_python_version` |
| `object` / `object_type` | value or entity reference |
| `context` | dict, e.g. `{"env": "prod"}` — facts in non-overlapping contexts can coexist |
| `valid_from`, `valid_to` | **world time**: when the fact is true (valid_to null = still valid) |
| `recorded_at`, `retracted_at` | **system time**: when we learned / stopped believing it (bi-temporal) |
| `status` | `active | superseded | conflicted | rejected | needs_review` |
| `confidence` | 0–1 |
| `source_ids[]` | provenance |
| `embedding` | vector for semantic search |

**Predicate registry**: canonical predicates with `cardinality` (`single` → only one value valid at a
time, e.g. Python version; `multi` → many allowed, e.g. installed packages) and synonyms.

**Graph relationships (Neo4j)**
- `(Entity)-[:HAS_FACT]->(Fact)`
- `(Fact)-[:FROM_SOURCE]->(Source)`
- `(Fact)-[:SUPERSEDES]->(Fact)`
- `(Fact)-[:REFINES]->(Fact)`
- `(Fact)-[:DUPLICATE_OF]->(Fact)`
- `(Fact)-[:CONFLICTS_WITH]->(Fact)`
- `(Fact)-[:DEPENDS_ON]->(Fact)`

**ResolutionLog**: `id, new_fact_id, candidate_fact_id, action, reason, decided_by (rule|llm|user), confidence, timestamp` — the machine-readable decision trace shown in the UI.

### 5.3 Resolution rules (deterministic first)

For a new fact N against each candidate C (same subject + predicate):
1. Same object, overlapping context → **DUPLICATE**: merge sources, raise confidence.
2. Non-overlapping context (prod vs staging) → **COEXIST**.
3. Predicate is `multi` cardinality → **COEXIST**.
4. `single` cardinality, N.valid_from > C.valid_from → **SUPERSEDE**: C.valid_to = N.valid_from, C.status = superseded.
5. N.valid_from < C.valid_from (older info arriving late) → **HISTORICAL**: insert N with valid_to = C.valid_from.
6. N's object is a more specific version of C's (e.g. "Python 3" → "Python 3.12") → **REFINE**.
7. N contradicts a high-confidence C and N's source trust is much lower → **REJECT** (stored with reason, never deleted).
8. No usable time info and both credible → **CONFLICT**: both kept, confidence lowered, sent to Conflict Inbox.
9. Anything ambiguous → **LLM judge** with structured output `{action, reason, confidence}`; if the LLM fails → CONFLICT (safe default).

Thresholds live in `config.py`, not scattered in code.

**Confidence update**
- Corroboration (duplicate): `c_new = 1 - (1 - c_old) * (1 - trust_new)`
- Conflict: both facts' confidence multiplied by a penalty (e.g. 0.6)
- User resolution in Conflict Inbox sets the winner to high confidence and logs `decided_by=user`

### 5.4 Dependency propagation (the innovation highlight)

Facts can `DEPENDS_ON` other facts (declared at ingest, or inferred by the LLM during extraction —
e.g. "library X works on prod-server-01" depends on "prod-server-01 runs Python 3.10").
When a fact is superseded/rejected → walk `DEPENDS_ON` edges (BFS, max depth 3) → mark dependents
`needs_review`, decay confidence per hop, show them in the UI with the reason chain.

### 5.5 Retrieval

1. Parse the question: entities, time ("as of March", "currently"), context (env, team…)
2. Filter: facts valid at time *t* in matching context (default *t* = now, status active)
3. Score = semantic similarity × confidence × recency weight; expand 1 graph hop
4. LLM answers **only from retrieved facts**, cites `[F12]`, and explicitly warns when a used fact is
   `conflicted` or `needs_review`
5. **Baseline for comparison:** naive RAG — all raw inputs appended as chunks in a vector store, top-k, same LLM

### 5.6 API (FastAPI)

| Method | Path | Purpose |
|---|---|---|
| POST | `/ingest` | `{text, source:{type,name,trust}, observed_at?}` → extracted facts + resolution decisions |
| GET | `/facts` | filters: `entity, predicate, status, as_of, context` |
| GET | `/facts/{id}` | fact + provenance + history chain |
| GET | `/entities/{id}/timeline` | all versions of an entity's facts over time |
| GET | `/conflicts` | Conflict Inbox |
| POST | `/conflicts/{id}/resolve` | user picks the winner / coexist |
| POST | `/query` | `{question, as_of?, context?}` → answer + cited facts + warnings |
| GET | `/graph` | nodes/edges for Cytoscape, supports `as_of` |
| GET | `/log` | resolution decision trace |
| POST | `/demo/reset`, `/demo/load/{scenario}` | demo control |
| GET | `/health` | health check |

### 5.7 UI screens (React)

1. **Ingest panel** — text box, source picker (type + trust), observed date
2. **Graph view** — Cytoscape.js; nodes colored by status (active / superseded / conflicted / needs_review / rejected); **timeline slider** re-renders the graph "as of" any date
3. **Conflict Inbox** — unresolved conflicts with both sides, sources and a resolve button
4. **Chat** — answers with clickable citations; warnings for stale/conflicted facts
5. **Fact drawer** — click a fact: history, provenance, confidence, dependents, resolution log entries
6. **Compare toggle** (stretch) — same question answered by MemoryMesh vs naive RAG side by side

### 5.8 Demo scenarios (synthetic, fictional names only)

1. **Server upgrade (canonical):** `prod-server-01` runs Python 3.10 (Jan, deploy log, trust 0.9) → Python 3.12 (Jun, ops chat, trust 0.8) → SUPERSEDE; "billing-lib v2 works on prod-server-01" depends on the old fact → needs_review. `staging-server-01` stays on 3.10 → COEXIST by context.
2. **Duplicate corroboration:** same fact from two sources → one fact, two sources, higher confidence.
3. **Low-trust rumor:** a low-trust chat message says "Team Lead of Payments is Ravi" while HR system (trust 0.95) says "Meera" → REJECT with reason.
4. **Unresolvable conflict:** two equally trusted sources, no dates → CONFLICT → resolved live in Conflict Inbox.
5. **Late-arriving history:** an old fact arrives after a newer one → HISTORICAL, timeline stays correct.
6. **Time travel query:** "What Python version did prod-server-01 run in March?" → 3.10, with citation; "now?" → 3.12.

---

## 6. Evaluation (real numbers only)

- `eval/scenarios.jsonl` — 30–50 hand-written cases: input sequence, expected resolution actions, questions with expected answers (including "as of" questions)
- `eval/baseline.py` — naive append-only RAG
- `eval/run_eval.py` — runs both systems, writes `eval/results/<timestamp>.json`
- Metrics:
  - Resolution action accuracy (+ per-action breakdown)
  - Current-fact QA accuracy
  - Temporal ("as of") QA accuracy
  - **Stale-answer rate** (answers that used outdated facts) — MemoryMesh vs baseline
  - Avg latency per ingest/query, LLM calls per ingest
- LLM responses cached on disk (`.cache/`) so runs are reproducible and save free-tier quota
- README reports numbers copied from the latest results file, with the file name

---

## 7. Tech stack

| Layer | Choice | Notes |
|---|---|---|
| Language | Python 3.11+ | type hints everywhere |
| API | FastAPI + Pydantic v2 + Uvicorn | |
| Graph DB | Neo4j Aura Free | graph + built-in vector index. Storage behind a `MemoryStore` interface so a SQLite/NetworkX fallback can be swapped in |
| LLM | Groq `openai/gpt-oss-120b` (verified Dec 2; Llama 3.3 70B is no longer offered on our account) | JSON mode, temperature 0; Gemini as backup provider. `backend/scripts/check_connections.py` verifies key + model |
| Embeddings | `all-MiniLM-L6-v2` via fastembed (ONNX, no PyTorch) | local, free; lexical fallback (`EMBEDDING_BACKEND`) for tests/offline |
| Frontend | React + Vite + TypeScript + Tailwind + Cytoscape.js | |
| Tests | pytest | |
| Lint/format | ruff | |
| Deploy | Render (API), Vercel (UI), Neo4j Aura (DB) | |

All of these go in `docs/DISCLOSURES.md` with license and purpose.

---

## 8. Repository structure

```
memorymesh/
├── CLAUDE.md
├── README.md
├── LICENSE                     # MIT
├── .env.example                # GROQ_API_KEY, NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD, ...
├── backend/
│   ├── app/
│   │   ├── main.py             # FastAPI app + routers
│   │   ├── config.py           # settings, thresholds
│   │   ├── models.py           # Pydantic models: Entity, Source, Fact, ResolutionLog
│   │   ├── store/              # MemoryStore interface + neo4j_store.py (+ fallback)
│   │   ├── llm.py              # provider client, JSON mode, disk cache
│   │   ├── embeddings.py
│   │   ├── extraction.py       # text → facts
│   │   ├── normalize.py        # entities, predicates, predicate registry
│   │   ├── resolution.py       # contradiction engine (rules + LLM judge)
│   │   ├── temporal.py         # validity windows, as-of queries
│   │   ├── provenance.py
│   │   ├── dependencies.py     # propagation
│   │   ├── retrieval.py        # query parse, search, answer with citations
│   │   └── routes/
│   ├── tests/
│   └── requirements.txt
├── frontend/                   # Vite React app
├── demo/scenarios/*.json
├── eval/
│   ├── scenarios.jsonl
│   ├── baseline.py
│   ├── run_eval.py
│   └── results/
└── docs/
    ├── architecture.md (+ diagram)
    ├── DISCLOSURES.md
    └── SUBMISSION.md           # text ready to paste into the platform form
```

---

## 9. Day plan & status

- [x] **Dec 1** — repo created, LICENSE, .gitignore, README stub, .env.example, this file; accounts: Groq, Neo4j Aura (done Dec 2). Render, Vercel: still to create (needed Dec 5)
- [x] **Dec 2** — data model, MemoryStore + Neo4j, extraction, resolution engine (rules + LLM judge), tests for scenario 1 *(most important day — core engine must work by night)*
  - Also done early: dependency propagation (`dependencies.py`), as-of filtering (`temporal.py`), Conflict Inbox resolution (`MemoryMesh.resolve_conflict`). 92 tests (Neo4j ones opt-in: `MEMORYMESH_NEO4J_TESTS=1`).
- [x] **Dec 3** — temporal as-of queries, provenance, dependency propagation, retrieval + answer API, demo loader *(missed on Dec 3, done on Dec 4)*
  - FastAPI app + all routes of 5.6 (+ `GET /entities`, `GET /demo/scenarios`), retrieval with rule-based question parsing ("in March", "on 2026-06-20", "2 months ago", env context), cited answers (unknown citations stripped, template fallback), naive-RAG baseline (`app/baseline.py`), six demo scenarios in `demo/scenarios/*.json` with pre-extracted facts + expected actions (loading never calls the LLM).
  - Verified end to end on Aura + Groq + fastembed. 125 tests with `MEMORYMESH_NEO4J_TESTS=1` (every demo scenario also runs on Neo4j).
- [x] **Dec 4** — React UI: ingest, graph + timeline slider, Conflict Inbox, chat, fact drawer
  - `frontend/` (Vite + React + TS + Tailwind + Cytoscape). Graph uses a deterministic per-entity cluster layout (versions left→right in time). Slider re-checks validity client-side. Chat has "Compare with naive RAG". Checked in the browser against the real stack.
  - Run locally: `uvicorn app.main:app --app-dir backend --port 8000` and `npm --prefix frontend run dev` (or `.claude/launch.json`). The "main" Neo4j namespace is seeded with all demo scenarios.
- [ ] **Dec 5** — eval set + baseline + results, deploy (Render/Vercel/Aura), README, architecture diagram, DISCLOSURES, SUBMISSION.md
  - Deploy the Render API **in the same region as the Aura instance**: from the dev PC an Aura round trip is ~137 ms and an ingest makes 6–10 queries (1–2 s per fact); co-located it is a few ms.
  - Render free tier has 512 MB RAM: check memory with fastembed loaded. If it does not fit, set `EMBEDDING_BACKEND=lexical` and say so honestly in the README. The model (~87 MB) downloads on first start into `.cache/models`.
  - Eval honesty note: in the Dec 4 smoke test the baseline LLM answered simple supersede questions correctly (it sees dates in the notes). MemoryMesh's measurable edge is on dependencies (needs_review), conflicts, low-trust rumors, late history and context. The eval set must cover all case types; report whatever the numbers are.
  - **Eval done (Dec 5 morning):** 44 cases / 110 facts / 69 questions in `eval/scenarios.jsonl`; `eval/run_eval.py`; method, results and run history in `eval/README.md`. Reference run `eval/results/20261205T054227Z.json`; live latency only in run 1 (`20261205T054002Z.json`). Real finding: the edge is on as-of questions, rumors and conflicts; on context, list and uncertain questions the baseline tied (it reasons from dated raw notes), so do not claim an edge there. `--extract` mode (LLM extraction end to end) has not been run yet (token budget); `eval/measure_usage.py` measured raw-text extraction, tokens and latency on scenarios 1, 3, 4 (`usage-20261205T155333Z.json`, LLM cache off).
  - **README + architecture done (Dec 5):** `README.md` rewritten (problem, users, decisions table, features, diagram, results copied from the reference run with file names, demo scenarios, setup, API, stack, impact, disclosures); `docs/architecture.svg` (hand-written SVG, white card so it reads in GitHub dark mode) + `docs/architecture.md` (component map, rule-order Mermaid flowchart, confidence formulas, data model, honest scaling path). README still has placeholders for the live demo and video links. Still to do: deploy, SUBMISSION.md.
  - **Deployed (Dec 5):** UI https://memorymesh-frontend.vercel.app (Vercel, root `frontend`, `VITE_API_URL`), API https://memorymesh-api-fqvz.onrender.com (Render free, Singapore = Aura region, `render.yaml`; secrets only in the Render dashboard). `memorymesh-api.onrender.com` and `memorymesh.vercel.app` belong to others. Checked live: health (Neo4j/Groq/fastembed), CORS, cited answers ~1.4–1.9 s, compare with baseline, Load demo restores all 6 scenarios (14 facts). Local RAM with the model ~260 MB. Risks for evaluation week: Render sleeps after 15 min idle (UI shows a waking banner), Aura Free can pause when idle, and anyone can press Load demo/Reset on the shared memory.
  - **SUBMISSION.md done (Dec 5):** `docs/SUBMISSION.md` has paste-ready text for every form field (copy boxes), the pre-submit checklist and known limitations. The Registration ID is entered only on the form (not in the repo); the demo video link still has to be added there and in the README on Dec 6.
  - **Keep-alive (Dec 5):** `.github/workflows/keep-alive.yml` runs every 10 min, Dec 5–14 UTC: `/health` (keeps Render awake) + `/entities` (a Neo4j read, so Aura doesn't hit its 72 h idle pause) and fails if any of the 8 demo entities is missing (GitHub emails the owner → press Load demo). Costs Render free hours (~24 h/day of the 750 h/month workspace pool). Found and fixed on Dec 5: the live memory held only scenario 5; it was reloaded with all scenarios.
  - **UI (Dec 5):** the header pill says what the memory holds (`memorySummary.ts`); loading a single scenario asks first, because it replaces everything. Then a dark redesign: tokens in `frontend/src/index.css` (`ink-*`, `fg*`, `accent`, `line`), Inter font (disclosed), graph in the middle with timeline + status strip (`MemoryStats.tsx`) under it, chat-style Ask panel on the right (grouped suggestions, toggles for compare / timeline date). The tech labels (DB, LLM, embedder names) were removed from the header on purpose; `/health` still reports them. The graph layout picks the cluster packing that fills the panel best.
  - **Demo guide (Dec 5):** first-time visitors could not tell what the data was or what to look for. The Ask panel now opens with "How to use this demo" and one card per story (`DemoGuide.tsx`): description, inputs with source + trust, a `look_for` line (new field in `demo/scenarios/*.json`, returned by `/demo/scenarios`) and its questions. Opening a card highlights and zooms to that story on the graph. Fact nodes read in words with their context ("runs Python version / 3.11 (prod)"; `/graph` now returns `context`), and "What it means" explains every colour and line.
  - **Deck (Dec 5):** 19-slide PPTX + PDF in the SNH format order (01 basic info → 05 impact/demo) plus the AI-track checklist, in the gitignored `submission/` folder (generator scripts in `submission/deck-src/`). Slide 1 has blanks for full name and Project ID. Every number on it is copied from `eval/results/`. Also fixed on Dec 5: graph labels were clipped when the data arrived before the Inter font (`GraphView.tsx` waits for the font). The form takes the deck as a Google Drive link and the video as a link (5 min max); there is no live-demo field.
- [ ] **Dec 6 (morning)** — demo video, check all links in incognito, tag `v1.0-submission`, **submit**
  - **UI wording + logo (Dec 6):** the six demo scenarios are called **stories** in the UI ("All stories" / "Load stories"; files and API still say scenario). New original logo `frontend/public/favicon.svg` (an "M" drawn as a five-node graph), bigger "MemoryMesh" title, no subtitle, no caption under "Memory graph". The video opens with a non-server example (Python 3.10→3.12 is the organizer's own example).

Priority if time runs short: working end-to-end demo path (scenario 1 + 6) > UI polish > extra scenarios > stretch features.

---

## 10. Working agreements for Claude Code

- **Explain as you go.** After each feature, give Thameem a 3–5 line plain-English summary he could repeat to a judge.
- **Small, frequent commits** with clear messages (`feat: resolution engine supersede rule`). Push at least once per working session — daily commit history is our proof of original work done during the hackathon.
- **Never commit secrets.** Keys only via environment variables; `.env` is gitignored.
- **New dependency → update `docs/DISCLOSURES.md` in the same commit.**
- **No copied code** from other memory frameworks or other participants.
- **No invented numbers** anywhere. Metrics only from `eval/results/`.
- **Rules first, LLM second.** Every LLM call has a timeout, validation and a safe fallback; the demo must not break if the LLM is slow.
- **Tests** for every resolution action and for as-of queries.
- **Keep it simple and finished.** Don't add features outside Section 5 unless the day plan is on track.
- Synthetic, fictional demo data only.

---

## 11. Definition of done (before submitting)

- [ ] All 6 required components work and are visible in the demo
- [ ] All demo scenarios load and behave as described
- [ ] Eval run saved; README numbers match it
- [ ] Deployed UI + API reachable from incognito; DB seeded with demo data
- [ ] README: problem, target users, solution, features, architecture diagram, tech stack, setup steps, results, disclosures, impact
- [ ] Demo video (3–4 min): problem → live demo → architecture → results → impact
- [ ] Repo public, `v1.0-submission` tag, no secrets in history
- [ ] Submission form filled from `docs/SUBMISSION.md`, submitted before the Dec 6 deadline
