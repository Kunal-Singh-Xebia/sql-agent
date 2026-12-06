import json
from collections.abc import Callable
from typing import Any

from langchain_core.messages import AIMessage, SystemMessage, ToolMessage

from app.config import MAX_FAILED_QUERIES
from app.prompts import SYSTEM_PROMPT
from .state import AgentState
from app.utils.helpers import sql_footer, text_content


def build_nodes(
    model: Any,
    tools: list[Any],
) -> dict[str, Callable[[AgentState], dict[str, Any]]]:
    tools_by_name = {tool.name: tool for tool in tools}

    def agent_node(state: AgentState) -> dict[str, Any]:
        reply = model.invoke(
            [SystemMessage(SYSTEM_PROMPT), *state["messages"]]
        )
        return {"messages": [reply]}

    def tools_node(state: AgentState) -> dict[str, Any]:
        last: AIMessage = state["messages"][-1]
        out_messages: list[ToolMessage] = []
        schema_loaded = state["schema_loaded"]
        failed_queries = state["failed_queries"]
        executed_sql: list[str] = []
        errors: list[str] = []

        for call in last.tool_calls:
            name, args = call["name"], call["args"]
            if name == "run_sql" and not schema_loaded:
                content = json.dumps({
                    "ok": False,
                    "error": "Call get_schema before run_sql.",
                })
            elif name in tools_by_name:
                content = tools_by_name[name].invoke(args)
                result = json.loads(content)
                if name == "get_schema":
                    schema_loaded = True
                elif name == "run_sql":
                    executed_sql.append(str(args.get("query", "")))
                    if not result["ok"]:
                        failed_queries += 1
                        errors.append(result["error"])
            else:
                content = json.dumps({
                    "ok": False,
                    "error": f"Unknown tool {name}",
                })

            out_messages.append(
                ToolMessage(
                    content=content,
                    tool_call_id=call["id"],
                    name=name,
                )
            )

        return {
            "messages": out_messages,
            "schema_loaded": schema_loaded,
            "failed_queries": failed_queries,
            "executed_sql": executed_sql,
            "errors": errors,
        }

    def finalize_node(state: AgentState) -> dict[str, str]:
        answer = text_content(state["messages"][-1].content).strip()
        return {
            "final_answer": answer + sql_footer(state["executed_sql"]),
        }

    def failure_report_node(state: AgentState) -> dict[str, str]:
        details = "\n".join(f"- {error}" for error in state["errors"])
        message = (
            f"I could not answer this after {MAX_FAILED_QUERIES} failed queries.\n"
            f"Errors:\n{details}"
        )
        return {
            "final_answer": message + sql_footer(state["executed_sql"]),
        }

    return {
        "agent": agent_node,
        "tools": tools_node,
        "finalize": finalize_node,
        "failure_report": failure_report_node,
    }
