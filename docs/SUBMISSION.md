# SNH'26 submission text: MemoryMesh

Text ready to paste into the SNH'26 submission form, one block per field. Each block is in a code
box, so GitHub's copy button copies it as plain text.

- Results come from the reference eval run
  [`eval/results/20261205T054227Z.json`](../eval/results/20261205T054227Z.json). Latency comes from
  run 1, [`eval/results/20261205T054002Z.json`](../eval/results/20261205T054002Z.json), the only run
  with live LLM calls. Do not change a number here without a new run.
- Fields marked **fill in on the form** are not stored in this public file.

## Before pressing Submit

- [ ] Registration ID and Project ID at hand
- [ ] Deck: name and Project ID filled in on slide 1, exported to PDF, uploaded to Google Drive with "Anyone with the link can view"
- [ ] Demo video (5 minutes at most) uploaded (YouTube unlisted, or Drive with "anyone with the link"); link added below and in the README
- [ ] Every link below opened in an incognito window: UI, API docs, repo, video
- [ ] Live memory shows the demo (if not: **Load demo** with "All demo scenarios")
- [ ] Submitted commit tagged `v1.0-submission` and pushed

---

## 1. Participant and project

| Field | Value |
|---|---|
| Participant name | M A Mohamed Thameem |
| Registration ID | **fill in on the form** |
| Project ID | **fill in on the form** |
| Track | AI |
| Problem statement | SNH-AI-03: MemoryMesh: Conflict-Aware Long-Term AI Memory |
| Project title | MemoryMesh: Conflict-Aware Long-Term Memory for AI Agents |

## 2. Links

| Field | Link |
|---|---|
| GitHub repository (public) | https://github.com/mamdthameem/memorymesh |
| Live demo (UI) | https://memorymesh-frontend.vercel.app |
| API (interactive docs) | https://memorymesh-api-fqvz.onrender.com/docs |
| Demo video (max 5 min) | **fill in on Dec 6** |
| PPT (Google Drive link to the PDF) | **fill in on the form** (the deck is kept outside the repo, in the ignored `submission/` folder) |
| Documentation | https://github.com/mamdthameem/memorymesh#readme |
| Architecture | https://github.com/mamdthameem/memorymesh/blob/main/docs/architecture.md |
| Evaluation method and results | https://github.com/mamdthameem/memorymesh/blob/main/eval/README.md |
| Disclosures | https://github.com/mamdthameem/memorymesh/blob/main/docs/DISCLOSURES.md |

The form has no separate field for the live demo, so its link goes in the deck (slides 1, 14 and 19), the README and the note below.

Note for evaluators (paste it wherever the form allows a note):

```text
The demo runs on free hosting. After a quiet spell the API takes up to a minute to wake up; the page shows a "Waking up the API" banner and loads by itself. The demo memory is shared: if someone changed or reset it, choose "All demo scenarios" and press "Load demo" to restore the six scenarios (no LLM needed).
```

## 3. One-line description

```text
Conflict-aware long-term memory for AI agents: it keeps every version of a fact with the time it was true, resolves contradictions with its own rule engine, flags facts that depended on a change, and answers with cited sources.
```

## 4. Problem statement

```text
AI agents usually remember by storing text and retrieving similar text. Real facts do not stay put: they change, contradict each other, repeat, depend on context and expire. An append-only memory keeps every note side by side, so the agent answers from stale or contradictory information without noticing, and cannot say where a belief came from or when it stopped being true. The example in SNH-AI-03: a server is recorded running Python 3.10 and later Python 3.12. A flat memory now holds two competing statements, while the agent needs both, each with the time it was valid.
```

## 5. Solution overview

Short version (about 580 characters; use it if the field has a length limit):

```text
MemoryMesh is a long-term memory layer for AI agents built on a temporal knowledge graph (Neo4j). For every new fact, our own contradiction engine decides whether it supersedes, refines, duplicates, coexists with, conflicts with, or is rejected against what memory already holds, and logs why. Nothing is deleted: each version keeps the time window in which it was true, its sources and a confidence score. When a fact changes, facts that depended on it are flagged for review. Questions are answered only from facts valid at the asked time and context, with citations and warnings.
```

Full version (about 2,400 characters):

```text
MemoryMesh turns incoming text (with its source, trust level and date) into structured facts: subject, predicate, value, context and validity time. Each new fact is compared with the facts already stored for the same subject and property, and a contradiction engine written for this project picks one of seven decisions:
- SUPERSEDE: a newer dated value replaces the old one; the old fact is closed, not deleted
- HISTORICAL: older information arrives late and is placed in the past
- DUPLICATE: the same fact again; sources merge and confidence rises
- REFINE: a more specific value ("Python 3" to "Python 3.12")
- COEXIST: a different context (prod vs staging) or a property that allows several values
- REJECT: a low-trust source contradicts a well-established fact; it is kept with its reason
- CONFLICT: two credible sources disagree and nothing orders them; it goes to a Conflict Inbox where a person decides

Deterministic rules decide first. An LLM judge is asked only about cases the rules cannot order, and if it fails or times out the safe default is CONFLICT, never a silent overwrite.

Facts are bi-temporal: world time (valid_from / valid_to) says when a fact was true, and system time (recorded_at / retracted_at) says when we learned or stopped believing it. Every fact keeps its sources and a confidence score that corroboration raises and conflicts lower, and every decision is written to a decision log with its reason and decider (rule, LLM or user).

Dependency propagation: when a fact is superseded or loses a conflict, MemoryMesh follows DEPENDS_ON links (up to 3 hops) and marks the dependent facts "needs_review" with the reason chain. Example: "billing-lib v2 works on prod-server-01" depended on "prod-server-01 runs Python 3.10", which was superseded by 3.12.

Retrieval reads the time ("in March", "2 months ago", "on 2026-06-20") and context ("in staging") from the question, keeps only the facts valid then and there, ranks them by similarity, confidence and recency, and lets the LLM answer only from those facts. Answers cite fact IDs such as [F12] and warn when they rely on a conflicted, needs-review or outdated fact.

The web UI shows the memory graph with a timeline slider ("what was true on this date"), a chat with a side-by-side comparison against a naive RAG memory, the Conflict Inbox, the decision log and a drawer with each fact's history and provenance.
```

## 6. Key features

```text
- Contradiction engine with 7 decisions (supersede, historical, duplicate, refine, coexist, reject, conflict); rules first, LLM judge only for ambiguous cases, safe CONFLICT fallback
- Bi-temporal facts: "as of" questions about any past date, and a timeline slider that redraws the graph as it was on that date
- Provenance: every fact lists its sources (type, trust, raw text, date); confidence follows from them
- Decision log: what was decided, why, and by whom (rule, LLM or user)
- Dependency propagation: facts that relied on a changed fact are flagged "needs review", up to 3 hops
- Context-aware retrieval: time and context are read from the question; answers carry checked citations and warnings
- Conflict Inbox: a person picks the winner or keeps both, and the decision is logged
- Compare with naive RAG: the same question answered side by side by MemoryMesh and a plain append-and-retrieve memory
- Fact drawer: history, sources, confidence, linked facts and decisions for any fact
- Six one-click demo scenarios built on intentionally conflicting, fictional information
- Works without keys: in-memory store and rules-only mode when Neo4j or the LLM is not configured
```

## 7. Technology stack

```text
- Backend: Python 3.13, FastAPI, Pydantic v2, Uvicorn
- Memory graph: Neo4j Aura (graph database, indexes, namespaces); in-memory store for tests and evaluation
- LLM: gpt-oss-120b served by Groq (JSON mode, temperature 0, timeouts, validation, disk cache)
- Embeddings: all-MiniLM-L6-v2 via fastembed (ONNX, runs locally on CPU)
- Frontend: React, Vite, TypeScript, Tailwind CSS, Cytoscape.js
- Quality: pytest (118 tests offline, 17 more against Neo4j), ruff
- Hosting: Render (API, Singapore, same region as the database), Vercel (UI), Neo4j Aura Free (database)
```

## 8. Technical architecture and workflow

Diagram: https://github.com/mamdthameem/memorymesh/blob/main/docs/architecture.svg (upload
[`architecture.svg`](architecture.svg) if the form takes a file). Details:
[`architecture.md`](architecture.md).

```text
Write path (POST /ingest):
1. Extract: the LLM turns text into structured facts in strict JSON, validated with Pydantic (demo scenarios ship pre-extracted facts)
2. Normalize: entity aliases, canonical predicate names, context
3. Find candidates: stored facts with the same subject and predicate
4. Decide: rule engine first, LLM judge only if ambiguous, CONFLICT on failure
5. Write: fact node and edges (SUPERSEDES, REFINES, DUPLICATE_OF, CONFLICTS_WITH, DEPENDS_ON, FROM_SOURCE), confidence update, decision-log entry
6. Propagate: walk DEPENDS_ON edges (max 3 hops) and mark dependents needs_review

Read path (POST /query):
1. Parse the question for time and context
2. Filter to facts valid at that time and in that context
3. Rank by similarity x confidence x recency, plus one graph hop
4. LLM answers only from the retrieved facts and cites them; unknown citations are removed; template answer if the LLM fails
5. Warnings for conflicted, needs-review or outdated facts

Components: React UI (Vercel) -> FastAPI (Render) -> Neo4j Aura (memory graph), Groq (LLM), fastembed (embeddings in the API process).
```

## 9. Results

```text
Measured with eval/run_eval.py on 44 hand-written fictional cases (110 facts, 69 questions). Both systems use the same LLM, the same embeddings and the same date. Reference run: eval/results/20261205T054227Z.json.

QA accuracy: MemoryMesh 100.0% (69/69), naive RAG baseline 81.2% (56/69)
- "As of" (past-time) questions, 17: 100.0% vs 52.9%
- Conflict questions, 4: 100.0% vs 50.0%
- "Current value" questions, 31: 100.0% vs 90.3%
- Context, list and "may be outdated" questions, 17: 100.0% vs 100.0%
Wrong-answer rate (repeats a rumor or another context's value, 16 questions): 0.0% vs 18.8%
Stale-answer rate (uses an outdated value, 42 questions): 0.0% vs 2.4%
Contradiction engine: expected decision for 110/110 facts; dependency flags right in 5/5 checks
LLM calls per ingest: 0.0 (rules decided every case)
Average query latency with live LLM calls (run 1, eval/results/20261205T054002Z.json): 2.26 s MemoryMesh, 2.08 s baseline

Honest reading: the advantage is on past-time questions, low-trust rumors and conflicts. With dated raw notes the baseline LLM often worked out the current value and the context by itself, and it tied there. The cases were written by the same developer who wrote the rules, so the engine score mainly shows that the specification is implemented. All runs are kept in the repo, including a first run with a grader bug that was later fixed.
```

## 10. AI, model and dataset details

```text
Models (no training or fine-tuning; both are used as published):
- gpt-oss-120b (OpenAI open-weight model, Apache-2.0), served by the Groq API. Used for fact extraction from free text, as the judge for ambiguous conflicts (not needed in the evaluation: 0.0 calls per ingest), for writing cited answers, and to grade the few evaluation answers that rules cannot grade. Temperature 0, JSON mode, timeouts, schema validation and safe fallbacks; responses cached on disk so evaluation runs are reproducible.
- all-MiniLM-L6-v2 (sentence-transformers, Apache-2.0), run locally through fastembed / ONNX Runtime. Used for semantic ranking in retrieval and in the naive RAG baseline.

Datasets: all synthetic and fictional, written for this project. No real people, no company data.
- 6 demo scenarios (demo/scenarios/*.json): server upgrade, duplicate corroboration, low-trust rumor, unresolvable conflict, late-arriving history, time-travel questions
- 44 evaluation cases (eval/scenarios.jsonl): 110 facts and 69 questions with expected decisions and answers; drafted with Claude Code's help and reviewed by the participant

AI-assisted development: Claude Code (Anthropic) was used as a coding assistant; commits made with it carry a Co-Authored-By trailer. The participant reviewed, understands and owns all of the code.

Every library, model, service and dataset is listed with its license and purpose in docs/DISCLOSURES.md.
```

## 11. Impact and use cases

```text
- AI agent and assistant builders: user preferences, plans and roles change; an assistant should not act on last month's preference or an expired agreement.
- IT operations and SRE: server versions, owners, regions and "X works on Y" compatibility facts come from deploy logs, chats and documents of varying reliability, and go stale constantly. Dependency propagation shows what to re-check after a change.
- Customer support: plans, SLAs and contacts change, and the agent must say which source it relies on and since when.

What it changes: fewer confidently wrong answers (in the evaluation the plain memory repeated low-trust rumors and missed past-time questions), memory that can be audited (every answer cites facts, every fact cites sources, every change has a logged reason and decider), and low running cost (rules decide the common cases without an LLM, and the storage layer can be swapped).
```

## 12. Originality

```text
The contradiction engine, temporal logic, dependency propagation, retrieval, evaluation harness and UI were written for this project during the SNH'26 build phase (Dec 1-6, 2026); the public commit history shows the work day by day. No code from other memory frameworks (such as mem0, Zep, Graphiti or Letta) is used. Third-party libraries, models and services are disclosed with their licenses in docs/DISCLOSURES.md.
```

## 13. Known limitations

```text
- The evaluation cases were written by the same developer who wrote the rules; results show the specification is implemented, not performance on unseen data.
- The QA evaluation uses pre-extracted facts; the full 44-case run with LLM extraction from raw text (run_eval.py --extract) has not been run. Raw-text extraction was measured on three demo scenarios (eval/results/usage-20261205T155333Z.json): 8 of 9 inputs gave the expected decisions; in the ninth the LLM extracted one extra fact.
- A query loads the namespace's facts and filters time and context in Python: fine at demo scale (hundreds to a few thousand facts). The scaling path (filters in Cypher, a Neo4j vector index, embeddings stored at write time, per-entity locking) is in docs/architecture.md.
- Free hosting: the API sleeps when idle and takes up to a minute to wake up; the Aura Free database can pause when idle.
- The live demo memory is shared, so anyone can change or reset it ("Load demo" restores it).
```
