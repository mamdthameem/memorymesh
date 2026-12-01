# MemoryMesh

**Conflict-aware long-term memory for AI agents.**
Submission for the Specto National Hackathon 2026 (SNH'26), AI track, problem statement **SNH-AI-03**.

> 🚧 **Work in progress.** This project is being built during the SNH'26 build phase (Dec 1 – Dec 6, 2026).
> Sections marked *planned* describe the design. They are not finished features yet.

---

## The problem

Most AI agent memory just stores text, retrieves it and generates an answer. Real-world facts don't
stay put: they **change, contradict each other, duplicate, depend on context and expire**. If you append
everything into a vector store, the agent will answer with stale or contradictory facts and never notice.

Example: a server is recorded as running **Python 3.10**, and months later as running **Python 3.12**.
A naive memory keeps two flat, competing statements. MemoryMesh should keep **both**, each with the
time window in which it was true, and answer "what does it run now?" and "what did it run in March?"
correctly.

## The approach (planned)

For every new piece of information, MemoryMesh decides whether it should **replace, refine, coexist with,
or be rejected against** what is already in memory, and it keeps the full history:

- **Memory graph**: entities, facts, sources and the relationships between facts (Neo4j)
- **Contradiction engine**: deterministic rules first, an LLM judge only for ambiguous cases. Actions:
  `DUPLICATE · SUPERSEDE · REFINE · COEXIST · CONFLICT · REJECT · HISTORICAL`
- **Temporal reasoning**: bi-temporal facts (when it was true / when we learned it) and "as of" queries
- **Provenance tracking**: every fact links to its sources, their trust level and a decision log
- **Dependency propagation**: when a fact changes, facts that depend on it are flagged for review
- **Context-aware retrieval**: answers cite fact IDs and warn about conflicted or stale facts
- **Conflict Inbox UI**: live graph, timeline slider, and a human-in-the-loop conflict resolver

## Tech stack (planned)

Python · FastAPI · Pydantic · Neo4j Aura · Groq LLM API · sentence-transformers · React + Vite +
TypeScript · Tailwind · Cytoscape.js. Full list with licenses: [`docs/DISCLOSURES.md`](docs/DISCLOSURES.md).

## Results

No results yet. All metrics in this README will be copied from a committed run of `eval/run_eval.py`
in `eval/results/`, with the file name cited. No estimated or hand-written numbers.

## Setup

*Coming soon.* Configuration is done through environment variables. See [`.env.example`](.env.example).

## Disclosures

Third-party libraries, models, APIs and services are listed in [`docs/DISCLOSURES.md`](docs/DISCLOSURES.md).
Development is AI-assisted with **Claude Code** (Anthropic). The participant reviews, understands and owns
all of the code.

## License

[MIT](LICENSE) © 2026 M A Mohamed Thameem
