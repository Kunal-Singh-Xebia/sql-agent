import os
import sqlite3
from typing import Any

from app.config import MAX_ROWS

def _read_only_authorizer(action: int, *_args: Any) -> int:
    allowed = {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
        getattr(sqlite3, "SQLITE_RECURSIVE", 33),
    }

    return (
        sqlite3.SQLITE_OK
        if action in allowed
        else sqlite3.SQLITE_DENY
    )

class ReadOnlyDB:

    def __init__(self, db_path: str):

        if not os.path.exists(db_path):
            raise FileNotFoundError(
                f"Database not found: {db_path}"
            )

        self.conn = sqlite3.connect(
            f"file:{db_path}?mode=ro",
            uri=True,
            check_same_thread=False,
        )

        self.conn.execute("PRAGMA query_only = ON")
        self.conn.set_authorizer(_read_only_authorizer)

    def schema(self) -> str:
        rows = self.conn.execute(
            """
            SELECT sql
            FROM sqlite_master
            WHERE type='table'
            AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        ).fetchall()

        return "\n\n".join(r[0] for r in rows)

    def query(self, sql: str):

        cursor = self.conn.execute(sql)

        columns = [
            c[0]
            for c in (cursor.description or [])
        ]

        rows = cursor.fetchmany(MAX_ROWS + 1)

        return {
            "columns": columns,
            "rows": [list(r) for r in rows[:MAX_ROWS]],
            "truncated": len(rows) > MAX_ROWS,
        }

    def close(self):
        self.conn.close()