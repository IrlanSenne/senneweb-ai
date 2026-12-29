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
"""
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from langchain_core.messages import HumanMessage
from pydantic import BaseModel

from app.agent import wp
from app.agent.graph import build_graph
from app.agent.preview import PREVIEW_DIR

graph = build_graph()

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
