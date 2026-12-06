import json
import sqlite3

from langchain_core.tools import tool

from app.database.readonly_db import ReadOnlyDB


def build_tools(db: ReadOnlyDB):
    @tool
    def get_schema() -> str:
        """Return the database schema."""
        return json.dumps({
            "ok": True,
            "schema": db.schema(),
        })

    @tool
    def run_sql(query: str) -> str:
        """Execute a read-only SQL query."""
        try:
            return json.dumps(
                {
                    "ok": True,
                    **db.query(query),
                },
                default=str,
            )
        except sqlite3.Error as exc:
            return json.dumps({
                "ok": False,
                "error": str(exc),
            })

    return [get_schema, run_sql]
