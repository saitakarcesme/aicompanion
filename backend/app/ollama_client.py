from __future__ import annotations

import logging
import re
from typing import Any

import httpx

from .config import EMBEDDING_MODEL, OLLAMA_BASE_URL, PREFERRED_CHAT_MODELS, PREFERRED_FAST_CHAT_MODELS
from .schemas import ModelInfo

logger = logging.getLogger(__name__)


class OllamaClient:
    def __init__(self, base_url: str = OLLAMA_BASE_URL) -> None:
        self.base_url = base_url

    async def is_reachable(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=3) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                return response.status_code == 200
        except httpx.HTTPError:
            return False

    async def list_models(self) -> list[ModelInfo]:
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                response.raise_for_status()
                payload = response.json()
        except Exception as exc:
            logger.warning("Could not list Ollama models: %s", exc)
            return []

        models: list[ModelInfo] = []
        for item in payload.get("models", []):
            details = item.get("details") or {}
            models.append(
                ModelInfo(
                    name=item.get("name") or item.get("model") or "",
                    size=item.get("size"),
                    modified_at=item.get("modified_at"),
                    family=details.get("family"),
                )
            )
        return [model for model in models if model.name]

    def choose_default_model(self, models: list[ModelInfo]) -> str:
        names = [model.name for model in models]
        for preferred in PREFERRED_CHAT_MODELS:
            if preferred in names:
                return preferred
        return names[0] if names else ""

    def choose_fast_model(self, models: list[ModelInfo]) -> str:
        names = [model.name for model in models]
        for preferred in PREFERRED_FAST_CHAT_MODELS:
            if preferred in names:
                return preferred
        for name in names:
            if re.search(r"(^|:)(1\.7|3|4)b\b|mini|small|phi", name, flags=re.IGNORECASE):
                return name
        return self.choose_default_model(models)

    async def ensure_chat_model(self, requested: str | None) -> str:
        models = await self.list_models()
        names = {model.name for model in models}
        if requested and requested in names:
            return requested
        return self.choose_default_model(models)

    async def chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        reply_length: str = "Short",
        speed_mode: str = "Fast",
    ) -> str:
        if not model:
            raise RuntimeError("No Ollama chat model is installed.")

        max_tokens = {"Very short": 32, "Short": 64, "Normal": 128}.get(reply_length, 64)
        temperature = {"Instant": 0.55, "Fast": 0.62, "Balanced": 0.72}.get(speed_mode, 0.62)
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": False,
            "think": False,
            "options": {
                "temperature": temperature,
                "top_p": 0.9,
                "num_predict": max_tokens,
                "stop": ["\nUser:", "\nAssistant:", "\nAURA:", "\nSystem:"],
            },
        }

        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(f"{self.base_url}/api/chat", json=payload)
            response.raise_for_status()
            data = response.json()

        content = (data.get("message") or {}).get("content") or data.get("response") or ""
        return clean_model_reply(content)

    async def embedding_model_available(self, models: list[ModelInfo] | None = None) -> bool:
        if models is None:
            models = await self.list_models()
        return any(model.name == EMBEDDING_MODEL for model in models)

    async def embed(self, text: str, model: str = EMBEDDING_MODEL) -> list[float] | None:
        if not text.strip():
            return None

        async with httpx.AsyncClient(timeout=60) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/api/embeddings",
                    json={"model": model, "prompt": text},
                )
                response.raise_for_status()
                data = response.json()
                vector = data.get("embedding")
                if isinstance(vector, list):
                    return [float(value) for value in vector]
            except Exception as exc:
                logger.debug("Legacy Ollama embeddings endpoint failed: %s", exc)

            try:
                response = await client.post(
                    f"{self.base_url}/api/embed",
                    json={"model": model, "input": text},
                )
                response.raise_for_status()
                data = response.json()
                embeddings = data.get("embeddings")
                if isinstance(embeddings, list) and embeddings:
                    return [float(value) for value in embeddings[0]]
            except Exception as exc:
                logger.warning("Ollama embedding failed: %s", exc)
                return None

        return None


def clean_model_reply(text: str) -> str:
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"^\s*(assistant|aura)\s*:\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.strip().strip('"')
    return cleaned or "I'm here, but that one came out tangled. Try me again?"
