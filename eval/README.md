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

## Limits (read before quoting numbers)

- The cases were written by the same developer who wrote the rules, from the spec in CLAUDE.md
  Section 5.3, so the default (structured) mode mainly checks that the engine implements the spec.
  `--extract` is the harder end-to-end test: the LLM must also extract the facts correctly.
- 69 questions is a small set: a difference of one question is about 1.4 percentage points.
- The store is in-memory for speed; the same engine code runs on Neo4j (tested in
  `backend/tests/test_demo_scenarios.py`).
