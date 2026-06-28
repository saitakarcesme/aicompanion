from __future__ import annotations

import re

from .base import ActionIntent
from ..memory import MemoryStore
from ..schemas import ActionResult


class MusicAction:
    name = "music"

    def __init__(self, memory_store: MemoryStore) -> None:
        self.memory_store = memory_store

    def detect(self, text: str) -> ActionIntent | None:
        if re.search(r"\b(play|pause|skip)\b.+\b(song|music|playlist|spotify|apple music)\b", text.lower()):
            return ActionIntent(name=self.name, text=text)
        return None

    def execute(self, intent: ActionIntent) -> ActionResult:
        result = ActionResult(
            name=self.name,
            status="not_available",
            message="Music control is not wired in yet, but the action path is ready for it.",
        )
        self.memory_store.log_action(self.name, result.status, intent.text, result.data)
        return result
