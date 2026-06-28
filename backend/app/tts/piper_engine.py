from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
from pathlib import Path
from uuid import uuid4

from .base import BaseTTSEngine, TTSResult, clean_spoken_text
from ..config import AUDIO_DIR, VENDOR_DIR, VOICE_DIR
from ..schemas import VoiceInfo

logger = logging.getLogger(__name__)


class PiperTTS(BaseTTSEngine):
    engine_id = "piper"
    display_name = "Piper"

    def __init__(self) -> None:
        self.voice_dir = VOICE_DIR

    def available(self) -> tuple[bool, str]:
        if not self.find_piper_executable():
            return False, "Piper executable was not found."
        if not self.list_voices():
            return False, "No Piper voices are installed."
        return True, "Piper ready."

    def find_piper_executable(self) -> str | None:
        env_path = os.getenv("PIPER_EXE")
        candidates = [
            Path(env_path) if env_path else None,
            Path(shutil.which("piper") or "") if shutil.which("piper") else None,
            VENDOR_DIR / "piper" / "piper.exe",
            VENDOR_DIR / "piper" / "piper" / "piper.exe",
            VENDOR_DIR / "piper" / "piper",
        ]
        for candidate in candidates:
            if candidate and candidate.exists():
                return str(candidate)
        return None

    def list_voices(self) -> list[VoiceInfo]:
        voices: list[VoiceInfo] = []
        if not self.voice_dir.exists():
            return voices

        for model_path in sorted(self.voice_dir.rglob("*.onnx")):
            config_path = Path(f"{model_path}.json")
            if not config_path.exists():
                alt_config = model_path.with_suffix(".json")
                config_path = alt_config if alt_config.exists() else config_path
            voice_id = model_path.stem
            display = voice_id.replace("_", " ").replace("-", " ")
            voices.append(
                VoiceInfo(
                    id=voice_id,
                    name=display,
                    model_path=str(model_path),
                    config_path=str(config_path) if config_path.exists() else None,
                    engine=self.engine_id,
                )
            )
        return voices

    def get_voice(self, voice_id: str | None) -> VoiceInfo | None:
        voices = self.list_voices()
        if voice_id:
            for voice in voices:
                if voice.id == voice_id:
                    return voice
        return voices[0] if voices else None

    def synthesize(self, text: str, voice_id: str | None) -> TTSResult:
        start = time.perf_counter()
        executable = self.find_piper_executable()
        if not executable:
            return TTSResult(
                audio_id=None,
                elapsed_ms=0,
                error="Piper is not installed. Run backend/scripts/setup_models.py to download it.",
                engine=self.engine_id,
                voice_id=voice_id or "",
            )

        voice = self.get_voice(voice_id)
        if not voice:
            return TTSResult(
                audio_id=None,
                elapsed_ms=0,
                error="No Piper voice is installed. Run backend/scripts/setup_models.py to download one.",
                engine=self.engine_id,
                voice_id=voice_id or "",
            )

        AUDIO_DIR.mkdir(parents=True, exist_ok=True)
        audio_id = f"{uuid4().hex}.wav"
        output_path = AUDIO_DIR / audio_id
        command = [
            executable,
            "--model",
            voice.model_path,
            "--output_file",
            str(output_path),
        ]
        if voice.config_path:
            command.extend(["--config", voice.config_path])

        try:
            completed = subprocess.run(
                command,
                input=clean_spoken_text(text),
                text=True,
                capture_output=True,
                timeout=90,
                check=False,
            )
        except Exception as exc:
            logger.warning("Piper failed to run: %s", exc)
            return TTSResult(None, int((time.perf_counter() - start) * 1000), str(exc), self.engine_id, voice.id)

        elapsed_ms = int((time.perf_counter() - start) * 1000)
        if completed.returncode != 0:
            error = completed.stderr.strip() or completed.stdout.strip() or "Piper failed."
            logger.warning("Piper synthesis failed: %s", error)
            return TTSResult(None, elapsed_ms, error, self.engine_id, voice.id)

        if not output_path.exists() or output_path.stat().st_size == 0:
            return TTSResult(None, elapsed_ms, "Piper did not create an audio file.", self.engine_id, voice.id)

        return TTSResult(audio_id=audio_id, elapsed_ms=elapsed_ms, engine=self.engine_id, voice_id=voice.id)
