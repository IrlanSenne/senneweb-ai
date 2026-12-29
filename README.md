# senneweb-ai

An AI agent that **sells websites through conversation**. A client describes the
site they want in a chat; the agent runs a guided interview, picks a matching
template, generates the content, shows a live preview, and — once approved and
paid — publishes the site (WordPress + Elementor) to managed hosting.

> Work in progress. Built as a learning + portfolio project around
> **LangGraph** agent design and pragmatic LLM engineering.

## What this project demonstrates

- **LangGraph** agent with a typed state, conditional edges, and a checkpointer
  for multi-turn memory.
- **A deliberate design decision:** the intake interview is **deterministic**
  (code owns the flow and captures answers), not LLM-driven. Small local models
  proved unreliable at extracting structured data from free chat — they
  hallucinated fields and drifted language. The LLM is reserved for where it
  genuinely excels (content generation), keeping the data layer reliable and
  near-free.
- **Provider switching** between a local model (Ollama, free, for development)
  and the Claude API (for production) behind a single interface — change one
  line in `.env`, not the code.
- **Structured outputs**: the interview produces a clean `brief` object that is
  the single source of truth feeding template choice, content, and publishing.

## Architecture

```
Client (chat)
   → Next.js frontend            (Vercel)
   → FastAPI + LangGraph backend (Render)
         → Claude API            (content generation)
   → WordPress Multisite         (client sites, managed hosting)
```

### Interview graph (current)

```
START → capture → (brief complete?) ──yes──→ choose_template → generate_content → build_preview → END
                        └────────────no────→ ask → END
```

- `capture` — maps the client's reply into the right `brief` field (deterministic).
- `ask` — asks about the next missing field (fixed options + free text).
- `choose_template` — picks the Elementor kit from the business niche.
- `generate_content` — the LLM writes each page from the `brief`.
- `build_preview` — renders the final, self-contained HTML preview.

## Tech stack

- **Backend:** Python, FastAPI, LangGraph, LangChain
- **LLM:** Ollama (dev) / Claude API (prod)
- **Frontend:** Next.js, deployed on Vercel
- **Hosting target:** WordPress (Hostinger Premium) via the REST API

## Running it locally

Backend (requires [uv](https://docs.astral.sh/uv/) and a local [Ollama](https://ollama.com/) model):

```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload   # HTTP API on :8000
uv run python chat_cli.py              # or: try the interview in the terminal
```

Copy `.env.example` to `.env` to switch models or point to the Claude API.

Frontend:

```bash
cd frontend
npm install
npm run dev   # chat UI on :3000/chat, talking to the local backend on :8000
```

## Deploying

- **Backend → Render.** Connect this repo as a Blueprint (`render.yaml` at the
  root); it builds `backend/` as a Python web service. Set
  `LLM_PROVIDER=anthropic`, `ANTHROPIC_API_KEY`, `WP_BASE_URL`, `WP_USER` and
  `WP_APP_PASSWORD` in the Render dashboard (never committed).
- **Frontend → Vercel.** Import this repo with `frontend/` as the project
  root. Set `NEXT_PUBLIC_API_URL` to the Render service's URL.

## API

| Route | Method | What it does |
| --- | --- | --- |
| `/health` | GET | Liveness check for Render |
| `/chat` | POST | One interview turn. `thread_id: null` starts a new conversation |
| `/previews/{file}` | GET | The generated preview HTML, served statically |
| `/publish` | POST | Publishes the thread's preview to WordPress as a public page |

## Project layout

```
backend/     FastAPI + LangGraph (the agent)
frontend/    Next.js chat UI (Vercel)
templates/   Elementor Template Kits per niche
docs/        notes and decisions
```

## Roadmap

- [x] Interview graph with structured `brief`
- [x] Deterministic template selection by niche
- [x] `generate_content` — LLM-written page content
- [x] HTML preview build
- [x] FastAPI HTTP API (`/chat`, `/publish`) + Next.js chat UI
- [x] WordPress publishing via REST API
- [ ] Deploy backend to Render / frontend to Vercel
- [ ] Payment + automated publishing
