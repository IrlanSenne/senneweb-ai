"""LangGraph: deterministic interviewer that fills a structured brief.

Flow (one turn per invoke):
    START -> capture -> (complete?) --yes--> choose_template -> generate_content -> build_preview -> END
                              \-----no------> ask -> END

- capture:           map the client's last reply into the brief field we asked about.
- ask:               ask about the NEXT missing field (fixed PT-PT text + options).
- choose_template:   fires when the brief is complete — picks the Elementor kit
                     (deterministic, silent).
- generate_content:  LLM writes each page from the brief (silent).
- build_preview:     renders the HTML preview and sends the summary + link.

The CODE owns the flow and the capture; no LLM is used here on purpose (see
questions.py). State persists across invokes via the checkpointer.
"""
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import START, END, StateGraph
from langgraph.graph.message import add_messages

from app.agent import content as C
from app.agent import preview as P
from app.agent import questions as Q
from app.agent import templates as T
from app.agent.brief import empty_brief, first_missing, is_complete
from app.config import settings


class InterviewState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    brief: dict
    pending_field: str | None   # the field the last question was about
    pending_options: list[str]  # its options, so capture can map a number
    template: dict | None       # the Elementor kit chosen once the brief is done
    content: dict | None        # LLM-written content, keyed by page name
    preview_path: str | None    # path to the rendered HTML preview


def _last_human(messages: list[AnyMessage]) -> str:
    for msg in reversed(messages):
        if isinstance(msg, HumanMessage):
            return str(msg.content)
    return ""


def capture(state: InterviewState) -> dict:
    brief = dict(state.get("brief") or empty_brief())
    field = state.get("pending_field")
    if field:  # nothing to capture on the very first turn
        brief[field] = Q.capture_answer(field, _last_human(state["messages"]), state.get("pending_options") or [])
    return {"brief": brief, "pending_field": None, "pending_options": []}


def ask(state: InterviewState) -> dict:
    field = first_missing(state["brief"])
    spec = Q.QUESTIONS[field]
    lines = [spec["intro"]]
    for i, option in enumerate(spec["options"], 1):
        lines.append(f"{i}) {option}")
    hint = spec["free_hint"]
    if field == "services":  # tailor the examples to the business niche
        niche = T.choose_kit(state["brief"].get("business_type") or "")["niche"]
        hint = Q.SERVICE_EXAMPLES.get(niche, hint)
    if hint:
        lines.append(f"({hint})")
    return {
        "messages": [AIMessage(content="\n".join(lines))],
        "pending_field": field,
        "pending_options": spec["options"],
    }


def choose_template(state: InterviewState) -> dict:
    # Deterministic and silent: just record the kit. The summary is sent by
    # generate_content, so the client sees one clean message.
    kit = T.choose_kit(state["brief"]["business_type"])
    return {"template": kit}


def generate_content(state: InterviewState) -> dict:
    # Silent, and guarded: do not re-run the (paid, in prod) LLM on every message.
    if state.get("content"):
        return {}
    b, kit = state["brief"], state["template"]
    content = {page: C.write_page(b, kit, page) for page in b["pages"]}
    return {"content": content}


def build_preview(state: InterviewState) -> dict:
    # Guard: build once; later turns just keep showing the same link.
    if state.get("preview_path"):
        return {}
    b, kit, content = state["brief"], state["template"], state["content"]
    path = P.build(b, kit, content)

    summary = (
        "Perfeito, tenho tudo o que preciso! ✅\n"
        f"• Negócio: {b['business_type']}\n"
        f"• Nome: {b['name']}\n"
        f"• Serviços: {', '.join(b['services'])}\n"
        f"• Cores: {', '.join(b['colors'])}\n"
        f"• Páginas: {', '.join(b['pages'])}\n"
        f"🎨 Modelo: *{kit['name']}*\n"
        f"✍️ Conteúdo criado para {len(content)} páginas.\n"
        f"🔗 A tua pré-visualização está pronta aqui em baixo 👇"
    )
    return {"preview_path": str(path), "messages": [AIMessage(content=summary)]}


def route(state: InterviewState) -> str:
    """Conditional edge: the brief decides whether we advance or keep asking."""
    return "choose_template" if is_complete(state["brief"]) else "ask"


def build_graph():
    g = StateGraph(InterviewState)
    g.add_node("capture", capture)
    g.add_node("ask", ask)
    g.add_node("choose_template", choose_template)
    g.add_node("generate_content", generate_content)
    g.add_node("build_preview", build_preview)

    g.add_edge(START, "capture")
    g.add_conditional_edges("capture", route, {"ask": "ask", "choose_template": "choose_template"})
    g.add_edge("ask", END)
    g.add_edge("choose_template", "generate_content")
    g.add_edge("generate_content", "build_preview")
    g.add_edge("build_preview", END)

    # Checkpointer keeps state (messages + brief) between invokes per thread_id.
    return g.compile(checkpointer=_make_checkpointer())


def _make_checkpointer():
    """Postgres in production (survives a Render free-tier idle spin-down or a
    redeploy); plain in-memory for local dev when there's no DATABASE_URL."""
    if not settings.database_url:
        return MemorySaver()

    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool
    from langgraph.checkpoint.postgres import PostgresSaver

    pool = ConnectionPool(
        conninfo=settings.database_url,
        max_size=5,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )
    saver = PostgresSaver(pool)
    saver.setup()  # idempotent: creates/migrates the checkpoint tables if needed
    return saver
