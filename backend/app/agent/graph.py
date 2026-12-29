"""LangGraph: deterministic interviewer that fills a structured brief.

Flow (one turn per invoke):
    START -> capture -> (complete?) --yes--> choose_template -> END
                              \-----no------> ask -> END

- capture:          map the client's last reply into the brief field we asked about.
- ask:              ask about the NEXT missing field (fixed PT-PT text + options).
- choose_template:  fires when the brief is complete — picks the Elementor kit
                    (deterministic) and announces it. Next phase: generate_content.

The CODE owns the flow and the capture; no LLM is used here on purpose (see
questions.py). State persists across invokes via the checkpointer.
"""
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import START, END, StateGraph
from langgraph.graph.message import add_messages

from app.agent import questions as Q
from app.agent import templates as T
from app.agent.brief import empty_brief, first_missing, is_complete


class InterviewState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    brief: dict
    pending_field: str | None   # the field the last question was about
    pending_options: list[str]  # its options, so capture can map a number
    template: dict | None       # the Elementor kit chosen once the brief is done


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
    if spec["free_hint"]:
        lines.append(f"({spec['free_hint']})")
    return {
        "messages": [AIMessage(content="\n".join(lines))],
        "pending_field": field,
        "pending_options": spec["options"],
    }


def choose_template(state: InterviewState) -> dict:
    b = state["brief"]
    kit = T.choose_kit(b["business_type"])
    text = (
        "Perfeito, tenho tudo o que preciso! ✅\n"
        f"• Negócio: {b['business_type']}\n"
        f"• Nome: {b['name']}\n"
        f"• Cores: {', '.join(b['colors'])}\n"
        f"• Páginas: {', '.join(b['pages'])}\n"
        f"• Conteúdo: {'o cliente fornece' if b['has_content'] else 'criamos nós'}\n"
        f"🎨 Modelo escolhido: *{kit['name']}*\n"
        "Vou preparar a pré-visualização. 🚀"
    )
    return {"messages": [AIMessage(content=text)], "template": kit}


def route(state: InterviewState) -> str:
    """Conditional edge: the brief decides whether we advance or keep asking."""
    return "choose_template" if is_complete(state["brief"]) else "ask"


def build_graph():
    g = StateGraph(InterviewState)
    g.add_node("capture", capture)
    g.add_node("ask", ask)
    g.add_node("choose_template", choose_template)

    g.add_edge(START, "capture")
    g.add_conditional_edges("capture", route, {"ask": "ask", "choose_template": "choose_template"})
    g.add_edge("ask", END)
    g.add_edge("choose_template", END)

    # Checkpointer keeps state (messages + brief) between invokes per thread_id.
    return g.compile(checkpointer=MemorySaver())
