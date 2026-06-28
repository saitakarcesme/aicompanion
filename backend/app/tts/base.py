from __future__ import annotations

import re
from dataclasses import dataclass

from ..schemas import VoiceInfo


@dataclass
class TTSResult:
    audio_id: str | None
    elapsed_ms: int
    error: str | None = None
    engine: str = "piper"
    voice_id: str = ""


class BaseTTSEngine:
    engine_id = "base"
    display_name = "Base"

    def available(self) -> tuple[bool, str]:
        return False, "Not implemented."

    def list_voices(self) -> list[VoiceInfo]:
        return []

    def synthesize(self, text: str, voice_id: str | None) -> TTSResult:
        return TTSResult(None, 0, "Not implemented.", self.engine_id, voice_id or "")


def clean_spoken_text(text: str, reply_length: str = "Short") -> str:
    cleaned = re.sub(r"```.*?```", "I can show the code on screen, but I will not read the whole block aloud.", text, flags=re.DOTALL)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"[*_#>\[\]]", "", cleaned)
    cleaned = re.sub(r"^\s*[-+]\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"\n{2,}", ". ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    if reply_length in {"Very short", "Short"}:
        sentences = re.split(r"(?<=[.!?])\s+", cleaned)
        limit = 1 if reply_length == "Very short" else 3
        cleaned = " ".join(sentence for sentence in sentences[:limit] if sentence).strip()
    return cleaned or text.strip()
