import operator
from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    schema_loaded: bool
    failed_queries: int
    executed_sql: Annotated[list[str], operator.add]
    errors: Annotated[list[str], operator.add]
    final_answer: str
