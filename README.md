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
makes just that block editable in place — but only for blocks actually backed
by a `content` field (services/about sections, the shared CTA button; static
template copy like the FAQ has no backing field, so it's left out of the
editable set). "Salvar" POSTs the edited text to `/save-edits`, which merges
it into the thread's `content` and rebuilds the preview, so the next
`/publish` or Stripe webhook already carries the edit. It's stripped out
automatically before a page is published to WordPress — once a site is live,
edits go through support rather than self-service, by design.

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
- **Hosting target:** the senneweb.online preview proxy (WordPress via REST
  API) stays up for a while after payment; the real deliverable is the
  client's own purchased domain, hosted for real as an addon website on our
  Hostinger Premium plan (same plan senneweb.online itself lives on) — see
  `agent/hostinger.py`'s `publish_site_to_hosting()`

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
| `/save-edits` | POST | Merges the in-preview editor's edited texts into the thread's `content` and rebuilds the preview |
| `/create-checkout` | POST | Starts a Stripe Checkout Session (site + domain one-time, hosting fee recurring with a 30-day trial) |
| `/webhooks/stripe` | POST | The only trigger for a real publish: on `checkout.session.completed`, buys the domain for real and hosts the site on our Hostinger plan |
| `/checkout-status` | GET | Polled by the frontend after the Stripe redirect to pick up the resulting `published_url` |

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
- [x] Domain made mandatory (no more "decide later"); real annual price
      (incl. VAT) shown for the exact domain or for real available
      alternatives, with an explicit confirm step either way
- [x] Recurring billing for real: Stripe Checkout now `mode="subscription"`,
      mixing one-time items (site + domain, charged today) with a recurring
      hosting-fee item on a 30-day trial (first recurring charge 30 days
      out) — see `agent/payments.py`
- [x] Live + test Stripe keys side by side (`STRIPE_TEST_MODE` picks the
      pair) — no more re-typing keys to go back to testing
- [x] In-preview inline editor's edits are persisted: `POST /save-edits`
      merges them into the thread's `content` and rebuilds the preview, so
      a later `/publish` or Stripe webhook already carries them
- [x] Real domain purchase + real hosting: on a confirmed Stripe payment,
      the webhook buys the domain for real (`HOSTINGER_DRY_RUN=false`) and
      attaches it as an addon website on our own Hostinger Premium plan
      (same account senneweb.online lives on, up to 100 sites), uploads the
      generated page as its `index.html`, and issues its TLS cert — see
      `agent/hostinger.py`'s `publish_site_to_hosting()`
- [ ] 🔴 **Blocked, not a code issue:** the live Stripe account currently has
      `charges_enabled: False` (confirmed via `stripe.Account.retrieve()`) —
      no payment method, including card, is active yet in live mode, so a
      real checkout session can't be created at all. Needs the account's
      pending verification resolved in the Stripe Dashboard before a real
      end-to-end (payment → domain purchase → hosting) test can run.
- [ ] Optional Instagram/Facebook fields in the client's own contact info
- [ ] **A real LangChain `Tool` via LangGraph's `ToolNode`** for the next
      step: payments. First place the LLM itself picks an action instead of
      the graph deciding deterministically.
- [ ] Same ephemeral-disk self-heal already done for `/previews` still needs
      doing for `/logos` and `/photos`.
