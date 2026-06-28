from __future__ import annotations

import time
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from .config import AUDIO_DIR, DATA_DIR, MAX_AUDIO_AGE_HOURS, VOICE_DIR


def ensure_data_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    VOICE_DIR.mkdir(parents=True, exist_ok=True)


def cleanup_old_audio(max_age_hours: int = MAX_AUDIO_AGE_HOURS) -> int:
    ensure_data_dirs()
    cutoff = time.time() - (max_age_hours * 3600)
    removed = 0
    for path in AUDIO_DIR.glob("*.wav"):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
                removed += 1
        except OSError:
            continue
    return removed


async def save_upload_to_temp(upload: UploadFile) -> Path:
    ensure_data_dirs()
    suffix = Path(upload.filename or "recording.webm").suffix or ".webm"
    target = AUDIO_DIR / f"upload-{uuid4().hex}{suffix}"
    with target.open("wb") as handle:
        while True:
            chunk = await upload.read(1024 * 1024)
            if not chunk:
                break
            handle.write(chunk)
    return target


def safe_audio_path(audio_id: str) -> Path | None:
    if "/" in audio_id or "\\" in audio_id or ".." in audio_id:
        return None
    path = AUDIO_DIR / audio_id
    try:
        path.relative_to(AUDIO_DIR)
    except ValueError:
        return None
    return path if path.exists() and path.is_file() else None
