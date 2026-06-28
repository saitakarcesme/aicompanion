from __future__ import annotations

import os
import time
from pathlib import Path

from .base import BaseWakeEngine, WakeDetectionResult


class OpenWakeWordEngine(BaseWakeEngine):
    engine_id = "openwakeword"
    display_name = "openWakeWord"

    def available(self) -> tuple[bool, str]:
        try:
            import openwakeword  # noqa: F401
        except Exception as exc:
            return False, f"openWakeWord is not installed: {exc}"
        if not os.getenv("AURA_OPENWAKEWORD_MODEL"):
            return False, "openWakeWord is installed, but no custom Aura model is configured. Use STT fallback for now."
        return True, "openWakeWord package and model path detected."

    def detect_file(self, audio_path: Path, wake_names: list[str], sensitivity: str) -> WakeDetectionResult:
        del wake_names, sensitivity
        start = time.perf_counter()
        model_path = os.getenv("AURA_OPENWAKEWORD_MODEL")
        if not model_path:
            return WakeDetectionResult(
                detected=False,
                elapsed_ms=int((time.perf_counter() - start) * 1000),
                engine=self.engine_id,
                error="No AURA_OPENWAKEWORD_MODEL is configured.",
            )
        return WakeDetectionResult(
            detected=False,
            elapsed_ms=int((time.perf_counter() - start) * 1000),
            engine=self.engine_id,
            error=(
                "openWakeWord custom Aura model support is configured as an extension point. "
                "Use STT fallback until a trained model is available."
            ),
        )
