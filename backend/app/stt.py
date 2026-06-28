from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class TranscriptionResult:
    text: str
    duration_seconds: float | None
    language: str | None
    elapsed_ms: int


class WhisperTranscriber:
    def __init__(self) -> None:
        self._model_name: str | None = None
        self._model: Any | None = None
        self._device = "cpu"
        self._compute_type = "int8"
        self._force_cpu = False

    def _detect_device(self) -> tuple[str, str]:
        if self._force_cpu:
            return "cpu", "int8"

        requested = os.getenv("AURA_STT_DEVICE", "auto").lower()
        if requested in {"cpu", "cuda"}:
            device = requested
        else:
            device = "cpu"
            try:
                import ctranslate2

                if ctranslate2.get_cuda_device_count() > 0:
                    device = "cuda"
            except Exception:
                device = "cpu"

        compute_type = "float16" if device == "cuda" else "int8"
        return device, compute_type

    def _load_model(self, model_name: str) -> Any:
        if self._model is not None and self._model_name == model_name:
            return self._model

        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError(
                "faster-whisper is not installed. Run ./setup_backend.ps1 first."
            ) from exc

        self._device, self._compute_type = self._detect_device()
        logger.info(
            "Loading faster-whisper model=%s device=%s compute_type=%s",
            model_name,
            self._device,
            self._compute_type,
        )
        self._model = WhisperModel(
            model_name,
            device=self._device,
            compute_type=self._compute_type,
        )
        self._model_name = model_name
        return self._model

    def _transcribe_once(self, audio_path: Path, model_name: str) -> TranscriptionResult:
        start = time.perf_counter()
        model = self._load_model(model_name)
        segments, info = model.transcribe(
            str(audio_path),
            language="en",
            vad_filter=True,
            beam_size=1,
            condition_on_previous_text=False,
        )
        text = " ".join(segment.text.strip() for segment in segments).strip()
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        logger.info(
            "Transcribed %.2fs audio in %sms using %s/%s",
            getattr(info, "duration", 0.0) or 0.0,
            elapsed_ms,
            self._device,
            self._compute_type,
        )
        return TranscriptionResult(
            text=text,
            duration_seconds=getattr(info, "duration", None),
            language=getattr(info, "language", None),
            elapsed_ms=elapsed_ms,
        )

    def transcribe(self, audio_path: Path, model_name: str) -> TranscriptionResult:
        try:
            return self._transcribe_once(audio_path, model_name)
        except RuntimeError as exc:
            message = str(exc).lower()
            cuda_runtime_problem = any(
                marker in message
                for marker in ["cublas", "cudnn", "cuda", "gpu", "library"]
            )
            if self._device == "cuda" and cuda_runtime_problem:
                logger.warning("CUDA STT failed (%s). Falling back to CPU/int8.", exc)
                self._force_cpu = True
                self._model = None
                self._model_name = None
                return self._transcribe_once(audio_path, model_name)
            raise
