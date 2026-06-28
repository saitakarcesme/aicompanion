from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request


def main() -> int:
    url = "http://localhost:11434/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        print(f"Ollama is not reachable at {url}: {exc}", file=sys.stderr)
        return 1

    models = payload.get("models", [])
    if not models:
        print("No Ollama models are installed. Try: ollama pull llama3.1:8b")
        return 0

    for model in models:
        name = model.get("name") or model.get("model")
        size = model.get("size")
        size_gb = f"{size / 1024 / 1024 / 1024:.1f} GB" if isinstance(size, int) else "unknown size"
        print(f"{name} ({size_gb})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
