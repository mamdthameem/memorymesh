# MemoryMesh

**Conflict-aware long-term memory for AI agents.** It knows what changed, what conflicts, what is
only a rumor and what was true *when*, and it shows its sources.

Submission for the Specto National Hackathon 2026 (SNH'26), **AI track**, problem statement
**SNH-AI-03: MemoryMesh: Conflict-Aware Long-Term AI Memory**.

| | |
|---|---|
| Live demo | **[memorymesh-frontend.vercel.app](https://memorymesh-frontend.vercel.app)** · API: [memorymesh-api-fqvz.onrender.com/docs](https://memorymesh-api-fqvz.onrender.com/docs) (free hosting: after a quiet spell the API takes up to a minute to wake up, and the page says so; **Load stories** restores the six stories if the memory was changed) |
| Demo video | **[youtu.be/E5uR7LTSCTw](https://youtu.be/E5uR7LTSCTw)** (4:36, narrated walkthrough of the app and the results) |
| Architecture | [`docs/architecture.md`](docs/architecture.md) |
| Evaluation | [`eval/README.md`](eval/README.md) · results in [`eval/results/`](eval/results/) |
| Disclosures | [`docs/DISCLOSURES.md`](docs/DISCLOSURES.md) |
| Pitch deck (PDF) | [MemoryMesh-SNH26.pdf on Google Drive](https://drive.google.com/file/d/1MSePA4LLLDtX4lqJVoU4bl-NagJQE8qh/view?usp=sharing) |

---

## The problem

Most agent memory works the same way: store text, retrieve similar text, generate. Real facts don't
stay put, though. They **change, contradict each other, repeat, depend on context and expire**.
Append everything into a vector store, and the agent will answer from stale or contradictory notes
without noticing.

The example from the problem statement: a server is recorded running **Python 3.10**, and months
later running **Python 3.12**. A flat memory now holds two competing statements. MemoryMesh keeps
**both, each with the time window in which it was true**. So "what does it run now?" gets 3.12,
"what did it run in March?" gets 3.10, and a library that was only tested on 3.10 is flagged as
*needs review*.

## What MemoryMesh does

Every new fact is compared with what memory already holds about the same subject and property. A
contradiction engine then decides what to do, and every decision is stored with its reason:

| Decision | When | Example (from the demo) |
|---|---|---|
| **SUPERSEDE** | A newer dated value replaces the old one. The old fact is kept and closed, not deleted | Python 3.10 (Jan) → 3.12 (Jun) on `prod-server-01` |
| **HISTORICAL** | Older information arrives late and is placed in the past | An audit says `reporting-server` ran Ubuntu 23.10 in May, after 24.04 is already known |
| **DUPLICATE** | The same fact again | A second source says `identity-team` owns `auth-service`: one fact, two sources, higher confidence |
| **REFINE** | A more specific value | "Python 3" → "Python 3.12" |
| **COEXIST** | A different context, or a property that allows several values | prod runs 3.12 while staging runs 3.10 |
| **REJECT** | A low-trust source contradicts a well-established fact | A chat rumor says Ravi leads Payments; the HR system says Meera |
| **CONFLICT** | Two credible sources disagree and nothing can order them | Two documents give `analytics-db` different regions → **Conflict Inbox** |

Then **dependency propagation** runs. When a fact stops being true, every fact that depended on it
(up to 3 hops) is marked **`needs_review`**, with the reason chain: *"billing-lib v2 works on
prod-server-01" depended on "prod-server-01 runs Python 3.10", which was superseded.*

Questions are answered only from facts that were **valid at the asked time and in the asked
context**. Answers cite facts (`[F12]`), and every fact links to its sources. Warnings appear when
an answer relies on a conflicted, needs-review or outdated fact.

## Who it is for

- **AI agent and assistant builders.** User preferences, plans and roles change. An assistant
  should not recommend a vegetarian restaurant to someone who went vegan last month, or keep
  quoting an expired SLA.
- **IT operations and SRE knowledge.** Server versions, owners, regions and "X works on Y"
  compatibility facts come from deploy logs, chats and docs of varying reliability, and they go
  stale constantly.
- **Customer support.** Account plans, SLAs and contacts change, and the agent must say *which*
  source it relies on and *since when*.

## Key features

- **Contradiction engine** with 7 decisions. Deterministic rules come first, so the LLM judge is
  asked only about ambiguous cases. If the judge times out or returns bad output, the safe
  default is CONFLICT, never a silent overwrite.
- **Bi-temporal facts.** World time (`valid_from` / `valid_to`) and system time (`recorded_at` /
  `retracted_at`). Ask "as of" any date; drag the **timeline slider** to watch the graph change.
- **Provenance.** Every fact records its sources (type, trust, raw text, date), and confidence
  follows from them: corroboration raises it, conflicts lower it. A decision log records what
  was decided, why, and by whom (rule, LLM or user).
- **Dependency propagation.** A change in one fact flags the facts that rely on it.
- **Context-aware retrieval.** The parser reads time ("in March", "2 months ago", "on
  2026-06-20") and context ("in staging") from the question itself, and answers carry checked
  citations and warnings.
- **Conflict Inbox.** A human picks the winner or marks both as true, and the decision is logged.
- **Compare with naive RAG.** The same question is answered side by side by MemoryMesh and by a
  plain append-and-retrieve memory.
- **Fact drawer.** Each fact shows its history, sources, confidence, linked facts and decisions.
- **Works without keys.** With no Neo4j it uses an in-memory store. With no LLM it decides by rules
  and answers from templates (only free-text ingest needs the LLM).

## Architecture

![MemoryMesh architecture](docs/architecture.svg)

| Required component | Where |
|---|---|
| Memory graph | Neo4j Aura (`backend/app/store/`), behind a `MemoryStore` interface |
| Contradiction engine | `backend/app/resolution.py` (rules) + `judge.py` (LLM for ambiguous cases) |
| Temporal reasoning | `backend/app/temporal.py`, validity windows and "as of" filtering |
| Provenance tracker | `backend/app/provenance.py`, sources, confidence and the decision log |
| Context-aware retrieval | `backend/app/retrieval.py` |
| Demo with conflicting information | `demo/scenarios/` (6 scenarios) and `eval/` (44 cases) |

Details, the rule order as a flowchart, the confidence formulas and the scaling path are in
[`docs/architecture.md`](docs/architecture.md).

## Results

Measured with [`eval/run_eval.py`](eval/run_eval.py) on 44 hand-written, fictional cases (110 facts,
69 questions). Both systems use the same LLM, embeddings and date. Numbers are copied from the
reference run [`eval/results/20261205T054227Z.json`](eval/results/20261205T054227Z.json).

| | MemoryMesh | Naive RAG baseline |
|---|---|---|
| **QA accuracy** | **100.0%** (69/69) | **81.2%** (56/69) |
| "As of" (past-time) questions, n=17 | 100.0% | 52.9% |
| Conflict questions, n=4 | 100.0% | 50.0% |
| "Current value" questions, n=31 | 100.0% | 90.3% |
| Context (n=9), list (n=4) and "may be outdated" (n=4) questions | 100.0% | 100.0% |
| Wrong-answer rate: repeats a rumor or another context's value (16 questions) | 0.0% | 18.8% |
| Stale-answer rate: uses an outdated value (42 questions) | 0.0% | 2.4% |

- **Contradiction engine:** the decided action matched the expected one for **110/110** facts,
  and dependency flags were right in **5/5** checks.
- **LLM calls per ingest: 0.0.** In the eval, rules decided every case, so the LLM judge was
  never needed.
- **Latency** (live LLM calls, from run 1:
  [`eval/results/20261205T054002Z.json`](eval/results/20261205T054002Z.json)): an average query
  took **2.26 s** with MemoryMesh and **2.08 s** with the baseline, mostly LLM time.

**How to read this.** MemoryMesh's advantage is on **past-time questions, low-trust rumors and
conflicts**. Given dated raw notes, the baseline's LLM often worked out the current value, the
context and "this may be outdated" by itself, and it tied there. The cases were written by the
same developer who wrote the rules, so the engine score mainly shows that the spec is implemented.
All runs are kept, including a first run with a grader bug that was later fixed. See
[`eval/README.md`](eval/README.md) for the method, the run history and the limits.

## Demo scenarios

All data is synthetic and fictional. Load them from the UI ("All stories" → "Load stories") or with
`POST /demo/load/all?reset=true`. Loading uses pre-extracted facts, so it needs no LLM.

| # | Scenario | What to look at |
|---|---|---|
| 1 | Server upgrade: Python 3.10 → 3.12 | SUPERSEDE; `billing-lib v2` becomes needs_review; staging keeps 3.10 (COEXIST) |
| 2 | Duplicate corroboration | One fact, two sources, confidence goes up |
| 3 | Low-trust rumor | The rumor is REJECTED with its reason and kept for the record |
| 4 | Unresolvable conflict | CONFLICT → resolve it live in the Conflict Inbox |
| 5 | Late-arriving history | HISTORICAL: the timeline stays correct |
| 6 | Time-travel queries | "What Python version did prod-server-01 run in March?" → 3.10; "now?" → 3.12, each cited |

## Run it locally

Requires Python 3.11+ and Node.js 20.19+ or 22.12+ (for Vite).

**1. API**

```bash
git clone https://github.com/mamdthameem/memorymesh.git
cd memorymesh
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --port 8000
```

That is enough to try it: without a `.env`, the API uses an in-memory store and rules only, and
answers come from templates. For the full system, copy `.env.example` to `.env` and set
`GROQ_API_KEY` (free at console.groq.com) and the `NEO4J_*` values (free Aura instance), then check
them with:

```bash
python backend/scripts/check_connections.py
```

The embedding model (all-MiniLM-L6-v2, about 87 MB) downloads into `.cache/models` on first use.
Set `EMBEDDING_BACKEND=lexical` to skip it.

**2. UI** (in a second terminal)

```bash
cd frontend
npm install
npm run dev                         # http://localhost:5173, talks to http://localhost:8000
```

Click **Load stories**, then try the **Ask** tab, the timeline slider and the **Conflict Inbox**.

**3. Tests and eval**

```bash
pip install -r backend/requirements-dev.txt
cd backend && pytest                # add MEMORYMESH_NEO4J_TESTS=1 to also test against Neo4j
cd .. && python eval/run_eval.py    # needs GROQ_API_KEY; --no-llm for a free smoke run
```

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/ingest` | Text (LLM extraction) or structured facts, plus source and date → facts and decisions |
| POST | `/query` | `{question, as_of?, context?, compare?}` → cited answer, warnings, optional baseline answer |
| GET | `/facts`, `/facts/{id}` | Filter by entity, predicate, status, `as_of`, context; a fact with its provenance and history |
| GET | `/entities`, `/entities/{id}/timeline` | Entities, and every version of an entity's facts over time |
| GET | `/graph?as_of=` | Nodes and edges for the graph view |
| GET / POST | `/conflicts`, `/conflicts/{id}/resolve` | Conflict Inbox |
| GET | `/log` | Decision trace |
| GET / POST | `/demo/scenarios`, `/demo/load/{id}`, `/demo/reset` | Demo control |
| GET | `/health` | Store, LLM and embedder in use |

Interactive docs are at `http://localhost:8000/docs` (FastAPI).

## Tech stack

| Layer | Choice |
|---|---|
| Backend | Python, FastAPI, Pydantic v2, Uvicorn |
| Memory graph | Neo4j Aura (in-memory store for dev, tests and eval) |
| LLM | Groq, `openai/gpt-oss-120b` (JSON mode, temperature 0, disk cache, timeouts and fallbacks) |
| Embeddings | all-MiniLM-L6-v2 via fastembed (ONNX, CPU, local) |
| Frontend | React, Vite, TypeScript, Tailwind CSS, Cytoscape.js |
| Quality | pytest, ruff |

Every library, model and service is listed with its license in
[`docs/DISCLOSURES.md`](docs/DISCLOSURES.md).

## Impact

- **Fewer confidently wrong answers.** In the eval, the plain memory repeated low-trust rumors
  and missed past-time questions that MemoryMesh got right.
- **Auditable memory.** Every answer cites facts, every fact cites sources, and every change has
  a recorded reason and decider. You can ask *why does the agent believe this?* and get an answer.
- **Cheap to run.** Rules decide the common cases without an LLM, nothing is ever deleted, and
  the storage layer is swappable. The scaling path is described in
  [`docs/architecture.md`](docs/architecture.md#storage-performance-and-scaling-path).

## Disclosures and originality

- The contradiction engine, temporal logic, propagation, retrieval and UI were written for this
  project during the SNH'26 build phase (Dec 1–6, 2026). No code from other memory frameworks is
  used.
- **AI assistance:** development was assisted by **Claude Code** (Anthropic), and commits carry a
  `Co-Authored-By` trailer. The participant reviewed, understands and owns all of the code.
- Third-party libraries, models, APIs, services and datasets: [`docs/DISCLOSURES.md`](docs/DISCLOSURES.md).
- All demo and evaluation data is synthetic and fictional.

## License

[MIT](LICENSE) © 2026 M A Mohamed Thameem
