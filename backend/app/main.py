from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, File, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from .actions.registry import ActionRegistry
from .audio_utils import cleanup_old_audio, ensure_data_dirs, safe_audio_path, save_upload_to_temp
from .config import (
    AUDIO_DIR,
    API_TOKEN,
    BACKEND_PORT,
    CORS_ORIGINS,
    EMBEDDING_MODEL,
    FRONTEND_PORT,
    MAX_MEMORY_ITEMS,
    MAX_RECENT_MESSAGES,
    PUBLIC_BASE_URL,
    STT_MODELS,
    TAILSCALE_URL,
)
from .instant import instant_companion_reply
from .memory import MemoryStore, extract_memory_candidates, normalize_space, semantic_rank
from .network import detect_lan_ipv4, is_local_host, join_url
from .ollama_client import OllamaClient
from .persona import build_system_prompt
from .schemas import (
    AppSettings,
    ConverseResponse,
    GreetingResponse,
    HealthResponse,
    HistoryResponse,
    MemoryCreate,
    MemoryItem,
    MemoryListResponse,
    MemoryUpdate,
    ModelInfo,
    NotesResponse,
    OllamaModelsResponse,
    PhoneSetupResponse,
    PhoneUrlItem,
    SettingsUpdate,
    STTModelsResponse,
    TextConverseRequest,
    TimingInfo,
    TTSPreviewRequest,
    TTSPreviewResponse,
    VoicesResponse,
    WakeDetectResponse,
)
from .stt import WhisperTranscriber
from .tts import TTSRegistry, TTSResult
from .wake import WakeRegistry
from .wake.fallback_stt import detect_wake_phrase as detect_wake_phrase_impl

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("aura")

app = FastAPI(title="AURA Local Companion", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

memory_store = MemoryStore()
ollama = OllamaClient()
transcriber = WhisperTranscriber()
tts = TTSRegistry()
wake_registry = WakeRegistry(transcriber)
actions = ActionRegistry(memory_store)
tts_audio_cache: dict[tuple[str, str, str, str], str] = {}


@app.middleware("http")
async def optional_api_token(request: Request, call_next):
    protected_path = request.url.path.startswith("/api/") or request.url.path == "/health"
    public_audio_path = request.url.path.startswith("/api/audio/")
    if API_TOKEN and request.method != "OPTIONS" and protected_path and not public_audio_path:
        supplied = request.headers.get("x-aura-token") or request.query_params.get("token")
        if supplied != API_TOKEN:
            return JSONResponse(status_code=401, content={"detail": "AURA API token required."})
    return await call_next(request)


@app.on_event("startup")
async def startup() -> None:
    ensure_data_dirs()
    memory_store.init_db()
    removed = cleanup_old_audio()
    logger.info("AURA backend started. Removed %s old audio files.", removed)
    asyncio.create_task(warm_selected_model_once())
    asyncio.create_task(warmup_runtime(background=True))


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    settings = await resolved_settings()
    models = await ollama.list_models()
    model_names = {model.name for model in models}
    ollama_online = bool(models) or await ollama.is_reachable()
    voices = tts.list_voices()
    tts_statuses = tts.status()
    semantic_available = EMBEDDING_MODEL in model_names
    warnings: list[str] = []

    if not ollama_online:
        warnings.append("Ollama is not reachable at localhost:11434.")
    if not models:
        warnings.append("No Ollama chat models are installed.")
    if not semantic_available:
        warnings.append("nomic-embed-text is not installed, so memory uses keyword fallback.")
    piper_status = next((item for item in tts_statuses if item.id == "piper"), None)
    selected_tts_available = next((item.available for item in tts_statuses if item.id == settings.tts_engine), False)
    wake_statuses = wake_registry.status()
    selected_wake_available = next(
        (bool(item["available"]) for item in wake_statuses if item["id"] == settings.wake_engine),
        settings.wake_engine == "stt_fallback",
    )
    if piper_status and not piper_status.available:
        warnings.append(piper_status.message)
    if not voices:
        warnings.append("No Piper voices are installed.")
    if settings.tts_engine != "piper" and not selected_tts_available:
        warnings.append(f"{settings.tts_engine} TTS is not available; Piper fallback will be used.")
    if settings.wake_engine != "stt_fallback" and not selected_wake_available:
        warnings.append("openWakeWord is not available for Aura yet; STT wake fallback will be used.")

    return HealthResponse(
        status="ok" if ollama_online else "degraded",
        ollama_online=ollama_online,
        selected_model=settings.ollama_model,
        stt_model=settings.stt_model,
        tts_available=bool(selected_tts_available or (piper_status and piper_status.available)),
        tts_engine=settings.tts_engine,
        tts_voice=settings.tts_voice,
        memory_enabled=settings.memory_enabled,
        semantic_memory_available=semantic_available,
        wake_engine=settings.wake_engine,
        wake_engine_available=selected_wake_available,
        websocket_available=True,
        public_base_url=PUBLIC_BASE_URL,
        security_status=security_status(PUBLIC_BASE_URL or settings.tailscale_url),
        token_required=bool(API_TOKEN),
        warnings=warnings,
    )


@app.get("/api/models/ollama", response_model=OllamaModelsResponse)
async def list_ollama_models() -> OllamaModelsResponse:
    settings = await resolved_settings()
    models = await ollama.list_models()
    return OllamaModelsResponse(
        models=models,
        selected=settings.ollama_model,
        reachable=bool(models) or await ollama.is_reachable(),
    )


@app.get("/api/models/stt", response_model=STTModelsResponse)
async def list_stt_models() -> STTModelsResponse:
    return STTModelsResponse(models=STT_MODELS, default="base.en")


@app.get("/api/voices", response_model=VoicesResponse)
async def list_voices() -> VoicesResponse:
    settings = await resolved_settings()
    voices = tts.list_voices()
    engine_statuses = tts.status()
    piper_available = next((item.available for item in engine_statuses if item.id == "piper"), False)
    instructions = [
        "Run: python backend/scripts/setup_models.py",
        "Optional Kokoro: python backend/scripts/setup_models.py --install-kokoro",
        "Recommended default voice: en_US-amy-medium",
        "If you already have Piper, set PIPER_EXE to its executable path.",
    ]
    message = ""
    if not voices:
        message = "No Piper voices were found under backend/data/voices."
    elif not piper_available:
        message = "Voices were found, but the Piper executable was not found."
    return VoicesResponse(
        voices=voices,
        piper_available=piper_available,
        engines=[item.model_dump() for item in engine_statuses],
        selected_engine=settings.tts_engine,
        message=message,
        setup_instructions=instructions if (not voices or not piper_available) else [],
    )


@app.get("/api/settings", response_model=AppSettings)
async def get_settings() -> AppSettings:
    return await resolved_settings()


@app.post("/api/settings", response_model=AppSettings)
async def update_settings(update: SettingsUpdate) -> AppSettings:
    current = memory_store.get_settings()
    payload = current.model_dump()
    for key, value in update.model_dump(exclude_unset=True).items():
        if value is not None:
            payload[key] = value

    if payload.get("wake_names"):
        payload["wake_names"] = [
            normalize_space(name)
            for name in payload["wake_names"]
            if normalize_space(name)
        ][:4]
    if not payload.get("wake_names"):
        payload["wake_names"] = ["Aura", "Hey Aura"]
    if payload.get("tailscale_url"):
        payload["tailscale_url"] = str(payload["tailscale_url"]).strip().rstrip("/")

    settings = AppSettings(**payload)
    if settings.ollama_model:
        installed_models = await ollama.list_models()
        installed = {model.name for model in installed_models}
        if installed and settings.ollama_model not in installed:
            settings.ollama_model = ollama.choose_default_model(installed_models)
    voice = tts.get_voice(settings.tts_engine, settings.tts_voice)
    if voice and settings.tts_voice != voice.id:
        settings.tts_voice = voice.id
    return memory_store.save_settings(settings)


@app.get("/api/greeting", response_model=GreetingResponse)
async def greeting() -> GreetingResponse:
    memories = memory_store.list_memories(limit=80)
    name = extract_user_name(memories)
    if name:
        return GreetingResponse(greeting=f"Hey {name}, I'm here.")
    if memories:
        return GreetingResponse(greeting="Welcome back. I'm here when you need me.")
    return GreetingResponse(greeting="I'm here. Just say Aura when you need me.")


@app.get("/api/history", response_model=HistoryResponse)
async def history() -> HistoryResponse:
    return HistoryResponse(messages=memory_store.history())


@app.get("/api/memories", response_model=MemoryListResponse)
async def list_memories() -> MemoryListResponse:
    semantic_available = await ollama.embedding_model_available()
    message = "" if semantic_available else "Semantic memory is not active. Run: ollama pull nomic-embed-text"
    return MemoryListResponse(
        memories=memory_store.list_memories(),
        semantic_memory_available=semantic_available,
        message=message,
    )


@app.post("/api/memories", response_model=MemoryItem)
async def create_memory(memory: MemoryCreate) -> MemoryItem:
    memory_id = memory_store.save_memory(memory.text, memory.importance, None, memory.pinned)
    if memory_id is None:
        raise HTTPException(status_code=400, detail="Memory was too short to save.")
    await embed_memory(memory_id, memory.text)
    item = memory_store.get_memory(memory_id)
    if not item:
        raise HTTPException(status_code=500, detail="Memory could not be loaded after saving.")
    return item


@app.patch("/api/memories/{memory_id}", response_model=MemoryItem)
async def update_memory(memory_id: int, update: MemoryUpdate) -> MemoryItem:
    item = memory_store.update_memory(
        memory_id,
        text=update.text,
        importance=update.importance,
        pinned=update.pinned,
    )
    if not item:
        raise HTTPException(status_code=404, detail="Memory not found.")
    if update.text:
        await embed_memory(memory_id, update.text)
        item = memory_store.get_memory(memory_id) or item
    return item


@app.delete("/api/memories/{memory_id}")
async def delete_memory(memory_id: int) -> dict[str, bool]:
    deleted = memory_store.delete_memory(memory_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Memory not found.")
    return {"deleted": True}


@app.get("/api/notes", response_model=NotesResponse)
async def list_notes() -> NotesResponse:
    return NotesResponse(notes=memory_store.list_notes())


@app.post("/api/warmup")
async def warmup() -> dict[str, object]:
    return await warmup_runtime(background=False)


@app.post("/api/tts/preview", response_model=TTSPreviewResponse)
async def preview_tts(request: TTSPreviewRequest) -> TTSPreviewResponse:
    settings = await resolved_settings()
    engine = request.engine or settings.tts_engine
    voice_id = request.voice_id or settings.tts_voice
    result = await asyncio.to_thread(tts.synthesize, request.text, engine, voice_id, "Short")
    return TTSPreviewResponse(
        audio_url=f"/api/audio/{result.audio_id}" if result.audio_id else None,
        engine=result.engine,
        voice_id=result.voice_id,
        elapsed_ms=result.elapsed_ms,
        error=result.error,
    )


@app.get("/api/phone-setup", response_model=PhoneSetupResponse)
async def phone_setup(request: Request) -> PhoneSetupResponse:
    settings = await resolved_settings()
    request_host = request.url.hostname or "127.0.0.1"
    local_frontend_url = f"http://127.0.0.1:{FRONTEND_PORT}"
    local_backend_url = f"http://127.0.0.1:{BACKEND_PORT}"
    request_backend_url = str(request.base_url).rstrip("/")
    lan_ip = detect_lan_ipv4()
    lan_frontend_url = f"http://{lan_ip}:{FRONTEND_PORT}" if lan_ip else ""
    lan_backend_url = f"http://{lan_ip}:{BACKEND_PORT}" if lan_ip else ""
    configured_tailscale = (settings.tailscale_url or TAILSCALE_URL).rstrip("/")
    tailscale_frontend_url, tailscale_backend_url = split_remote_urls(configured_tailscale)
    public_frontend_url, public_backend_url = split_remote_urls(PUBLIC_BASE_URL)

    urls: list[PhoneUrlItem] = [
        PhoneUrlItem(
            id="local",
            label="Local PC",
            frontend_url=local_frontend_url,
            backend_url=local_backend_url,
            usable_on_phone=False,
            secure_context=False,
            note="Works only on this PC.",
        )
    ]
    if lan_frontend_url and lan_backend_url:
        urls.append(
            PhoneUrlItem(
                id="lan",
                label="Same Wi-Fi LAN",
                frontend_url=lan_frontend_url,
                backend_url=lan_backend_url,
                usable_on_phone=True,
                secure_context=False,
                note="Use this QR when your iPhone and PC are on the same network. Safari microphone behavior can vary on plain HTTP.",
            )
        )
    if tailscale_frontend_url:
        urls.append(
            PhoneUrlItem(
                id="tailscale",
                label="Tailscale/private HTTPS",
                frontend_url=tailscale_frontend_url,
                backend_url=tailscale_backend_url,
                usable_on_phone=True,
                secure_context=tailscale_frontend_url.startswith("https://"),
                note="Best private remote option when Tailscale Serve provides HTTPS.",
            )
        )
    if public_frontend_url:
        urls.append(
            PhoneUrlItem(
                id="public",
                label="Public tunnel",
                frontend_url=public_frontend_url,
                backend_url=public_backend_url,
                usable_on_phone=True,
                secure_context=public_frontend_url.startswith("https://"),
                note="Protect public URLs with API token, passcode, and tunnel authentication.",
            )
        )

    if not is_local_host(request_host) and request_backend_url not in {local_backend_url, lan_backend_url}:
        request_frontend_url = f"{request.url.scheme}://{request_host}:{FRONTEND_PORT}"
        urls.append(
            PhoneUrlItem(
                id="current",
                label="Current host",
                frontend_url=request_frontend_url,
                backend_url=request_backend_url,
                usable_on_phone=True,
                secure_context=request.url.scheme == "https",
                note="Derived from the URL used to reach the backend.",
            )
        )

    recommended = next((item for item in urls if item.id == "public"), None)
    recommended = recommended or next((item for item in urls if item.id == "tailscale"), None)
    recommended = recommended or next((item for item in urls if item.id == "lan"), None)
    recommended = recommended or urls[0]

    return PhoneSetupResponse(
        frontend_url=recommended.frontend_url,
        backend_url=recommended.backend_url,
        local_frontend_url=local_frontend_url,
        local_backend_url=local_backend_url,
        lan_ip=lan_ip,
        lan_frontend_url=lan_frontend_url,
        lan_backend_url=lan_backend_url,
        tailscale_url=configured_tailscale,
        tailscale_frontend_url=tailscale_frontend_url,
        tailscale_backend_url=tailscale_backend_url,
        public_base_url=PUBLIC_BASE_URL,
        public_frontend_url=public_frontend_url,
        public_backend_url=public_backend_url,
        recommended_frontend_url=recommended.frontend_url,
        recommended_backend_url=recommended.backend_url,
        security_status=security_status(recommended.frontend_url),
        token_required=bool(API_TOKEN),
        urls=urls,
        lan_hint="Run .\\Start-Aura.ps1 -Lan, allow Windows Firewall private-network prompts, then scan the LAN QR.",
    )


@app.post("/api/wake-detect", response_model=WakeDetectResponse)
async def wake_detect(audio: UploadFile = File(...)) -> WakeDetectResponse:
    total_start = time.perf_counter()
    settings = await resolved_settings()
    temp_path: Path | None = None
    transcript = ""
    stt_ms = 0
    result = None

    try:
        temp_path = await save_upload_to_temp(audio)
        result = await asyncio.to_thread(
            wake_registry.detect_file,
            temp_path,
            settings.wake_engine,
            settings.stt_model,
            settings.wake_names,
            settings.wake_sensitivity,
        )
        transcript = result.transcript
        stt_ms = result.stt_ms
    finally:
        if temp_path:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass

    total_ms = int((time.perf_counter() - total_start) * 1000)
    return WakeDetectResponse(
        detected=bool(result and result.detected),
        transcript=transcript,
        command_text=result.command_text if result else "",
        wake_name=result.wake_name if result else "",
        confidence=result.confidence if result else 0,
        match_text=result.match_text if result else "",
        audio_received=bool(result and result.audio_received),
        engine=result.engine if result else settings.wake_engine,
        error=result.error if result else None,
        timings=TimingInfo(wake_detect_ms=total_ms, stt_ms=stt_ms, total_ms=total_ms),
    )


@app.post("/api/converse/text", response_model=ConverseResponse)
async def converse_text(request: TextConverseRequest) -> ConverseResponse:
    settings = await resolved_settings()
    return await run_companion_turn(
        transcript=strip_leading_wake_name(request.text, settings.wake_names),
        settings=settings,
        stt_ms=0,
        wake_detect_ms=request.wake_detect_ms,
        audio_capture_ms=request.audio_capture_ms,
    )


@app.post("/api/converse", response_model=ConverseResponse)
async def converse(audio: UploadFile = File(...)) -> ConverseResponse:
    total_start = time.perf_counter()
    settings = await resolved_settings()
    temp_path: Path | None = None
    stt_ms = 0
    stt_error = None
    transcript = ""

    try:
        temp_path = await save_upload_to_temp(audio)
        try:
            stt_result = await asyncio.to_thread(transcriber.transcribe, temp_path, settings.stt_model)
            transcript = stt_result.text
            stt_ms = stt_result.elapsed_ms
        except Exception as exc:
            stt_error = str(exc)
            logger.exception("Transcription failed")
    finally:
        if temp_path:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass

    response = await run_companion_turn(
        transcript=strip_leading_wake_name(transcript, settings.wake_names),
        settings=settings,
        stt_ms=stt_ms,
        wake_detect_ms=0,
        audio_capture_ms=0,
        stt_error=stt_error,
    )
    response.timings.total_ms = int((time.perf_counter() - total_start) * 1000)
    return response


@app.websocket("/ws/voice")
async def websocket_voice(websocket: WebSocket) -> None:
    if API_TOKEN and websocket.query_params.get("token") != API_TOKEN:
        await websocket.close(code=1008)
        return

    await websocket.accept()
    settings = await resolved_settings()
    mode = "wake"
    chunks: list[bytes] = []
    capture_started = time.perf_counter()
    wake_detect_ms = 0

    async def emit(event: str, **payload) -> None:
        await websocket.send_json({"event": event, **payload})

    async def run_turn_from_audio(audio_chunks: list[bytes], audio_capture_ms: int) -> None:
        if not audio_chunks:
            await emit("error", message="No audio chunks were received.")
            return
        path = save_ws_audio(audio_chunks)
        try:
            await emit("silence_detected")
            await emit("transcribing")
            stt_result = await asyncio.to_thread(transcriber.transcribe, path, settings.stt_model)
            transcript = strip_leading_wake_name(stt_result.text, settings.wake_names)
            await emit("transcript_ready", transcript=transcript, stt_ms=stt_result.elapsed_ms)
            await emit("thinking")
            response = await run_companion_turn(
                transcript=transcript,
                settings=settings,
                stt_ms=stt_result.elapsed_ms,
                wake_detect_ms=wake_detect_ms,
                audio_capture_ms=audio_capture_ms,
            )
            await emit("reply_ready", response=response.model_dump())
            if response.audio_url:
                await emit("speaking", audio_url=response.audio_url)
        except Exception as exc:
            logger.exception("WebSocket voice turn failed")
            await emit("error", message=str(exc))
        finally:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass

    try:
        await emit("wake_listening", transport="websocket")
        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                break

            if message.get("text") is not None:
                payload = json.loads(message["text"])
                message_type = payload.get("type")

                if message_type == "start":
                    settings = await resolved_settings()
                    mode = payload.get("mode", "wake")
                    chunks = []
                    capture_started = time.perf_counter()
                    await emit("wake_listening" if mode == "wake" else "recording", transport="websocket")
                elif message_type == "utterance_start":
                    mode = "recording"
                    chunks = []
                    wake_detect_ms = int(payload.get("wake_detect_ms") or 0)
                    capture_started = time.perf_counter()
                    await emit("recording")
                elif message_type == "utterance_end":
                    audio_capture_ms = int(payload.get("audio_capture_ms") or ((time.perf_counter() - capture_started) * 1000))
                    await run_turn_from_audio(chunks, audio_capture_ms)
                    chunks = []
                    mode = "wake"
                    await emit("wake_listening", transport="websocket")
                elif message_type == "text":
                    text = str(payload.get("text") or "")
                    await emit("thinking")
                    response = await run_companion_turn(
                        transcript=strip_leading_wake_name(text, settings.wake_names),
                        settings=settings,
                        stt_ms=0,
                        wake_detect_ms=int(payload.get("wake_detect_ms") or 0),
                        audio_capture_ms=int(payload.get("audio_capture_ms") or 0),
                    )
                    await emit("reply_ready", response=response.model_dump())
                    if response.audio_url:
                        await emit("speaking", audio_url=response.audio_url)
                elif message_type == "ping":
                    await emit("pong")
                continue

            data = message.get("bytes")
            if not data:
                continue

            if mode == "wake":
                path = save_ws_audio([data])
                try:
                    result = await asyncio.to_thread(
                        wake_registry.detect_file,
                        path,
                        settings.wake_engine,
                        settings.stt_model,
                        settings.wake_names,
                        settings.wake_sensitivity,
                    )
                    await emit(
                        "wake_listening",
                        transcript=result.transcript,
                        wake_detect_ms=result.elapsed_ms,
                        detected=result.detected,
                        confidence=result.confidence,
                        match_text=result.match_text,
                        audio_received=result.audio_received,
                        engine=result.engine,
                        error=result.error,
                    )
                    if result.detected:
                        wake_detect_ms = result.elapsed_ms
                        await emit(
                            "wake_detected",
                            transcript=result.transcript,
                            command_text=result.command_text,
                            wake_name=result.wake_name,
                            wake_detect_ms=result.elapsed_ms,
                            confidence=result.confidence,
                            match_text=result.match_text,
                        )
                        if result.command_text:
                            await emit("thinking")
                            response = await run_companion_turn(
                                transcript=result.command_text,
                                settings=settings,
                                stt_ms=0,
                                wake_detect_ms=result.elapsed_ms,
                                audio_capture_ms=0,
                            )
                            await emit("reply_ready", response=response.model_dump())
                            if response.audio_url:
                                await emit("speaking", audio_url=response.audio_url)
                        else:
                            mode = "recording"
                            chunks = []
                            capture_started = time.perf_counter()
                            await emit("recording")
                finally:
                    try:
                        path.unlink(missing_ok=True)
                    except OSError:
                        pass
            else:
                chunks.append(data)
    except WebSocketDisconnect:
        return


def save_ws_audio(chunks: list[bytes], suffix: str = ".webm") -> Path:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    path = AUDIO_DIR / f"ws-{uuid4().hex}{suffix}"
    with path.open("wb") as handle:
        for chunk in chunks:
            handle.write(chunk)
    return path


def split_remote_urls(base_url: str) -> tuple[str, str]:
    base = (base_url or "").rstrip("/")
    if not base:
        return "", ""
    if ":8000" in base:
        return base.replace(":8000", f":{FRONTEND_PORT}"), base
    if ":5173" in base:
        return base, base.replace(":5173", f":{BACKEND_PORT}")
    return base, base


def security_status(frontend_url: str) -> str:
    if not frontend_url:
        return "local"
    if "trycloudflare.com" in frontend_url or "cloudflare" in frontend_url:
        return "public tunnel warning"
    if "ts.net" in frontend_url or "tailscale" in frontend_url:
        return "tailscale/private"
    if frontend_url.startswith("https://"):
        return "public tunnel warning"
    if frontend_url.startswith("http://127.0.0.1") or frontend_url.startswith("http://localhost"):
        return "local only"
    return "LAN exposed"


@app.get("/api/audio/{audio_id}")
async def get_audio(audio_id: str) -> FileResponse:
    path = safe_audio_path(audio_id)
    if not path:
        raise HTTPException(status_code=404, detail="Audio file not found.")
    return FileResponse(path, media_type="audio/wav", filename=audio_id)


async def run_companion_turn(
    transcript: str,
    settings: AppSettings,
    stt_ms: int,
    wake_detect_ms: int = 0,
    audio_capture_ms: int = 0,
    stt_error: str | None = None,
) -> ConverseResponse:
    total_start = time.perf_counter()
    llm_ms = 0
    tts_ms = 0
    llm_error = None
    tts_error = None
    audio_url = None
    reply_text = ""
    used_memories: list[MemoryItem] = []
    action_results = []
    skip_memory_storage = False
    instant_turn = False

    transcript = normalize_space(transcript)
    conversation_id = memory_store.get_or_create_active_conversation()
    user_message_id = None
    recent = memory_store.recent_messages(recent_context_limit(settings))

    if transcript:
        user_message_id = memory_store.save_message(conversation_id, "user", transcript, stt_ms)

    if not transcript:
        reply_text = "I didn't catch that clearly. Give me another try?"
    else:
        memory_command = await handle_memory_command(transcript, user_message_id)
        if memory_command:
            reply_text, skip_memory_storage = memory_command
        else:
            intent = actions.detect(transcript)
            if intent:
                result = actions.execute(intent)
                action_results.append(result)
                reply_text = result.message
                if result.name == "take_note" and result.status == "executed":
                    skip_memory_storage = True

        if not reply_text:
            user_name = extract_user_name(memory_store.list_memories(limit=80))
            instant = instant_companion_reply(transcript, settings.wake_names, user_name)
            if instant:
                reply_text = instant.text
                skip_memory_storage = instant.skip_memory_storage
                instant_turn = True

        if not reply_text:
            used_memories = await retrieve_relevant_memories(transcript, settings)
            minimal_prompt = settings.speed_personality_mode in {"Instant", "Fast"}
            messages = [{"role": "system", "content": build_system_prompt(settings, used_memories, recent, minimal=minimal_prompt)}]
            messages.extend(
                {"role": item["role"], "content": item["content"]}
                for item in recent
                if item["role"] in {"user", "assistant"}
            )
            messages.append({"role": "user", "content": transcript})

            llm_start = time.perf_counter()
            try:
                chat_model = await select_chat_model(settings)
                if chat_model and chat_model != settings.ollama_model:
                    settings.ollama_model = chat_model
                    memory_store.save_settings(settings)
                reply_text = await ollama.chat(chat_model, messages, settings.reply_length, settings.speed_personality_mode)
            except Exception as exc:
                llm_error = str(exc)
                logger.exception("Ollama chat failed")
                reply_text = "I can hear you, but my local language model is not answering right now."
            llm_ms = int((time.perf_counter() - llm_start) * 1000)

    memory_store.save_message(conversation_id, "assistant", reply_text, llm_ms)

    if transcript and settings.memory_enabled and not skip_memory_storage:
        await persist_new_memories(transcript, reply_text, user_message_id)
        memory_store.summarize_older_history()

    tts_start = time.perf_counter()
    tts_result = await asyncio.to_thread(synthesize_reply, reply_text, settings, instant_turn)
    tts_ms = tts_result.elapsed_ms or int((time.perf_counter() - tts_start) * 1000)
    if tts_result.audio_id:
        audio_url = f"/api/audio/{tts_result.audio_id}"
    else:
        tts_error = tts_result.error

    total_ms = int((time.perf_counter() - total_start) * 1000)
    return ConverseResponse(
        transcript=transcript,
        reply_text=reply_text,
        audio_url=audio_url,
        used_memory_items=used_memories,
        actions=action_results,
        timings=TimingInfo(
            wake_detect_ms=wake_detect_ms,
            audio_capture_ms=audio_capture_ms,
            stt_ms=stt_ms,
            llm_first_token_ms=llm_ms,
            llm_total_ms=llm_ms,
            llm_ms=llm_ms,
            tts_ms=tts_ms,
            total_ms=total_ms,
        ),
        tts_error=tts_error,
        stt_error=stt_error,
        llm_error=llm_error,
    )


def recent_context_limit(settings: AppSettings) -> int:
    return {"Instant": 4, "Fast": 6, "Balanced": MAX_RECENT_MESSAGES}.get(settings.speed_personality_mode, 6)


async def select_chat_model(settings: AppSettings) -> str:
    models = await ollama.list_models()
    names = {model.name for model in models}
    if settings.speed_personality_mode in {"Instant", "Fast"}:
        fast_model = ollama.choose_fast_model(models)
        if fast_model:
            return fast_model
    if settings.ollama_model and settings.ollama_model in names:
        return settings.ollama_model
    return ollama.choose_default_model(models)


def synthesize_reply(reply_text: str, settings: AppSettings, instant_turn: bool = False) -> TTSResult:
    engine_id = settings.tts_engine
    voice_id = settings.tts_voice
    if instant_turn and settings.speed_personality_mode == "Instant":
        piper_voice = tts.get_voice("piper", None)
        if piper_voice:
            engine_id = "piper"
            voice_id = piper_voice.id

    selected_voice = tts.get_voice(engine_id, voice_id)
    resolved_voice_id = selected_voice.id if selected_voice else (voice_id or "")
    cache_key = (engine_id, resolved_voice_id, settings.reply_length, reply_text)
    if instant_turn:
        cached_audio_id = tts_audio_cache.get(cache_key)
        if cached_audio_id and safe_audio_path(cached_audio_id):
            return TTSResult(cached_audio_id, 0, None, engine_id, resolved_voice_id)

    result = tts.synthesize(reply_text, engine_id, resolved_voice_id, settings.reply_length)
    if instant_turn and result.audio_id:
        tts_audio_cache[(result.engine, result.voice_id or resolved_voice_id, settings.reply_length, reply_text)] = result.audio_id
        tts_audio_cache[cache_key] = result.audio_id
    return result


async def warm_selected_model_once() -> None:
    await asyncio.sleep(0.2)
    try:
        settings = await resolved_settings()
        chat_model = await select_chat_model(settings)
        if not chat_model:
            return
        await ollama.chat(
            chat_model,
            [
                {"role": "system", "content": "Reply with one short word."},
                {"role": "user", "content": "Warm up."},
            ],
            "Very short",
            settings.speed_personality_mode,
        )
        logger.info("Warmed Ollama model %s.", chat_model)
    except Exception as exc:
        logger.debug("Startup Ollama warmup failed: %s", exc)


async def warmup_runtime(background: bool = False) -> dict[str, object]:
    settings = await resolved_settings()
    if background and not settings.keep_model_warm:
        return {"started": False, "reason": "keep_model_warm disabled"}

    started = time.perf_counter()
    result: dict[str, object] = {"started": True, "ollama": "skipped", "tts": "skipped"}

    try:
        chat_model = await select_chat_model(settings)
        if chat_model:
            await ollama.chat(
                chat_model,
                [
                    {"role": "system", "content": "Reply with one short word."},
                    {"role": "user", "content": "Warm up."},
                ],
                "Very short",
                settings.speed_personality_mode,
            )
            result["ollama"] = chat_model
    except Exception as exc:
        result["ollama_error"] = str(exc)

    try:
        tts_result = await asyncio.to_thread(
            tts.synthesize,
            "Ready.",
            settings.tts_engine,
            settings.tts_voice,
            "Very short",
        )
        result["tts"] = {
            "engine": tts_result.engine,
            "voice_id": tts_result.voice_id,
            "elapsed_ms": tts_result.elapsed_ms,
            "error": tts_result.error,
        }
        if tts_result.audio_id:
            audio_path = safe_audio_path(tts_result.audio_id)
            if audio_path:
                audio_path.unlink(missing_ok=True)
    except Exception as exc:
        result["tts_error"] = str(exc)

    result["elapsed_ms"] = int((time.perf_counter() - started) * 1000)

    if background and settings.keep_model_warm:
        asyncio.create_task(keep_model_warm_loop())
    return result


async def keep_model_warm_loop() -> None:
    while True:
        await asyncio.sleep(180)
        settings = await resolved_settings()
        if not settings.keep_model_warm:
            return
        try:
            chat_model = await select_chat_model(settings)
            if chat_model:
                await ollama.chat(
                    chat_model,
                    [
                        {"role": "system", "content": "Reply with one word."},
                        {"role": "user", "content": "ping"},
                    ],
                    "Very short",
                    settings.speed_personality_mode,
                )
        except Exception as exc:
            logger.debug("Keep-warm ping failed: %s", exc)


async def resolved_settings() -> AppSettings:
    settings = memory_store.get_settings()
    changed = False
    models: list[ModelInfo] = []

    if not settings.ollama_model:
        models = await ollama.list_models()
        selected = ollama.choose_default_model(models)
        if selected:
            settings.ollama_model = selected
            changed = True

    if not settings.tts_voice:
        voice = tts.get_voice(settings.tts_engine, None) or tts.get_voice("piper", None)
        if voice:
            settings.tts_voice = voice.id
            changed = True

    if not settings.wake_names:
        settings.wake_names = ["Aura", "Hey Aura"]
        changed = True

    if TAILSCALE_URL and not settings.tailscale_url:
        settings.tailscale_url = TAILSCALE_URL
        changed = True

    if changed:
        memory_store.save_settings(settings)
    return settings


async def retrieve_relevant_memories(query: str, settings: AppSettings) -> list[MemoryItem]:
    if not settings.memory_enabled:
        return []

    influence_limit = {"low": 3, "medium": MAX_MEMORY_ITEMS, "high": 8}.get(settings.memory_influence, MAX_MEMORY_ITEMS)
    pinned_limit = {"low": 1, "medium": 2, "high": 4}.get(settings.memory_influence, 2)
    if settings.speed_personality_mode == "Instant":
        influence_limit = min(influence_limit, 3)
        pinned_limit = min(pinned_limit, 1)
    elif settings.speed_personality_mode == "Fast":
        influence_limit = min(influence_limit, 4)
        pinned_limit = min(pinned_limit, 2)
    pinned = [item for item in memory_store.list_memories(limit=30) if item.pinned][:pinned_limit]
    models = await ollama.list_models()
    if await ollama.embedding_model_available(models):
        query_vector = await ollama.embed(query)
        if query_vector:
            memories = memory_store.memories_with_embeddings(EMBEDDING_MODEL)
            ranked = semantic_rank(memories, query_vector, influence_limit)
            combined = unique_memories(pinned + ranked)[:influence_limit]
            if combined:
                memory_store.mark_memories_used(item.id for item in combined)
                return combined

    fallback = memory_store.keyword_memories(query, influence_limit)
    combined = unique_memories(pinned + fallback)[:influence_limit]
    memory_store.mark_memories_used(item.id for item in combined)
    return combined


async def persist_new_memories(
    transcript: str,
    reply_text: str,
    source_message_id: int | None,
) -> None:
    candidates = extract_memory_candidates(transcript, reply_text)
    if not candidates:
        return

    embedding_available = await ollama.embedding_model_available()
    for candidate in candidates:
        memory_id = memory_store.save_memory(candidate.text, candidate.importance, source_message_id)
        if memory_id and embedding_available:
            vector = await ollama.embed(candidate.text)
            if vector:
                memory_store.save_embedding(memory_id, EMBEDDING_MODEL, vector)


async def embed_memory(memory_id: int, text: str) -> None:
    if not await ollama.embedding_model_available():
        return
    vector = await ollama.embed(text)
    if vector:
        memory_store.save_embedding(memory_id, EMBEDDING_MODEL, vector)


async def handle_memory_command(
    transcript: str,
    source_message_id: int | None,
) -> tuple[str, bool] | None:
    lower = transcript.lower()

    if "what do you remember about me" in lower or "what do you remember" in lower:
        memories = memory_store.list_memories(limit=8)
        if not memories:
            return ("I don't have much saved yet. Tell me what matters and I'll keep it close.", True)
        lines = "; ".join(memory.text for memory in memories[:5])
        return (f"I remember this: {lines}", True)

    if "don't remember this" in lower or "do not remember this" in lower:
        return ("Got it. I won't save that as a memory.", True)

    if "forget that" in lower or "forget this" in lower or "forget the last memory" in lower:
        deleted = memory_store.delete_latest_memory()
        if deleted:
            return ("Done. I forgot the last saved memory.", True)
        return ("I don't have a saved memory to forget yet.", True)

    if re.search(r"\bremember\s+(?:this|that)\s+as\s+(?:a\s+)?note\b", transcript, flags=re.IGNORECASE):
        return None

    remember_match = re.search(r"\bremember\s+(?:this|that)\s*[:,-]?\s*(.+)", transcript, flags=re.IGNORECASE)
    if remember_match:
        memory_text = normalize_space(remember_match.group(1))
        if len(memory_text) < 4:
            return ("Tell me the thing after 'remember this' and I'll save it.", True)
        memory_id = memory_store.save_memory(f"User wants remembered: {memory_text}", 0.8, source_message_id, pinned=False)
        if memory_id:
            await embed_memory(memory_id, memory_text)
        return ("I'll remember that.", True)

    update_match = re.search(r"\bupdate\s+(?:my\s+)?memory\s+about\s+(.+?)\s+(?:to|as)\s+(.+)", transcript, flags=re.IGNORECASE)
    if update_match:
        topic = normalize_space(update_match.group(1)).lower()
        new_text = normalize_space(update_match.group(2))
        candidates = memory_store.keyword_memories(topic, limit=1)
        if not candidates:
            memory_id = memory_store.save_memory(f"User updated memory: {new_text}", 0.75, source_message_id)
            if memory_id:
                await embed_memory(memory_id, new_text)
            return ("I saved that as a new memory.", True)
        updated = memory_store.update_memory(candidates[0].id, text=f"User updated memory about {topic}: {new_text}", importance=max(candidates[0].importance, 0.75))
        if updated:
            await embed_memory(updated.id, updated.text)
            return ("Updated. I'll use the new version.", True)

    if "update that" in lower:
        return ("I can edit memories from the Memory panel too. For voice, say: update my memory about topic to new wording.", True)

    return None


def detect_wake_phrase(transcript: str, wake_names: list[str]) -> tuple[bool, str, str]:
    return detect_wake_phrase_impl(transcript, wake_names)


def strip_leading_wake_name(text: str, wake_names: list[str]) -> str:
    cleaned = normalize_space(text)
    for wake_name in sorted(wake_names or ["Aura"], key=len, reverse=True):
        escaped = re.escape(wake_name).replace("\\ ", r"\s+")
        cleaned = re.sub(rf"^\s*{escaped}\s*[,.:;-]?\s*", "", cleaned, flags=re.IGNORECASE)
    return normalize_space(cleaned)


def extract_user_name(memories: list[MemoryItem]) -> str | None:
    for memory in memories:
        match = re.search(r"\bmy name is\s+([A-Z][a-zA-Z'-]{1,30})", memory.text, flags=re.IGNORECASE)
        if match:
            return match.group(1).capitalize()
        match = re.search(r"\bcall me\s+([A-Z][a-zA-Z'-]{1,30})", memory.text, flags=re.IGNORECASE)
        if match:
            return match.group(1).capitalize()
    return None


def unique_memories(memories: list[MemoryItem]) -> list[MemoryItem]:
    seen: set[int] = set()
    output: list[MemoryItem] = []
    for memory in memories:
        if memory.id in seen:
            continue
        seen.add(memory.id)
        output.append(memory)
    return output
