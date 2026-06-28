from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from ..schemas import ActionResult


@dataclass
class ActionIntent:
    name: str
    text: str
    slots: dict[str, str] = field(default_factory=dict)
    requires_confirmation: bool = False


class ActionHandler(Protocol):
    name: str

    def detect(self, text: str) -> ActionIntent | None:
        ...

    def execute(self, intent: ActionIntent) -> ActionResult:
        ...
