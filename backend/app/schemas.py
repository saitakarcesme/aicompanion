from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

STTModel = Literal["tiny.en", "base.en", "small.en", "medium.en"]
CompanionStyle = Literal["Warm", "Witty", "Calm", "Direct", "Curious"]
CompanionMode = Literal[
    "Natural Companion",
    "Witty Friend",
    "Calm Presence",
    "Curious Partner",
    "Soft Roleplay",
    "Cinematic Companion",
]
RoleplayIntensity = Literal["Off", "Light", "Medium"]
ReplyLength = Literal["Very short", "Short", "Normal"]
VoiceTransport = Literal["http", "websocket"]
WakeEngine = Literal["stt_fallback", "openwakeword"]
WakeSensitivity = Literal["low", "medium", "high"]
TTSEngine = Literal["piper", "kokoro"]
MemoryInfluence = Literal["low", "medium", "high"]
SpeedPersonalityMode = Literal["Instant", "Fast", "Balanced"]


class AppSettings(BaseModel):
    ollama_model: str = ""
    stt_model: STTModel = "base.en"
    tts_voice: str = ""
    companion_style: CompanionStyle = "Warm"
    companion_mode: CompanionMode = "Natural Companion"
    roleplay_intensity: RoleplayIntensity = "Light"
    reply_length: ReplyLength = "Short"
    memory_enabled: bool = True
    memory_influence: MemoryInfluence = "medium"
    auto_stop_enabled: bool = True
    wake_mode_enabled: bool = False
    wake_names: list[str] = Field(default_factory=lambda: ["Aura", "Hey Aura"])
    wake_engine: WakeEngine = "stt_fallback"
    wake_sensitivity: WakeSensitivity = "medium"
    auto_return_to_wake: bool = True
    follow_up_window_seconds: Literal[0, 5, 10, 20] = 5
    voice_transport: VoiceTransport = "http"
    tts_engine: TTSEngine = "piper"
    tailscale_url: str = ""
    phone_mode_enabled: bool = True
    keep_model_warm: bool = False
    speed_personality_mode: SpeedPersonalityMode = "Fast"
    debug_enabled: bool = False


class SettingsUpdate(BaseModel):
    ollama_model: str | None = None
    stt_model: STTModel | None = None
    tts_voice: str | None = None
    companion_style: CompanionStyle | None = None
    companion_mode: CompanionMode | None = None
    roleplay_intensity: RoleplayIntensity | None = None
    reply_length: ReplyLength | None = None
    memory_enabled: bool | None = None
    memory_influence: MemoryInfluence | None = None
    auto_stop_enabled: bool | None = None
    wake_mode_enabled: bool | None = None
    wake_names: list[str] | None = None
    wake_engine: WakeEngine | None = None
    wake_sensitivity: WakeSensitivity | None = None
    auto_return_to_wake: bool | None = None
    follow_up_window_seconds: Literal[0, 5, 10, 20] | None = None
    voice_transport: VoiceTransport | None = None
    tts_engine: TTSEngine | None = None
    tailscale_url: str | None = None
    phone_mode_enabled: bool | None = None
    keep_model_warm: bool | None = None
    speed_personality_mode: SpeedPersonalityMode | None = None
    debug_enabled: bool | None = None


class ModelInfo(BaseModel):
    name: str
    size: int | None = None
    modified_at: str | None = None
    family: str | None = None


class VoiceInfo(BaseModel):
    id: str
    name: str
    model_path: str
    config_path: str | None = None
    engine: str = "piper"


class VoicesResponse(BaseModel):
    voices: list[VoiceInfo]
    piper_available: bool
    engines: list[dict[str, Any]] = Field(default_factory=list)
    selected_engine: str = "piper"
    message: str = ""
    setup_instructions: list[str] = Field(default_factory=list)


class TimingInfo(BaseModel):
    wake_detect_ms: int = 0
    audio_capture_ms: int = 0
    stt_ms: int = 0
    llm_first_token_ms: int = 0
    llm_total_ms: int = 0
    audio_playback_ready_ms: int = 0
    llm_ms: int = 0
    tts_ms: int = 0
    total_ms: int = 0


class MemoryItem(BaseModel):
    id: int
    text: str
    importance: float = 0.5
    score: float | None = None
    pinned: bool = False
    created_at: str | None = None
    last_used_at: str | None = None


class MemoryCreate(BaseModel):
    text: str = Field(min_length=2, max_length=2000)
    importance: float = Field(default=0.7, ge=0, le=1)
    pinned: bool = False


class MemoryUpdate(BaseModel):
    text: str | None = Field(default=None, min_length=2, max_length=2000)
    importance: float | None = Field(default=None, ge=0, le=1)
    pinned: bool | None = None


class MemoryListResponse(BaseModel):
    memories: list[MemoryItem]
    semantic_memory_available: bool
    message: str = ""


class NoteItem(BaseModel):
    id: int
    text: str
    created_at: str


class NotesResponse(BaseModel):
    notes: list[NoteItem]


class ActionResult(BaseModel):
    name: str
    status: Literal["executed", "confirmation_required", "not_available", "ignored"]
    message: str
    data: dict[str, Any] = Field(default_factory=dict)


class ConverseResponse(BaseModel):
    transcript: str
    reply_text: str
    audio_url: str | None = None
    used_memory_items: list[MemoryItem] = Field(default_factory=list)
    actions: list[ActionResult] = Field(default_factory=list)
    timings: TimingInfo
    tts_error: str | None = None
    stt_error: str | None = None
    llm_error: str | None = None


class HealthResponse(BaseModel):
    status: str
    ollama_online: bool
    selected_model: str
    stt_model: str
    tts_available: bool
    tts_engine: str = "piper"
    tts_voice: str
    memory_enabled: bool
    semantic_memory_available: bool
    wake_engine: str = "stt_fallback"
    wake_engine_available: bool = True
    websocket_available: bool = True
    public_base_url: str = ""
    security_status: str = "local"
    token_required: bool = False
    warnings: list[str] = Field(default_factory=list)


class HistoryMessage(BaseModel):
    id: int
    role: Literal["user", "assistant", "system"]
    content: str
    created_at: str


class HistoryResponse(BaseModel):
    messages: list[HistoryMessage]


class STTModelsResponse(BaseModel):
    models: list[str]
    default: str


class OllamaModelsResponse(BaseModel):
    models: list[ModelInfo]
    selected: str
    reachable: bool


class TextConverseRequest(BaseModel):
    text: str = Field(min_length=1, max_length=8000)
    wake_detect_ms: int = 0
    audio_capture_ms: int = 0


class WakeDetectResponse(BaseModel):
    detected: bool
    transcript: str
    command_text: str = ""
    wake_name: str = ""
    confidence: float = 0
    match_text: str = ""
    audio_received: bool = False
    engine: str = "stt_fallback"
    error: str | None = None
    timings: TimingInfo


class GreetingResponse(BaseModel):
    greeting: str


class TTSPreviewRequest(BaseModel):
    text: str = "Hey, I'm Aura. I'm here when you need me."
    engine: TTSEngine | None = None
    voice_id: str | None = None


class TTSPreviewResponse(BaseModel):
    audio_url: str | None = None
    engine: str
    voice_id: str
    elapsed_ms: int
    error: str | None = None


class VoiceEngineStatus(BaseModel):
    id: str
    name: str
    available: bool
    message: str = ""


class PhoneUrlItem(BaseModel):
    id: str
    label: str
    frontend_url: str
    backend_url: str
    usable_on_phone: bool
    secure_context: bool
    note: str = ""


class PhoneSetupResponse(BaseModel):
    frontend_url: str
    backend_url: str
    local_frontend_url: str = ""
    local_backend_url: str = ""
    lan_ip: str = ""
    lan_frontend_url: str = ""
    lan_backend_url: str = ""
    tailscale_url: str = ""
    tailscale_frontend_url: str = ""
    tailscale_backend_url: str = ""
    public_base_url: str
    public_frontend_url: str = ""
    public_backend_url: str = ""
    recommended_frontend_url: str = ""
    recommended_backend_url: str = ""
    security_status: str = "local"
    token_required: bool = False
    urls: list[PhoneUrlItem] = Field(default_factory=list)
    lan_hint: str = ""


class ErrorResponse(BaseModel):
    detail: str
    context: dict[str, Any] = Field(default_factory=dict)
