# Disclosures

SNH'26 rules allow third-party tools but require significant ones to be disclosed.
**Rule for this repo:** a library, model, API, dataset or service is added to this file in the same
commit that starts using it, with its license and purpose.

## AI assistance

| Tool | Provider | How it is used |
|---|---|---|
| Claude Code | Anthropic | AI coding assistant: scaffolding, code suggestions, tests and documentation drafts. The participant reviews, understands and owns all of the code. Commits made with its help carry a `Co-Authored-By: Claude` trailer. |

## Libraries, frameworks and tools in use

| Name | Version | License | Purpose | Added |
|---|---|---|---|---|
| GitHub `.gitignore` template (Python) | — | CC0-1.0 | Base `.gitignore` | Dec 1, 2026 |
| Python | 3.13 | PSF-2.0 | Backend language | Dec 2, 2026 |
| Pydantic | 2.14 | MIT | Data models and validation (facts, sources, decisions) | Dec 2, 2026 |
| pydantic-settings | 2.16 | MIT | Load configuration from environment / `.env` | Dec 2, 2026 |
| python-dotenv | 1.2 | BSD-3-Clause | Reads `.env` files (installed by pydantic-settings) | Dec 2, 2026 |
| pytest | 9.2 | MIT | Test runner (dev only) | Dec 2, 2026 |
| Ruff | 0.17 | MIT | Linter / formatter (dev only) | Dec 2, 2026 |
| Neo4j Python driver | 6.4 | Apache-2.0 AND Python-2.0 | Connect to the Neo4j graph database | Dec 2, 2026 |
| pytz | 2026.6 | MIT | Timezone data (installed by the Neo4j driver) | Dec 2, 2026 |
| HTTPX | 0.29 | BSD-3-Clause | HTTP client for the Groq API (timeouts, retries) | Dec 2, 2026 |
| httpcore, h11, anyio, idna | 1.0 / 0.16 / 4.16 / 3.20 | BSD-3-Clause / MIT / MIT / BSD-3-Clause | Installed by HTTPX | Dec 2, 2026 |
| certifi | 2026.11 | MPL-2.0 | Mozilla's root certificate list, so the Neo4j Aura TLS certificate verifies on every OS (used unmodified) | Dec 2, 2026 |

## AI models and APIs in use

| Name | Provider | License / terms | Purpose | Added |
|---|---|---|---|---|
| gpt-oss-120b (`openai/gpt-oss-120b`) | OpenAI open-weight model, served by Groq | Apache-2.0 (model weights); Groq API terms | Fact extraction, LLM judge for ambiguous conflicts, answer generation | Dec 2, 2026 |

## Cloud services in use

| Service | Purpose | Added |
|---|---|---|
| GitHub | Source hosting (public repo) | Dec 1, 2026 |
| Neo4j Aura Free | Hosted graph database for the memory graph | Dec 2, 2026 |
| Groq Cloud (free tier) | LLM inference API | Dec 2, 2026 |

## Datasets

All demo and evaluation data is **synthetic and fictional**, written for this project. No real people,
no company data.

| Name | Origin | Purpose | Added |
|---|---|---|---|
| *(none yet)* | | | |

---

## Planned (not added yet: move each row up with a verified license when it is actually used)

FastAPI, Uvicorn, sentence-transformers + `all-MiniLM-L6-v2`, Gemini API (backup),
React, Vite, TypeScript, Tailwind CSS, Cytoscape.js, Render, Vercel.
