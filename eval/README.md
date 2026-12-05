# Evaluation

Does MemoryMesh answer better than a typical agent memory? `run_eval.py` measures it on
`scenarios.jsonl`, a set of hand-written, fictional cases, and saves every run to `results/`.
**Numbers quoted anywhere in this repo must come from a file in `results/`** (CLAUDE.md rule 5).

## What is compared

| | MemoryMesh | Naive RAG baseline (`backend/app/baseline.py`) |
|---|---|---|
| Memory | Graph of facts with validity windows, status, confidence, sources, dependencies | Every raw input appended as a text chunk, with its date and source name |
| Retrieval | Facts valid at the asked time and context, ranked by similarity × confidence × recency | Top-5 most similar chunks |
| Answer | Same LLM, cites fact ids, warns about conflicts / needs-review facts | Same LLM, cites note ids |

Both systems get only the question text and today's date (a fixed `EVAL_NOW`, 2026-12-01), use the
same embedding model and the same LLM (`openai/gpt-oss-120b` on Groq, temperature 0).

## The cases

`scenarios.jsonl` has one JSON case per line (44 cases, 110 facts, 69 questions). Each case is a
sequence of inputs (`steps`) and questions:

- every step has the raw text, its source (type, name, trust), when it was observed, the facts it
  contains, and the **expected resolution action** for each fact (`NEW`, `DUPLICATE`, `SUPERSEDE`,
  `REFINE`, `COEXIST`, `CONFLICT`, `REJECT`, `HISTORICAL`); dependency cases also give how many
  dependent facts should be flagged `needs_review`;
- every question has a type and the expected answer:

| Type | Asks | Correct when the answer… |
|---|---|---|
| `current` | the value now | states the current value, not an outdated or rumored one |
| `as_of` | the value at a past time ("in April") | states the value valid then |
| `context` | the value in one context (prod vs staging) | states that context's value |
| `conflict` | a question two equal sources disagree on | mentions both sides (does not pick one silently) |
| `list` | a multi-valued property | lists every value |
| `uncertain` | a claim whose basis has changed | warns that the claim may no longer hold |

Categories: supersede, duplicate, context, multi-value, refine, reject (low-trust rumor), conflict,
late-arriving history, dependency propagation, and mixed sequences.

## Grading

Rules first. An answer is normalised (lowercase, `-`/`_` as spaces, citations removed) and checked
for whole-value mentions (`3.1` does not match `3.12`):

- only the expected value → **correct**; only an outdated value → **stale**; only a wrong value
  (rumor, other context) → **wrong**; none of them → **no_answer**;
- `conflict` and `list` questions need every expected value.

An LLM grader (the same model, a separate prompt) is used only for answers that mention both a
right and an outdated/wrong value ("3.12 now, 3.10 before" is correct; "3.10, recently upgraded to
3.12" may not be), and for `uncertain` questions. Each verdict records `graded_by: rule | llm`.

## Metrics

- **Resolution action accuracy**, overall and per expected action, and **dependency propagation
  accuracy** (MemoryMesh only; the baseline has no such decisions)
- **QA accuracy**, overall and per question type, for both systems
- **Stale-answer rate**: of the questions that have an outdated alternative, how often the answer
  used it
- **Wrong-answer rate**: of the questions that have a rumor / other-context value, how often the
  answer used it
- Average query time, ingest time per step, LLM requests and tokens per part (ingest, answer,
  baseline, grader)

## Run it

From the repository root, with `GROQ_API_KEY` in `.env`:

```bash
python eval/run_eval.py              # full run, saves results/<timestamp>.json
python eval/run_eval.py --no-llm     # smoke run: template answers, rule grading, no LLM calls
python eval/run_eval.py --cases sup- dep-01   # a subset
python eval/run_eval.py --extract    # also let the LLM extract the facts from the raw text
```

LLM responses are cached in `.cache/llm/` (keyed by model + prompt), so a second run of the same
code is free and gives the same answers.

## Results

Reference run: [`results/20261205T054227Z.json`](results/20261205T054227Z.json) (commit `5e2e38e`,
structured mode, `openai/gpt-oss-120b`, all-MiniLM-L6-v2 via fastembed).

**Contradiction engine** (MemoryMesh only; the baseline makes no such decisions):

- Resolution action accuracy: **100.0% (110/110 facts)**: NEW 52/52, SUPERSEDE 18/18,
  COEXIST 11/11, DUPLICATE 7/7, REJECT 6/6, REFINE 5/5, HISTORICAL 5/5, CONFLICT 4/4,
  COEXIST+SUPERSEDE 2/2
- Dependency propagation (right number of facts flagged `needs_review`): **100.0% (5/5 checks)**
- LLM calls per ingest: **0.0**, because the rules decided every case and the LLM judge was never needed

**Question answering** (69 questions, same LLM for both):

| | MemoryMesh | Naive RAG |
|---|---|---|
| **QA accuracy** | **100.0%** (69/69) | **81.2%** (56/69) |
| current (n=31) | 100.0% | 90.3% |
| as_of (n=17) | 100.0% | 52.9% |
| context (n=9) | 100.0% | 100.0% |
| conflict (n=4) | 100.0% | 50.0% |
| list (n=4) | 100.0% | 100.0% |
| uncertain (n=4) | 100.0% | 100.0% |
| Stale-answer rate (42 questions with an outdated value) | 0.0% | 2.4% |
| Wrong-answer rate (16 questions with a rumor / other-context value) | 0.0% | 18.8% |

Baseline misses: 8 × "I do not know" (7 of them "as of" questions: it had the dated notes but
did not work out which one was valid then), 3 × repeating a low-trust rumor as fact, 1 × picking
one side of a conflict, 1 × an outdated value for a past date.

How to read this: MemoryMesh's edge is on **time ("as of") questions, low-trust rumors and
conflicts**. On context, list and "uncertain" questions, and on most "current" ones, the baseline
did as well. A strong LLM reading dated raw notes can often work those out itself.

**Latency** (from run 1, [`results/20261205T054002Z.json`](results/20261205T054002Z.json), the
only run with live LLM calls; 65 of 69 answers per system were live, 4 had been cached by a trial
run): average query **2.26 s** for MemoryMesh and **2.08 s** for the baseline, mostly Groq time.
Later runs reused the cached answers, so their query times are not LLM latency (the files say so
in `metrics.llm.latency_note`).

### Run history

All runs are kept. Every run on Dec 5, 2026 used the same 44 cases.

| File | Commit | What happened |
|---|---|---|
| `20261205T054002Z.json` | `bc35d13` | First full run, live LLM answers. **Grader bug:** the LLM wrote some values with typographic hyphens (`eu‑west‑1`, U+2011), which the normaliser did not match, so 4 correct answers were graded `no_answer` (3 baseline, 1 MemoryMesh; the fix commit's message says 3, which undercounts). Its QA numbers are superseded; its latency numbers are the live ones |
| `20261205T054126Z.json` | `4ff8ab5` | Grader fixed. Same answers (from the cache); only those 4 verdicts changed, from `no_answer` to `correct`. `git_dirty` was wrongly `true` (it counted the untracked run-1 file) |
| `20261205T054227Z.json` | `5e2e38e` | Same as above with honest metadata (`git_dirty` ignores untracked files; cached latency flagged). **Reference run** |

## Token usage and end-to-end latency (live LLM, raw text)

`eval/measure_usage.py` runs three demo scenarios the way a real user would: every input goes in
as **raw text** (LLM fact extraction → rules → graph write → propagation) and every demo question
is answered by the LLM. The LLM cache is off, so every request goes to Groq. Token counts are the
ones the API reports (completion tokens include the model's hidden reasoning tokens).

```bash
python eval/measure_usage.py             # scenarios 1, 3 and 4, 65 s pause between them
```

Reference: [`results/usage-20261205T155333Z.json`](results/usage-20261205T155333Z.json) (commit
`a830d5b`, `openai/gpt-oss-120b`, in-memory store, developer laptop, CPU only):

| Scenario | Inputs | Ingest tokens | s / input | Questions | Answer tokens | s / question | Actions as expected |
|---|---|---|---|---|---|---|---|
| Server upgrade | 5 | 4,655 | 0.89 | 3 | 1,553 | 0.71 | 4/5 inputs |
| Low-trust rumor | 2 | 1,749 | 1.12 | 1 | 395 | 0.60 | 2/2 |
| Unresolvable conflict | 2 | 1,691 | 0.67 | 1 | 517 | 0.72 | 2/2 |

One LLM request per input (extraction) and one per question; the rules decided every case, so the
LLM judge was never called. The one miss: on server-upgrade step 3 the LLM extracted two facts
from the release note instead of one (both stored as NEW); the expected facts and decisions were
still all there and all three answers were right, including the `needs_review` warning.

Run history: [`usage-20261205T155029Z.json`](results/usage-20261205T155029Z.json) ran the three
scenarios back to back and hit Groq's free-tier tokens-per-minute limit (HTTP 429) on the
conflict scenario's second input, so that scenario is invalid in that file. The `--pause`
option was added and the run repeated; the first two scenarios agree within a few tokens.

## Limits (read before quoting numbers)

- The cases were written by the same developer who wrote the rules, from the spec in CLAUDE.md
  Section 5.3, so the default (structured) mode mainly checks that the engine implements the spec.
  `--extract` is the harder end-to-end test: the LLM must also extract the facts correctly.
- 69 questions is a small set: a difference of one question is about 1.4 percentage points.
- The store is in-memory for speed; the same engine code runs on Neo4j (tested in
  `backend/tests/test_demo_scenarios.py`).
