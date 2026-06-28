from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class WakeDetectionResult:
    detected: bool
    transcript: str = ""
    command_text: str = ""
    wake_name: str = ""
    elapsed_ms: int = 0
    stt_ms: int = 0
    engine: str = "stt_fallback"
    confidence: float = 0
    match_text: str = ""
    audio_received: bool = False
    error: str | None = None


class BaseWakeEngine:
    engine_id = "base"
    display_name = "Base"

    def available(self) -> tuple[bool, str]:
        return False, "Not implemented."

    def detect_file(self, audio_path: Path, wake_names: list[str], sensitivity: str) -> WakeDetectionResult:
        return WakeDetectionResult(False, engine=self.engine_id, error="Not implemented.")
