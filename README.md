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
START → capture → (brief complete?) ──yes──→ choose_template → END
                        └────────────no────→ ask → END
```

- `capture` — maps the client's reply into the right `brief` field (deterministic).
- `ask` — asks about the next missing field (fixed options + free text).
- `choose_template` — picks the Elementor kit from the business niche.
- next: `generate_content` — the LLM writes each page from the `brief`.

## Tech stack

- **Backend:** Python, FastAPI, LangGraph, LangChain
- **LLM:** Ollama (dev) / Claude API (prod)
- **Frontend:** Next.js *(planned)*
- **Hosting target:** WordPress Multisite + Elementor

## Running the backend (dev)

Requires [uv](https://docs.astral.sh/uv/) and a local [Ollama](https://ollama.com/) model.

```bash
cd backend
uv sync
uv run python chat_cli.py    # try the interview in the terminal
```

Copy `.env.example` to `.env` to switch models or point to the Claude API.

## Project layout

```
backend/     FastAPI + LangGraph (the agent)
frontend/    Next.js chat UI (planned)
templates/   Elementor Template Kits per niche
docs/        notes and decisions
```

## Roadmap

- [x] Interview graph with structured `brief`
- [x] Deterministic template selection by niche
- [ ] `generate_content` — LLM-written page content
- [ ] WordPress preview build
- [ ] Payment + automated publishing
