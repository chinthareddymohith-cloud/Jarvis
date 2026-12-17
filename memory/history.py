import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
CHAT_FOLDER = BASE_DIR / "chat_history"
DB_PATH = Path(__file__).resolve().parent / "jarvis_memory.db"

STOP_WORDS = {
    "what", "when", "where", "which", "who", "whom", "whose", "why", "how",
    "is", "are", "was", "were", "am", "be", "been", "being", "have", "has",
    "had", "do", "does", "did", "will", "would", "shall", "should", "can",
    "could", "may", "might", "must", "the", "a", "an", "and", "or", "but",
    "if", "then", "else", "for", "of", "on", "in", "to", "from", "by", "with",
    "about", "as", "into", "like", "through", "after", "over", "between",
    "out", "against", "during", "without", "before", "under", "around", "among",
    "my", "your", "his", "her", "its", "our", "their", "me", "you", "him",
    "it", "us", "them", "this", "that", "these", "those", "jarvis", "hey",
    "tell", "give", "show", "find", "remember", "previous", "chat", "chats",
    "conversation", "conversations", "yesterday", "today", "earlier", "last",
}


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    CHAT_FOLDER.mkdir(parents=True, exist_ok=True)
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_date TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                user_command TEXT NOT NULL,
                jarvis_reply TEXT NOT NULL,
                module TEXT DEFAULT 'brain'
            )
            """
        )
        # Migrate older database table if chat_date column does not exist yet
        cols = [row["name"] for row in conn.execute("PRAGMA table_info(history)").fetchall()]
        if "chat_date" not in cols:
            today_str = datetime.now().strftime("%Y-%m-%d")
            conn.execute(f"ALTER TABLE history ADD COLUMN chat_date TEXT DEFAULT '{today_str}'")


def _save_to_daily_file(chat_date: str, entry: dict):
    CHAT_FOLDER.mkdir(parents=True, exist_ok=True)
    day_file = CHAT_FOLDER / f"{chat_date}.json"
    records = []
    if day_file.exists():
        try:
            records = json.loads(day_file.read_text(encoding="utf-8"))
        except Exception:
            records = []
    records.append(entry)
    day_file.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")


def save_interaction(user_command: str, jarvis_reply: str, module: str = "brain"):
    now = datetime.now()
    chat_date = now.strftime("%Y-%m-%d")
    ts = now.strftime("%I:%M %p")

    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO history (chat_date, timestamp, user_command, jarvis_reply, module)
            VALUES (?, ?, ?, ?, ?)
            """,
            (chat_date, ts, user_command, jarvis_reply, module),
        )

    _save_to_daily_file(
        chat_date,
        {
            "date": chat_date,
            "time": ts,
            "user": user_command,
            "jarvis": jarvis_reply,
            "module": module,
        },
    )


def get_recent_history(limit: int = 50):
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, chat_date, timestamp, user_command, jarvis_reply, module
            FROM history
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in reversed(rows)]


def get_history_by_date(chat_date: str):
    day_file = CHAT_FOLDER / f"{chat_date}.json"
    if day_file.exists():
        try:
            return json.loads(day_file.read_text(encoding="utf-8"))
        except Exception:
            pass
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT chat_date AS date, timestamp AS time, user_command AS user, jarvis_reply AS jarvis, module
            FROM history
            WHERE chat_date = ?
            ORDER BY id ASC
            """,
            (chat_date,),
        ).fetchall()
    return [dict(r) for r in rows]


def list_chat_days():
    CHAT_FOLDER.mkdir(parents=True, exist_ok=True)
    return sorted([f.stem for f in CHAT_FOLDER.glob("*.json")], reverse=True)


def search_all_history(query: str, max_matches: int = 15):
    """Search across all stored days for past chats relevant to the user's question."""
    words = [w for w in re.findall(r"[a-zA-Z0-9_]+", query.lower()) if len(w) > 2 and w not in STOP_WORDS]
    date_matches = re.findall(r"\d{4}-\d{2}-\d{2}", query)

    with _connect() as conn:
        all_rows = conn.execute(
            """
            SELECT id, chat_date, timestamp, user_command, jarvis_reply, module
            FROM history
            ORDER BY id ASC
            """
        ).fetchall()

    if not all_rows:
        return []

    scored = []
    for row in all_rows:
        item = dict(row)
        haystack = f"{item['chat_date']} {item['user_command']} {item['jarvis_reply']}".lower()
        score = 0
        for d in date_matches:
            if d == item["chat_date"]:
                score += 5
        for w in words:
            if w in haystack:
                score += 2 if w in item["user_command"].lower() else 1
        if score > 0:
            scored.append((score, item["id"], item))

    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [entry for _, _, entry in scored[:max_matches]]


def build_context_prompt(current_question: str, recent_limit: int = 12, search_limit: int = 12) -> str:
    recent = get_recent_history(limit=recent_limit)
    relevant = search_all_history(current_question, max_matches=search_limit)

    if not recent and not relevant:
        return current_question

    seen_ids = set()
    relevant_older = []
    recent_ids = {r["id"] for r in recent}

    for item in relevant:
        if item["id"] not in recent_ids and item["id"] not in seen_ids:
            seen_ids.add(item["id"])
            relevant_older.append(item)

    lines = [
        "Stored conversation memory across days (use these past records to answer questions about earlier chats):"
    ]

    if relevant_older:
        lines.append("\n--- Relevant Past Conversations From Earlier Days ---")
        for item in sorted(relevant_older, key=lambda x: x["id"]):
            lines.append(f"[{item['chat_date']} {item['timestamp']}] User: {item['user_command']}")
            lines.append(f"[{item['chat_date']} {item['timestamp']}] J.A.R.V.I.S.: {item['jarvis_reply']}")

    if recent:
        lines.append("\n--- Most Recent Conversations ---")
        for item in recent:
            lines.append(f"[{item['chat_date']} {item['timestamp']}] User: {item['user_command']}")
            lines.append(f"[{item['chat_date']} {item['timestamp']}] J.A.R.V.I.S.: {item['jarvis_reply']}")

    lines.append(f"\nCurrent User Command: {current_question}")
    return "\n".join(lines)


def clear_history():
    with _connect() as conn:
        conn.execute("DELETE FROM history")
    if CHAT_FOLDER.exists():
        for file in CHAT_FOLDER.glob("*.json"):
            try:
                file.unlink()
            except Exception:
                pass