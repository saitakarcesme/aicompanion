from __future__ import annotations

import re
import time
from difflib import SequenceMatcher
from pathlib import Path

from .base import BaseWakeEngine, WakeDetectionResult
from ..memory import normalize_space
from ..stt import WhisperTranscriber


class STTFallbackWakeEngine(BaseWakeEngine):
    engine_id = "stt_fallback"
    display_name = "STT fallback"

    def __init__(self, transcriber: WhisperTranscriber, stt_model: str = "base.en") -> None:
        self.transcriber = transcriber
        self.stt_model = stt_model

    def available(self) -> tuple[bool, str]:
        return True, "Uses faster-whisper rolling chunks. Reliable, but not as fast as a trained wake-word model."

    def detect_file(self, audio_path: Path, wake_names: list[str], sensitivity: str) -> WakeDetectionResult:
        start = time.perf_counter()
        stt = self.transcriber.transcribe(audio_path, self.stt_model)
        detected, command_text, wake_name, confidence, match_text = detect_wake_phrase_details(stt.text, wake_names, sensitivity)
        elapsed = int((time.perf_counter() - start) * 1000)
        return WakeDetectionResult(
            detected=detected,
            transcript=stt.text,
            command_text=command_text,
            wake_name=wake_name,
            elapsed_ms=elapsed,
            stt_ms=stt.elapsed_ms,
            engine=self.engine_id,
            confidence=confidence,
            match_text=match_text,
            audio_received=audio_path.exists() and audio_path.stat().st_size > 0,
        )


def detect_wake_phrase(transcript: str, wake_names: list[str], sensitivity: str = "medium") -> tuple[bool, str, str]:
    detected, command, wake_name, _, _ = detect_wake_phrase_details(transcript, wake_names, sensitivity)
    return detected, command, wake_name


def detect_wake_phrase_details(transcript: str, wake_names: list[str], sensitivity: str = "medium") -> tuple[bool, str, str, float, str]:
    if not transcript.strip():
        return False, "", "", 0, ""

    normalized = normalize_wake_text(transcript)
    candidates = wake_candidates(wake_names)
    threshold = {"low": 0.9, "medium": 0.78, "high": 0.66}.get(sensitivity, 0.78)

    for candidate, canonical in candidates:
        escaped = re.escape(candidate).replace("\\ ", r"\s+")
        match = re.search(rf"\b{escaped}\b", normalized)
        if match:
            command = command_after_match(transcript, normalized, match.end())
            return True, command, canonical, 1.0, candidate

    words = normalized.split()
    max_window = min(3, max(1, len(words)))
    best: tuple[float, str, str, int] = (0, "", "", 0)
    for start_index in range(len(words)):
        for window_size in range(1, max_window + 1):
            phrase = " ".join(words[start_index : start_index + window_size])
            if not phrase:
                continue
            end_char = len(" ".join(words[: start_index + window_size]))
            for candidate, canonical in candidates:
                score = SequenceMatcher(None, phrase, candidate).ratio()
                if score > best[0]:
                    best = (score, phrase, canonical, end_char)

    if best[0] >= threshold:
        command = command_after_match(transcript, normalized, best[3])
        return True, command, best[2], best[0], best[1]
    return False, "", "", best[0], best[1]


def wake_candidates(wake_names: list[str]) -> list[tuple[str, str]]:
    names = wake_names or ["Aura", "Hey Aura"]
    output: list[tuple[str, str]] = []
    for name in sorted(names, key=len, reverse=True):
        normalized = normalize_wake_text(name)
        variants = {
            normalized,
            normalized.replace("aurora", "aura"),
            normalized.replace("aura", "aurora"),
            normalized.replace("aura", "ora"),
            f"hey {normalized}" if not normalized.startswith("hey ") else normalized,
        }
        for variant in sorted(variants, key=len, reverse=True):
            if variant.strip():
                output.append((variant.strip(), name))
    output.extend([("ora", "Aura"), ("aurora", "Aura"), ("hey aurora", "Hey Aura")])
    seen: set[str] = set()
    unique: list[tuple[str, str]] = []
    for candidate, canonical in sorted(output, key=lambda item: len(item[0]), reverse=True):
        if candidate in seen:
            continue
        seen.add(candidate)
        unique.append((candidate, canonical))
    return unique


def normalize_wake_text(text: str) -> str:
    cleaned = text.lower()
    cleaned = cleaned.replace("hey, aura", "hey aura")
    cleaned = re.sub(r"[^a-z0-9\s]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def command_after_match(original: str, normalized: str, normalized_end: int) -> str:
    if not normalized:
        return ""
    ratio = len(original) / max(len(normalized), 1)
    start = min(len(original), int(normalized_end * ratio))
    command = original[start:].strip(" ,.!?:;-")
    return normalize_space(command)
