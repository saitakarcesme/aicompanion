from __future__ import annotations

import logging
import time
import wave
from pathlib import Path
from uuid import uuid4

from .base import BaseTTSEngine, TTSResult, clean_spoken_text
from ..config import AUDIO_DIR
from ..schemas import VoiceInfo

logger = logging.getLogger(__name__)

KOKORO_VOICES = [
    "af_heart",
    "af_bella",
    "af_sarah",
    "am_adam",
    "am_michael",
]


class KokoroTTS(BaseTTSEngine):
    engine_id = "kokoro"
    display_name = "Kokoro"

    def __init__(self) -> None:
        self._pipeline = None

    def available(self) -> tuple[bool, str]:
        try:
            import kokoro  # noqa: F401
            import numpy  # noqa: F401
            import soundfile  # noqa: F401
        except Exception as exc:
            return False, f"Kokoro is not installed or missing dependencies: {exc}"
        return True, "Kokoro package detected. First synthesis may download/load local model assets."

    def list_voices(self) -> list[VoiceInfo]:
        available, _ = self.available()
        if not available:
            return []
        return [
            VoiceInfo(id=voice, name=voice.replace("_", " "), model_path="", config_path=None, engine=self.engine_id)
            for voice in KOKORO_VOICES
        ]

    def synthesize(self, text: str, voice_id: str | None) -> TTSResult:
        start = time.perf_counter()
        voice = voice_id or KOKORO_VOICES[0]
        try:
            import soundfile as sf
        except Exception as exc:
            return TTSResult(None, 0, f"Kokoro is not available: {exc}", self.engine_id, voice)

        try:
            pipeline = self.pipeline()
            generator = pipeline(clean_spoken_text(text), voice=voice, speed=1.0)
            chunks = []
            sample_rate = 24000
            for _, _, audio in generator:
                chunks.append(audio)
            if not chunks:
                return TTSResult(None, int((time.perf_counter() - start) * 1000), "Kokoro produced no audio.", self.engine_id, voice)

            AUDIO_DIR.mkdir(parents=True, exist_ok=True)
            audio_id = f"{uuid4().hex}.wav"
            output_path = AUDIO_DIR / audio_id
            try:
                import numpy as np

                combined = np.concatenate(chunks)
                sf.write(str(output_path), combined, sample_rate)
            except Exception:
                write_empty_wav(output_path, sample_rate)
                raise
        except Exception as exc:
            logger.warning("Kokoro synthesis failed: %s", exc)
            return TTSResult(None, int((time.perf_counter() - start) * 1000), str(exc), self.engine_id, voice)

        return TTSResult(audio_id=audio_id, elapsed_ms=int((time.perf_counter() - start) * 1000), engine=self.engine_id, voice_id=voice)

    def pipeline(self):
        if self._pipeline is None:
            from kokoro import KPipeline

            self._pipeline = KPipeline(lang_code="a")
        return self._pipeline


def write_empty_wav(path: Path, sample_rate: int) -> None:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(b"")
