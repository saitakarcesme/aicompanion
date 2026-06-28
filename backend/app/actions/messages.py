from __future__ import annotations

import re

from .base import ActionIntent
from ..memory import MemoryStore
from ..schemas import ActionResult


class MessageAction:
    name = "send_message"

    def __init__(self, memory_store: MemoryStore) -> None:
        self.memory_store = memory_store

    def detect(self, text: str) -> ActionIntent | None:
        if re.search(r"\b(send|text|message)\b.+\b(message|text|sms|dm)\b|\b(send|text)\s+.+", text.lower()):
            return ActionIntent(name=self.name, text=text, requires_confirmation=True)
        return None

    def execute(self, intent: ActionIntent) -> ActionResult:
        result = ActionResult(
            name=self.name,
            status="confirmation_required",
            message="I can prepare that, but sending messages is not enabled yet.",
        )
        self.memory_store.log_action(self.name, result.status, intent.text, result.data)
        return result
