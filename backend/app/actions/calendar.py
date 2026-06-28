from __future__ import annotations

import re

from .base import ActionIntent
from ..memory import MemoryStore
from ..schemas import ActionResult


class CalendarAction:
    name = "calendar"

    def __init__(self, memory_store: MemoryStore) -> None:
        self.memory_store = memory_store

    def detect(self, text: str) -> ActionIntent | None:
        if re.search(r"\b(calendar|meeting|appointment|schedule)\b", text.lower()):
            return ActionIntent(name=self.name, text=text, requires_confirmation=True)
        return None

    def execute(self, intent: ActionIntent) -> ActionResult:
        result = ActionResult(
            name=self.name,
            status="not_available",
            message="Calendar actions are not connected yet, but I can remember or note the plan.",
        )
        self.memory_store.log_action(self.name, result.status, intent.text, result.data)
        return result
