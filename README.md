# AURA Local Companion

AURA is a Windows-first local voice companion. You open a minimal PWA, tap AURA's animated presence, talk through your selected microphone or AirPods, and hear a short spoken reply from your local Ollama model. It is designed to feel warm, concise, and companion-like rather than like a research assistant.

Phase 4 fixes the iPhone real-use path: QR codes now prefer a phone-usable LAN/Tailscale/public URL instead of localhost, the frontend auto-detects the backend from the current host or query string, wake matching is fuzzier and faster, and the UI includes Ultra Fast and Balanced Companion presets.

Phase 5 changes the feel: the home screen is now a radical, Her-inspired presence surface with a light purple background, short greeting, animated AURA object, and one pentagon control button. It also adds Instant Companion mode, which bypasses Ollama for tiny casual turns such as greetings, thanks, "are you there?", and light companion-style acknowledgements.

## Architecture

```text
iPhone / desktop browser PWA
  MediaRecorder + Web Audio RMS silence detection
  Push-to-talk, wake mode, optional WebSocket chunks
        |
        v
FastAPI backend on PC
  /api/converse       HTTP stable voice turn
  /ws/voice           experimental real-time voice session events
  /api/wake-detect    STT wake fallback or wake engine abstraction
  /api/tts/preview    voice preview
  /api/memories       editable local memory
  /api/notes          local note action
        |
        v
SQLite memory + Ollama chat/embeddings + Piper/Kokoro WAV audio
```

HTTP remains the stable default. WebSocket mode is available from Settings as an experimental lower-latency path and falls back to HTTP from the UI if the socket cannot connect.

## Requirements

- Windows 10/11 recommended
- Python 3.11+
- Node.js 20+
- Ollama running at `http://localhost:11434`
- At least one Ollama chat model
- Piper runtime and at least one Piper voice
- Optional: `nomic-embed-text` for semantic memory
- Optional: Kokoro for more natural local TTS

## Setup

```powershell
.\setup_backend.ps1
.\setup_frontend.ps1
```

The backend setup creates `.venv`, installs Python dependencies, downloads Piper for Windows if needed, and downloads the recommended `en_US-amy-medium` Piper voice.

Optional model setup:

```powershell
.\.venv\Scripts\python.exe backend\scripts\setup_models.py --pull-embeddings
.\.venv\Scripts\python.exe backend\scripts\setup_models.py --install-kokoro
.\.venv\Scripts\python.exe backend\scripts\setup_models.py --install-openwakeword
```

Kokoro can take a little while on first synthesis because it downloads local model assets. openWakeWord still needs a trained/custom Aura model via `AURA_OPENWAKEWORD_MODEL`; without that, AURA honestly keeps using the STT fallback wake detector.

## Run

```powershell
.\Start-Aura.ps1
```

LAN/iPhone mode:

```powershell
.\Start-Aura.ps1 -Lan
```

Explicit host or remote URL:

```powershell
.\Start-Aura.ps1 -Host 0.0.0.0
.\Start-Aura.ps1 -Lan -PublicBaseUrl https://your-private-url.example
.\Start-Aura.ps1 -Lan -TailscaleUrl https://your-pc.your-tailnet.ts.net
```

Manual:

```powershell
.\start_backend.ps1
.\start_frontend.ps1
```

Open:

- Frontend: `http://127.0.0.1:5173`
- Backend health: `http://127.0.0.1:8000/health`

For LAN diagnostics:

```powershell
.\scripts\Show-AuraNetworkInfo.ps1
```

## Voice Modes

Push-to-talk:

1. Choose `Push to talk`.
2. Tap once to record.
3. Tap again, or pause if silence auto-stop is enabled.
4. AURA transcribes, thinks, speaks, stores memory, and updates the timeline.

Wake mode:

1. Choose `Wake mode`.
2. Tap the orb once to grant microphone permission and enable wake listening.
3. Say `Aura` or `Hey Aura`.
4. AURA gives a tiny acknowledgment, records the command, replies, and returns to wake listening if enabled.

Wake mode works only while the web app is open and active. A PWA cannot do true iOS background 24/7 listening.

Wake detection now uses `tiny.en` for rolling wake scans even if your final command STT model is larger. It also accepts common STT variants such as `Aura`, `Ora`, `Aurora`, `Hey Aura`, and `Hey Aurora`. Turn on `Debug timings` in Settings to see microphone permission, audio level, chunk count, last wake transcript, match text, confidence, and backend audio status.

## WebSocket Voice Mode

Open Settings, set `Voice transport` to `WebSocket experimental`, then use the orb normally. The backend emits session events such as `wake_listening`, `recording`, `transcribing`, `thinking`, `reply_ready`, `speaking`, and `error`.

If WebSocket fails, the UI switches back to HTTP stable mode and continues the conversation loop.

## Lower Latency

Settings includes:

- `Instant Companion` preset: `tiny.en`, fastest local chat model preference, WebSocket, Piper, very short replies, keep-warm enabled, and local curated replies for tiny casual turns.
- `Ultra Fast` preset: `tiny.en`, preferred small Ollama model such as `qwen3:1.7b`/`qwen3:4b`, WebSocket transport, Piper, very short replies, 10 second follow-up window, keep-warm enabled.
- `Balanced Companion` preset: `base.en`, selected or `gemma3:12b`, Kokoro if available, high memory influence, short replies, keep-warm enabled.
- `Speed personality mode`: `Instant`, `Fast`, or `Balanced`.
- STT selector: `tiny.en`, `base.en`, `small.en`, `medium.en`.
- Reply length selector: `Very short`, `Short`, `Normal`.
- Hidden debug timings for wake, capture, STT, first token, LLM, TTS, playback-ready, and total time.

For simple greetings and acknowledgements, AURA stores the turn and still speaks with TTS, but skips memory retrieval, large prompts, embeddings, and Ollama. This avoids robotic "As an AI..." responses and keeps tiny turns feeling immediate.

LLM token caps:

- `Very short`: 32 tokens
- `Short`: 64 tokens
- `Normal`: 128 tokens

## TTS

AURA supports a TTS registry:

- Piper: stable, fast fallback.
- Kokoro: more natural, experimental local voice.

Use Settings to choose the engine and voice, then press `Test voice`. AURA cleans spoken output before TTS by removing markdown, skipping code blocks, and shortening speech in short-reply modes.

## Memory

Memory remains central:

- every turn is stored in SQLite
- long-term facts/preferences/projects can be extracted
- pinned memories rank higher
- `Memory influence`: low, medium, high
- semantic memory uses Ollama `nomic-embed-text` when available
- keyword memory fallback works without embeddings
- used memories appear in the debug drawer

Voice memory commands include:

- `What do you remember about me?`
- `Remember this ...`
- `Forget this`
- `Forget the last memory`
- `Update my memory about coffee to I prefer espresso`

## Notes And Actions

Implemented:

- `Take a note ...`
- `Note that ...`
- `Remember this as a note ...`

Placeholders are wired for future action agents:

- music
- messages and calls
- notifications
- calendar
- app/system control
- Akorith integration

Risky actions are not executed yet. AURA responds naturally that it can prepare the action later or that sending/control is not enabled.

## iPhone PWA

AURA includes:

- home-screen manifest and icon placeholder
- iOS safe-area support
- larger orb tap target
- no horizontal scrolling
- viewport zoom prevention
- first-run microphone/audio unlock flow
- phone setup drawer with QR code
- backend setup screen if the phone cannot reach the PC
- copyable phone URL and backend test button

On iPhone, open the frontend URL in Safari, tap Share, then `Add to Home Screen`.

The QR code now points to `recommended_frontend_url` from `/api/phone-setup`: public URL first, then Tailscale URL, then LAN URL, and only falls back to `127.0.0.1` when no phone-usable address is detected.

## Same Wi-Fi iPhone Usage

Find your PC IP:

```powershell
ipconfig
```

Look for your Wi-Fi adapter IPv4 address, for example `192.168.1.42`.

Start services on the LAN:

```powershell
.\Start-Aura.ps1 -Lan
```

Then open on iPhone:

```text
http://192.168.1.42:5173
```

Windows Firewall may ask for permission for Python and Node. Allow private network access.

Important: iPhone microphone access is reliable on `localhost` and HTTPS secure contexts. Plain HTTP LAN behavior can vary. Use Tailscale Serve or another HTTPS option for serious phone use.

## Remote Access

Recommended private path:

1. Install Tailscale on the PC and iPhone.
2. Sign into the same tailnet.
3. Run AURA on the PC in LAN mode.
4. Use Tailscale Serve when Safari needs HTTPS for microphone access.

Tailscale's current docs describe `tailscale serve` as the command for sharing a local service securely inside your tailnet, with HTTPS support and local reverse proxy targets such as `localhost:3000`.

Typical dev commands:

```powershell
.\Start-Aura.ps1 -Lan -TailscaleUrl https://your-pc.your-tailnet.ts.net
tailscale serve --https=443 localhost:5173
```

If you create a separate backend route, point the frontend Settings `Backend API URL` at that HTTPS backend URL. Otherwise AURA can still use LAN/Tailscale IP URLs where Safari permits microphone access.

Cloudflare Tunnel can provide a public HTTPS URL, but protect it with Cloudflare Access or another authentication layer. Do not expose AURA openly; it contains personal memory and local-control surfaces will grow over time.

## Deployment Strategy

AURA is a hybrid local app:

- Frontend/PWA: can be served locally or deployed to Vercel.
- Backend: should stay on your Windows PC because it depends on Ollama, faster-whisper, Kokoro/Piper, SQLite memory, generated audio, wake detection, and future local action tools.

Do not deploy the FastAPI backend to Vercel. Vercel is serverless/edge-oriented and is not the right place for local Ollama/STT/TTS/wake services.

### Local PC

```powershell
.\Start-Aura.ps1
```

Open `http://127.0.0.1:5173`.

### Same-Wi-Fi iPhone

```powershell
.\Start-Aura.ps1 -Lan
```

Open Phone Setup from the pentagon control center, then scan the LAN QR. The QR should point at `http://<LAN_IP>:5173`, not localhost.

### Tailscale Remote

1. Install Tailscale on the PC and iPhone.
2. Log into the same tailnet.
3. Run AURA in LAN/remote mode:

```powershell
.\Start-Aura.ps1 -Lan -TailscaleUrl https://your-pc.your-tailnet.ts.net
```

4. Use Tailscale Serve for HTTPS when Safari needs a secure microphone context:

```powershell
tailscale serve --https=443 localhost:5173
```

If backend and frontend use separate HTTPS routes, set the frontend `Backend API URL` to the backend route and add that frontend origin to `AURA_CORS_ORIGINS`.

### Cloudflare Tunnel

Use this only when you intentionally want public/domain access. Protect it with Cloudflare Access, AURA's local passcode, and ideally `AURA_API_TOKEN`. Do not expose AURA publicly without auth.

### Vercel Frontend Only

This repo includes `vercel.json` for frontend-only deployment. Vercel builds `frontend/` and serves `frontend/dist`.

For a Vercel-hosted PWA:

1. Keep the backend running on the PC.
2. Expose the backend privately with Tailscale HTTPS or a protected tunnel.
3. In Vercel, set:

```text
VITE_API_BASE_URL=https://your-pc-backend-url
```

4. If the backend uses `AURA_API_TOKEN`, set `VITE_AURA_API_TOKEN` too, understanding that `VITE_` variables are visible in browser code.
5. Set backend CORS to allow the Vercel frontend origin:

```powershell
$env:AURA_CORS_ORIGINS="https://your-aura-app.vercel.app"
```

The Vercel frontend still talks to your PC backend for every voice, memory, model, and TTS operation.

## GitHub And License

The project is prepared for GitHub with `.gitignore`, env examples, and frontend-only Vercel config. No open-source license has been selected yet; until a license is added, treat the code as all rights reserved by default.

## API Token And Passcode

Backend token:

```powershell
$env:AURA_API_TOKEN="choose-a-long-random-token"
```

Set the same token in AURA Settings. It protects `/health`, JSON API endpoints, and WebSocket connections. Audio file URLs remain playable so the browser can fetch generated WAVs.

Frontend passcode:

- Set `Local passcode` in Settings.
- Use `Lock screen` to require it before reopening the UI.
- This is a lightweight client-side screen lock, not encryption.

Frontend backend URL:

- Query param: `?api=http://192.168.1.42:8000`
- Settings: `Backend API URL`
- Stored locally in browser storage
- Fallback: same hostname as the frontend with backend port `8000`

## Useful Env Vars

- `AURA_HOST=0.0.0.0`
- `AURA_FRONTEND_HOST=0.0.0.0`
- `AURA_BACKEND_PORT=8000`
- `AURA_FRONTEND_PORT=5173`
- `AURA_CORS_ORIGINS=http://127.0.0.1:5173,http://192.168.1.42:5173`
- `AURA_PUBLIC_BASE_URL=https://your-private-url`
- `AURA_TAILSCALE_URL=https://your-pc.your-tailnet.ts.net`
- `AURA_API_TOKEN=...`
- `AURA_OPENWAKEWORD_MODEL=C:\path\to\aura.onnx`
- `PIPER_EXE=C:\path\to\piper.exe`
- `VITE_API_BASE_URL=https://your-pc-backend-url`
- `VITE_AURA_API_TOKEN=...`

## Troubleshooting

- Ollama not running: start Ollama, then run `ollama list`.
- No chat model: run `ollama pull llama3.1:8b` or another local model.
- No semantic memory: run `ollama pull nomic-embed-text`.
- No TTS voice installed: run `.\.venv\Scripts\python.exe backend\scripts\setup_models.py`.
- Piper missing: set `PIPER_EXE`, or check `backend/vendor/piper`.
- Kokoro slow first time: first synthesis downloads/loads local assets.
- openWakeWord unavailable: install it and set `AURA_OPENWAKEWORD_MODEL`, or keep STT fallback.
- faster-whisper slow on CPU: use `tiny.en` or `base.en`.
- Browser microphone denied: reset site permissions and reload.
- Audio does not play: tap the page once, check speaker selection, and confirm `/api/audio/{id}` returns WAV.
- WebSocket fails: use HTTP stable transport.
- QR opens localhost on phone: run `.\Start-Aura.ps1 -Lan`, refresh Phone Setup, and scan the LAN/Tailscale QR.
- Wake mode does not trigger: turn on Debug timings, confirm microphone permission is granted, audio level moves, rolling chunks increase, and backend chunks are received.
- iPhone microphone fails on LAN: use HTTPS through Tailscale Serve or a protected tunnel.

## Verification

Core checks:

```powershell
.\.venv\Scripts\python.exe -m compileall backend\app backend\scripts
.\.venv\Scripts\python.exe -m pytest backend\tests -q
cd frontend
npm run build
npm run lint
```

## Roadmap

- Streaming STT with partial transcripts
- Better WebSocket live voice mode with server-side silence detection
- Native desktop/mobile wrapper
- Wake-word training for `Aura`
- Barge-in interruption
- Action confirmations and permissions
- Music, calls, messages, calendar, notifications
- App control and file/project awareness
- Akorith integration
