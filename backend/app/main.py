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
"""
import os
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel

from app.agent import logo as L
from app.agent import photos as PH
from app.agent import preview as P
from app.agent import wp
from app.agent.graph import build_graph
from app.agent.preview import PREVIEW_DIR

graph = build_graph()

# Render sets RENDER_EXTERNAL_URL automatically for a web service; local dev
# has neither, so it falls back to the FastAPI dev server's own address. Used
# to build an absolute URL for an uploaded logo (the HTML preview it's
# embedded in is served from a different origin — WordPress's proxy).
BACKEND_PUBLIC_URL = (
    os.environ.get("BACKEND_PUBLIC_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "http://localhost:8000"
).rstrip("/")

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
app.mount("/previews", StaticFiles(directory=str(PREVIEW_DIR)), name="previews")

L.LOGO_DIR.mkdir(exist_ok=True)
app.mount("/logos", StaticFiles(directory=str(L.LOGO_DIR)), name="logos")

PH.PHOTOS_DIR.mkdir(exist_ok=True)
app.mount("/photos", StaticFiles(directory=str(PH.PHOTOS_DIR)), name="photos")


class ChatIn(BaseModel):
    thread_id: str | None = None
    message: str = ""
    market: str | None = None  # "pt" or "br"; only read on the first call of a thread


class ChatOut(BaseModel):
    thread_id: str
    reply: str
    done: bool
    preview_url: str | None = None
    field: str | None = None  # the brief field this turn's question is about
    editing: bool = False     # mid a post-preview edit exchange (see graph.py)


class PublishIn(BaseModel):
    thread_id: str


class PublishOut(BaseModel):
    url: str


class LogoOut(BaseModel):
    colors: list[str]
    logo_url: str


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

    return ChatOut(
        thread_id=thread_id,
        reply=reply,
        done=bool(preview_path),
        preview_url=preview_url,
        field=state.get("pending_field"),
        editing=bool(state.get("edit_target") or state.get("edit_awaiting_menu")),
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
        path = P.build(brief, snapshot["template"], snapshot["content"], market)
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


@app.post("/publish", response_model=PublishOut)
def publish(body: PublishIn):
    """Publish this thread's generated preview to WordPress as a public page."""
    config = {"configurable": {"thread_id": body.thread_id}}
    snapshot = graph.get_state(config).values
    path = snapshot.get("preview_path")
    brief = snapshot.get("brief")
    if not path:
        raise HTTPException(400, "Esta conversa ainda não tem uma pré-visualização pronta.")

    title = brief["name"]
    slug = f"preview-{Path(path).stem}"
    try:
        url = wp.publish_preview_file(title, path, slug)
    except Exception as exc:  # noqa: BLE001 — surface as a clean 502 to the client
        raise HTTPException(502, f"Falha ao publicar no WordPress: {exc}") from exc

    return PublishOut(url=url)
