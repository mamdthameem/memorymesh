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
| FastAPI | 0.165 | MIT | HTTP API (routes, validation, OpenAPI docs) | Dec 4, 2026 |
| Starlette | 1.10 | BSD-3-Clause | ASGI toolkit under FastAPI; its TestClient is used in API tests | Dec 4, 2026 |
| Uvicorn | 0.55 | BSD-3-Clause | ASGI server that runs the API | Dec 4, 2026 |
| click, colorama, annotated-doc, typing-inspection | 8.5 / 0.4.6 / 0.0.7 / 0.4 | BSD-3-Clause / BSD-3-Clause / MIT / MIT | Installed by FastAPI / Uvicorn | Dec 4, 2026 |
| fastembed | 0.9 | Apache-2.0 | Runs the `all-MiniLM-L6-v2` embedding model with ONNX Runtime, without PyTorch (fits a small server) | Dec 4, 2026 |
| ONNX Runtime | 1.32 | MIT | Inference engine used by fastembed | Dec 4, 2026 |
| tokenizers, huggingface_hub, hf-xet | 0.23 / 1.33 / 1.8 | Apache-2.0 | Tokenizer and model download (installed by fastembed) | Dec 4, 2026 |
| NumPy | 2.5 | BSD-3-Clause (+ bundled 0BSD, MIT, Zlib parts) | Vector math (installed by fastembed) | Dec 4, 2026 |
| Other fastembed dependencies | — | MIT: PyYAML, charset-normalizer, filelock, mmh3, loguru, urllib3, win32-setctime, py-rust-stemmers; Apache-2.0: requests, flatbuffers; BSD-3-Clause: fsspec, protobuf; MIT-CMU: Pillow; MPL-2.0 AND MIT: tqdm | Installed by fastembed; not used directly | Dec 4, 2026 |
| React, React DOM (+ scheduler) | 19.3 | MIT | Web UI | Dec 4, 2026 |
| Cytoscape.js | 3.35 | MIT | Memory graph visualization in the UI | Dec 4, 2026 |
| Vite + @vitejs/plugin-react | 8.4 / 6.3 | MIT | Frontend dev server and build (dev only) | Dec 4, 2026 |
| TypeScript | 5.9 | Apache-2.0 | Type checking for the UI (dev only) | Dec 4, 2026 |
| Tailwind CSS + @tailwindcss/vite | 4.3 | MIT | UI styling (dev only; compiled to plain CSS) | Dec 4, 2026 |
| @types/react, @types/react-dom | 19.3 | MIT | Type definitions (dev only) | Dec 4, 2026 |
| Other frontend build dependencies | — | MIT (most); MPL-2.0: lightningcss; Apache-2.0: detect-libc; BlueOak-1.0.0: graceful-fs; ISC: picocolors; BSD-3-Clause: source-map-js | Installed by Vite / Tailwind for the build only; not shipped in the app bundle except as compiled output | Dec 4, 2026 |
| Inter (typeface, by Rasmus Andersson) | 4.x (as served) | SIL Open Font License 1.1 | UI font, loaded from Google Fonts in `frontend/index.html`; the system sans-serif font is used if it does not load | Dec 5, 2026 |

## AI models and APIs in use

| Name | Provider | License / terms | Purpose | Added |
|---|---|---|---|---|
| gpt-oss-120b (`openai/gpt-oss-120b`) | OpenAI open-weight model, served by Groq | Apache-2.0 (model weights); Groq API terms | Fact extraction, LLM judge for ambiguous conflicts, answer generation | Dec 2, 2026 |
| all-MiniLM-L6-v2 (`sentence-transformers/all-MiniLM-L6-v2`, ONNX export `Qdrant/all-MiniLM-L6-v2-onnx`, fetched by fastembed from Hugging Face) | sentence-transformers / Hugging Face | Apache-2.0 | Text embeddings for semantic ranking in retrieval and in the naive-RAG baseline. Runs locally | Dec 4, 2026 |

## Cloud services in use

| Service | Purpose | Added |
|---|---|---|
| GitHub | Source hosting (public repo) | Dec 1, 2026 |
| Neo4j Aura Free | Hosted graph database for the memory graph | Dec 2, 2026 |
| Groq Cloud (free tier) | LLM inference API | Dec 2, 2026 |
| Render (free web service, Singapore) | Hosts the FastAPI backend (`render.yaml`) | Dec 5, 2026 |
| Vercel (Hobby) | Hosts the React UI (static build of `frontend/`) | Dec 5, 2026 |
| Google Fonts | Serves the Inter font file to the browser (no account, no API key) | Dec 5, 2026 |
| GitHub Actions | Scheduled keep-alive (`.github/workflows/keep-alive.yml`): calls the live API every 10 minutes from Dec 5 to Dec 14 so the free tiers don't sleep, and checks that the demo memory is complete. Uses only `curl` and Python on GitHub's runner, no third-party actions | Dec 5, 2026 |

## Datasets

All demo and evaluation data is **synthetic and fictional**, written for this project. No real people,
no company data.

| Name | Origin | Purpose | Added |
|---|---|---|---|
| Demo scenarios (`demo/scenarios/*.json`) | Written for this project; fictional servers, teams and people | The six demo cases of the live demo and their tests | Dec 4, 2026 |
| Eval cases (`eval/scenarios.jsonl`, 44 cases) | Hand-written for this project (drafted with Claude Code's help, reviewed by Thameem); fictional servers, shops, clinics and people | Measures MemoryMesh against the naive-RAG baseline (`eval/run_eval.py`) | Dec 5, 2026 |

The eval answers are graded by rules first; only answers that mention both a right and an outdated
value, and the "uncertain" questions, are graded by the same Groq model (`openai/gpt-oss-120b`).
Every verdict in `eval/results/*.json` records whether a rule or the LLM graded it.

## Submission materials (not part of the app)

The demo video and the slide deck are not stored in this repo. They were made with these tools:

| Item | How it was made |
|---|---|
| Demo video | The narration is Thameem's own voice. Everything else was produced by scripts written with Claude Code: headless Microsoft Edge, driven over the DevTools protocol, records the real MemoryMesh UI and the deck slides with real clicks; the pointer, highlight rings and subtitles are drawn on top of the page by the script; subtitles use the narration script, timed to the voice with faster-whisper (MIT) and its `base.en` Whisper model (MIT); FFmpeg (LGPL/GPL build, through imageio-ffmpeg, BSD-2-Clause) cleans the audio and encodes the MP4. |
| Slide deck | Built by a pptxgenjs (MIT) script written with Claude Code, with react-icons (MIT; icon sets under their own open licenses) and sharp (Apache-2.0) for the icons, and screenshots of the real UI; exported to PDF with Microsoft PowerPoint. Every number on it is copied from `eval/results/`. |

---

## Planned (not added yet: move each row up with a verified license when it is actually used)

Gemini API (backup; config fields exist but no client is implemented).

Note: the plan said `sentence-transformers` for embeddings; we use the same model through
fastembed/ONNX instead, because PyTorch does not fit a free 512 MB server.
