# testchat

A local, single-user browser chat UI for local LLMs. The FastAPI backend serves a vanilla JS/CSS chat page, stores conversations in crash-safe local JSON, and proxies messages to Vortex or any OpenAI-compatible local endpoint.

**Built with sw-dev-blueprint and Night Manager** — specs and frozen tests are ground truth.

---

## Milestones

| Milestone / Spec | What it adds | Status |
|---|---|---|
| M1–M4 | Echo chat, live local LLM calls, SSE streaming, conversation history | done |
| M5–M35 | Multi-thread persistence with revisioned saves and conflict detection, settings, markdown rendering, Tavily web search, status bar, thread search | done |
| T8–T9 / v126–v129 | Vortex router integration (`VORTEX_URL`), ready-only model picker, per-thread revisioned saves, local model loader retired (`archive/local-loader`) | done |
| v134 | Vortex model identity pinned per conversation | done |
| v135–v146 | Thread attachments: M1 documents (PDF, `.docx`, text/Markdown, CSV, code), M2 images (PNG, JPG, WebP, scanned PDFs) + 85% coverage floor, M3 Excel (`.xlsx`) and startup picker lock | done |
| v147–v152 | Model picker refresh on open, connected folder read access, unified `+` button, context usage readout | done |
| v153–v158 | Crash-safe saves (`F_FULLFSYNC` + `.bak` rotation + `.corrupt-*` quarantine), retry/copy chats, quick jump, long-chat handling | done |
| v159–v163 | Local image generation (`pictures`), controlled folder writes (`folder_write`), thinking toggle, file-room budget indicator | done |
| v164–v165 | Two-step web research (`web_research`) and remembered web pages (`web_pages`) for follow-up questions | done |
| v166–v167 | Bundled offline KaTeX math and highlight.js code colouring | done |
| v168–v169 | Email attachments (`.eml`) and unencrypted e-books (`.epub`, `.mobi`) for uploads and connected folders (PR #48) | done |
| v170 | Auto-scroll to live reply and follow during streaming (PR #49) | done |
| v171 | MOBI PalmDOC header & extracted-text limit fixes + same-origin protection on mutating `/api/*` routes (PR #50) | done |
| v172 | Web-search page cleanup early exit and single-read storage snapshot helpers (PR #51) | done |

Frozen spec history lives in `scripts/.approved/`; session notes in `tasks/CURRENT.md`.

---

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env    # then set TAVILY_API_KEY if you want web search
uvicorn src.main:app --reload --port 8080
# open http://localhost:8080
```

Or double-click `Start Testchat.command`.

Models come from **Vortex** (`VORTEX_URL`, default `http://127.0.0.1:9000`): load a model in Vortex and it appears in the picker. Testchat does not load or unload models itself. To fall back to LM Studio, see the rollback note in `.env.example`.

### Choosing a model

Start Testchat after loading a model in Vortex. A new conversation selects a sole ready Vortex model automatically; with multiple choices, pick one in the dropdown. This browser remembers the exact Vortex model identity per conversation and pauses sending if that identity disappears or changes.

- dev venv: pin Python 3.12 via `.python-version`

> **Do not run the app on port 8000.** Local model servers (e.g. `ds4-server`) use it. `8080` is the project convention, matching `.claude/launch.json`.

---

## Project structure

```
testchat/
├── src/
│   ├── main.py              # FastAPI app, TrustedHostMiddleware, same-origin guard, landing page
│   ├── api/                 # chat, folders, models, pictures, settings, status, threads
│   ├── services/            # llm, models, storage, settings, attachments, books (epub/mobi),
│   │                        # folder_* tools, pictures, websearch, web_research, web_pages
│   └── static/              # index.html, vanilla JS/CSS modules, vendored KaTeX + highlight.js
├── data/                    # threads.json, settings.json, files/, web-pages/ (runtime, gitignored)
├── tests/                   # TPM-authored, frozen
├── scripts/                 # Frozen spec (.approved/); pipeline runs from the builder (.swbp)
├── docs/                    # Architecture, decisions, product, build failure logs
└── tasks/                   # Current work + backlog
```

---

## How it works

See `CLAUDE.md` and `sw-dev-blueprint` for the full pipeline. Short version:

1. Handed spec (`PRD.md`, `ERD-DELTA.md`, `contracts.json`, frozen tests) is checked and refrozen against `main`
2. Night Manager runs Blueprint (`orchestrate.sh`) in `dev-vm`, driving the local EM/coder models with strict lane separation
3. Frozen tests and the full suite gate completion before Night Manager opens a PR, verifies CI, merges, backs up `data/`, and restarts the live app
