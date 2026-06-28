import type {
  AppSettings,
  ConverseResponse,
  HealthResponse,
  HistoryMessage,
  MemoryItem,
  ModelInfo,
  NoteItem,
  PhoneSetupResponse,
  TTSPreviewResponse,
  VoiceEngineStatus,
  VoiceInfo,
  VoiceEvent,
  WakeDetectResponse,
} from './types'
import { readStorage, removeStorage, writeStorage } from './storage'

const ENV_API_BASE = import.meta.env.VITE_API_BASE_URL ?? ''
const ENV_TOKEN = import.meta.env.VITE_AURA_API_TOKEN ?? ''
const API_BASE_KEY = 'aura-api-base'

export let API_BASE = resolveInitialApiBase()

export function getApiBase(): string {
  return API_BASE
}

export function setApiBase(value: string): string {
  API_BASE = normalizeApiBase(value)
  writeStorage(API_BASE_KEY, API_BASE)
  return API_BASE
}

export function clearApiBase(): string {
  removeStorage(API_BASE_KEY)
  API_BASE = resolveInitialApiBase(false)
  return API_BASE
}

function resolveInitialApiBase(allowStored = true): string {
  const params = new URLSearchParams(window.location.search)
  const queryApi = params.get('api') || params.get('backend')
  if (queryApi) {
    const normalized = normalizeApiBase(queryApi)
    writeStorage(API_BASE_KEY, normalized)
    return normalized
  }
  if (allowStored) {
    const stored = readStorage(API_BASE_KEY)
    if (stored) return normalizeApiBase(stored)
  }
  if (ENV_API_BASE) return normalizeApiBase(ENV_API_BASE)
  const host = window.location.hostname
  if (host && host !== 'localhost' && host !== '127.0.0.1') {
    return `${window.location.protocol}//${host}:8000`
  }
  return 'http://127.0.0.1:8000'
}

function normalizeApiBase(value: string): string {
  const trimmed = value.trim().replace(/\/+$/, '')
  if (!trimmed) return 'http://127.0.0.1:8000'
  if (/^https?:\/\//i.test(trimmed)) return trimmed
  return `http://${trimmed}`
}

export function getToken(): string {
  return readStorage('aura-api-token') || ENV_TOKEN
}

export function voiceWsUrl(): string {
  const base = API_BASE.replace(/^http/, 'ws')
  const token = getToken()
  return `${base}/ws/voice${token ? `?token=${encodeURIComponent(token)}` : ''}`
}

function authHeaders(extra?: HeadersInit): HeadersInit {
  const token = getToken()
  return token ? { ...extra, 'X-AURA-Token': token } : (extra ?? {})
}

async function readJson<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`
    try {
      const payload = await response.json()
      detail = payload.detail ?? detail
    } catch {
      detail = await response.text()
    }
    throw new Error(detail)
  }
  return response.json() as Promise<T>
}

export async function getHealth(): Promise<HealthResponse> {
  return readJson<HealthResponse>(await fetch(`${API_BASE}/health`, { headers: authHeaders() }))
}

export async function checkHealth(base = API_BASE): Promise<HealthResponse> {
  return readJson<HealthResponse>(await fetch(`${normalizeApiBase(base)}/health`, { headers: authHeaders() }))
}

export async function getGreeting(): Promise<string> {
  const payload = await readJson<{ greeting: string }>(await fetch(`${API_BASE}/api/greeting`, { headers: authHeaders() }))
  return payload.greeting
}

export async function getSettings(): Promise<AppSettings> {
  return readJson<AppSettings>(await fetch(`${API_BASE}/api/settings`, { headers: authHeaders() }))
}

export async function updateSettings(update: Partial<AppSettings>): Promise<AppSettings> {
  return readJson<AppSettings>(
    await fetch(`${API_BASE}/api/settings`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(update),
    }),
  )
}

export async function getOllamaModels(): Promise<{ models: ModelInfo[]; selected: string; reachable: boolean }> {
  return readJson(await fetch(`${API_BASE}/api/models/ollama`, { headers: authHeaders() }))
}

export async function getSttModels(): Promise<{ models: AppSettings['stt_model'][]; default: string }> {
  return readJson(await fetch(`${API_BASE}/api/models/stt`, { headers: authHeaders() }))
}

export async function getVoices(): Promise<{
  voices: VoiceInfo[]
  piper_available: boolean
  engines: VoiceEngineStatus[]
  selected_engine: string
  message: string
  setup_instructions: string[]
}> {
  return readJson(await fetch(`${API_BASE}/api/voices`, { headers: authHeaders() }))
}

export async function previewTts(text = "Hey, I'm Aura. I'm here when you need me."): Promise<TTSPreviewResponse> {
  return readJson(
    await fetch(`${API_BASE}/api/tts/preview`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ text }),
    }),
  )
}

export async function warmupRuntime(): Promise<{ elapsed_ms?: number; [key: string]: unknown }> {
  return readJson(
    await fetch(`${API_BASE}/api/warmup`, {
      method: 'POST',
      headers: authHeaders(),
    }),
  )
}

export async function getPhoneSetup(): Promise<PhoneSetupResponse> {
  return readJson(await fetch(`${API_BASE}/api/phone-setup`, { headers: authHeaders() }))
}

export async function getHistory(): Promise<HistoryMessage[]> {
  const payload = await readJson<{ messages: HistoryMessage[] }>(await fetch(`${API_BASE}/api/history`, { headers: authHeaders() }))
  return payload.messages
}

export async function getMemories(): Promise<{ memories: MemoryItem[]; semantic_memory_available: boolean; message: string }> {
  return readJson(await fetch(`${API_BASE}/api/memories`, { headers: authHeaders() }))
}

export async function createMemory(text: string, pinned = false): Promise<MemoryItem> {
  return readJson(
    await fetch(`${API_BASE}/api/memories`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ text, pinned, importance: pinned ? 0.9 : 0.7 }),
    }),
  )
}

export async function updateMemory(id: number, update: Partial<Pick<MemoryItem, 'text' | 'importance' | 'pinned'>>): Promise<MemoryItem> {
  return readJson(
    await fetch(`${API_BASE}/api/memories/${id}`, {
      method: 'PATCH',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(update),
    }),
  )
}

export async function deleteMemory(id: number): Promise<void> {
  await readJson<{ deleted: boolean }>(
    await fetch(`${API_BASE}/api/memories/${id}`, {
      method: 'DELETE',
      headers: authHeaders(),
    }),
  )
}

export async function getNotes(): Promise<NoteItem[]> {
  const payload = await readJson<{ notes: NoteItem[] }>(await fetch(`${API_BASE}/api/notes`, { headers: authHeaders() }))
  return payload.notes
}

export async function converse(blob: Blob): Promise<ConverseResponse> {
  const form = new FormData()
  const extension = blob.type.includes('ogg') ? 'ogg' : 'webm'
  form.append('audio', blob, `aura-recording.${extension}`)
  return readJson<ConverseResponse>(
    await fetch(`${API_BASE}/api/converse`, {
      method: 'POST',
      headers: authHeaders(),
      body: form,
    }),
  )
}

export async function converseText(text: string, wakeDetectMs = 0): Promise<ConverseResponse> {
  return readJson<ConverseResponse>(
    await fetch(`${API_BASE}/api/converse/text`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ text, wake_detect_ms: wakeDetectMs }),
    }),
  )
}

export function isVoiceEvent(value: unknown): value is VoiceEvent {
  return typeof value === 'object' && value !== null && 'event' in value
}

export async function detectWake(blob: Blob): Promise<WakeDetectResponse> {
  const form = new FormData()
  const extension = blob.type.includes('ogg') ? 'ogg' : 'webm'
  form.append('audio', blob, `aura-wake.${extension}`)
  return readJson<WakeDetectResponse>(
    await fetch(`${API_BASE}/api/wake-detect`, {
      method: 'POST',
      headers: authHeaders(),
      body: form,
    }),
  )
}
