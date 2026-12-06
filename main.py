import sys

from app.agent import ask


def run_cli() -> None:
    history: list[tuple[str, str]] = []
    print("SQL agent ready. Type a question, or 'exit' to quit.")

    while True:
        try:
            question = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return

        if question.lower() in {"exit", "quit"}:
            print("Goodbye.")
            return
        if not question:
            continue

        answer = ask(question, history=history)
        print(f"Agent: {answer}\n")
        history.extend((("user", question), ("assistant", answer)))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(ask(" ".join(sys.argv[1:])))
    else:
        run_cli()

# from __future__ import annotations  # modern type hints on older Python versions

# import json  # serialise query results into text the model can read
# import operator  # operator.add is used as a "append lists" reducer in the graph state
# import os  # read configuration from environment variables
# import sqlite3  # standard-library SQLite driver
# import sys  # read the question from the command line
# from typing import Annotated, Any, Literal, TypedDict  # typing helpers for graph state

# from langchain_groq import ChatGroq  # LangChain wrapper around Groq
# from langchain_core.messages import AIMessage, AnyMessage, SystemMessage, ToolMessage  # message types
# from langchain_core.tools import tool  # decorator that turns a function into a LangChain tool
# from langgraph.errors import GraphRecursionError  # raised if the graph exceeds its step limit
# from langgraph.graph import END, START, StateGraph  # graph building blocks
# from langgraph.graph.message import add_messages  # reducer that appends/merges chat messages
# from dotenv import load_dotenv

# load_dotenv()

# # ----------------------------------------------------------------------------
# # Configuration constants (one place to change behaviour)
# # ----------------------------------------------------------------------------
# DB_PATH = os.environ.get("SQL_AGENT_DB", "chinook.db")  # path to the SQLite file
# DEFAULT_MODEL = "openai/gpt-oss-20b"
# MODEL = os.environ.get("SQL_AGENT_MODEL", "").strip()  # model id
# if not MODEL or MODEL.lower().startswith("claude"):
#     MODEL = DEFAULT_MODEL
# MAX_ROWS = 50  # hard cap on rows returned per query
# MAX_FAILED_QUERIES = 3  # stop after this many SQL errors
# RECURSION_LIMIT = 25  # LangGraph step limit: a safety net against endless loops

# # System prompt = guidance for the model. It is NOT the security layer; the
# # database connection and graph edges below enforce the rules regardless.
# SYSTEM_PROMPT = """You are a data analyst answering questions about ONE SQLite database.
# Rules:
# - ALWAYS call get_schema first, before writing any SQL.
# - Only write read-only SELECT queries via run_sql.
# - If the question cannot be answered from the tables and columns in the schema,
#   say clearly that the data is not available in this database. Do not guess.
# - If the user asks to modify data (INSERT/UPDATE/DELETE/DROP...), explain that
#   this agent is read-only and do not retry it.
# - Keep the final answer short and based only on the query results."""


# # ----------------------------------------------------------------------------
# # Database layer (plain Python, no LangChain, easy to unit-test)
# # ----------------------------------------------------------------------------
# def _read_only_authorizer(action: int, *_args: Any) -> int:
#     """SQLite authorizer callback: approve only read-type operations.

#     SQLite calls this for every operation a statement wants to perform.
#     Returning SQLITE_DENY makes the statement fail before it executes.
#     """
#     allowed = {
#         sqlite3.SQLITE_SELECT,  # the SELECT statement itself
#         sqlite3.SQLITE_READ,  # reading a column
#         sqlite3.SQLITE_FUNCTION,  # functions such as COUNT(), SUM()
#         getattr(sqlite3, "SQLITE_RECURSIVE", 33),  # recursive CTEs (33 on older Pythons)
#     }
#     return sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY


# class ReadOnlyDB:
#     """Thin wrapper around a read-only SQLite connection."""

#     def __init__(self, db_path: str) -> None:
#         """Open the database read-only (enforced by SQLite, not by the prompt)."""
#         if not os.path.exists(db_path):  # mode=ro would give a vaguer error for a missing file
#             raise FileNotFoundError(f"Database file not found: {db_path}")
#         # "mode=ro" makes SQLite refuse every write; uri=True lets us pass that flag.
#         self.conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, check_same_thread=False)
#         self.conn.execute("PRAGMA query_only = ON")  # extra guard against any write
#         self.conn.set_authorizer(_read_only_authorizer)  # defence in depth

#     def schema(self) -> str:
#         """Return CREATE TABLE statements for all user tables (columns + types included)."""
#         rows = self.conn.execute(
#             "SELECT sql FROM sqlite_master "
#             "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' AND sql IS NOT NULL "
#             "ORDER BY name"
#         ).fetchall()
#         return "\n\n".join(r[0] for r in rows) or "The database has no tables."

#     def query(self, sql: str) -> dict[str, Any]:
#         """Run one query and return columns, at most MAX_ROWS rows, and a truncated flag.

#         Raises sqlite3.Error on syntax errors, unknown columns, denied writes, etc.
#         """
#         cursor = self.conn.execute(sql)  # sqlite3 rejects multi-statement strings itself
#         columns = [d[0] for d in (cursor.description or [])]  # column names
#         rows = cursor.fetchmany(MAX_ROWS + 1)  # one extra row tells us if we truncated
#         return {
#             "columns": columns,
#             "rows": [list(r) for r in rows[:MAX_ROWS]],  # enforce the 50-row cap
#             "truncated": len(rows) > MAX_ROWS,
#         }

#     def close(self) -> None:
#         """Release the database file."""
#         self.conn.close()


# # ----------------------------------------------------------------------------
# # LangChain tools (what the model can call)
# # ----------------------------------------------------------------------------
# def build_tools(db: ReadOnlyDB) -> list:
#     """Create the two LangChain tools, bound to one database instance.

#     Tools never raise on SQL errors. They return JSON with "ok": false so the
#     graph can count the failure and the model can read the error and retry.
#     """

#     @tool
#     def get_schema() -> str:
#         """Return the CREATE TABLE statements for every table in the database."""
#         return json.dumps({"ok": True, "schema": db.schema()})

#     @tool
#     def run_sql(query: str) -> str:
#         """Run ONE read-only SQLite SELECT statement. Returns at most 50 rows."""
#         try:
#             return json.dumps({"ok": True, **db.query(query)}, default=str)  # default=str: dates/bytes
#         except sqlite3.Error as exc:  # any SQLite problem, including denied writes
#             return json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"})

#     return [get_schema, run_sql]


# # ----------------------------------------------------------------------------
# # Graph state
# # ----------------------------------------------------------------------------
# class AgentState(TypedDict):
#     """Data that flows between graph nodes. Annotated reducers say how updates merge."""

#     messages: Annotated[list[AnyMessage], add_messages]  # chat history (appended, not replaced)
#     schema_loaded: bool  # True once get_schema has run (the schema gate)
#     failed_queries: int  # SQL errors so far (the retry budget)
#     executed_sql: Annotated[list[str], operator.add]  # every query attempted (lists are concatenated)
#     errors: Annotated[list[str], operator.add]  # every error message seen
#     final_answer: str  # the text returned to the user


# # ----------------------------------------------------------------------------
# # Helpers
# # ----------------------------------------------------------------------------
# def _text(content: Any) -> str:
#     """Flatten a message's content (a str or a list of blocks) into plain text."""
#     if isinstance(content, str):
#         return content
#     return "".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")


# def format_sql_footer(queries: list[str]) -> str:
#     """Build the 'SQL executed' section appended to every reply."""
#     if not queries:  # e.g. an out-of-scope question answered without querying
#         return "\n\nSQL executed: none"
#     blocks = "\n\n".join(f"```sql\n{q.strip()}\n```" for q in queries)
#     return f"\n\nSQL executed:\n{blocks}"


# # ----------------------------------------------------------------------------
# # Graph construction
# # ----------------------------------------------------------------------------
# def build_graph(db: ReadOnlyDB, llm: Any | None = None):
#     """Assemble and compile the LangGraph agent for one database.

#     `llm` can be injected for testing; by default a ChatGroq model is used.
#     """
#     tools = build_tools(db)  # LangChain tool objects
#     tools_by_name = {t.name: t for t in tools}  # lookup used by the tools node
#     if llm is None:
#         api_key = os.environ.get("GROQ_API_KEY")
#         legacy_key = os.environ.get("ANTHROPIC_API_KEY", "")
#         if not api_key and legacy_key.startswith("gsk_"):
#             api_key = legacy_key
#         if not api_key:
#             raise RuntimeError(
#                 "Missing Groq API key. Set GROQ_API_KEY in your .env file."
#             )
#         llm = ChatGroq(
#             model=MODEL,
#             api_key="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",
#             temperature=0,
#             max_tokens=1024,
#         )  # deterministic answers
#     model = llm.bind_tools(tools)  # lets the model emit tool calls using our tool schemas

#     def agent_node(state: AgentState) -> dict:
#         """Ask the model what to do next (call a tool or give the final answer)."""
#         reply = model.invoke([SystemMessage(SYSTEM_PROMPT), *state["messages"]])  # prompt + history
#         return {"messages": [reply]}  # add_messages appends it to the history

#     def tools_node(state: AgentState) -> dict:
#         """Execute the model's tool calls and update the guardrail counters."""
#         last: AIMessage = state["messages"][-1]  # the AI message that requested the tools
#         out_messages: list[ToolMessage] = []  # tool results to feed back to the model
#         schema_loaded = state["schema_loaded"]  # local copies we update as we go
#         failed = state["failed_queries"]
#         new_sql: list[str] = []
#         new_errors: list[str] = []

#         for call in last.tool_calls:  # the model may request several tools at once
#             name, args = call["name"], call["args"]
#             if name == "run_sql" and not schema_loaded:  # schema gate, enforced in code
#                 content = json.dumps({"ok": False, "error": "Call get_schema before run_sql."})
#                 # protocol error: tell the model, but do NOT spend a retry
#             elif name in tools_by_name:
#                 content = tools_by_name[name].invoke(args)  # run the real tool
#                 result = json.loads(content)  # tools always return JSON text
#                 if name == "get_schema":
#                     schema_loaded = True  # unlock run_sql
#                 else:  # run_sql
#                     new_sql.append(str(args.get("query", "")))  # record SQL even if it failed
#                     if not result["ok"]:  # SQL error -> spend one retry
#                         failed += 1
#                         new_errors.append(result["error"])
#             else:  # the model invented a tool name
#                 content = json.dumps({"ok": False, "error": f"Unknown tool {name}"})
#             out_messages.append(ToolMessage(content=content, tool_call_id=call["id"], name=name))

#         return {
#             "messages": out_messages,
#             "schema_loaded": schema_loaded,
#             "failed_queries": failed,
#             "executed_sql": new_sql,  # reducer concatenates with earlier entries
#             "errors": new_errors,
#         }

#     def finalize_node(state: AgentState) -> dict:
#         """Return the model's final text plus the SQL that was executed."""
#         answer = _text(state["messages"][-1].content).strip()
#         return {"final_answer": answer + format_sql_footer(state["executed_sql"])}

#     def failure_report_node(state: AgentState) -> dict:
#         """Stop after too many failed queries and explain what went wrong."""
#         details = "\n".join(f"- {e}" for e in state["errors"])
#         msg = f"I could not answer this after {MAX_FAILED_QUERIES} failed queries.\nErrors:\n{details}"
#         return {"final_answer": msg + format_sql_footer(state["executed_sql"])}

#     def route_after_agent(state: AgentState) -> Literal["tools", "finalize"]:
#         """Edge: run tools if the model asked for them, otherwise finish."""
#         return "tools" if state["messages"][-1].tool_calls else "finalize"

#     def route_after_tools(state: AgentState) -> Literal["agent", "failure_report"]:
#         """Edge: stop when the retry budget is spent, otherwise go back to the model."""
#         return "failure_report" if state["failed_queries"] >= MAX_FAILED_QUERIES else "agent"

#     graph = StateGraph(AgentState)  # state schema defines what nodes can read/write
#     graph.add_node("agent", agent_node)  # register nodes
#     graph.add_node("tools", tools_node)
#     graph.add_node("finalize", finalize_node)
#     graph.add_node("failure_report", failure_report_node)
#     graph.add_edge(START, "agent")  # entry point
#     graph.add_conditional_edges("agent", route_after_agent)  # tools or finalize
#     graph.add_conditional_edges("tools", route_after_tools)  # agent or failure_report
#     graph.add_edge("finalize", END)  # both terminal nodes end the run
#     graph.add_edge("failure_report", END)
#     return graph.compile()  # returns a runnable graph


# # ----------------------------------------------------------------------------
# # Public entry point
# # ----------------------------------------------------------------------------
# def ask(
#     question: str,
#     db_path: str = DB_PATH,
#     llm: Any | None = None,
#     history: list[tuple[str, str]] | None = None,
# ) -> str:
#     """Answer one question about the database and return the final reply text."""
#     db = ReadOnlyDB(db_path)  # fresh read-only connection per question
#     try:
#         app = build_graph(db, llm)
#         result = app.invoke(
#             {  # initial state: every key the graph reads must exist
#                 "messages": [*(history or []), ("user", question)],
#                 "schema_loaded": False,
#                 "failed_queries": 0,
#                 "executed_sql": [],
#                 "errors": [],
#                 "final_answer": "",
#             },
#             config={"recursion_limit": RECURSION_LIMIT},  # bounded number of graph steps
#         )
#         return result["final_answer"]
#     except GraphRecursionError:  # the model kept looping without answering
#         return "Stopped: too many steps without a final answer."
#     finally:
#         db.close()  # always release the database file


# def run_cli() -> None:
#     """Run an interactive chat session until the user exits."""
#     history: list[tuple[str, str]] = []
#     print("SQL agent ready. Ask a question, or type 'exit' to quit.")

#     while True:
#         try:
#             question = input("You: ").strip()
#         except (EOFError, KeyboardInterrupt):
#             print("\nGoodbye.")
#             return

#         if question.lower() in {"exit", "quit"}:
#             print("Goodbye.")
#             return
#         if not question:
#             continue

#         answer = ask(question, history=history)
#         print(f"Agent: {answer}\n")
#         history.extend((("user", question), ("assistant", answer)))


# if __name__ == "__main__":
#     if len(sys.argv) < 2:
#         run_cli()
#     else:
#         print(ask(" ".join(sys.argv[1:])))  # join so quotes are optional
