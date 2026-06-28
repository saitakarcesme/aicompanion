from __future__ import annotations

import re

from .base import ActionIntent
from ..memory import MemoryStore
from ..schemas import ActionResult


class NotificationAction:
    name = "notifications"

    def __init__(self, memory_store: MemoryStore) -> None:
        self.memory_store = memory_store

    def detect(self, text: str) -> ActionIntent | None:
        if re.search(r"\b(notification|notifications|alerts)\b", text.lower()):
            return ActionIntent(name=self.name, text=text)
        return None

    def execute(self, intent: ActionIntent) -> ActionResult:
        result = ActionResult(
            name=self.name,
            status="not_available",
            message="Notification access is not enabled yet. That will need a native or OS-level integration.",
        )
        self.memory_store.log_action(self.name, result.status, intent.text, result.data)
        return result
