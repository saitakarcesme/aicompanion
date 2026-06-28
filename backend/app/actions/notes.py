from __future__ import annotations

import re

from .base import ActionIntent
from ..memory import MemoryStore, normalize_space
from ..schemas import ActionResult


class NoteAction:
    name = "take_note"

    def __init__(self, memory_store: MemoryStore) -> None:
        self.memory_store = memory_store

    def detect(self, text: str) -> ActionIntent | None:
        cleaned = normalize_space(text)
        lower = cleaned.lower()
        if re.search(r"\b(?:list|read|show)\s+(?:my\s+)?notes\b", lower):
            return ActionIntent(name=self.name, text=cleaned, slots={"mode": "list"})
        if re.search(r"\b(?:read|show)\s+(?:my\s+)?latest\s+note\b", lower):
            return ActionIntent(name=self.name, text=cleaned, slots={"mode": "latest"})

        patterns = [
            r"\bremind\s+me\s+to\s+(.+)",
            r"\b(?:take|make|save)\s+(?:a\s+)?note\s+(?:that\s+)?(.+)",
            r"\bremember\s+(?:this|that)\s+as\s+(?:a\s+)?note\s*[:,-]?\s*(.+)",
            r"\bnote\s+(?:that\s+)?(.+)",
            r"\bwrite\s+(?:this\s+)?down\s*[:,-]?\s*(.+)",
        ]
        for pattern in patterns:
            match = re.search(pattern, lower, flags=re.IGNORECASE)
            if match:
                note_text = cleaned[match.start(1) :].strip(" .,:;-")
                if len(note_text) >= 3:
                    slots = {"note": note_text}
                    if re.search(r"\bremind\s+me\s+to\b", lower):
                        slots["mode"] = "reminder_note"
                    return ActionIntent(name=self.name, text=cleaned, slots=slots)
        return None

    def execute(self, intent: ActionIntent) -> ActionResult:
        mode = intent.slots.get("mode", "")
        if mode in {"list", "latest"}:
            notes = self.memory_store.list_notes(limit=5)
            if not notes:
                return ActionResult(
                    name=self.name,
                    status="executed",
                    message="You do not have any notes yet.",
                    data={"notes": []},
                )
            if mode == "latest":
                latest = notes[0]
                return ActionResult(
                    name=self.name,
                    status="executed",
                    message=f"Your latest note says: {latest.text}",
                    data={"notes": [latest.model_dump()]},
                )
            spoken = "; ".join(note.text for note in notes[:5])
            return ActionResult(
                name=self.name,
                status="executed",
                message=f"Here are your latest notes: {spoken}",
                data={"notes": [note.model_dump() for note in notes[:5]]},
            )

        note = intent.slots.get("note", "").strip()
        if not note:
            return ActionResult(
                name=self.name,
                status="ignored",
                message="I heard the note request, but not the note itself.",
            )
        note_id = self.memory_store.save_note(note)
        self.memory_store.log_action(
            self.name,
            "executed",
            intent.text,
            {"note_id": note_id, "note": note},
        )
        message = "Noted. I saved that."
        if intent.slots.get("mode") == "reminder_note":
            message = "I saved that as a note. Real reminders are not wired up yet."
        return ActionResult(
            name=self.name,
            status="executed",
            message=message,
            data={"note_id": note_id, "note": note},
        )
