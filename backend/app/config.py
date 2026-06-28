from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "AURA Local Companion"
BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
AUDIO_DIR = DATA_DIR / "audio"
VOICE_DIR = DATA_DIR / "voices"
VENDOR_DIR = BASE_DIR / "vendor"
DB_PATH = DATA_DIR / "aura.sqlite"

OLLAMA_BASE_URL = os.getenv("AURA_OLLAMA_URL", "http://localhost:11434").rstrip("/")
EMBEDDING_MODEL = os.getenv("AURA_EMBEDDING_MODEL", "nomic-embed-text")
PUBLIC_BASE_URL = os.getenv("AURA_PUBLIC_BASE_URL", "").rstrip("/")
TAILSCALE_URL = os.getenv("AURA_TAILSCALE_URL", "").rstrip("/")
API_TOKEN = os.getenv("AURA_API_TOKEN", "")
BACKEND_PORT = int(os.getenv("AURA_BACKEND_PORT", "8000"))
FRONTEND_PORT = int(os.getenv("AURA_FRONTEND_PORT", "5173"))

DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
_cors_env = os.getenv("AURA_CORS_ORIGINS", "")
CORS_ORIGINS = DEFAULT_CORS_ORIGINS + [
    origin.strip().rstrip("/")
    for origin in _cors_env.split(",")
    if origin.strip()
]

STT_MODELS = ["tiny.en", "base.en", "small.en", "medium.en"]
PERSONA_STYLES = ["Warm", "Witty", "Calm", "Direct", "Curious"]
COMPANION_MODES = [
    "Natural Companion",
    "Witty Friend",
    "Calm Presence",
    "Curious Partner",
    "Soft Roleplay",
    "Cinematic Companion",
]
REPLY_LENGTHS = ["Very short", "Short", "Normal"]
ROLEPLAY_INTENSITIES = ["Off", "Light", "Medium"]
VOICE_TRANSPORTS = ["http", "websocket"]
WAKE_ENGINES = ["stt_fallback", "openwakeword"]
WAKE_SENSITIVITIES = ["low", "medium", "high"]
TTS_ENGINES = ["piper", "kokoro"]
FOLLOW_UP_WINDOWS = [0, 5, 10, 20]
MEMORY_INFLUENCES = ["low", "medium", "high"]
SPEED_PERSONALITY_MODES = ["Instant", "Fast", "Balanced"]

PREFERRED_FAST_CHAT_MODELS = [
    "qwen3:1.7b",
    "qwen3:4b",
    "mistral:latest",
    "llama3.1:8b",
    "hermes3:8b",
]

PREFERRED_CHAT_MODELS = [
    "hermes3:8b",
    "llama3.1:8b-64k",
    "llama3.1:8b",
    "mistral:latest",
    "gemma3:12b-64k",
    "gemma3:12b",
    "qwen3:4b",
]

DEFAULT_SETTINGS = {
    "ollama_model": "",
    "stt_model": "base.en",
    "tts_voice": "",
    "companion_style": "Warm",
    "companion_mode": "Natural Companion",
    "roleplay_intensity": "Light",
    "reply_length": "Short",
    "memory_enabled": True,
    "memory_influence": "medium",
    "auto_stop_enabled": True,
    "wake_mode_enabled": False,
    "wake_names": ["Aura", "Hey Aura"],
    "wake_engine": "stt_fallback",
    "wake_sensitivity": "medium",
    "auto_return_to_wake": True,
    "follow_up_window_seconds": 5,
    "voice_transport": "http",
    "tts_engine": "piper",
    "tailscale_url": TAILSCALE_URL,
    "phone_mode_enabled": True,
    "keep_model_warm": False,
    "speed_personality_mode": "Fast",
    "debug_enabled": False,
}

MAX_RECENT_MESSAGES = 12
MAX_MEMORY_ITEMS = 5
MAX_AUDIO_AGE_HOURS = 12
