import os
from typing import Any

from langchain_groq import ChatGroq
from langgraph.graph import END, START, StateGraph

from app.config import MODEL
from app.database.readonly_db import ReadOnlyDB
from app.graph.state import AgentState
from app.tools.sql_tools import build_tools
from .nodes import build_nodes
from .routes import route_after_agent, route_after_tools


def build_graph(db: ReadOnlyDB, llm: Any | None = None):
    tools = build_tools(db)

    if llm is None:
        api_key = os.environ.get("GROQ_API_KEY")
        legacy_key = os.environ.get("ANTHROPIC_API_KEY", "")
        if not api_key and legacy_key.startswith("gsk_"):
            api_key = legacy_key
        if not api_key:
            raise RuntimeError(
                "Missing Groq API key. Set GROQ_API_KEY in your .env file."
            )

        llm = ChatGroq(
            model=MODEL,
            api_key=api_key,
            temperature=0,
            max_tokens=1024,
        )

    nodes = build_nodes(llm.bind_tools(tools), tools)
    graph = StateGraph(AgentState)
    graph.add_node("agent", nodes["agent"])
    graph.add_node("tools", nodes["tools"])
    graph.add_node("finalize", nodes["finalize"])
    graph.add_node("failure_report", nodes["failure_report"])
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", route_after_agent)
    graph.add_conditional_edges("tools", route_after_tools)
    graph.add_edge("finalize", END)
    graph.add_edge("failure_report", END)
    return graph.compile()
