from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOICE_DIR = ROOT / "data" / "voices"


def main() -> int:
    voices = sorted(VOICE_DIR.rglob("*.onnx")) if VOICE_DIR.exists() else []
    if not voices:
        print("No Piper voices found under backend/data/voices.")
        print("Run: python backend/scripts/setup_models.py")
        return 0

    for voice in voices:
        config = Path(f"{voice}.json")
        print(f"{voice.stem} -> {voice}")
        if not config.exists():
            print("  warning: matching .onnx.json config file is missing", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
