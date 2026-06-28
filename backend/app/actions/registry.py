from __future__ import annotations

import logging

from .base import ActionIntent
from .calendar import CalendarAction
from .messages import MessageAction
from .music import MusicAction
from .notes import NoteAction
from .notifications import NotificationAction
from .system import SystemAction
from ..memory import MemoryStore
from ..schemas import ActionResult

logger = logging.getLogger(__name__)


class ActionRegistry:
    def __init__(self, memory_store: MemoryStore) -> None:
        self.handlers = [
            NoteAction(memory_store),
            MessageAction(memory_store),
            MusicAction(memory_store),
            NotificationAction(memory_store),
            CalendarAction(memory_store),
            SystemAction(memory_store),
        ]

    def detect(self, text: str) -> ActionIntent | None:
        for handler in self.handlers:
            intent = handler.detect(text)
            if intent:
                logger.info("Detected action intent name=%s confirmation=%s", intent.name, intent.requires_confirmation)
                return intent
        return None

    def execute(self, intent: ActionIntent) -> ActionResult:
        for handler in self.handlers:
            if handler.name == intent.name:
                return handler.execute(intent)
        return ActionResult(
            name=intent.name,
            status="not_available",
            message="That action is not available yet.",
        )
