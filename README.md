# senneweb-ai

An AI agent that **sells websites through conversation**. A client describes the
site they want in a chat; the agent runs a guided interview, picks a matching
template, generates the content, shows a live preview, and — once approved and
paid — publishes the site (WordPress + Elementor) to managed hosting.

> Work in progress. Built as a learning + portfolio project around
> **LangGraph** agent design and pragmatic LLM engineering.

**Live:** [app.senneweb.online/chat](https://app.senneweb.online/chat) (the
assistant) · [senneweb.online](https://senneweb.online) (the business site it
is sold from)

|  |  |
| --- | --- |
| ![Homepage](docs/screenshots/site-homepage.png) | ![Chat assistant](docs/screenshots/chat-assistant.png) |

The generated output is a real, deployable landing page — here with the
in-preview editor open (see [Reviewing & editing a preview](#reviewing--editing-a-preview)):

![Generated preview with the inline editor](docs/screenshots/generated-preview.png)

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
- **Persistence & observability as first-class concerns**, not afterthoughts:
  LangGraph checkpoints in Postgres so a conversation survives a backend
  restart mid-interview, and every LLM call is traced in LangSmith.
- **Next AI-engineering step (planned):** real LLM **tool calling** — a
  LangChain `Tool` wired in through LangGraph's `ToolNode` — for payments.
  Domain availability (Hostinger API) is already live, but still called
  deterministically from the graph, same as everything else; this next step
  is the first place the agent itself decides to call an external action.

## Architecture

```
Client (chat, app.senneweb.online/chat)
   → Next.js frontend            (Vercel)
   → FastAPI + LangGraph backend (Render)
         → Claude API            (content generation)
         → Postgres (Neon)       (conversation checkpoints — survives restarts)
         → LangSmith             (tracing / cost observability)
   → WordPress REST API          (publishes the approved preview as a page
                                   on the live senneweb.online site)
```

### Interview graph (current)

```
START → capture → route() ──┬─ brief incomplete ──────→ ask ──────────────→ END
                             ├─ brief complete ────────→ choose_template
                             │                            → generate_content
                             │                            → build_preview ──→ END
                             ├─ "__EDIT__" sentinel ────→ offer_edit_menu ──→ END
                             ├─ edit target chosen ─────→ ask_edit_value ──→ END
                             ├─ edit value answered ────→ apply_edit ───────→ END
                             └─ stray message, done ────→ noop ────────────→ END
```

- `capture` — maps the client's reply into the right `brief` field
  (deterministic), or into the matching edit-flow step; sets a routing hint
  (`edit_next`) so `route()` never has to re-derive intent.
- `ask` — asks about the next missing field (fixed options + free text).
- `choose_template` — picks the Elementor kit from the business niche.
- `generate_content` — the LLM writes each page from the `brief`.
- `build_preview` — renders the final, self-contained HTML preview.
- `offer_edit_menu` / `ask_edit_value` / `apply_edit` — a chat-driven "change
  one thing" flow once the preview is ready (pick a page/field, give the new
  value or free-text feedback, only that part regenerates). Reachable over
  the API; the chat UI now points people at the in-preview editor instead
  (see below), so this is mostly exercised directly or kept for future reuse.

## Reviewing & editing a preview

The preview `build_preview` renders is a real static HTML page, served at
`/previews/{slug}.html` — not an iframe or a mockup. It ships with a small,
self-contained inline editor (vanilla JS, no framework): a floating "Editar"
button reveals a pencil next to every visible text block; clicking a pencil
makes just that block editable in place. It's visual-only today (nothing is
saved back to the backend yet), and it's stripped out automatically before a
page is published to WordPress — once a site is live, edits go through
support rather than self-service, by design.

Until publishing + payment are fully automated, the chat also surfaces a
"Falar no WhatsApp" button once the preview is ready, pre-filled with the
preview's link, so a lead isn't lost to an unfinished last step.

## Tech stack

- **Backend:** Python, FastAPI, LangGraph, LangChain
- **LLM:** Ollama (dev) / Claude API (prod)
- **Conversation state:** Postgres (Neon, free tier) via `langgraph-checkpoint-postgres`;
  falls back to in-memory when there's no `DATABASE_URL` (local dev)
- **Observability:** LangSmith tracing (optional, enabled when `LANGSMITH_API_KEY` is set)
- **Frontend:** Next.js, deployed on Vercel (`app.senneweb.online`)
- **Hosting target:** WordPress (Hostinger Premium) via the REST API — the
  approved preview is published as a page on the existing senneweb.online site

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
  `LLM_PROVIDER=anthropic`, `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`,
  `WP_BASE_URL`, `WP_USER`, `WP_APP_PASSWORD`, `DATABASE_URL` (Postgres,
  e.g. from [Neon](https://neon.tech)), `LANGSMITH_API_KEY`,
  `LANGSMITH_ENDPOINT`, `HOSTINGER_TOKEN_API`, `STRIPE_SECRET_KEY`,
  `STRIPE_WEBHOOK_SECRET` and `FRONTEND_PUBLIC_URL` in the Render dashboard
  (never committed). Live at
  `senneweb-ai-backend.onrender.com`.
- **Frontend → Vercel.** Import this repo with `frontend/` as the project
  root. Set `NEXT_PUBLIC_API_URL` to the Render service's URL. Live at
  `app.senneweb.online` (custom domain on top of the Vercel deployment).

## API

| Route | Method | What it does |
| --- | --- | --- |
| `/health` | GET | Liveness check for Render |
| `/chat` | POST | One interview turn. `thread_id: null` starts a new conversation |
| `/previews/{file}` | GET | The generated preview HTML, served statically |
| `/upload-logo` | POST | Client's own logo: validates it, extracts its brand colors into the brief, embeds it in the preview |
| `/upload-photos` | POST | Up to 3 of the client's own photos; any slot left empty falls back to a stock photo |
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
- [x] Deploy backend to Render / frontend to Vercel, custom domain (`app.senneweb.online`)
- [x] Color picker (hex, 2 colors) in the interview
- [x] Persistent conversation state (Postgres/Neon) — survives Render restarts
- [x] LangSmith tracing
- [x] Chat-driven post-interview edit flow (menu → regenerate just that part)
- [x] In-preview inline editor (floating button + pencils, visual-only)
- [x] Interim WhatsApp lead-capture button (while publish/payment isn't automated)
- [x] Logo upload with color extraction for the palette (has_content=True swaps
      the colors question for an upload; brand colors + the real logo feed
      straight into the preview)
- [x] Photo upload (up to 3; any slot left empty falls back to a stock photo
      from the niche), replacing the separate gallery section — the template
      now has exactly 3 photos (hero / "why us" / CTA band), never repeated
- [x] Domain field + live availability check in the interview (last question,
      via the Hostinger API — see `agent/hostinger.py`): the client types a
      domain, we check it for real across a few TLDs and re-ask if it's
      taken; "ainda não sei" skips it. Purchase itself (`purchase_domain`)
      stays behind `HOSTINGER_DRY_RUN=true` until payments exist — Hostinger
      has no sandbox, so every real call there costs money
- [x] Specialty detection within each niche (e.g. "Personal Trainer" vs
      "Ginásio" inside the `sports` niche) from free-text services/business
      type — see `SPECIALTIES` in `agent/templates.py`; fed into the LLM
      prompt in `content.py` so the copy is specific, not generic-per-niche
- [x] Stripe Checkout for the one-time PT/EU site-build fee (59,90€ + 23%
      IVA = 73,68€ — see `agent/payments.py`, `pt_setup_total_cents()`):
      `POST /create-checkout` starts it, `POST /webhooks/stripe` is what
      actually triggers `/publish` once `checkout.session.completed` fires
      (never the frontend's own success-redirect — that's not proof of
      payment), `GET /checkout-status` is what the frontend polls after the
      redirect back to pick up the resulting `published_url`. Idempotent
      (repeated Stripe webhook deliveries don't double-publish) and signature
      verified. BR (Pagar.me/Pix) still falls back to the WhatsApp handoff —
      `pagar.me`'s main site 403'd when we tried to sign up; try
      `dashboard.pagar.me` directly next. **Still needed before this can take
      a real payment: `STRIPE_WEBHOOK_SECRET` (create the webhook endpoint in
      the Stripe Dashboard pointing at `<backend>/webhooks/stripe` for the
      `checkout.session.completed` event, then copy its signing secret into
      `.env`/Render), and eventually swapping the test key for a live one.**
- [ ] Optional Instagram/Facebook fields in the client's own contact info
- [ ] **A real LangChain `Tool` via LangGraph's `ToolNode`** for the next
      step: payments. First place the LLM itself picks an action instead of
      the graph deciding deterministically.
- [ ] Real domain purchase (flip `HOSTINGER_DRY_RUN` off — real money, no
      Hostinger sandbox, so this needs a deliberate, awake decision) +
      automated hosting/site provisioning + publishing to the client's own
      chosen domain instead of always `senneweb.online`. No Hostinger API
      for "create a new WordPress site on this hosting account" has been
      researched yet — that's the big unknown here, not just the purchase.
- [ ] Capture edits made via the in-preview inline editor (currently
      visual-only, text-only, never saved) before a real publish — otherwise
      a client's in-preview edits get silently discarded by `/publish`.
- [ ] A polished pre-checkout confirmation summary (everything chosen, incl.
      the new domain) shown right before the "pay" button.
