from __future__ import annotations

import json
import math
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .config import DB_PATH, DEFAULT_SETTINGS, MAX_MEMORY_ITEMS
from .schemas import AppSettings, MemoryItem, NoteItem


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class MemoryCandidate:
    text: str
    importance: float


class MemoryStore:
    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path

    def connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def init_db(self) -> None:
        with self.connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL DEFAULT 'AURA conversation',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id INTEGER NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('user', 'assistant', 'system')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    latency_ms INTEGER,
                    FOREIGN KEY(conversation_id) REFERENCES conversations(id)
                );

                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    importance REAL NOT NULL DEFAULT 0.5,
                    source_message_id INTEGER,
                    last_used_at TEXT,
                    pinned INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY(source_message_id) REFERENCES messages(id)
                );

                CREATE TABLE IF NOT EXISTS embeddings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    memory_id INTEGER NOT NULL,
                    model TEXT NOT NULL,
                    vector_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(memory_id) REFERENCES memories(id),
                    UNIQUE(memory_id, model)
                );

                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    source_message_id INTEGER,
                    FOREIGN KEY(source_message_id) REFERENCES messages(id)
                );

                CREATE TABLE IF NOT EXISTS actions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    input_text TEXT NOT NULL DEFAULT '',
                    result_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                """
            )
            ensure_column(db, "memories", "pinned", "INTEGER NOT NULL DEFAULT 0")

            for key, value in DEFAULT_SETTINGS.items():
                db.execute(
                    "INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES (?, ?, ?)",
                    (key, json.dumps(value), utc_now()),
                )

    def get_settings(self) -> AppSettings:
        self.init_db()
        values = dict(DEFAULT_SETTINGS)
        with self.connect() as db:
            for row in db.execute("SELECT key, value FROM settings"):
                try:
                    values[row["key"]] = json.loads(row["value"])
                except json.JSONDecodeError:
                    values[row["key"]] = row["value"]
        return AppSettings(**values)

    def save_settings(self, settings: AppSettings) -> AppSettings:
        self.init_db()
        payload = settings.model_dump()
        with self.connect() as db:
            for key, value in payload.items():
                db.execute(
                    """
                    INSERT INTO settings(key, value, updated_at) VALUES (?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
                    """,
                    (key, json.dumps(value), utc_now()),
                )
        return settings

    def get_or_create_active_conversation(self) -> int:
        self.init_db()
        with self.connect() as db:
            row = db.execute("SELECT id FROM conversations ORDER BY id DESC LIMIT 1").fetchone()
            if row:
                return int(row["id"])
            cursor = db.execute(
                "INSERT INTO conversations(title, created_at, updated_at) VALUES (?, ?, ?)",
                ("AURA conversation", utc_now(), utc_now()),
            )
            return int(cursor.lastrowid)

    def save_message(
        self,
        conversation_id: int,
        role: str,
        content: str,
        latency_ms: int | None = None,
    ) -> int:
        with self.connect() as db:
            cursor = db.execute(
                """
                INSERT INTO messages(conversation_id, role, content, created_at, latency_ms)
                VALUES (?, ?, ?, ?, ?)
                """,
                (conversation_id, role, content, utc_now(), latency_ms),
            )
            db.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (utc_now(), conversation_id),
            )
            return int(cursor.lastrowid)

    def recent_messages(self, limit: int = 12) -> list[dict[str, str]]:
        conversation_id = self.get_or_create_active_conversation()
        with self.connect() as db:
            rows = db.execute(
                """
                SELECT role, content FROM messages
                WHERE conversation_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (conversation_id, limit),
            ).fetchall()
        return [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]

    def history(self, limit: int = 40) -> list[dict[str, str | int]]:
        conversation_id = self.get_or_create_active_conversation()
        with self.connect() as db:
            rows = db.execute(
                """
                SELECT id, role, content, created_at FROM messages
                WHERE conversation_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (conversation_id, limit),
            ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def save_memory(
        self,
        text: str,
        importance: float,
        source_message_id: int | None,
        pinned: bool = False,
    ) -> int | None:
        cleaned = normalize_space(text)
        if len(cleaned) < 12:
            return None
        with self.connect() as db:
            existing = db.execute("SELECT id FROM memories WHERE lower(text) = lower(?)", (cleaned,)).fetchone()
            if existing:
                if pinned:
                    db.execute("UPDATE memories SET pinned = 1 WHERE id = ?", (int(existing["id"]),))
                return int(existing["id"])
            cursor = db.execute(
                """
                INSERT OR IGNORE INTO memories(text, created_at, importance, source_message_id, pinned)
                VALUES (?, ?, ?, ?, ?)
                """,
                (cleaned, utc_now(), importance, source_message_id, 1 if pinned else 0),
            )
            return int(cursor.lastrowid) if cursor.lastrowid else None

    def list_memories(self, limit: int = 200) -> list[MemoryItem]:
        with self.connect() as db:
            rows = db.execute(
                """
                SELECT id, text, importance, pinned, created_at, last_used_at
                FROM memories
                ORDER BY pinned DESC, importance DESC, id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            MemoryItem(
                id=int(row["id"]),
                text=row["text"],
                importance=float(row["importance"]),
                pinned=bool(row["pinned"]),
                created_at=row["created_at"],
                last_used_at=row["last_used_at"],
            )
            for row in rows
        ]

    def update_memory(
        self,
        memory_id: int,
        text: str | None = None,
        importance: float | None = None,
        pinned: bool | None = None,
    ) -> MemoryItem | None:
        updates: list[str] = []
        params: list[object] = []
        if text is not None:
            cleaned = normalize_space(text)
            if len(cleaned) < 2:
                return None
            updates.append("text = ?")
            params.append(cleaned)
        if importance is not None:
            updates.append("importance = ?")
            params.append(float(importance))
        if pinned is not None:
            updates.append("pinned = ?")
            params.append(1 if pinned else 0)
        if not updates:
            return self.get_memory(memory_id)

        params.append(memory_id)
        with self.connect() as db:
            db.execute(f"UPDATE memories SET {', '.join(updates)} WHERE id = ?", params)
            db.execute("DELETE FROM embeddings WHERE memory_id = ?", (memory_id,))
        return self.get_memory(memory_id)

    def get_memory(self, memory_id: int) -> MemoryItem | None:
        with self.connect() as db:
            row = db.execute(
                """
                SELECT id, text, importance, pinned, created_at, last_used_at
                FROM memories WHERE id = ?
                """,
                (memory_id,),
            ).fetchone()
        if not row:
            return None
        return MemoryItem(
            id=int(row["id"]),
            text=row["text"],
            importance=float(row["importance"]),
            pinned=bool(row["pinned"]),
            created_at=row["created_at"],
            last_used_at=row["last_used_at"],
        )

    def delete_memory(self, memory_id: int) -> bool:
        with self.connect() as db:
            db.execute("DELETE FROM embeddings WHERE memory_id = ?", (memory_id,))
            cursor = db.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            return cursor.rowcount > 0

    def delete_latest_memory(self) -> MemoryItem | None:
        with self.connect() as db:
            row = db.execute(
                """
                SELECT id, text, importance, pinned, created_at, last_used_at
                FROM memories
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        if not row:
            return None
        memory = MemoryItem(
            id=int(row["id"]),
            text=row["text"],
            importance=float(row["importance"]),
            pinned=bool(row["pinned"]),
            created_at=row["created_at"],
            last_used_at=row["last_used_at"],
        )
        self.delete_memory(memory.id)
        return memory

    def save_embedding(self, memory_id: int, model: str, vector: list[float]) -> None:
        with self.connect() as db:
            db.execute(
                """
                INSERT INTO embeddings(memory_id, model, vector_json, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(memory_id, model) DO UPDATE SET vector_json=excluded.vector_json
                """,
                (memory_id, model, json.dumps(vector), utc_now()),
            )

    def memories_with_embeddings(self, model: str) -> list[dict[str, object]]:
        with self.connect() as db:
            rows = db.execute(
                """
                SELECT memories.id, memories.text, memories.importance, embeddings.vector_json
                FROM memories
                JOIN embeddings ON embeddings.memory_id = memories.id
                WHERE embeddings.model = ?
                """,
                (model,),
            ).fetchall()
        output: list[dict[str, object]] = []
        for row in rows:
            try:
                vector = json.loads(row["vector_json"])
            except json.JSONDecodeError:
                continue
            output.append(
                {
                    "id": int(row["id"]),
                    "text": row["text"],
                    "importance": float(row["importance"]),
                    "vector": vector,
                }
            )
        return output

    def keyword_memories(self, query: str, limit: int = MAX_MEMORY_ITEMS) -> list[MemoryItem]:
        terms = keyword_terms(query)
        if not terms:
            return []
        with self.connect() as db:
            rows = db.execute(
                "SELECT id, text, importance, pinned, created_at, last_used_at FROM memories ORDER BY pinned DESC, importance DESC, id DESC"
            ).fetchall()

        scored: list[MemoryItem] = []
        for row in rows:
            haystack = row["text"].lower()
            score = sum(1 for term in terms if term in haystack)
            if score:
                scored.append(
                    MemoryItem(
                        id=int(row["id"]),
                        text=row["text"],
                        importance=float(row["importance"]),
                        pinned=bool(row["pinned"]),
                        created_at=row["created_at"],
                        last_used_at=row["last_used_at"],
                        score=float(score),
                    )
                )
        scored.sort(key=lambda item: (item.score or 0, item.importance), reverse=True)
        return scored[:limit]

    def mark_memories_used(self, memory_ids: Iterable[int]) -> None:
        ids = list(memory_ids)
        if not ids:
            return
        with self.connect() as db:
            db.executemany(
                "UPDATE memories SET last_used_at = ? WHERE id = ?",
                [(utc_now(), memory_id) for memory_id in ids],
            )

    def summarize_older_history(self, keep_recent: int = 80) -> int | None:
        conversation_id = self.get_or_create_active_conversation()
        with self.connect() as db:
            rows = db.execute(
                """
                SELECT id, role, content FROM messages
                WHERE conversation_id = ?
                ORDER BY id DESC
                LIMIT -1 OFFSET ?
                """,
                (conversation_id, keep_recent),
            ).fetchall()
        if len(rows) < 20:
            return None

        user_themes = [
            normalize_space(row["content"])
            for row in rows
            if row["role"] == "user" and len(row["content"]) > 40
        ][:8]
        if not user_themes:
            return None
        summary = "Older conversation themes: " + " / ".join(user_themes)
        return self.save_memory(summary[:1400], 0.45, None)

    def save_note(self, text: str, source_message_id: int | None = None) -> int:
        cleaned = normalize_space(text)
        with self.connect() as db:
            cursor = db.execute(
                "INSERT INTO notes(text, created_at, source_message_id) VALUES (?, ?, ?)",
                (cleaned, utc_now(), source_message_id),
            )
            return int(cursor.lastrowid)

    def list_notes(self, limit: int = 100) -> list[NoteItem]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT id, text, created_at FROM notes ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            NoteItem(id=int(row["id"]), text=row["text"], created_at=row["created_at"])
            for row in rows
        ]

    def log_action(
        self,
        name: str,
        status: str,
        input_text: str,
        result: dict[str, object] | None = None,
    ) -> int:
        with self.connect() as db:
            cursor = db.execute(
                """
                INSERT INTO actions(name, status, input_text, result_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (name, status, input_text, json.dumps(result or {}), utc_now()),
            )
            return int(cursor.lastrowid)


def extract_memory_candidates(user_text: str, assistant_text: str = "") -> list[MemoryCandidate]:
    del assistant_text
    text = normalize_space(user_text)
    if len(text) < 10:
        return []

    candidates: list[MemoryCandidate] = []
    lower = text.lower()
    high_value_markers = [
        "remember that",
        "my name is",
        "call me",
        "i prefer",
        "i like",
        "i love",
        "i hate",
        "i'm working on",
        "i am working on",
        "my project",
        "my goal",
        "i want to",
        "i need to",
        "i live in",
        "i work as",
        "i'm a",
        "i am a",
    ]
    for marker in high_value_markers:
        if marker in lower:
            candidates.append(MemoryCandidate(text=f"User said: {text}", importance=0.75))
            break

    preference_match = re.search(r"\b(?:prefer|like|love|hate)\s+(.{3,120})", lower)
    if preference_match and not candidates:
        candidates.append(MemoryCandidate(text=f"User preference: {text}", importance=0.65))

    if len(text) > 80 and any(word in lower for word in ["project", "goal", "plan", "building", "working on"]):
        candidates.append(MemoryCandidate(text=f"User context: {text}", importance=0.6))

    unique: dict[str, MemoryCandidate] = {}
    for candidate in candidates:
        key = candidate.text.lower()
        unique[key] = candidate
    return list(unique.values())[:3]


def semantic_rank(
    memories: list[dict[str, object]],
    query_vector: list[float],
    limit: int = MAX_MEMORY_ITEMS,
) -> list[MemoryItem]:
    scored: list[MemoryItem] = []
    for memory in memories:
        vector = memory.get("vector")
        if not isinstance(vector, list):
            continue
        score = cosine_similarity(query_vector, [float(value) for value in vector])
        if score > 0.18:
            scored.append(
                MemoryItem(
                    id=int(memory["id"]),
                    text=str(memory["text"]),
                    importance=float(memory["importance"]),
                    score=score,
                )
            )
    scored.sort(key=lambda item: ((item.score or 0) + item.importance * 0.05), reverse=True)
    return scored[:limit]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    mag_a = math.sqrt(sum(x * x for x in a))
    mag_b = math.sqrt(sum(y * y for y in b))
    if mag_a == 0 or mag_b == 0:
        return 0.0
    return dot / (mag_a * mag_b)


def keyword_terms(text: str) -> list[str]:
    stop = {
        "about",
        "after",
        "again",
        "could",
        "would",
        "should",
        "there",
        "their",
        "what",
        "when",
        "where",
        "with",
        "this",
        "that",
        "have",
        "from",
        "your",
        "just",
    }
    return [
        term
        for term in re.findall(r"[a-zA-Z][a-zA-Z0-9']{3,}", text.lower())
        if term not in stop
    ][:12]


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def ensure_column(db: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    rows = db.execute(f"PRAGMA table_info({table})").fetchall()
    if any(row["name"] == column for row in rows):
        return
    db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
