from __future__ import annotations

from .base import TTSResult, clean_spoken_text
from .kokoro_engine import KokoroTTS
from .piper_engine import PiperTTS
from ..schemas import VoiceEngineStatus, VoiceInfo


class TTSRegistry:
    def __init__(self) -> None:
        self.engines = {
            "piper": PiperTTS(),
            "kokoro": KokoroTTS(),
        }

    def status(self) -> list[VoiceEngineStatus]:
        return [
            VoiceEngineStatus(
                id=engine_id,
                name=engine.display_name,
                available=available,
                message=message,
            )
            for engine_id, engine in self.engines.items()
            for available, message in [engine.available()]
        ]

    def list_voices(self, engine_id: str | None = None) -> list[VoiceInfo]:
        if engine_id:
            engine = self.engines.get(engine_id)
            return engine.list_voices() if engine else []
        voices: list[VoiceInfo] = []
        for engine in self.engines.values():
            voices.extend(engine.list_voices())
        return voices

    def get_voice(self, engine_id: str, voice_id: str | None) -> VoiceInfo | None:
        voices = self.list_voices(engine_id)
        if voice_id:
            for voice in voices:
                if voice.id == voice_id:
                    return voice
        return voices[0] if voices else None

    def synthesize(self, text: str, engine_id: str, voice_id: str | None, reply_length: str = "Short") -> TTSResult:
        spoken = clean_spoken_text(text, reply_length)
        requested = self.engines.get(engine_id) or self.engines["piper"]
        result = requested.synthesize(spoken, voice_id)
        if result.audio_id or requested.engine_id == "piper":
            return result

        fallback_voice = self.get_voice("piper", None)
        fallback = self.engines["piper"].synthesize(spoken, fallback_voice.id if fallback_voice else None)
        if fallback.audio_id:
            fallback.error = result.error
        return fallback
