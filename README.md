# testchat

A minimal browser-based chat UI for local LLMs. FastAPI backend serves a chat page and proxies messages to any OpenAI-compatible local endpoint.

**Built with [sw-dev-blueprint](https://github.com/developer-learner/sw-dev-blueprint)** — the pipeline owns all procedure; tests are ground truth.

---

## Milestones

| Milestone | What it adds | Status |
|-----------|-------------|--------|
| M1 | Echo chat — canned responses, full stack wired | done |
| M2 | Live LLM — real HTTP call to local endpoint | done |
| M3 | Streaming — SSE token-by-token | done |
| M4 | Conversation history — full context to LLM | done |
| M5–M35 | Script-model management, multi-thread chat with file persistence, revisioned saves + conflict detection, settings, markdown rendering, Tavily web search, status bar, thread search | done |
| T8 | Router: route any Vortex-ready model through `VORTEX_URL` | done |
| T9 | Vortex cutover UI: ready-only Vortex/Local picker, lifecycle controls removed | done (spec v126) |
| v128 | Per-thread revisioned saves (PUT/DELETE one thread instead of the whole history) | done |
| v129 | Local model loader retired — Vortex owns model lifecycle (archived: tag `archive/local-loader`, `docs/archive/local-loader.md`) | done |
| v134 | Vortex model identity per conversation | implemented |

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

Models come from **Vortex** (`VORTEX_URL`, default `http://127.0.0.1:9000`):
load a model in Vortex and it appears in the picker. Testchat does not
load or unload models itself. To fall back to LM Studio, see the rollback
note in `.env.example`.

### Choosing a model

Start Testchat with the launcher after loading a model in Vortex. A new
conversation selects a sole ready Vortex model automatically. With multiple
choices, pick one in the dropdown. The model name, quantization and engine
help distinguish variants. Reload the page to refresh the list.

This browser remembers the exact Vortex selection for each conversation.
If it disappears or changes, sending pauses. Load the original model and
refresh, or explicitly choose a replacement. The same name or port does
not authorize a switch. Older conversations may require one confirmation.
Legacy endpoints without model identity cannot provide this protection.

- dev venv: pin 3.12 via `.python-version`

> **Do not run the app on port 8000.** Local model servers (e.g. the
> DeepSeek `ds4-server`) use it. 8080 is the project convention, matching
> `.claude/launch.json`.

---

## Project structure

```
testchat/
├── src/
│   ├── main.py              # FastAPI app + landing page
│   ├── api/                 # chat, models, threads, settings, status routes
│   ├── services/            # llm, models, storage, settings, websearch
│   └── static/              # index.html + JS/CSS modules (no build step)
├── data/                    # threads.json, settings.json (runtime, gitignored)
├── tests/                   # TPM-authored, frozen
├── scripts/                 # Frozen spec (.approved/); pipeline runs from the builder (.swbp)
├── docs/                    # Architecture, decisions, product
└── tasks/                   # Current work + backlog
```

---

## How it works

See `BLUEPRINT.md` for the full pipeline. Short version:

1. TPM seat (LLM assigned by the CEO per session — D-139) writes the spec and tests
2. TPM runs the refreeze — auto-applies when all mechanical preflights are green (no approval step, D-121)
3. `orchestrate.sh` drives EM (planner) and coder (local LLM) to build it
4. Frozen tests are ground truth — feature is done when the delta's mapped tests are green (D-112; full suite = on-demand `--full-suite` regression check)
