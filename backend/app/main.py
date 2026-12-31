"""FastAPI entry point: exposes the LangGraph interview agent over HTTP.

This is the service that goes to Render. It wraps the existing graph/preview/wp
modules with no changes to their logic — just an HTTP boundary.

Routes:
  GET  /health            — liveness check (Render pings this).
  POST /chat               — one turn of the interview. Pass thread_id=null to
                              start a new conversation; keep reusing the same
                              thread_id for the rest of that client's session.
  GET  /previews/{file}    — the generated preview HTML, served statically so
                              the frontend can show it in an <iframe> before
                              the client approves publishing.
  POST /publish             — push the generated preview to WordPress as a
                              public page (the "site preview" the client can
                              open and approve).
  POST /upload-logo         — client's own logo, when the interview reaches
                              the "logo" field (has_content=True): validates
                              it, extracts its brand colors into the brief and
                              serves it back for the preview to embed.
  POST /upload-photos       — up to 3 of the client's own photos, when the
                              interview reaches the "photos" field
                              (has_photos=True); any slot left empty is
                              filled with a stock photo by preview.py. Also
                              doubles as the post-preview "Fotos" edit: if a
                              preview already exists, it rebuilds it right
                              away instead of waiting for a /chat turn.
  POST /create-checkout     — starts a Stripe Checkout (PT/EU only so far)
                              for the one-time site-build fee; returns the
                              hosted checkout_url to redirect the client to.
  POST /webhooks/stripe     — Stripe's own callback once a Checkout Session
                              completes; this is what actually calls /publish
                              internally (never the frontend's redirect).
  GET  /checkout-status     — poll target after returning from Checkout, to
                              pick up the published_url once the webhook
                              above has run (it's asynchronous).
"""
import copy
import os
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel
import stripe

from app.config import BACKEND_PUBLIC_URL, settings
from app.agent import hostinger as H
from app.agent import logo as L
from app.agent import payments as PAY
from app.agent import photos as PH
from app.agent import preview as P
from app.agent import render_api as RA
from app.agent import wp
from app.agent.graph import build_graph
from app.agent.preview import PREVIEW_DIR

graph = build_graph()

# Where Stripe Checkout sends the client back after paying (or cancelling).
FRONTEND_PUBLIC_URL = (os.environ.get("FRONTEND_PUBLIC_URL") or "https://app.senneweb.online").rstrip("/")

app = FastAPI(title="senneweb-ai backend", version="0.1.0")

# Origins allowed to call this API: the WP site, local dev, and any Vercel
# deployment of the frontend (production + preview URLs all match this).
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://senneweb.online",
        "https://www.senneweb.online",
        "https://app.senneweb.online",
        "http://localhost:3000",
    ],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_methods=["*"],
    allow_headers=["*"],
)

PREVIEW_DIR.mkdir(exist_ok=True)

# The backend's own hostname (no scheme) — what a client's purchased domain's
# DNS gets pointed at (see hostinger.point_domain_to_backend), and what
# serve_client_domain below must recognize as "this is us, not a client
# domain" so our own traffic never gets mistaken for a client site.
_BACKEND_HOST = BACKEND_PUBLIC_URL.split("://", 1)[-1].split("/", 1)[0]
_OWN_HOSTS = {_BACKEND_HOST, "senneweb.online", "www.senneweb.online", "app.senneweb.online", "localhost"}


def _find_published_site_by_domain(domain: str) -> Path | None:
    """Scan threads for the one whose brief.domain matches and is published,
    then return its PUBLISHED_DIR file — rebuilding it if the file isn't on
    disk (Render's disk is wiped on every deploy)."""
    seen: set[str] = set()
    for item in graph.checkpointer.list(None, limit=1000):
        tid = item.config["configurable"]["thread_id"]
        if tid in seen:
            continue
        seen.add(tid)
        vals = item.checkpoint.get("channel_values", {})
        brief = vals.get("brief") or {}
        if brief.get("domain") != domain or not vals.get("published_url"):
            continue
        if not vals.get("template") or not vals.get("content"):
            continue
        path = P.PUBLISHED_DIR / f"{Path(vals['preview_path']).stem}.html" if vals.get("preview_path") else None
        if path and path.exists():
            return path
        return P.build_published(brief, vals["template"], vals["content"], vals.get("market", "pt"))
    return None


@app.middleware("http")
async def serve_client_domain(request: Request, call_next):
    """If this request's Host header is a client's own purchased domain
    (not senneweb.online/this backend itself), serve that client's published
    site directly — this is "the domain has the site", not just the
    senneweb.online preview proxy. Everything else (our own API routes,
    requests to this backend's own hostname) goes through normal routing."""
    host = (request.headers.get("host") or "").split(":")[0].lower()
    bare = host[4:] if host.startswith("www.") else host
    if bare and bare not in _OWN_HOSTS:
        path = _find_published_site_by_domain(bare)
        if path:
            return FileResponse(path, media_type="text/html")
    return await call_next(request)


@app.get("/previews/{filename}")
def get_preview(filename: str):
    """Serves the generated preview HTML. Render's disk is ephemeral — wiped
    on every deploy — so a file generated before our latest push can be gone
    even though nothing is actually wrong with that conversation. Since the
    same brief/template/content that produced it are still in Postgres, self-
    heal: scan recent threads for the one whose slug matches and rebuild,
    instead of a dead link for the client."""
    path = PREVIEW_DIR / filename
    if path.exists():
        return FileResponse(path, media_type="text/html")

    stem = Path(filename).stem
    seen_threads: set[str] = set()
    for item in graph.checkpointer.list(None, limit=1000):
        tid = item.config["configurable"]["thread_id"]
        if tid in seen_threads:
            continue
        seen_threads.add(tid)
        vals = item.checkpoint.get("channel_values", {})
        pp = vals.get("preview_path")
        if pp and Path(pp).stem == stem and vals.get("brief") and vals.get("template") and vals.get("content"):
            rebuilt = P.build(
                vals["brief"], vals["template"], vals["content"], vals.get("market", "pt"),
                thread_id=tid, api_base=BACKEND_PUBLIC_URL,
            )
            return FileResponse(rebuilt, media_type="text/html")

    raise HTTPException(404, "Esta pré-visualização já não está disponível.")

L.LOGO_DIR.mkdir(exist_ok=True)
app.mount("/logos", StaticFiles(directory=str(L.LOGO_DIR)), name="logos")

PH.PHOTOS_DIR.mkdir(exist_ok=True)
app.mount("/photos", StaticFiles(directory=str(PH.PHOTOS_DIR)), name="photos")


class ChatIn(BaseModel):
    thread_id: str | None = None
    message: str = ""
    market: str | None = None  # "pt" or "br"; only read on the first call of a thread


class BriefSummary(BaseModel):
    """Structured brief, sent once done=True — the confirmation popup (and
    any other UI) reads these instead of scraping the reply's own text."""
    name: str
    business_type: str
    domain: str | None = None
    domain_price: str | None = None  # e.g. "17,99€/ano (estimado, IVA incluído)"
    site_price: str  # e.g. "59,90€"
    total_price: str  # site + domain (what's charged on the first invoice, today)
    monthly_price: str  # e.g. "8,90€/mês" — recurring, starts billing from today
    colors: list[str] = []
    pages: list[str] = []


class ChatOut(BaseModel):
    thread_id: str
    reply: str
    done: bool
    preview_url: str | None = None
    field: str | None = None  # the brief field this turn's question is about
    options: list[str] = []   # this turn's clickable choices, if any (reply's own numbered list is just text)
    editing: bool = False     # mid a post-preview edit exchange (see graph.py)
    summary: BriefSummary | None = None  # set once done=True


class PublishIn(BaseModel):
    thread_id: str


class PublishOut(BaseModel):
    url: str


class CheckoutIn(BaseModel):
    thread_id: str


class CheckoutOut(BaseModel):
    checkout_url: str


class CheckoutStatusOut(BaseModel):
    published_url: str | None = None


class LogoOut(BaseModel):
    colors: list[str]
    logo_url: str


class SaveEditsIn(BaseModel):
    thread_id: str
    # {"<page>.title": "...", "<page>.sections.0.heading": "...", ...} —
    # exactly the data-sw-key -> text pairs the preview's inline editor
    # collects; see agent/preview.py's INLINE_EDITOR_TEMPLATE.
    edits: dict[str, str]


class SaveEditsOut(BaseModel):
    preview_url: str


class PhotosOut(BaseModel):
    photo_urls: list[str]


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatOut)
def chat(body: ChatIn):
    """Advance the interview by one turn and return the agent's reply.

    First call: send thread_id=null (and message can be empty) to get the
    agent's opening question. Every following call must reuse the same
    thread_id so the LangGraph checkpointer keeps the brief for that client.
    """
    thread_id = body.thread_id or str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    is_new = not graph.get_state(config).values
    text = body.message.strip() or ("Olá, quero um site." if is_new else "")
    if not text:
        raise HTTPException(400, "message não pode estar vazia depois da primeira chamada.")

    invoke_input = {"messages": [HumanMessage(content=text)]}
    if is_new:
        invoke_input["market"] = body.market if body.market in ("pt", "br") else "pt"
    state = graph.invoke(invoke_input, config)

    reply = state["messages"][-1].content
    preview_path = state.get("preview_path")
    # A client-facing URL on the main domain, not the Render backend's own
    # hostname — wp-content/mu-plugins/senneweb-preview-proxy.php on the
    # WordPress server fetches /previews/{stem}.html from this backend and
    # serves it back under senneweb.online so the link looks like our own site.
    preview_url = f"https://senneweb.online/preview-{Path(preview_path).stem}" if preview_path else None
    brief = state.get("brief") or {}
    domain = brief.get("domain") or None
    summary = None
    if preview_path:
        is_br = state.get("market") == "br"
        if is_br:
            # BR is site-only for now — no reliable BRL domain price yet (see payments.py).
            site_cents = PAY.br_setup_total_cents()
            summary = BriefSummary(
                name=brief.get("name") or "",
                business_type=brief.get("business_type") or "",
                domain=domain,
                domain_price=None,
                site_price=PAY.format_brl_cents(site_cents),
                total_price=PAY.format_brl_cents(site_cents),
                monthly_price=PAY.format_brl_cents(PAY.br_hosting_monthly_cents()) + "/mês",
                colors=brief.get("colors") or [],
                pages=brief.get("pages") or [],
            )
        else:
            site_cents = PAY.pt_setup_total_cents()
            domain_cents = H.domain_annual_price_cents(domain.split(".", 1)[1]) if domain else None
            summary = BriefSummary(
                name=brief.get("name") or "",
                business_type=brief.get("business_type") or "",
                domain=domain,
                domain_price=H.domain_annual_price_text(domain) if domain else None,
                site_price=PAY.format_eur_cents(site_cents),
                total_price=PAY.format_eur_cents(site_cents + (domain_cents or 0)),
                monthly_price=PAY.format_eur_cents(PAY.pt_hosting_monthly_cents()) + "/mês",
                colors=brief.get("colors") or [],
                pages=brief.get("pages") or [],
            )

    return ChatOut(
        thread_id=thread_id,
        reply=reply,
        done=bool(preview_path),
        preview_url=preview_url,
        field=state.get("pending_field"),
        options=state.get("pending_options") or [],
        editing=bool(state.get("edit_target") or state.get("edit_awaiting_menu")),
        summary=summary,
    )


@app.post("/upload-logo", response_model=LogoOut)
async def upload_logo(thread_id: str = Form(...), file: UploadFile = File(...)):
    """Called when the interview is waiting on the "logo" field (field=="logo"
    in /chat's response). Validates the image, extracts its brand colors
    straight into the brief, and writes brief["logo_url"] so preview.py can
    render the real logo instead of the auto-generated niche mark.

    This sets state directly (not via graph.invoke) because an upload isn't a
    chat message: it clears pending_field itself, so the next ordinary /chat
    call just continues the interview from wherever is_complete() picks up.
    """
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = graph.get_state(config).values
    if not snapshot:
        raise HTTPException(400, "Conversa inválida ou expirada. Recarregue a página.")

    data = await file.read()
    ok, message = L.validate(data, file.filename or "")
    if not ok:
        raise HTTPException(400, message)

    path = L.save(thread_id, data, file.filename or "")
    colors = L.extract_colors(path)
    logo_url = f"{BACKEND_PUBLIC_URL}/logos/{path.name}"

    brief = dict(snapshot["brief"])
    brief["colors"] = colors
    brief["logo_path"] = str(path)
    brief["logo_url"] = logo_url
    graph.update_state(config, {"brief": brief, "pending_field": None, "pending_options": []})

    return LogoOut(colors=colors, logo_url=logo_url)


@app.post("/upload-photos", response_model=PhotosOut)
async def upload_photos(thread_id: str = Form(...), files: list[UploadFile] = File(...)):
    """Called when the interview is waiting on the "photos" field
    (field=="photos" in /chat's response, has_photos=True). Validates each
    image (1-3 of them) and writes brief["photo_urls"]; preview.py fills any
    remaining slot (up to 3) with a stock photo — see _template_photos.

    Same direct-state-update pattern as /upload-logo: this isn't a chat
    message, so it clears pending_field itself. If a preview already exists
    (the client got here via the post-preview "Fotos" edit, not the first
    interview), it also rebuilds the preview and closes the edit right here
    — same effect as graph.apply_edit, done directly since there's no chat
    message to route through the graph.
    """
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = graph.get_state(config).values
    if not snapshot:
        raise HTTPException(400, "Conversa inválida ou expirada. Recarregue a página.")
    if not files:
        raise HTTPException(400, "Envie pelo menos uma foto.")
    if len(files) > PH.MAX_PHOTOS:
        raise HTTPException(400, f"Envie no máximo {PH.MAX_PHOTOS} fotos.")

    urls: list[str] = []
    for i, file in enumerate(files):
        data = await file.read()
        ok, message = PH.validate(data, file.filename or "")
        if not ok:
            raise HTTPException(400, message)
        path = PH.save(thread_id, i, data, file.filename or "")
        urls.append(f"{BACKEND_PUBLIC_URL}/photos/{path.name}")

    brief = dict(snapshot["brief"])
    brief["photo_urls"] = urls

    if snapshot.get("preview_path"):  # mid post-preview edit: rebuild now, close the edit
        market = snapshot.get("market", "pt")
        path = P.build(
            brief, snapshot["template"], snapshot["content"], market,
            thread_id=thread_id, api_base=BACKEND_PUBLIC_URL,
        )
        summary = (
            "Pronto, atualizei suas fotos! 🔁\n🔗 Sua pré-visualização está atualizada aqui embaixo 👇"
            if market == "br"
            else "Feito, atualizei as tuas fotos! 🔁\n🔗 A tua pré-visualização está atualizada aqui em baixo 👇"
        )
        graph.update_state(config, {
            "brief": brief, "preview_path": str(path), "messages": [AIMessage(content=summary)],
            "edit_target": None, "edit_awaiting_menu": False, "edit_feedback": None,
            "pending_field": None, "pending_options": [],
        })
    else:
        graph.update_state(config, {"brief": brief, "pending_field": None, "pending_options": []})

    return PhotosOut(photo_urls=urls)


def _apply_content_edit(content: dict, key: str, value: str) -> None:
    """Merge one data-sw-key -> text pair into `content` (mutates it) —
    keys are exactly "<page>.title" / "<page>.subtitle" / "<page>.cta" /
    "<page>.sections.<i>.heading" / "<page>.sections.<i>.body", as tagged in
    agent/preview.py's render_html. Silently ignored if the page/index no
    longer exists (content was regenerated since the editor page loaded)."""
    page, _, rest = key.partition(".")
    page_content = content.get(page)
    if not page_content:
        return
    if rest in ("title", "subtitle", "cta"):
        page_content[rest] = value
        return
    parts = rest.split(".")
    if len(parts) == 3 and parts[0] == "sections" and parts[2] in ("heading", "body"):
        try:
            idx = int(parts[1])
            page_content["sections"][idx][parts[2]] = value
        except (ValueError, IndexError):
            pass


@app.post("/save-edits", response_model=SaveEditsOut)
def save_edits(body: SaveEditsIn):
    """Persist the preview's inline-editor changes into the thread's actual
    content, then rebuild the preview file — so whenever /publish or the
    Stripe webhook runs next, the published site already carries them."""
    config = {"configurable": {"thread_id": body.thread_id}}
    snapshot = graph.get_state(config).values
    if not snapshot or not snapshot.get("preview_path"):
        raise HTTPException(400, "Esta conversa ainda não tem uma pré-visualização pronta.")

    content = copy.deepcopy(snapshot["content"])
    for key, value in body.edits.items():
        _apply_content_edit(content, key, value)

    market = snapshot.get("market", "pt")
    path = P.build(
        snapshot["brief"], snapshot["template"], content, market,
        thread_id=body.thread_id, api_base=BACKEND_PUBLIC_URL,
    )
    graph.update_state(config, {"content": content, "preview_path": str(path)})
    preview_url = f"https://senneweb.online/preview-{path.stem}"
    return SaveEditsOut(preview_url=preview_url)


def _ensure_preview_file(snapshot: dict) -> Path:
    """Render's disk is wiped on every deploy, but `preview_path` only ever
    points at a filename derived from state that's ALSO still in Postgres
    (brief/template/content) — so if the file's gone, just rebuild it from
    that instead of trusting the path blindly. Cheap (no LLM call) and
    idempotent, so always doing it here costs nothing when the file is fine."""
    path = Path(snapshot["preview_path"])
    if not path.exists():
        path = P.build(snapshot["brief"], snapshot["template"], snapshot["content"], snapshot.get("market", "pt"))
    return path


@app.post("/publish", response_model=PublishOut)
def publish(body: PublishIn):
    """Publish this thread's generated preview to WordPress as a public page."""
    config = {"configurable": {"thread_id": body.thread_id}}
    snapshot = graph.get_state(config).values
    brief = snapshot.get("brief")
    if not snapshot.get("preview_path") or not brief:
        raise HTTPException(400, "Esta conversa ainda não tem uma pré-visualização pronta.")
    path = _ensure_preview_file(snapshot)

    title = brief["name"]
    slug = f"preview-{Path(path).stem}"
    try:
        url = wp.publish_preview_file(title, path, slug)
    except Exception as exc:  # noqa: BLE001 — surface as a clean 502 to the client
        raise HTTPException(502, f"Falha ao publicar no WordPress: {exc}") from exc

    return PublishOut(url=url)


@app.get("/checkout-status", response_model=CheckoutStatusOut)
def checkout_status(thread_id: str):
    """Poll target for the frontend after returning from Stripe Checkout:
    the webhook publishes asynchronously, so the redirect back from Stripe
    (?paid=1) doesn't itself carry the published URL yet."""
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = graph.get_state(config).values
    return CheckoutStatusOut(published_url=snapshot.get("published_url") if snapshot else None)


@app.post("/create-checkout", response_model=CheckoutOut)
def create_checkout(body: CheckoutIn):
    """Start a Stripe Checkout for the one-time site-build fee — PT bundles
    the chosen domain's 1st-year registration in (see payments.py); BR is
    site-only for now (no reliable BRL domain price yet). The client pays
    here BEFORE the real /publish happens; a successful payment is what
    actually triggers publishing, via the /webhooks/stripe handler below."""
    try:
        config = {"configurable": {"thread_id": body.thread_id}}
        snapshot = graph.get_state(config).values
        brief = snapshot.get("brief")
        if not snapshot.get("preview_path") or not brief:
            raise HTTPException(400, "Esta conversa ainda não tem uma pré-visualização pronta.")

        success_url = f"{FRONTEND_PUBLIC_URL}/chat?paid=1"
        cancel_url = f"{FRONTEND_PUBLIC_URL}/chat?paid=0"
        if snapshot.get("market") == "br":
            checkout_url = PAY.create_setup_checkout_br(
                thread_id=body.thread_id, business_name=brief["name"],
                success_url=success_url, cancel_url=cancel_url,
            )
        else:
            domain = brief.get("domain") or None
            checkout_url = PAY.create_setup_checkout(
                thread_id=body.thread_id,
                business_name=brief["name"],
                success_url=success_url,
                cancel_url=cancel_url,
                domain=domain,
                domain_price_cents=H.domain_annual_price_cents(domain.split(".", 1)[1]) if domain else None,
            )
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 — surface as a clean 502 to the client, never a bare 500
        raise HTTPException(502, f"Falha ao criar o checkout: {exc}") from exc

    return CheckoutOut(checkout_url=checkout_url)


@app.post("/webhooks/stripe")
async def stripe_webhook(request: Request):
    """Stripe calls this once a Checkout Session actually completes. This is
    the ONLY place that should trigger a real /publish for a paid site —
    never trust the frontend's own success_url redirect for that, since a
    client can land on it without having actually paid (closed tab, network
    blip) or load it more than once."""
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature", "")
    try:
        event = PAY.verify_webhook(payload, sig_header)
    except (stripe.SignatureVerificationError, ValueError) as exc:
        raise HTTPException(400, f"Webhook inválido: {exc}") from exc
    except RuntimeError as exc:  # STRIPE_WEBHOOK_SECRET missing — our config, not Stripe's fault
        raise HTTPException(503, str(exc)) from exc

    if event["type"] != "checkout.session.completed":
        return {"ok": True}  # not interesting to us — ack anyway so Stripe stops retrying

    session = event["data"]["object"].to_dict()  # a StripeObject, not a plain dict — .get() needs to_dict() first
    thread_id = session.get("client_reference_id") or (session.get("metadata") or {}).get("thread_id")
    if not thread_id:
        return {"ok": True}

    config = {"configurable": {"thread_id": thread_id}}
    snapshot = graph.get_state(config).values
    if not snapshot:
        return {"ok": True}  # unknown thread — nothing to publish
    if snapshot.get("published_url"):
        return {"ok": True}  # already published — Stripe can deliver this event more than once

    brief = snapshot.get("brief")
    if not snapshot.get("preview_path") or not brief:
        return {"ok": True}  # shouldn't happen (checkout requires a ready preview), but don't crash the webhook
    path = _ensure_preview_file(snapshot)

    title = brief["name"]
    slug = f"preview-{Path(path).stem}"
    url = wp.publish_preview_file(title, path, slug)
    # Also render the no-editor version served directly by this backend when
    # a request's Host header is the client's own domain — see
    # serve_client_domain below. Independent of the WordPress proxy above.
    P.build_published(brief, snapshot["template"], snapshot["content"], snapshot.get("market", "pt"))
    graph.update_state(config, {"published_url": url, "stripe_subscription_id": session.get("subscription")})

    # Domain was charged together with the site (PT only, see payments.py —
    # BR's checkout doesn't bill for it yet) — register it now that payment
    # is confirmed. Wrapped so a Hostinger hiccup never undoes the publish
    # the client already paid for; still DRY_RUN-gated (no sandbox there,
    # real money) until that's deliberately switched off.
    domain = brief.get("domain") or None
    if domain and snapshot.get("market") != "br":
        try:
            tld = domain.split(".", 1)[1]
            item_id = H.domain_item_id(tld)
            if item_id:
                purchase = H.purchase_domain(domain, item_id)
                # Only a real (non-dry-run) purchase means we actually own a
                # zone to edit — in dry-run there's nothing to point DNS at.
                if not purchase.get("dry_run"):
                    H.point_domain_to_backend(domain, _BACKEND_HOST)
                    if settings.render_api_key:  # optional: works without it, just no auto-TLS
                        RA.register_client_domain(domain)
        except Exception:  # noqa: BLE001 — never fail the webhook over this
            pass
    return {"ok": True}
