"""Quick terminal test: chat with the interviewer agent (via Ollama, free).
Run:  uv run python chat_cli.py      (type 'sair' to quit)

Thanks to the checkpointer, we only send the NEW message each turn; the graph
keeps the history and the brief itself (per thread_id).
"""
from langchain_core.messages import HumanMessage

from app.agent.graph import build_graph
from app.config import settings

graph = build_graph()
config = {"configurable": {"thread_id": "cli-session"}}

print(f"[senneweb-ai] provider in use: {settings.llm_provider}\n")


def show(state: dict) -> None:
    print("\nAgente:", state["messages"][-1].content)
    brief = state.get("brief")
    if brief is not None:
        print("  · brief:", brief)
    content = state.get("content")
    if content:
        import json
        print("  · content:\n", json.dumps(content, ensure_ascii=False, indent=2))
    print()


# First move: let the agent open the conversation.
state = graph.invoke({"messages": [HumanMessage(content="Olá, quero um site.")]}, config)
show(state)

while True:
    user_text = input("Tu: ").strip()
    if user_text.lower() in {"sair", "exit", "quit"}:
        break
    state = graph.invoke({"messages": [HumanMessage(content=user_text)]}, config)
    show(state)
