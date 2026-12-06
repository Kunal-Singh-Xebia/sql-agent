from typing import Literal

from app.config import MAX_FAILED_QUERIES
from .state import AgentState


def route_after_agent(state: AgentState) -> Literal["tools", "finalize"]:
    return "tools" if state["messages"][-1].tool_calls else "finalize"


def route_after_tools(state: AgentState) -> Literal["agent", "failure_report"]:
    return (
        "failure_report"
        if state["failed_queries"] >= MAX_FAILED_QUERIES
        else "agent"
    )
