export type AppStatus =
  | 'Idle'
  | 'Wake'
  | 'Listening'
  | 'Transcribing'
  | 'Thinking'
  | 'Speaking'
  | 'Error'

export type InputMode = 'push' | 'wake'
export type VoiceTransport = 'http' | 'websocket'

export type AppSettings = {
  ollama_model: string
  stt_model: 'tiny.en' | 'base.en' | 'small.en' | 'medium.en'
  tts_voice: string
  companion_style: 'Warm' | 'Witty' | 'Calm' | 'Direct' | 'Curious'
  companion_mode:
    | 'Natural Companion'
    | 'Witty Friend'
    | 'Calm Presence'
    | 'Curious Partner'
    | 'Soft Roleplay'
    | 'Cinematic Companion'
  roleplay_intensity: 'Off' | 'Light' | 'Medium'
  reply_length: 'Very short' | 'Short' | 'Normal'
  memory_enabled: boolean
  memory_influence: 'low' | 'medium' | 'high'
  auto_stop_enabled: boolean
  wake_mode_enabled: boolean
  wake_names: string[]
  wake_engine: 'stt_fallback' | 'openwakeword'
  wake_sensitivity: 'low' | 'medium' | 'high'
  auto_return_to_wake: boolean
  follow_up_window_seconds: 0 | 5 | 10 | 20
  voice_transport: VoiceTransport
  tts_engine: 'piper' | 'kokoro'
  tailscale_url: string
  phone_mode_enabled: boolean
  keep_model_warm: boolean
  speed_personality_mode: 'Instant' | 'Fast' | 'Balanced'
  debug_enabled: boolean
}

export type ModelInfo = {
  name: string
  size?: number | null
  modified_at?: string | null
  family?: string | null
}

export type VoiceInfo = {
  id: string
  name: string
  model_path: string
  config_path?: string | null
  engine: string
}

export type VoiceEngineStatus = {
  id: string
  name: string
  available: boolean
  message: string
}

export type HealthResponse = {
  status: string
  ollama_online: boolean
  selected_model: string
  stt_model: string
  tts_available: boolean
  tts_engine: string
  tts_voice: string
  memory_enabled: boolean
  semantic_memory_available: boolean
  wake_engine: string
  wake_engine_available: boolean
  websocket_available: boolean
  public_base_url: string
  security_status: string
  token_required: boolean
  warnings: string[]
}

export type TimingInfo = {
  wake_detect_ms: number
  audio_capture_ms: number
  stt_ms: number
  llm_first_token_ms: number
  llm_total_ms: number
  audio_playback_ready_ms: number
  llm_ms: number
  tts_ms: number
  total_ms: number
}

export type MemoryItem = {
  id: number
  text: string
  importance: number
  score?: number | null
  pinned: boolean
  created_at?: string | null
  last_used_at?: string | null
}

export type ActionResult = {
  name: string
  status: 'executed' | 'confirmation_required' | 'not_available' | 'ignored'
  message: string
  data: Record<string, unknown>
}

export type ConverseResponse = {
  transcript: string
  reply_text: string
  audio_url?: string | null
  used_memory_items: MemoryItem[]
  actions: ActionResult[]
  timings: TimingInfo
  tts_error?: string | null
  stt_error?: string | null
  llm_error?: string | null
}

export type WakeDetectResponse = {
  detected: boolean
  transcript: string
  command_text: string
  wake_name: string
  confidence: number
  match_text: string
  audio_received: boolean
  engine: string
  error?: string | null
  timings: TimingInfo
}

export type HistoryMessage = {
  id: number
  role: 'user' | 'assistant' | 'system'
  content: string
  created_at: string
}

export type NoteItem = {
  id: number
  text: string
  created_at: string
}

export type TTSPreviewResponse = {
  audio_url?: string | null
  engine: string
  voice_id: string
  elapsed_ms: number
  error?: string | null
}

export type PhoneSetupResponse = {
  frontend_url: string
  backend_url: string
  local_frontend_url: string
  local_backend_url: string
  lan_ip: string
  lan_frontend_url: string
  lan_backend_url: string
  tailscale_url: string
  tailscale_frontend_url: string
  tailscale_backend_url: string
  public_base_url: string
  public_frontend_url: string
  public_backend_url: string
  recommended_frontend_url: string
  recommended_backend_url: string
  security_status: string
  token_required: boolean
  urls: PhoneUrlItem[]
  lan_hint: string
}

export type PhoneUrlItem = {
  id: string
  label: string
  frontend_url: string
  backend_url: string
  usable_on_phone: boolean
  secure_context: boolean
  note: string
}

export type VoiceEvent =
  | {
      event: 'wake_listening'
      transcript?: string
      wake_detect_ms?: number
      detected?: boolean
      transport?: string
      confidence?: number
      match_text?: string
      audio_received?: boolean
      engine?: string
      error?: string | null
    }
  | {
      event: 'wake_detected'
      transcript: string
      command_text: string
      wake_name: string
      wake_detect_ms: number
      confidence?: number
      match_text?: string
    }
  | { event: 'recording' }
  | { event: 'silence_detected' }
  | { event: 'partial_transcript'; transcript: string }
  | { event: 'transcribing' }
  | { event: 'transcript_ready'; transcript: string; stt_ms: number }
  | { event: 'thinking' }
  | { event: 'reply_ready'; response: ConverseResponse }
  | { event: 'speaking'; audio_url: string }
  | { event: 'error'; message: string }
  | { event: 'pong' }
