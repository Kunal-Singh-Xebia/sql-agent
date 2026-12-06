from typing import Any

from langgraph.errors import GraphRecursionError

from app.config import DB_PATH, RECURSION_LIMIT
from app.database.readonly_db import ReadOnlyDB
from app.graph.builder import build_graph


def ask(
    question: str,
    db_path: str = DB_PATH,
    llm: Any | None = None,
    history: list[tuple[str, str]] | None = None,
) -> str:
    db = ReadOnlyDB(db_path)

    try:
        app = build_graph(db, llm)
        result = app.invoke(
            {
                "messages": [
                    *(history or []),
                    ("user", question),
                ],
                "schema_loaded": False,
                "failed_queries": 0,
                "executed_sql": [],
                "errors": [],
                "final_answer": "",
            },
            config={"recursion_limit": RECURSION_LIMIT},
        )
        return result["final_answer"]
    except GraphRecursionError:
        return "Stopped: too many steps."
    finally:
        db.close()
