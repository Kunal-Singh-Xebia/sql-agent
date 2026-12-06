from typing import Any


def text_content(content: Any) -> str:
    if isinstance(content, str):
        return content

    return "".join(
        block.get("text", "")
        for block in content
        if isinstance(block, dict) and block.get("type") == "text"
    )


def sql_footer(queries: list[str]) -> str:
    if not queries:
        return "\n\nSQL executed: none"

    blocks = "\n\n".join(f"```sql\n{query.strip()}\n```" for query in queries)
    return f"\n\nSQL executed:\n{blocks}"
