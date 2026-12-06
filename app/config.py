import os
from dotenv import load_dotenv

load_dotenv()

DB_PATH = os.getenv("SQL_AGENT_DB", "data/chinook.db")

DEFAULT_MODEL = "openai/gpt-oss-20b"

MODEL = os.getenv("SQL_AGENT_MODEL", "").strip()

if not MODEL or MODEL.lower().startswith("claude"):
    MODEL = DEFAULT_MODEL

MAX_ROWS = 50
MAX_FAILED_QUERIES = 3
RECURSION_LIMIT = 25