from __future__ import annotations

from pathlib import Path

from .base import WakeDetectionResult
from .fallback_stt import STTFallbackWakeEngine
from .openwakeword_engine import OpenWakeWordEngine
from ..stt import WhisperTranscriber


class WakeRegistry:
    def __init__(self, transcriber: WhisperTranscriber) -> None:
        self.transcriber = transcriber
        self.openwakeword = OpenWakeWordEngine()

    def status(self) -> list[dict[str, object]]:
        fallback = STTFallbackWakeEngine(self.transcriber)
        engines = [fallback, self.openwakeword]
        return [
            {
                "id": engine.engine_id,
                "name": engine.display_name,
                "available": available,
                "message": message,
            }
            for engine in engines
            for available, message in [engine.available()]
        ]

    def detect_file(
        self,
        audio_path: Path,
        engine_id: str,
        stt_model: str,
        wake_names: list[str],
        sensitivity: str,
    ) -> WakeDetectionResult:
        if engine_id == "openwakeword":
            available, _ = self.openwakeword.available()
            if available:
                result = self.openwakeword.detect_file(audio_path, wake_names, sensitivity)
                if result.detected:
                    return result

        wake_model = "tiny.en" if stt_model != "tiny.en" else stt_model
        fallback = STTFallbackWakeEngine(self.transcriber, wake_model)
        return fallback.detect_file(audio_path, wake_names, sensitivity)
