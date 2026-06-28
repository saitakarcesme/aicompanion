import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { CSSProperties, FormEvent } from 'react'
import {
  Brain,
  History,
  Loader2,
  NotebookPen,
  Pin,
  QrCode,
  Save,
  ShieldCheck,
  Trash2,
  Volume2,
  X,
  Zap,
} from 'lucide-react'
import QRCode from 'qrcode'
import './App.css'
import {
  API_BASE,
  checkHealth,
  converse,
  converseText,
  createMemory,
  deleteMemory,
  detectWake,
  getApiBase,
  getGreeting,
  getHealth,
  getHistory,
  getMemories,
  getNotes,
  getOllamaModels,
  getPhoneSetup,
  getSettings,
  getSttModels,
  getVoices,
  isVoiceEvent,
  previewTts,
  setApiBase,
  updateMemory,
  updateSettings,
  warmupRuntime,
  voiceWsUrl,
} from './api'
import { readStorage, removeStorage, writeStorage } from './storage'
import type {
  AppSettings,
  AppStatus,
  ConverseResponse,
  HealthResponse,
  HistoryMessage,
  InputMode,
  MemoryItem,
  ModelInfo,
  NoteItem,
  PhoneSetupResponse,
  TimingInfo,
  VoiceEngineStatus,
  VoiceEvent,
  VoiceInfo,
  WakeDetectResponse,
} from './types'

const DEFAULT_SETTINGS: AppSettings = {
  ollama_model: '',
  stt_model: 'base.en',
  tts_voice: '',
  companion_style: 'Warm',
  companion_mode: 'Natural Companion',
  roleplay_intensity: 'Light',
  reply_length: 'Short',
  memory_enabled: true,
  memory_influence: 'medium',
  auto_stop_enabled: true,
  wake_mode_enabled: false,
  wake_names: ['Aura', 'Hey Aura'],
  wake_engine: 'stt_fallback',
  wake_sensitivity: 'medium',
  auto_return_to_wake: true,
  follow_up_window_seconds: 5,
  voice_transport: 'http',
  tts_engine: 'piper',
  tailscale_url: '',
  phone_mode_enabled: true,
  keep_model_warm: false,
  speed_personality_mode: 'Fast',
  debug_enabled: false,
}

const BUSY_STATUSES: AppStatus[] = ['Transcribing', 'Thinking', 'Speaking']

function App() {
  const [status, setStatus] = useState<AppStatus>('Idle')
  const [inputMode, setInputMode] = useState<InputMode>(() => (readStorage('aura-input-mode') as InputMode) || 'wake')
  const [settings, setSettings] = useState<AppSettings>(DEFAULT_SETTINGS)
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [ollamaModels, setOllamaModels] = useState<ModelInfo[]>([])
  const [sttModels, setSttModels] = useState<AppSettings['stt_model'][]>(['tiny.en', 'base.en', 'small.en', 'medium.en'])
  const [voices, setVoices] = useState<VoiceInfo[]>([])
  const [voiceEngines, setVoiceEngines] = useState<VoiceEngineStatus[]>([])
  const [history, setHistory] = useState<HistoryMessage[]>([])
  const [memories, setMemories] = useState<MemoryItem[]>([])
  const [notes, setNotes] = useState<NoteItem[]>([])
  const [memoryMessage, setMemoryMessage] = useState('')
  const [greeting, setGreeting] = useState("I'm here. Just say Aura when you need me.")
  const [panel, setPanel] = useState<'settings' | 'memory' | 'history' | 'phone' | null>(null)
  const [lastTranscript, setLastTranscript] = useState('')
  const [lastReply, setLastReply] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [recording, setRecording] = useState(false)
  const [wakeEnabled, setWakeEnabled] = useState(false)
  const [inputLevel, setInputLevel] = useState(0)
  const [lastTimings, setLastTimings] = useState<TimingInfo | null>(null)
  const [wakeLog, setWakeLog] = useState<string[]>([])
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([])
  const [selectedMic, setSelectedMic] = useState(readStorage('aura-mic'))
  const [selectedOutput, setSelectedOutput] = useState(readStorage('aura-output'))
  const [newMemory, setNewMemory] = useState('')
  const [apiToken, setApiToken] = useState(readStorage('aura-api-token'))
  const [apiBaseInput, setApiBaseInput] = useState(getApiBase())
  const [backendSetupOpen, setBackendSetupOpen] = useState(false)
  const [phoneSetup, setPhoneSetup] = useState<PhoneSetupResponse | null>(null)
  const [qrUrl, setQrUrl] = useState('')
  const [phoneTestMessage, setPhoneTestMessage] = useState('')
  const [copyMessage, setCopyMessage] = useState('')
  const [previewingVoice, setPreviewingVoice] = useState(false)
  const [usedMemories, setUsedMemories] = useState<MemoryItem[]>([])
  const [pendingAudioUrl, setPendingAudioUrl] = useState('')
  const [partialTranscript, setPartialTranscript] = useState('')
  const [wakeDebug, setWakeDebug] = useState({
    permission: 'unknown',
    chunks: 0,
    backendChunks: 0,
    lastTranscript: '',
    confidence: 0,
    matchText: '',
    lastError: '',
    audioReceived: false,
  })
  const [localPasscode, setLocalPasscode] = useState(readStorage('aura-local-passcode'))
  const [passcodeEntry, setPasscodeEntry] = useState('')
  const [locked, setLocked] = useState(Boolean(readStorage('aura-local-passcode')))
  const [lockError, setLockError] = useState('')

  const streamRef = useRef<MediaStream | null>(null)
  const voiceSocketRef = useRef<WebSocket | null>(null)
  const pushRecorderRef = useRef<MediaRecorder | null>(null)
  const wakeRecorderRef = useRef<MediaRecorder | null>(null)
  const commandRecorderRef = useRef<MediaRecorder | null>(null)
  const chunksRef = useRef<BlobPart[]>([])
  const wakeBusyRef = useRef(false)
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const audioContextRef = useRef<AudioContext | null>(null)
  const silenceFrameRef = useRef<number | null>(null)
  const followUpTimerRef = useRef<number | null>(null)
  const speechHeardRef = useRef(false)
  const wakeCooldownUntilRef = useRef(0)
  const turnTimeoutRef = useRef<number | null>(null)
  const inputLevelRef = useRef(0)

  const microphones = devices.filter((device) => device.kind === 'audioinput')
  const outputs = devices.filter((device) => device.kind === 'audiooutput')
  const canChooseOutput = typeof HTMLMediaElement !== 'undefined' && 'setSinkId' in HTMLMediaElement.prototype
  const isBusy = BUSY_STATUSES.includes(status)
  const filteredVoices = useMemo(
    () => voices.filter((voice) => voice.engine === settings.tts_engine),
    [settings.tts_engine, voices],
  )
  const selectedEngineStatus = useMemo(
    () => voiceEngines.find((engine) => engine.id === settings.tts_engine),
    [settings.tts_engine, voiceEngines],
  )
  const memoryLabel = useMemo(() => {
    if (!settings.memory_enabled) return 'Memory off'
    return health?.semantic_memory_available ? 'Memory semantic' : 'Memory keyword'
  }, [health?.semantic_memory_available, settings.memory_enabled])

  const shortStatus = useMemo(() => {
    if (status === 'Wake') return 'Listening for my name...'
    if (status === 'Listening') return "I'm listening."
    if (status === 'Transcribing') return 'Catching that...'
    if (status === 'Thinking') return 'Thinking...'
    if (status === 'Speaking') return 'Speaking...'
    if (status === 'Error') return 'Something needs attention.'
    return inputMode === 'wake' ? 'Say "Aura" when you need me.' : 'Tap to talk.'
  }, [inputMode, status])

  const refreshAll = useCallback(async () => {
    const [
      settingsPayload,
      modelPayload,
      sttPayload,
      voicePayload,
      historyPayload,
      healthPayload,
      greetingPayload,
      memoryPayload,
      notesPayload,
      phonePayload,
    ] =
      await Promise.all([
        getSettings(),
        getOllamaModels(),
        getSttModels(),
        getVoices(),
        getHistory(),
        getHealth(),
        getGreeting(),
        getMemories(),
        getNotes(),
        getPhoneSetup(),
      ])
    setSettings(settingsPayload)
    setInputMode(settingsPayload.wake_mode_enabled ? 'wake' : readStorage('aura-input-mode') === 'push' ? 'push' : 'wake')
    setOllamaModels(modelPayload.models)
    setSttModels(sttPayload.models)
    setVoices(voicePayload.voices)
    setVoiceEngines(voicePayload.engines)
    setHistory(historyPayload)
    setHealth(healthPayload)
    setGreeting(greetingPayload)
    setMemories(memoryPayload.memories)
    setMemoryMessage(memoryPayload.message)
    setNotes(notesPayload)
    setPhoneSetup(phonePayload)
    setBackendSetupOpen(false)
    QRCode.toDataURL(phonePayload.recommended_frontend_url || phonePayload.frontend_url, {
      margin: 1,
      color: { dark: '#0f0f0d', light: '#fffaf0' },
      width: 220,
    })
      .then(setQrUrl)
      .catch(() => setQrUrl(''))
    if (voicePayload.message) setNotice(voicePayload.message)
  }, [])

  useEffect(() => {
    refreshAll().catch((err: unknown) => {
      setStatus('Error')
      setBackendSetupOpen(true)
      setError(err instanceof Error ? err.message : 'Could not reach the backend.')
    })
    refreshDevices().catch(() => undefined)
    return () => {
      stopSilenceDetection()
      stopWakeScanner()
      closeVoiceSocket()
      clearFollowUpTimer()
      clearTurnTimeout()
      stopTracks()
    }
  }, [refreshAll])

  async function refreshDevices() {
    if (!navigator.mediaDevices?.enumerateDevices) return
    setDevices(await navigator.mediaDevices.enumerateDevices())
  }

  async function refreshLightweight() {
    const [historyPayload, memoryPayload, notesPayload, healthPayload] = await Promise.all([
      getHistory(),
      getMemories(),
      getNotes(),
      getHealth(),
    ])
    setHistory(historyPayload)
    setMemories(memoryPayload.memories)
    setMemoryMessage(memoryPayload.message)
    setNotes(notesPayload)
    setHealth(healthPayload)
  }

  async function patchSettings(update: Partial<AppSettings>) {
    const next = await updateSettings(update)
    setSettings(next)
    getHealth().then(setHealth).catch(() => undefined)
    getPhoneSetup()
      .then((payload) => {
        setPhoneSetup(payload)
        return QRCode.toDataURL(payload.recommended_frontend_url || payload.frontend_url, {
          margin: 1,
          color: { dark: '#0f0f0d', light: '#fffaf0' },
          width: 220,
        })
      })
      .then(setQrUrl)
      .catch(() => undefined)
  }

  async function applyPreset(kind: 'instant' | 'ultra' | 'balanced') {
    const firstVoiceFor = (engine: AppSettings['tts_engine']) => voices.find((voice) => voice.engine === engine)?.id
    if (kind === 'instant' || kind === 'ultra') {
      const preferredFast = ['qwen3:1.7b', 'qwen3:4b', 'mistral:latest', 'llama3.1:8b', 'hermes3:8b']
      const fastModel =
        preferredFast.find((name) => ollamaModels.some((model) => model.name === name)) ||
        ollamaModels.find((model) => /1\.7b|(^|:)(3|4)b|mini|small|phi/i.test(model.name))?.name ||
        ollamaModels[0]?.name ||
        settings.ollama_model
      await patchSettings({
        ollama_model: fastModel,
        stt_model: 'tiny.en',
        reply_length: 'Very short',
        voice_transport: 'websocket',
        tts_engine: 'piper',
        tts_voice: firstVoiceFor('piper') || settings.tts_voice,
        memory_influence: kind === 'instant' ? 'low' : 'medium',
        roleplay_intensity: 'Light',
        follow_up_window_seconds: 10,
        keep_model_warm: true,
        speed_personality_mode: kind === 'instant' ? 'Instant' : 'Fast',
      })
      warmupRuntime().catch(() => undefined)
      setNotice(
        kind === 'instant'
          ? 'Instant Companion is on. Tiny casual turns will bypass the model.'
          : 'Ultra Fast preset applied. AURA will warm the selected local model in the background.',
      )
      return
    }

    const kokoroReady = voiceEngines.some((engine) => engine.id === 'kokoro' && engine.available)
    const nextEngine: AppSettings['tts_engine'] = kokoroReady ? 'kokoro' : 'piper'
    const balancedModel =
      ollamaModels.find((model) => model.name === 'gemma3:12b')?.name ||
      ollamaModels.find((model) => model.name === settings.ollama_model)?.name ||
      settings.ollama_model
    await patchSettings({
      ollama_model: balancedModel,
      stt_model: 'base.en',
      reply_length: 'Short',
      voice_transport: 'http',
      tts_engine: nextEngine,
      tts_voice: firstVoiceFor(nextEngine) || settings.tts_voice,
      memory_influence: 'high',
      roleplay_intensity: settings.roleplay_intensity === 'Off' ? 'Light' : settings.roleplay_intensity,
      keep_model_warm: true,
      speed_personality_mode: 'Balanced',
    })
    warmupRuntime().catch(() => undefined)
    setNotice(kokoroReady ? 'Balanced Companion preset applied with Kokoro.' : 'Balanced Companion preset applied with Piper.')
  }

  function setMode(mode: InputMode) {
    setInputMode(mode)
    writeStorage('aura-input-mode', mode)
    patchSettings({ wake_mode_enabled: mode === 'wake' }).catch(() => undefined)
    if (mode === 'push') {
      stopWakeMode()
    }
  }

  function saveLocalPasscode(value: string) {
    setLocalPasscode(value)
    if (value.trim()) {
      writeStorage('aura-local-passcode', value)
    } else {
      removeStorage('aura-local-passcode')
      setLocked(false)
    }
  }

  function unlock(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (passcodeEntry === localPasscode) {
      setLocked(false)
      setPasscodeEntry('')
      setLockError('')
      return
    }
    setLockError('That passcode did not match.')
  }

  function chooseMimeType() {
    const options = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus']
    return options.find((option) => MediaRecorder.isTypeSupported(option)) ?? ''
  }

  async function getAudioStream() {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error('This browser does not expose microphone capture.')
    }
    const audio: MediaTrackConstraints = {
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
    }
    if (selectedMic) audio.deviceId = { exact: selectedMic }
    const stream = await navigator.mediaDevices.getUserMedia({ audio })
    setWakeDebug((current) => ({ ...current, permission: 'granted' }))
    streamRef.current = stream
    await refreshDevices()
    return stream
  }

  async function handleOrbClick() {
    setError('')
    setNotice('')
    await unlockAudioPlayback()
    if (inputMode === 'wake') {
      if (wakeEnabled) {
        stopWakeMode()
      } else {
        await enableWakeMode()
      }
      return
    }
    if (recording) {
      stopPushRecording()
    } else {
      await startPushRecording()
    }
  }

  async function unlockAudioPlayback() {
    const AudioContextClass =
      window.AudioContext || (window as Window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
    if (!AudioContextClass) return
    const context = new AudioContextClass()
    if (context.state === 'suspended') {
      await context.resume().catch(() => undefined)
    }
    const buffer = context.createBuffer(1, 1, 22050)
    const source = context.createBufferSource()
    source.buffer = buffer
    source.connect(context.destination)
    source.start(0)
    setTimeout(() => context.close().catch(() => undefined), 120)
  }

  async function startPushRecording() {
    if (recording || isBusy) return
    if (settings.voice_transport === 'websocket') {
      try {
        await startPushRecordingWebSocket()
        return
      } catch (err) {
        appendWakeLog(`websocket fallback: ${err instanceof Error ? err.message : 'connection failed'}`)
        await patchSettings({ voice_transport: 'http' })
      }
    }

    const stream = await getAudioStream()
    const mimeType = chooseMimeType()
    const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined)
    pushRecorderRef.current = recorder
    chunksRef.current = []

    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) chunksRef.current.push(event.data)
    }
    recorder.onstop = () => {
      const blob = new Blob(chunksRef.current, { type: mimeType || 'audio/webm' })
      chunksRef.current = []
      stopSilenceDetection()
      stopTracks()
      setRecording(false)
      setInputLevel(0)
      if (blob.size > 0) {
        sendAudio(blob).catch(handleTurnError)
      } else {
        setStatus('Idle')
      }
    }

    recorder.start()
    setRecording(true)
    setStatus('Listening')
    if (settings.auto_stop_enabled) startSilenceDetection(stream, stopPushRecording)
  }

  async function startPushRecordingWebSocket() {
    if (recording || isBusy) return
    const stream = await getAudioStream()
    const socket = await openVoiceSocket()
    const mimeType = chooseMimeType()
    const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined)
    const pendingSends: Promise<void>[] = []
    let startedAt = performance.now()
    pushRecorderRef.current = recorder

    recorder.ondataavailable = (event) => {
      if (event.data.size <= 0 || socket.readyState !== WebSocket.OPEN) return
      const sendPromise = event.data.arrayBuffer().then((buffer) => {
        if (socket.readyState === WebSocket.OPEN) socket.send(buffer)
      })
      pendingSends.push(sendPromise)
    }

    recorder.onstop = () => {
      void (async () => {
        stopSilenceDetection()
        stopTracks()
        setRecording(false)
        setInputLevel(0)
        await Promise.allSettled(pendingSends)
        if (socket.readyState === WebSocket.OPEN) {
          socket.send(JSON.stringify({ type: 'utterance_end', audio_capture_ms: Math.round(performance.now() - startedAt) }))
        }
      })()
    }

    socket.send(JSON.stringify({ type: 'start', mode: 'recording' }))
    socket.send(JSON.stringify({ type: 'utterance_start', wake_detect_ms: 0 }))
    recorder.start(450)
    startedAt = performance.now()
    setRecording(true)
    setStatus('Listening')
    if (settings.auto_stop_enabled) startSilenceDetection(stream, stopPushRecording)
  }

  function stopPushRecording() {
    const recorder = pushRecorderRef.current
    if (recorder && recorder.state === 'recording') recorder.stop()
  }

  async function enableWakeMode() {
    if (wakeEnabled || isBusy) return
    const stream = await getAudioStream()
    setWakeEnabled(true)
    await patchSettings({ wake_mode_enabled: true })
    startWakeScanner(stream)
  }

  function stopWakeMode() {
    clearFollowUpTimer()
    stopWakeScanner()
    stopCommandRecording()
    stopSilenceDetection()
    closeVoiceSocket()
    stopTracks()
    setWakeEnabled(false)
    setRecording(false)
    setInputLevel(0)
    inputLevelRef.current = 0
    setStatus('Idle')
  }

  function startWakeScanner(stream: MediaStream) {
    stopWakeScanner()
    wakeBusyRef.current = false
    const mimeType = chooseMimeType()
    const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined)
    wakeRecorderRef.current = recorder
    setStatus('Wake')
    setWakeEnabled(true)

    recorder.ondataavailable = (event) => {
      if (event.data.size <= 0 || wakeBusyRef.current) return
      if (performance.now() < wakeCooldownUntilRef.current) return
      if (inputLevelRef.current < 0.012 && settings.wake_sensitivity !== 'high') return
      const blob = new Blob([event.data], { type: mimeType || 'audio/webm' })
      setWakeDebug((current) => ({ ...current, chunks: current.chunks + 1 }))
      wakeBusyRef.current = true
      detectWake(blob)
        .then((response) => handleWakeDetection(response, stream))
        .catch((err: unknown) => {
          const message = err instanceof Error ? err.message : 'Wake detection failed.'
          setWakeDebug((current) => ({ ...current, lastError: message }))
          appendWakeLog(message)
        })
        .finally(() => {
          wakeBusyRef.current = false
        })
    }

    recorder.start(settings.wake_sensitivity === 'high' ? 1200 : 1600)
    startSilenceDetection(stream, () => undefined)
  }

  function stopWakeScanner() {
    const recorder = wakeRecorderRef.current
    if (recorder && recorder.state !== 'inactive') recorder.stop()
    wakeRecorderRef.current = null
  }

  async function handleWakeDetection(response: WakeDetectResponse, stream: MediaStream) {
    const heard = response.transcript ? `"${response.transcript}"` : 'quiet'
    setWakeDebug((current) => ({
      ...current,
      backendChunks: current.backendChunks + 1,
      lastTranscript: response.transcript,
      confidence: response.confidence,
      matchText: response.match_text,
      audioReceived: response.audio_received,
      lastError: response.error || '',
    }))
    appendWakeLog(
      `${response.detected ? 'wake' : 'scan'} ${response.timings.wake_detect_ms}ms ${Math.round(response.confidence * 100)}% ${heard}`,
    )
    if (!response.detected) return

    wakeCooldownUntilRef.current = performance.now() + 2200
    stopWakeScanner()
    setStatus('Listening')
    playAck()
    if (response.command_text.trim().length > 2) {
      await sendTextCommand(response.command_text, response.timings.wake_detect_ms)
      return
    }
    startWakeCommandRecording(stream, response.timings.wake_detect_ms)
  }

  function startWakeCommandRecording(stream: MediaStream, wakeDetectMs: number, followUp = false) {
    const mimeType = chooseMimeType()
    const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined)
    commandRecorderRef.current = recorder
    chunksRef.current = []
    speechHeardRef.current = !followUp
    setRecording(true)
    setStatus('Listening')

    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) chunksRef.current.push(event.data)
    }
    recorder.onstop = () => {
      clearFollowUpTimer()
      const blob = new Blob(chunksRef.current, { type: mimeType || 'audio/webm' })
      chunksRef.current = []
      setRecording(false)
      stopSilenceDetection()
      if (followUp && !speechHeardRef.current) {
        returnToWakeOrIdle(false)
      } else if (blob.size > 0) {
        sendAudio(blob, wakeDetectMs).catch(handleTurnError)
      } else {
        returnToWakeOrIdle()
      }
    }

    recorder.start()
    startSilenceDetection(stream, () => {
      if (!followUp || speechHeardRef.current) stopCommandRecording()
    })
  }

  function stopCommandRecording() {
    const recorder = commandRecorderRef.current
    if (recorder && recorder.state === 'recording') recorder.stop()
  }

  async function sendAudio(blob: Blob, localWakeDetectMs = 0) {
    startTurnTimeout()
    if (settings.voice_transport === 'websocket') {
      try {
        await sendBlobViaWebSocket(blob, localWakeDetectMs)
        return
      } catch (err) {
        appendWakeLog(`websocket fallback: ${err instanceof Error ? err.message : 'connection failed'}`)
        await patchSettings({ voice_transport: 'http' })
      }
    }

    setStatus('Transcribing')
    const thinkingTimer = window.setTimeout(() => {
      setStatus((current) => (current === 'Transcribing' ? 'Thinking' : current))
    }, 900)
    try {
      const response = await converse(blob)
      window.clearTimeout(thinkingTimer)
      if (localWakeDetectMs && !response.timings.wake_detect_ms) {
        response.timings.wake_detect_ms = localWakeDetectMs
      }
      await handleConverseResponse(response)
    } catch (err) {
      window.clearTimeout(thinkingTimer)
      throw err
    }
  }

  async function sendBlobViaWebSocket(blob: Blob, localWakeDetectMs = 0) {
    startTurnTimeout()
    setStatus('Transcribing')
    const socket = await openVoiceSocket()
    socket.send(JSON.stringify({ type: 'start', mode: 'recording' }))
    socket.send(JSON.stringify({ type: 'utterance_start', wake_detect_ms: localWakeDetectMs }))
    socket.send(await blob.arrayBuffer())
    socket.send(JSON.stringify({ type: 'utterance_end', wake_detect_ms: localWakeDetectMs, audio_capture_ms: 0 }))
  }

  async function sendTextCommand(text: string, wakeDetectMs = 0) {
    startTurnTimeout()
    setStatus('Thinking')
    const response = await converseText(text, wakeDetectMs)
    await handleConverseResponse(response)
  }

  function closeVoiceSocket() {
    const socket = voiceSocketRef.current
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.close()
    }
    voiceSocketRef.current = null
  }

  function openVoiceSocket(): Promise<WebSocket> {
    closeVoiceSocket()
    return new Promise((resolve, reject) => {
      const socket = new WebSocket(voiceWsUrl())
      socket.binaryType = 'arraybuffer'
      let settled = false
      const timeoutId = window.setTimeout(() => {
        if (settled) return
        settled = true
        socket.close()
        reject(new Error('WebSocket timed out.'))
      }, 5000)

      socket.onopen = () => {
        window.clearTimeout(timeoutId)
        settled = true
        voiceSocketRef.current = socket
        appendWakeLog('websocket connected')
        resolve(socket)
      }
      socket.onerror = () => {
        window.clearTimeout(timeoutId)
        if (!settled) {
          settled = true
          reject(new Error('WebSocket connection failed.'))
        }
      }
      socket.onclose = () => {
        if (voiceSocketRef.current === socket) voiceSocketRef.current = null
      }
      socket.onmessage = (message) => {
        try {
          const payload: unknown = JSON.parse(String(message.data))
          if (isVoiceEvent(payload)) handleVoiceEvent(payload)
        } catch {
          appendWakeLog('websocket sent unreadable data')
        }
      }
    })
  }

  function handleVoiceEvent(event: VoiceEvent) {
    switch (event.event) {
      case 'wake_listening':
        if (event.transcript) appendWakeLog(`${event.detected ? 'wake' : 'ws scan'} ${event.wake_detect_ms ?? 0}ms "${event.transcript}"`)
        break
      case 'wake_detected':
        appendWakeLog(`wake ${event.wake_detect_ms}ms "${event.wake_name}"`)
        setStatus('Listening')
        playAck()
        break
      case 'recording':
        setStatus('Listening')
        break
      case 'silence_detected':
      case 'transcribing':
        setStatus('Transcribing')
        break
      case 'transcript_ready':
        setLastTranscript(event.transcript)
        setLastTimings((current) => ({ ...(current ?? emptyTimings()), stt_ms: event.stt_ms }))
        break
      case 'partial_transcript':
        setPartialTranscript(event.transcript)
        break
      case 'thinking':
        setStatus('Thinking')
        break
      case 'reply_ready':
        void handleConverseResponse(event.response).finally(() => {
          if (inputMode === 'push') closeVoiceSocket()
        })
        break
      case 'speaking':
        break
      case 'error':
        setStatus('Error')
        setError(event.message)
        break
      case 'pong':
        appendWakeLog('websocket pong')
        break
    }
  }

  async function handleConverseResponse(response: ConverseResponse) {
    clearTurnTimeout()
    setPartialTranscript('')
    setLastTranscript(response.transcript)
    setLastReply(response.reply_text)
    setLastTimings(response.timings)
    setUsedMemories(response.used_memory_items ?? [])
    setNotice(response.tts_error ?? response.llm_error ?? response.stt_error ?? '')
    refreshLightweight().catch(() => undefined)

    if (response.audio_url) {
      await playAudio(response.audio_url)
    } else {
      if (response.tts_error) {
        setStatus('Error')
        setError(response.tts_error)
      } else {
        returnToWakeOrIdle()
      }
    }
  }

  async function playAudio(audioUrl: string) {
    setStatus('Speaking')
    const audio = audioRef.current ?? new Audio()
    audioRef.current = audio
    const readyStart = performance.now()

    if (selectedOutput && canChooseOutput) {
      await (audio as HTMLAudioElement & { setSinkId: (id: string) => Promise<void> }).setSinkId(selectedOutput)
    }

    await new Promise<void>((resolve) => {
      audio.onloadeddata = () => {
        setLastTimings((current) =>
          current ? { ...current, audio_playback_ready_ms: Math.round(performance.now() - readyStart) } : current,
        )
      }
      audio.onended = () => {
        returnToWakeOrIdle(true)
        resolve()
      }
      audio.onerror = () => {
        setStatus('Error')
        setError('The reply audio could not be played.')
        resolve()
      }
      audio.src = `${API_BASE}${audioUrl}?t=${Date.now()}`
      audio.play().catch(() => {
        setStatus('Error')
        setPendingAudioUrl(audioUrl)
        setError('The browser blocked autoplay. Tap Play reply.')
        resolve()
      })
    })
  }

  async function playPendingAudio() {
    const url = pendingAudioUrl
    if (!url) return
    setPendingAudioUrl('')
    setError('')
    await unlockAudioPlayback()
    await playAudio(url)
  }

  async function playPreviewAudio(audioUrl: string) {
    const audio = new Audio(`${API_BASE}${audioUrl}?t=${Date.now()}`)
    if (selectedOutput && canChooseOutput) {
      await (audio as HTMLAudioElement & { setSinkId: (id: string) => Promise<void> }).setSinkId(selectedOutput)
    }
    await audio.play()
  }

  function returnToWakeOrIdle(allowFollowUp = false) {
    if (inputMode === 'wake' && streamRef.current) {
      if (allowFollowUp && settings.follow_up_window_seconds > 0) {
        startFollowUpWindow()
        return
      }
      if (settings.auto_return_to_wake) {
        startWakeScanner(streamRef.current)
        return
      }
    }
    setStatus('Idle')
  }

  function startFollowUpWindow() {
    if (!streamRef.current || settings.follow_up_window_seconds <= 0) {
      returnToWakeOrIdle(false)
      return
    }
    appendWakeLog(`follow-up ${settings.follow_up_window_seconds}s`)
    startWakeCommandRecording(streamRef.current, 0, true)
    clearFollowUpTimer()
    followUpTimerRef.current = window.setTimeout(() => stopCommandRecording(), settings.follow_up_window_seconds * 1000)
  }

  function clearFollowUpTimer() {
    if (followUpTimerRef.current) {
      window.clearTimeout(followUpTimerRef.current)
      followUpTimerRef.current = null
    }
  }

  async function handleVoicePreview() {
    setPreviewingVoice(true)
    setNotice('')
    try {
      const response = await previewTts()
      if (response.audio_url) {
        await playPreviewAudio(response.audio_url)
      } else {
        setNotice(response.error || 'Voice preview did not create audio.')
      }
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Voice preview failed.')
    } finally {
      setPreviewingVoice(false)
    }
  }

  function lockNow() {
    if (!localPasscode.trim()) return
    setLocked(true)
    setPasscodeEntry('')
    setPanel(null)
  }

  function emptyTimings(): TimingInfo {
    return {
      wake_detect_ms: 0,
      audio_capture_ms: 0,
      stt_ms: 0,
      llm_first_token_ms: 0,
      llm_total_ms: 0,
      audio_playback_ready_ms: 0,
      llm_ms: 0,
      tts_ms: 0,
      total_ms: 0,
    }
  }

  function latencyBottleneck(timings: TimingInfo) {
    const values = [
      ['wake', timings.wake_detect_ms],
      ['capture', timings.audio_capture_ms],
      ['STT', timings.stt_ms],
      ['LLM', timings.llm_total_ms || timings.llm_ms],
      ['TTS', timings.tts_ms],
      ['playback', timings.audio_playback_ready_ms],
    ] as const
    const [label, value] = values.reduce((best, item) => (item[1] > best[1] ? item : best), values[0])
    return `${label} (${value}ms)`
  }

  function startSilenceDetection(stream: MediaStream, onSilence: () => void) {
    stopSilenceDetection()
    const AudioContextClass =
      window.AudioContext || (window as Window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
    if (!AudioContextClass) return

    const context = new AudioContextClass()
    const source = context.createMediaStreamSource(stream)
    const analyser = context.createAnalyser()
    analyser.fftSize = 2048
    source.connect(analyser)
    audioContextRef.current = context

    const samples = new Float32Array(analyser.fftSize)
    const startedAt = performance.now()
    let quietSince: number | null = null

    const tick = () => {
      analyser.getFloatTimeDomainData(samples)
      const rms = Math.sqrt(samples.reduce((sum, sample) => sum + sample * sample, 0) / samples.length)
      const level = Math.min(1, rms * 18)
      inputLevelRef.current = level
      setInputLevel(level)
      const now = performance.now()
      if (now - startedAt > 180 && rms > 0.024) speechHeardRef.current = true

      if (now - startedAt > 900 && rms < 0.018) {
        quietSince ??= now
        if (now - quietSince > 1250) {
          onSilence()
          return
        }
      } else {
        quietSince = null
      }
      silenceFrameRef.current = requestAnimationFrame(tick)
    }
    silenceFrameRef.current = requestAnimationFrame(tick)
  }

  function stopSilenceDetection() {
    if (silenceFrameRef.current) {
      cancelAnimationFrame(silenceFrameRef.current)
      silenceFrameRef.current = null
    }
    audioContextRef.current?.close().catch(() => undefined)
    audioContextRef.current = null
  }

  function stopTracks() {
    streamRef.current?.getTracks().forEach((track) => track.stop())
    streamRef.current = null
  }

  function playAck() {
    const AudioContextClass =
      window.AudioContext || (window as Window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
    if (!AudioContextClass) return
    const context = new AudioContextClass()
    const oscillator = context.createOscillator()
    const gain = context.createGain()
    oscillator.frequency.value = 660
    gain.gain.value = 0.025
    oscillator.connect(gain)
    gain.connect(context.destination)
    oscillator.start()
    oscillator.stop(context.currentTime + 0.08)
    setTimeout(() => context.close().catch(() => undefined), 180)
  }

  function appendWakeLog(line: string) {
    setWakeLog((current) => [line, ...current].slice(0, 8))
  }

  function handleTurnError(err: unknown) {
    clearTurnTimeout()
    const message = err instanceof Error ? err.message : 'The backend did not respond.'
    if (message.toLowerCase().includes('permission') || message.toLowerCase().includes('denied')) {
      setWakeDebug((current) => ({ ...current, permission: 'denied', lastError: message }))
    }
    setStatus('Error')
    setError(message)
  }

  function startTurnTimeout() {
    clearTurnTimeout()
    turnTimeoutRef.current = window.setTimeout(() => {
      appendWakeLog('turn timeout reset')
      setStatus('Error')
      setError('That turn took too long. I reset the voice state; try again.')
      stopPushRecording()
      stopCommandRecording()
      closeVoiceSocket()
      if (inputMode === 'wake' && streamRef.current && settings.auto_return_to_wake) {
        startWakeScanner(streamRef.current)
      }
    }, 45000)
  }

  function clearTurnTimeout() {
    if (turnTimeoutRef.current) {
      window.clearTimeout(turnTimeoutRef.current)
      turnTimeoutRef.current = null
    }
  }

  function resetVoiceState() {
    clearTurnTimeout()
    clearFollowUpTimer()
    stopWakeScanner()
    stopPushRecording()
    stopCommandRecording()
    closeVoiceSocket()
    stopSilenceDetection()
    setRecording(false)
    setInputLevel(0)
    inputLevelRef.current = 0
    setStatus('Idle')
  }

  function handleMicChange(deviceId: string) {
    setSelectedMic(deviceId)
    writeStorage('aura-mic', deviceId)
  }

  function handleOutputChange(deviceId: string) {
    setSelectedOutput(deviceId)
    writeStorage('aura-output', deviceId)
  }

  function saveToken(value: string) {
    setApiToken(value)
    writeStorage('aura-api-token', value)
  }

  async function saveBackendUrl() {
    const next = setApiBase(apiBaseInput)
    setApiBaseInput(next)
    try {
      await refreshAll()
      setBackendSetupOpen(false)
    } catch (err) {
      setBackendSetupOpen(true)
      throw err
    }
  }

  async function testBackendUrl(url: string) {
    setPhoneTestMessage('Testing...')
    try {
      const payload = await checkHealth(url)
      setPhoneTestMessage(payload.status === 'ok' ? 'Backend reachable.' : `Backend reachable but ${payload.status}.`)
    } catch (err) {
      setPhoneTestMessage(err instanceof Error ? err.message : 'Backend test failed.')
    }
  }

  async function copyPhoneUrl() {
    const url = phoneSetup?.recommended_frontend_url || phoneSetup?.frontend_url || ''
    if (!url) return
    try {
      await navigator.clipboard.writeText(url)
      setCopyMessage('Copied phone URL.')
    } catch {
      setCopyMessage(url)
    }
  }

  async function addManualMemory() {
    if (!newMemory.trim()) return
    await createMemory(newMemory.trim(), false)
    setNewMemory('')
    const payload = await getMemories()
    setMemories(payload.memories)
    setMemoryMessage(payload.message)
  }

  async function saveMemoryEdit(memory: MemoryItem, text: string) {
    const item = await updateMemory(memory.id, { text })
    setMemories((current) => current.map((existing) => (existing.id === item.id ? item : existing)))
  }

  async function toggleMemoryPin(memory: MemoryItem) {
    const item = await updateMemory(memory.id, { pinned: !memory.pinned })
    setMemories((current) => current.map((existing) => (existing.id === item.id ? item : existing)))
  }

  async function removeMemory(memory: MemoryItem) {
    await deleteMemory(memory.id)
    setMemories((current) => current.filter((existing) => existing.id !== memory.id))
  }

  const orbDisabled = isBusy || (inputMode === 'push' && status === 'Wake')
  const greetingName = /^Hey\s+([^,]+),/i.exec(greeting)?.[1] || 'Ibrahim'
  const mainGreeting =
    health && health.status !== 'ok'
      ? 'offline'
      : wakeEnabled || status === 'Wake'
        ? 'wake'
        : 'default'
  const presenceStyle = { '--audio-level': inputLevel.toFixed(3) } as CSSProperties

  if (locked) {
    return (
      <div className="app-shell lock-shell">
        <form className="passcode-panel" onSubmit={unlock}>
          <span className="brand-mark">A</span>
          <h1>AURA</h1>
          <p>Enter the local passcode to open your companion.</p>
          <input
            value={passcodeEntry}
            onChange={(event) => setPasscodeEntry(event.target.value)}
            type="password"
            inputMode="numeric"
            autoFocus
            placeholder="Passcode"
          />
          {lockError && <p className="lock-error">{lockError}</p>}
          <button type="submit" className="primary-button">
            <ShieldCheck size={17} />
            Unlock
          </button>
        </form>
      </div>
    )
  }

  if (backendSetupOpen) {
    return (
      <div className="app-shell lock-shell">
        <section className="passcode-panel backend-setup-panel">
          <span className="brand-mark">A</span>
          <h1>AURA</h1>
          <p>Backend connection needs a reachable PC URL.</p>
          <label>
            <span>Backend URL</span>
            <input value={apiBaseInput} onChange={(event) => setApiBaseInput(event.target.value)} placeholder="http://192.168.1.42:8000" />
          </label>
          {error && <p className="lock-error">{error}</p>}
          {phoneTestMessage && <p className="fine-print">{phoneTestMessage}</p>}
          <button type="button" className="primary-button" onClick={() => saveBackendUrl().catch(handleTurnError)}>
            <ShieldCheck size={17} />
            Save and reconnect
          </button>
          <button type="button" className="secondary-button" onClick={() => testBackendUrl(apiBaseInput)}>
            Test backend
          </button>
        </section>
      </div>
    )
  }

  return (
    <div className={`app-shell aura-cinema ${settings.phone_mode_enabled ? 'phone-mode' : ''}`}>
      <main className="aura-stage">
        <span
          className={`connection-dot ${health?.status === 'ok' ? 'online' : 'offline'}`}
          title={health?.status === 'ok' ? 'Connected to PC' : 'Backend offline'}
          aria-label={health?.status === 'ok' ? 'Connected to PC' : 'Backend offline'}
        />

        <button type="button" className="pentagon-button" onClick={() => setPanel('settings')} aria-label="Open AURA control center">
          <span aria-hidden="true" />
        </button>

        <section className="aura-presence-scene" aria-live="polite">
          <p className="cinematic-greeting">
            {mainGreeting === 'offline' && (
              <>
                <span className="script-word">Aura</span> is trying to reach your PC.
              </>
            )}
            {mainGreeting === 'wake' && <>Say <span className="script-word">Aura</span> when you need me.</>}
            {mainGreeting === 'default' && (
              <>
                Hey {greetingName}, <span className="script-word">Aura</span> here.
              </>
            )}
          </p>

          <button
            className={`presence-orb ${status.toLowerCase()} ${wakeEnabled ? 'wake-enabled' : ''}`}
            type="button"
            style={presenceStyle}
            onClick={() => handleOrbClick().catch(handleTurnError)}
            disabled={orbDisabled}
            aria-label={inputMode === 'wake' ? (wakeEnabled ? 'Stop wake mode' : 'Enable wake mode') : recording ? 'Stop recording' : 'Start recording'}
          >
            <span className="presence-halo" />
            <span className="presence-shape" />
            <span className="presence-core" />
            <span className="presence-wave wave-one" />
            <span className="presence-wave wave-two" />
            <span className="presence-status">{shortStatus}</span>
          </button>

          {(error || notice) && (
            <div className="cinema-notice">
              <span>{error || notice}</span>
            </div>
          )}

          {pendingAudioUrl && (
            <button type="button" className="play-reply-button" onClick={() => playPendingAudio().catch(handleTurnError)}>
              <Volume2 size={18} />
              Play reply
            </button>
          )}

          {status === 'Error' && (
            <button type="button" className="mini-reset-button" onClick={resetVoiceState}>
              Reset voice
            </button>
          )}
        </section>
      </main>

      {panel && (
        <div className="drawer-backdrop" role="presentation" onClick={() => setPanel(null)}>
          <aside className="drawer" onClick={(event) => event.stopPropagation()}>
            <div className="drawer-header">
              <h2>{panel === 'settings' ? 'AURA Control' : panel === 'memory' ? 'Memory' : panel === 'phone' ? 'Phone setup' : 'Timeline'}</h2>
              <button type="button" className="icon-button" onClick={() => setPanel(null)} aria-label="Close panel">
                <X size={20} />
              </button>
            </div>
            {panel === 'settings' && renderSettings()}
            {panel === 'memory' && renderMemory()}
            {panel === 'phone' && renderPhone()}
            {panel === 'history' && renderHistory()}
          </aside>
        </div>
      )}
    </div>
  )

  function renderSettings() {
    return (
      <div className="drawer-content">
        <section className="settings-section">
          <h3>Speed</h3>
          <div className="preset-grid">
            <button type="button" className="secondary-button" onClick={() => applyPreset('instant').catch(handleTurnError)}>
              <Zap size={16} />
              Instant Companion
            </button>
            <button type="button" className="secondary-button" onClick={() => applyPreset('ultra').catch(handleTurnError)}>
              <Zap size={16} />
              Ultra Fast
            </button>
            <button type="button" className="secondary-button" onClick={() => applyPreset('balanced').catch(handleTurnError)}>
              <Volume2 size={16} />
              Balanced Companion
            </button>
          </div>
          <label>
            <span>Speed personality mode</span>
            <select
              value={settings.speed_personality_mode}
              onChange={(event) => patchSettings({ speed_personality_mode: event.target.value as AppSettings['speed_personality_mode'] })}
            >
              {(['Instant', 'Fast', 'Balanced'] as const).map((mode) => (
                <option value={mode} key={mode}>
                  {mode}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>Voice transport</span>
            <select
              value={settings.voice_transport}
              onChange={(event) => patchSettings({ voice_transport: event.target.value as AppSettings['voice_transport'] })}
            >
              <option value="http">HTTP stable</option>
              <option value="websocket">WebSocket experimental</option>
            </select>
          </label>
          <label>
            <span>STT model</span>
            <select value={settings.stt_model} onChange={(event) => patchSettings({ stt_model: event.target.value as AppSettings['stt_model'] })}>
              {sttModels.map((model) => (
                <option value={model} key={model}>
                  {model}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>Ollama model</span>
            <select value={settings.ollama_model} onChange={(event) => patchSettings({ ollama_model: event.target.value })}>
              {ollamaModels.length === 0 && <option value="">No models found</option>}
              {ollamaModels.map((model) => (
                <option value={model.name} key={model.name}>
                  {model.name}
                </option>
              ))}
            </select>
          </label>
          <Toggle label="Keep model warm" value={settings.keep_model_warm} onChange={() => patchSettings({ keep_model_warm: !settings.keep_model_warm })} />
          <p className="fine-print">Instant bypasses Ollama for tiny casual turns. Ultra Fast uses the smallest local model path. Balanced keeps richer memory and voice quality.</p>
        </section>

        <section className="settings-section">
          <h3>Companion</h3>
          <label>
            <span>Style</span>
            <select
              value={settings.companion_style}
              onChange={(event) => patchSettings({ companion_style: event.target.value as AppSettings['companion_style'] })}
            >
              {(['Warm', 'Witty', 'Calm', 'Direct', 'Curious'] as const).map((style) => (
                <option value={style} key={style}>
                  {style}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>Mode</span>
            <select
              value={settings.companion_mode}
              onChange={(event) => patchSettings({ companion_mode: event.target.value as AppSettings['companion_mode'] })}
            >
              {(['Natural Companion', 'Witty Friend', 'Calm Presence', 'Curious Partner', 'Soft Roleplay', 'Cinematic Companion'] as const).map((mode) => (
                <option value={mode} key={mode}>
                  {mode}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>Roleplay intensity</span>
            <select
              value={settings.roleplay_intensity}
              onChange={(event) => patchSettings({ roleplay_intensity: event.target.value as AppSettings['roleplay_intensity'] })}
            >
              {(['Off', 'Light', 'Medium'] as const).map((mode) => (
                <option value={mode} key={mode}>
                  {mode}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>Reply length</span>
            <select value={settings.reply_length} onChange={(event) => patchSettings({ reply_length: event.target.value as AppSettings['reply_length'] })}>
              {(['Very short', 'Short', 'Normal'] as const).map((length) => (
                <option value={length} key={length}>
                  {length}
                </option>
              ))}
            </select>
          </label>
        </section>

        <section className="settings-section">
          <h3>Voice</h3>
          <label>
            <span>TTS engine</span>
            <select value={settings.tts_engine} onChange={(event) => patchSettings({ tts_engine: event.target.value as AppSettings['tts_engine'] })}>
              {voiceEngines.map((engine) => (
                <option value={engine.id} key={engine.id}>
                  {engine.name} {engine.available ? '' : '(setup needed)'}
                </option>
              ))}
              {voiceEngines.length === 0 && <option value="piper">Piper</option>}
            </select>
          </label>
          <label>
            <span>TTS voice</span>
            <select value={settings.tts_voice} onChange={(event) => patchSettings({ tts_voice: event.target.value })}>
              {filteredVoices.length === 0 && <option value="">No voices for this engine</option>}
              {filteredVoices.map((voice) => (
                <option value={voice.id} key={voice.id}>
                  {voice.name}
                </option>
              ))}
            </select>
          </label>
          <button type="button" className="secondary-button" onClick={() => handleVoicePreview()} disabled={previewingVoice}>
            {previewingVoice ? <Loader2 size={16} className="spin" /> : <Volume2 size={16} />}
            Test voice
          </button>
          {selectedEngineStatus && <p className="fine-print">{selectedEngineStatus.message}</p>}
          <label>
            <span>Microphone</span>
            <select value={selectedMic} onChange={(event) => handleMicChange(event.target.value)} onFocus={() => refreshDevices()}>
              <option value="">System default</option>
              {microphones.map((device, index) => (
                <option value={device.deviceId} key={device.deviceId}>
                  {device.label || `Microphone ${index + 1}`}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>Speaker</span>
            <select
              value={selectedOutput}
              onChange={(event) => handleOutputChange(event.target.value)}
              onFocus={() => refreshDevices()}
              disabled={!canChooseOutput}
            >
              <option value="">System default</option>
              {outputs.map((device, index) => (
                <option value={device.deviceId} key={device.deviceId}>
                  {device.label || `Speaker ${index + 1}`}
                </option>
              ))}
            </select>
          </label>
        </section>

        <section className="settings-section">
          <h3>Wake mode</h3>
          <div className="preset-grid">
            <button type="button" className={`secondary-button ${inputMode === 'wake' ? 'active-choice' : ''}`} onClick={() => setMode('wake')}>
              Wake mode
            </button>
            <button type="button" className={`secondary-button ${inputMode === 'push' ? 'active-choice' : ''}`} onClick={() => setMode('push')}>
              Push to talk
            </button>
          </div>
          <label>
            <span>Wake engine</span>
            <select value={settings.wake_engine} onChange={(event) => patchSettings({ wake_engine: event.target.value as AppSettings['wake_engine'] })}>
              <option value="stt_fallback">STT fallback</option>
              <option value="openwakeword">openWakeWord</option>
            </select>
          </label>
          <label>
            <span>Wake phrase</span>
            <input
              value={settings.wake_names.join(', ')}
              onChange={(event) =>
                patchSettings({
                  wake_names: event.target.value
                    .split(',')
                    .map((name) => name.trim())
                    .filter(Boolean),
                })
              }
              placeholder="Aura, Hey Aura"
            />
          </label>
          <label>
            <span>Sensitivity</span>
            <select
              value={settings.wake_sensitivity}
              onChange={(event) => patchSettings({ wake_sensitivity: event.target.value as AppSettings['wake_sensitivity'] })}
            >
              {(['low', 'medium', 'high'] as const).map((level) => (
                <option value={level} key={level}>
                  {level}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>Follow-up window</span>
            <select
              value={settings.follow_up_window_seconds}
              onChange={(event) => patchSettings({ follow_up_window_seconds: Number(event.target.value) as AppSettings['follow_up_window_seconds'] })}
            >
              <option value={0}>Off</option>
              <option value={5}>5 seconds</option>
              <option value={10}>10 seconds</option>
              <option value={20}>20 seconds</option>
            </select>
          </label>
          <Toggle label="Silence auto-stop" value={settings.auto_stop_enabled} onChange={() => patchSettings({ auto_stop_enabled: !settings.auto_stop_enabled })} />
          <Toggle
            label="Auto-return after speaking"
            value={settings.auto_return_to_wake}
            onChange={() => patchSettings({ auto_return_to_wake: !settings.auto_return_to_wake })}
          />
          <div className="privacy-note">
            <ShieldCheck size={16} />
            <span>Wake mode listens while this app is open. Audio is processed locally by your PC backend.</span>
          </div>
        </section>

        <section className="settings-section">
          <h3>Memory</h3>
          <Toggle label="Memory" value={settings.memory_enabled} onChange={() => patchSettings({ memory_enabled: !settings.memory_enabled })} />
          <label>
            <span>Memory influence</span>
            <select
              value={settings.memory_influence}
              onChange={(event) => patchSettings({ memory_influence: event.target.value as AppSettings['memory_influence'] })}
            >
              {(['low', 'medium', 'high'] as const).map((level) => (
                <option value={level} key={level}>
                  {level}
                </option>
              ))}
            </select>
          </label>
          <div className="preset-grid">
            <button type="button" className="secondary-button" onClick={() => setPanel('memory')}>
              <Brain size={16} />
              Memory drawer
            </button>
            <button type="button" className="secondary-button" onClick={() => setPanel('history')}>
              <History size={16} />
              Timeline
            </button>
          </div>
          <p className="fine-print">
            {memoryLabel}. {memories.filter((memory) => memory.pinned).length} pinned, {memories.length} total. {memoryMessage}
          </p>
        </section>

        <section className="settings-section">
          <h3>Phone</h3>
          <label>
            <span>Backend API URL</span>
            <input value={apiBaseInput} onChange={(event) => setApiBaseInput(event.target.value)} placeholder="http://192.168.1.42:8000" />
          </label>
          <div className="preset-grid">
            <button type="button" className="secondary-button" onClick={() => saveBackendUrl().catch(handleTurnError)}>
              <ShieldCheck size={16} />
              Save backend
            </button>
            <button type="button" className="secondary-button" onClick={() => testBackendUrl(apiBaseInput)}>
              <Zap size={16} />
              Test backend
            </button>
          </div>
          <label>
            <span>Optional API token</span>
            <input value={apiToken} onChange={(event) => saveToken(event.target.value)} placeholder="Only needed if AURA_API_TOKEN is set" />
          </label>
          <label>
            <span>Tailscale/Public frontend URL</span>
            <input
              value={settings.tailscale_url}
              onChange={(event) => patchSettings({ tailscale_url: event.target.value })}
              placeholder="https://your-pc.your-tailnet.ts.net"
            />
          </label>
          <label>
            <span>Local passcode</span>
            <input
              value={localPasscode}
              onChange={(event) => saveLocalPasscode(event.target.value)}
              placeholder="Optional app-screen passcode"
              type="password"
            />
          </label>
          <div className="preset-grid">
            <button type="button" className="secondary-button" onClick={() => setPanel('phone')}>
              <QrCode size={16} />
              Phone setup
            </button>
            <button type="button" className="secondary-button" onClick={lockNow} disabled={!localPasscode.trim()}>
              <ShieldCheck size={16} />
              Lock screen
            </button>
          </div>
          <Toggle label="Phone mode" value={settings.phone_mode_enabled} onChange={() => patchSettings({ phone_mode_enabled: !settings.phone_mode_enabled })} />
          {phoneTestMessage && <p className="fine-print">{phoneTestMessage}</p>}
          <p className="fine-print">
            iPhone microphone access requires HTTPS for remote URLs. Use Tailscale or a protected tunnel before leaving home Wi-Fi.
          </p>
        </section>

        <section className="settings-section">
          <h3>Notes/actions</h3>
          <div className="preset-grid">
            <button type="button" className="secondary-button" onClick={() => setPanel('memory')}>
              <NotebookPen size={16} />
              Notes
            </button>
            <button type="button" className="secondary-button" onClick={() => sendTextCommand('read my latest note').catch(handleTurnError)}>
              <Volume2 size={16} />
              Read latest note
            </button>
          </div>
          {notes.slice(0, 2).map((note) => (
            <p className="fine-print" key={note.id}>{note.text}</p>
          ))}
          {notes.length === 0 && <p className="fine-print">No notes yet.</p>}
          <p className="fine-print">Messages, calls, email, posting, and file deletion stay disabled until explicit tool integrations and confirmations exist.</p>
        </section>

        <div className="voice-state">
          <Volume2 size={16} />
          <span>{health?.tts_available ? `${settings.tts_engine} ready` : `${settings.tts_engine} setup needed`}</span>
        </div>

        <section className="settings-section">
          <h3>Debug</h3>
          <Toggle label="Debug timings" value={settings.debug_enabled} onChange={() => patchSettings({ debug_enabled: !settings.debug_enabled })} />
          {lastTimings && lastTimings.total_ms > 2000 && <p className="fine-print">Slow turn bottleneck: {latencyBottleneck(lastTimings)}</p>}
          <p className="fine-print">Latency, wake debug, used memories, and wake logs stay tucked away here.</p>
        </section>

        {settings.debug_enabled && (
          <section className="debug-panel">
            <h3>Debug</h3>
            <p>Backend: {health?.status ?? 'unknown'}</p>
            <p>Model: {health?.selected_model || settings.ollama_model || 'none'}</p>
            <p>Transport: {settings.voice_transport}</p>
            <p>Wake engine: {health?.wake_engine ?? settings.wake_engine}</p>
            <p>Security: {health?.security_status ?? 'unknown'}</p>
            <p>Public base: {health?.public_base_url || 'local'}</p>
            {lastTranscript && <p>Last user: {lastTranscript}</p>}
            {lastReply && <p>Last AURA: {lastReply}</p>}
            {lastTimings && (
              <p>
                Wake {lastTimings.wake_detect_ms}ms, capture {lastTimings.audio_capture_ms}ms, STT {lastTimings.stt_ms}ms, first token{' '}
                {lastTimings.llm_first_token_ms}ms, LLM {lastTimings.llm_total_ms || lastTimings.llm_ms}ms, TTS {lastTimings.tts_ms}ms, ready{' '}
                {lastTimings.audio_playback_ready_ms}ms, total{' '}
                {lastTimings.total_ms}ms
              </p>
            )}
            {lastTimings && <p>Bottleneck: {latencyBottleneck(lastTimings)}</p>}
            <h4>Wake debug</h4>
            <div className="wake-log">
              <p>Mic permission: {wakeDebug.permission}</p>
              <p>Input device: {selectedMic || 'system default'}</p>
              <p>Audio level: {Math.round(inputLevel * 100)}%</p>
              <p>Rolling chunks sent: {wakeDebug.chunks}</p>
              <p>Backend chunks received: {wakeDebug.backendChunks}</p>
              <p>Last wake transcript: {wakeDebug.lastTranscript || 'none'}</p>
              <p>Wake match: {wakeDebug.matchText || 'none'} ({Math.round(wakeDebug.confidence * 100)}%)</p>
              <p>Backend audio received: {wakeDebug.audioReceived ? 'yes' : 'no'}</p>
              <p>Wake phrase: {settings.wake_names.join(', ')}</p>
              <p>Wake error: {wakeDebug.lastError || 'none'}</p>
              {partialTranscript && <p>Partial: {partialTranscript}</p>}
            </div>
            <div className="wake-log">
              {usedMemories.length === 0 && <p>No memories used in the last reply.</p>}
              {usedMemories.map((memory) => (
                <p key={memory.id}>Memory: {memory.text}</p>
              ))}
            </div>
            <div className="wake-log">
              {wakeLog.length === 0 && <p>No wake scans yet.</p>}
              {wakeLog.map((line, index) => (
                <p key={`${line}-${index}`}>{line}</p>
              ))}
            </div>
          </section>
        )}
      </div>
    )
  }

  function renderPhone() {
    return (
      <div className="drawer-content">
        <section className="phone-card qr-card">
          <div>
            <h3>Open on iPhone</h3>
            <p>Keep AURA open and active while using wake mode. iOS will not allow true background listening from a PWA.</p>
          </div>
          {qrUrl ? <img className="qr-image" src={qrUrl} alt="QR code for AURA frontend URL" /> : <QrCode size={92} />}
          <p className="url-line">{phoneSetup?.recommended_frontend_url || phoneSetup?.frontend_url || 'No phone URL detected'}</p>
          <div className="preset-grid full-width">
            <button type="button" className="secondary-button" onClick={() => copyPhoneUrl()}>
              <QrCode size={16} />
              Copy phone URL
            </button>
            <button type="button" className="secondary-button" onClick={() => testBackendUrl(phoneSetup?.recommended_backend_url || phoneSetup?.backend_url || API_BASE)}>
              <Zap size={16} />
              Test backend
            </button>
          </div>
          {copyMessage && <p className="fine-print">{copyMessage}</p>}
          {phoneTestMessage && <p className="fine-print">{phoneTestMessage}</p>}
        </section>

        <section className="settings-section">
          <h3>Phone URLs</h3>
          {phoneSetup?.urls.map((item) => (
            <article className={`url-card ${item.usable_on_phone ? 'usable' : ''}`} key={item.id}>
              <strong>{item.label}</strong>
              <p className="url-line">Frontend: {item.frontend_url}</p>
              <p className="url-line">Backend: {item.backend_url}</p>
              <p className="fine-print">
                {item.usable_on_phone ? 'Phone usable' : 'PC only'} · {item.secure_context ? 'HTTPS/secure' : 'HTTP/not secure'} · {item.note}
              </p>
            </article>
          ))}
          <p className="url-line">LAN IP: {phoneSetup?.lan_ip || 'not detected'}</p>
          <p className="url-line">Security: {phoneSetup?.security_status || 'unknown'}</p>
          <p className="url-line">Public base: {phoneSetup?.public_base_url || 'not configured'}</p>
          <p className="fine-print">{phoneSetup?.lan_hint}</p>
        </section>

        <section className="settings-section">
          <h3>Same Wi-Fi</h3>
          <p className="fine-print">Run backend and frontend on 0.0.0.0, allow Windows Firewall prompts, then open the PC LAN address from Safari.</p>
        </section>

        <section className="settings-section">
          <h3>Tailscale or tunnel</h3>
          <p className="fine-print">
            For iPhone microphone access outside localhost, Safari needs HTTPS. Tailscale Serve is the friendliest private option; Cloudflare Tunnel works too,
            but protect it with a token and do not publish AURA openly.
          </p>
        </section>

        <section className="settings-section">
          <h3>First run</h3>
          <ol className="setup-list">
            <li>Open AURA on the phone.</li>
            <li>Tap the orb once so iOS unlocks audio.</li>
            <li>Grant microphone permission.</li>
            <li>Use wake mode while the app stays open.</li>
          </ol>
        </section>
      </div>
    )
  }

  function renderMemory() {
    return (
      <div className="drawer-content">
        {memoryMessage && <p className="semantic-warning">{memoryMessage}</p>}
        <section className="manual-memory">
          <textarea value={newMemory} onChange={(event) => setNewMemory(event.target.value)} placeholder="Remember this..." rows={3} />
          <button type="button" className="primary-button" onClick={() => addManualMemory().catch(handleTurnError)}>
            <Save size={16} />
            Remember this
          </button>
        </section>
        <section className="memory-list">
          {memories.length === 0 && <p className="empty">No memories yet. Say "remember this" or add one here.</p>}
          {memories.map((memory) => (
            <MemoryEditor key={memory.id} memory={memory} />
          ))}
        </section>
        <section className="notes-list">
          <h3>Notes</h3>
          {notes.length === 0 && <p className="empty">Try saying, "Aura, note that I need to test the iPhone version tomorrow."</p>}
          {notes.map((note) => (
            <article className="note-item" key={note.id}>
              <NotebookPen size={15} />
              <p>{note.text}</p>
            </article>
          ))}
        </section>
      </div>
    )
  }

  function renderHistory() {
    return (
      <div className="drawer-content">
        <div className="timeline-list">
          {history.length === 0 && <p className="empty">AURA will keep the thread here once you start talking.</p>}
          {history.map((message) => (
            <article className={`message ${message.role}`} key={message.id}>
              <span>{message.role === 'user' ? 'You' : 'AURA'}</span>
              <p>{message.content}</p>
            </article>
          ))}
        </div>
      </div>
    )
  }

  function MemoryEditor({ memory }: { memory: MemoryItem }) {
    const [draft, setDraft] = useState(memory.text)
    useEffect(() => setDraft(memory.text), [memory.text])
    return (
      <article className={`memory-item ${memory.pinned ? 'pinned' : ''}`}>
        <textarea value={draft} onChange={(event) => setDraft(event.target.value)} rows={3} />
        <div className="memory-actions">
          <button type="button" onClick={() => toggleMemoryPin(memory).catch(handleTurnError)} aria-label="Pin memory">
            <Pin size={15} />
            {memory.pinned ? 'Pinned' : 'Pin'}
          </button>
          <button type="button" onClick={() => saveMemoryEdit(memory, draft).catch(handleTurnError)}>
            <Save size={15} />
            Save
          </button>
          <button type="button" className="danger-button" onClick={() => removeMemory(memory).catch(handleTurnError)}>
            <Trash2 size={15} />
            Delete
          </button>
        </div>
      </article>
    )
  }
}

function Toggle({ label, value, onChange }: { label: string; value: boolean; onChange: () => void }) {
  return (
    <div className="toggle-row">
      <span>{label}</span>
      <button type="button" className={`toggle ${value ? 'on' : ''}`} onClick={onChange} aria-pressed={value}>
        <span />
      </button>
    </div>
  )
}

export default App
