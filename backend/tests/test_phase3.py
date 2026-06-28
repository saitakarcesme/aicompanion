import asyncio

from fastapi.testclient import TestClient

import backend.app.main as main
from backend.app.main import app, handle_memory_command
from backend.app.tts import TTSRegistry, clean_spoken_text
from backend.app.wake.fallback_stt import detect_wake_phrase


def test_spoken_text_cleanup_skips_markdown_blocks() -> None:
    cleaned = clean_spoken_text(
        "Sure.\n\n- **First** thing.\n```python\nprint('nope')\n```\nSecond thing.",
        "Short",
    )
    assert "**" not in cleaned
    assert "```" not in cleaned
    assert "print" not in cleaned
    assert cleaned.count(".") <= 3


def test_tts_registry_reports_piper_and_kokoro() -> None:
    statuses = TTSRegistry().status()
    ids = {item.id for item in statuses}
    assert {"piper", "kokoro"}.issubset(ids)


def test_wake_phrase_prefers_longer_name() -> None:
    detected, command, wake_name = detect_wake_phrase("Hey Aura, what do you remember about me?", ["Aura", "Hey Aura"])
    assert detected is True
    assert wake_name == "Hey Aura"
    assert command == "what do you remember about me"


def test_wake_phrase_accepts_common_stt_aliases() -> None:
    detected, command, wake_name = detect_wake_phrase("Hey Aurora, test the phone QR", ["Aura", "Hey Aura"], "high")
    assert detected is True
    assert wake_name == "Hey Aura"
    assert command == "test the phone QR"


def test_websocket_voice_ping_smoke() -> None:
    with TestClient(app) as client:
        with client.websocket_connect("/ws/voice") as websocket:
            first = websocket.receive_json()
            assert first["event"] == "wake_listening"
            websocket.send_json({"type": "ping"})
            pong = websocket.receive_json()
            assert pong["event"] == "pong"


def test_note_phrase_is_not_swallowed_by_memory_command() -> None:
    result = asyncio.run(handle_memory_command("Remember this as a note: test the iPhone layout", None))
    assert result is None


def test_phone_setup_recommends_lan_url(monkeypatch) -> None:
    monkeypatch.setattr(main, "detect_lan_ipv4", lambda: "192.168.4.22")
    with TestClient(app) as client:
        payload = client.get("/api/phone-setup").json()
    assert payload["recommended_frontend_url"] == "http://192.168.4.22:5173"
    assert payload["recommended_backend_url"] == "http://192.168.4.22:8000"
    assert "127.0.0.1" not in payload["recommended_frontend_url"]
    assert any(item["id"] == "lan" for item in payload["urls"])
