from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOICE_DIR = ROOT / "data" / "voices"
VENDOR_DIR = ROOT / "vendor"
PIPER_DIR = VENDOR_DIR / "piper"

PIPER_WINDOWS_URLS = [
    "https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_windows_amd64.zip",
    "https://sourceforge.net/projects/piper-tts.mirror/files/2023.11.14-2/piper_windows_amd64.zip/download",
]

VOICES = {
    "en_US-amy-medium": {
        "model": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium.onnx",
        "config": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium.onnx.json",
    },
    "en_US-lessac-medium": {
        "model": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx",
        "config": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx.json",
    },
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Download local models used by AURA.")
    parser.add_argument("--voice", choices=sorted(VOICES), default="en_US-amy-medium")
    parser.add_argument("--skip-piper-runtime", action="store_true")
    parser.add_argument("--pull-embeddings", action="store_true", help="Run 'ollama pull nomic-embed-text'.")
    parser.add_argument("--install-kokoro", action="store_true", help="Install optional Kokoro TTS Python packages.")
    parser.add_argument("--install-openwakeword", action="store_true", help="Install optional openWakeWord Python packages.")
    args = parser.parse_args()

    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    VENDOR_DIR.mkdir(parents=True, exist_ok=True)

    if not args.skip_piper_runtime:
        ensure_piper_runtime()

    download_voice(args.voice)

    if args.pull_embeddings:
        pull_embedding_model()
    else:
        print("Semantic memory is optional. For embeddings, run: ollama pull nomic-embed-text")

    if args.install_kokoro:
        pip_install(["kokoro", "soundfile"])

    if args.install_openwakeword:
        pip_install(["openwakeword"])

    print("Model setup complete.")
    return 0


def ensure_piper_runtime() -> None:
    if shutil.which("piper") or (PIPER_DIR / "piper.exe").exists() or (PIPER_DIR / "piper" / "piper.exe").exists():
        print("Piper runtime already found.")
        return

    if platform.system().lower() != "windows":
        print("Piper was not found on PATH.")
        print("Install Piper for your platform, or set PIPER_EXE to its executable path.")
        return

    zip_path = VENDOR_DIR / "piper_windows_amd64.zip"
    print("Downloading Piper Windows runtime...")
    download_first(PIPER_WINDOWS_URLS, zip_path)
    PIPER_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(PIPER_DIR)
    print(f"Piper runtime extracted to {PIPER_DIR}")


def download_voice(voice_name: str) -> None:
    voice = VOICES[voice_name]
    model_path = VOICE_DIR / f"{voice_name}.onnx"
    config_path = VOICE_DIR / f"{voice_name}.onnx.json"
    if model_path.exists() and config_path.exists():
        print(f"Voice {voice_name} already exists.")
        return

    print(f"Downloading Piper voice {voice_name}...")
    download(voice["model"], model_path)
    download(voice["config"], config_path)
    print(f"Voice saved under {VOICE_DIR}")


def pull_embedding_model() -> None:
    print("Pulling optional Ollama embedding model: nomic-embed-text")
    try:
        subprocess.run(["ollama", "pull", "nomic-embed-text"], check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"Could not pull nomic-embed-text: {exc}", file=sys.stderr)


def pip_install(packages: list[str]) -> None:
    print(f"Installing optional packages: {' '.join(packages)}")
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", *packages], check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"Could not install optional packages {packages}: {exc}", file=sys.stderr)


def download(url: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.stat().st_size > 0:
        return
    tmp = target.with_suffix(target.suffix + ".part")
    with urllib.request.urlopen(url) as response, tmp.open("wb") as output:
        total = response.headers.get("Content-Length")
        expected = int(total) if total and total.isdigit() else None
        copied = 0
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            output.write(chunk)
            copied += len(chunk)
            if expected:
                percent = copied / expected * 100
                print(f"\r  {percent:5.1f}%", end="")
    if expected:
        print()
    tmp.replace(target)


def download_first(urls: list[str], target: Path) -> None:
    last_error: Exception | None = None
    for url in urls:
        try:
            download(url, target)
            return
        except (urllib.error.URLError, urllib.error.HTTPError) as exc:
            last_error = exc
            print(f"Download failed from {url}: {exc}", file=sys.stderr)
            target.with_suffix(target.suffix + ".part").unlink(missing_ok=True)
    if last_error:
        raise last_error


if __name__ == "__main__":
    raise SystemExit(main())
