"""Provider-agnostic local LLM layer (Ollama native + OpenAI-compatible)."""

from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from typing import Any, Iterator

import requests

from subforge.config import ProviderConfig, validate_integration_url

logger = logging.getLogger("subforge.providers")

# Verified late-2026 Ollama library tags + specialized EN->RU GGUF slots
MODEL_PRESETS: list[dict[str, Any]] = [
    {
        "id": "gemma4:12b",
        "name": "Gemma 4 12B",
        "vram": "~8.2 GB",
        "vram_gb": 8.2,
        "size_gb": 8.0,
        "quality_score": 4.7,
        "speed_tier": "balanced",
        "can_be_aux": True,
        "pullable_ollama": True,
        "tier": "12gb",
        "role": "Best dialogue phrasing & slang for 12 GB GPUs (RTX 3060 winner)",
        "provider": "ollama",
        "recommended": True,
        "translation_only": False,
    },
    {
        "id": "qwen3.5:9b",
        "name": "Qwen 3.5 9B",
        "vram": "~6.2 GB",
        "vram_gb": 6.2,
        "size_gb": 6.6,
        "quality_score": 4.3,
        "speed_tier": "balanced",
        "can_be_aux": True,
        "pullable_ollama": True,
        "tier": "12gb",
        "role": "Balanced editor, glossary & cross-model QE judge",
        "provider": "ollama",
        "recommended": False,
        "translation_only": False,
    },
    {
        "id": "gemma4:e4b",
        "name": "Gemma 4 E4B",
        "vram": "~5.4 GB",
        "vram_gb": 5.4,
        "size_gb": 4.9,
        "quality_score": 3.8,
        "speed_tier": "fast",
        "can_be_aux": True,
        "pullable_ollama": True,
        "tier": "8gb",
        "role": "Fast lightweight model for 6–8 GB GPUs (140 languages)",
        "provider": "ollama",
        "recommended": False,
        "translation_only": False,
    },
    {
        "id": "qwen3:4b",
        "name": "Qwen 3 4B",
        "vram": "~3.2 GB",
        "vram_gb": 3.2,
        "size_gb": 2.5,
        "quality_score": 3.3,
        "speed_tier": "fast",
        "can_be_aux": True,
        "pullable_ollama": True,
        "tier": "6gb",
        "role": "Compact option for 4–6 GB GPUs or CPU fallback",
        "provider": "ollama",
        "recommended": False,
        "translation_only": False,
    },
    {
        "id": "translategemma:12b",
        "name": "TranslateGemma 12B",
        "vram": "~8.4 GB",
        "vram_gb": 8.4,
        "size_gb": 8.1,
        "quality_score": 4.1,
        "speed_tier": "balanced",
        "can_be_aux": False,
        "pullable_ollama": True,
        "tier": "12gb",
        "role": "Dedicated translation model (pairs with aux model for QE)",
        "provider": "ollama",
        "recommended": False,
        "translation_only": True,
    },
    {
        "id": "hf.co/tencent/HY-MT1.5-7B-GGUF",
        "name": "Tencent HY-MT 1.5 7B (GGUF)",
        "vram": "~4.8 GB",
        "vram_gb": 4.8,
        "size_gb": 4.6,
        "quality_score": 4.2,
        "speed_tier": "fast",
        "can_be_aux": False,
        "pullable_ollama": False,
        "tier": "8gb",
        "role": "Dedicated MT with strong tag/punctuation fidelity (llama-server)",
        "provider": "openai_compat",
        "recommended": False,
        "translation_only": True,
    },
    {
        "id": "hf.co/ByteDance-Seed/Seed-X-PPO-7B-GGUF",
        "name": "ByteDance Seed-X 7B (GGUF)",
        "vram": "~4.9 GB",
        "vram_gb": 4.9,
        "size_gb": 4.7,
        "quality_score": 4.2,
        "speed_tier": "fast",
        "can_be_aux": False,
        "pullable_ollama": False,
        "tier": "8gb",
        "role": "Dedicated 7B EN->RU media & idiom translator (llama-server)",
        "provider": "openai_compat",
        "recommended": False,
        "translation_only": True,
    },
    {
        "id": "gemma4:26b",
        "name": "Gemma 4 26B",
        "vram": "~16 GB",
        "vram_gb": 16.0,
        "size_gb": 16.0,
        "quality_score": 4.8,
        "speed_tier": "heavy",
        "can_be_aux": True,
        "pullable_ollama": True,
        "tier": "24gb",
        "role": "High-capacity multimodal model (24 GB+ VRAM)",
        "provider": "ollama",
        "recommended": False,
        "translation_only": False,
    },
    {
        "id": "qwen3.5:27b",
        "name": "Qwen 3.5 27B",
        "vram": "~17 GB",
        "vram_gb": 17.0,
        "size_gb": 17.0,
        "quality_score": 4.9,
        "speed_tier": "heavy",
        "can_be_aux": True,
        "pullable_ollama": True,
        "tier": "24gb",
        "role": "Strong long-context localization (24 GB+ VRAM)",
        "provider": "ollama",
        "recommended": False,
        "translation_only": False,
    },
    {
        "id": "qwen3.8:27b",
        "name": "Qwen 3.8 27B",
        "vram": "~17 GB",
        "vram_gb": 17.0,
        "size_gb": 17.0,
        "quality_score": 5.0,
        "speed_tier": "heavy",
        "can_be_aux": True,
        "pullable_ollama": True,
        "tier": "24gb",
        "role": "Flagship open model (24 GB+ VRAM)",
        "provider": "ollama",
        "recommended": False,
        "translation_only": False,
    },
]


class LLMProvider(ABC):
    """Unified interface for local LLM inference backends."""

    @abstractmethod
    def chat(
        self,
        system: str,
        user: str,
        model: str,
        temperature: float = 0.0,
        num_ctx: int = 8192,
        timeout: int = 120,
    ) -> str:
        """Send a chat completion request and return stripped assistant text."""

    @abstractmethod
    def list_models(self) -> list[str]:
        """Return available model identifiers on the backend."""

    @abstractmethod
    def unload(self, model: str) -> None:
        """Release ONLY the specified model from VRAM if supported."""

    @abstractmethod
    def health(self) -> dict[str, Any]:
        """Check backend reachability and return diagnostic dict."""

    def pull(self, model: str) -> Iterator[dict[str, Any]]:
        """Stream model download events (Ollama only; no-op elsewhere)."""
        yield {"status": "unsupported", "detail": f"Pull not supported for model {model}"}

    def delete(self, model: str) -> bool:
        """Delete a model from the backend if supported."""
        return False


class OllamaProvider(LLMProvider):
    """Native Ollama HTTP API provider."""

    def __init__(self, base_url: str, session: requests.Session | None = None) -> None:
        self.base_url = validate_integration_url(base_url)
        self._owns_session = session is None
        self._session = session or requests.Session()

    def chat(
        self,
        system: str,
        user: str,
        model: str,
        temperature: float = 0.0,
        num_ctx: int = 8192,
        timeout: int = 120,
    ) -> str:
        payload: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "think": False,
            "options": {
                "num_ctx": int(num_ctx),
                "temperature": float(temperature),
            },
        }
        resp = self._session.post(f"{self.base_url}/api/chat", json=payload, timeout=timeout, allow_redirects=False)
        if resp.status_code == 400 and "think" in (getattr(resp, "text", "") or "").lower():
            retry_payload = {k: v for k, v in payload.items() if k != "think"}
            resp = self._session.post(
                f"{self.base_url}/api/chat", json=retry_payload, timeout=timeout, allow_redirects=False
            )
        if resp.status_code != 200:
            raise RuntimeError(f"Ollama HTTP {resp.status_code}: {getattr(resp, 'text', '')[:200]}")
        data = resp.json()
        return str(data.get("message", {}).get("content", "")).strip()

    def list_models(self) -> list[str]:
        resp = self._session.get(f"{self.base_url}/api/tags", timeout=5, allow_redirects=False)
        if resp.status_code != 200:
            raise RuntimeError(f"Ollama /api/tags HTTP {resp.status_code}")
        return [str(m["name"]) for m in resp.json().get("models", []) if "name" in m]

    def unload(self, model: str) -> None:
        """Unload ONLY the explicitly named model (never touches unrelated resident models)."""
        target = (model or "").strip()
        if not target:
            return
        try:
            resp = self._session.post(
                f"{self.base_url}/api/generate",
                json={"model": target, "prompt": "", "keep_alive": 0},
                timeout=30,
                allow_redirects=False,
            )
            if 200 <= resp.status_code < 300:
                logger.info("Unloaded Ollama model %s from VRAM", target)
            else:
                logger.warning("Unload Ollama model %s returned HTTP %s", target, resp.status_code)
        except Exception as exc:
            logger.warning("Failed to unload Ollama model %s: %s", target, exc)

    def pull(self, model: str) -> Iterator[dict[str, Any]]:
        resp = self._session.post(
            f"{self.base_url}/api/pull",
            json={"name": model, "stream": True},
            stream=True,
            timeout=3600,
            allow_redirects=False,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Ollama /api/pull HTTP {resp.status_code}: {getattr(resp, 'text', '')[:200]}")
        for line in resp.iter_lines(decode_unicode=True):
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue

    def delete(self, model: str) -> bool:
        target = (model or "").strip()
        if not target:
            return False
        resp = self._session.delete(
            f"{self.base_url}/api/delete",
            json={"name": target},
            timeout=30,
            allow_redirects=False,
        )
        if 200 <= resp.status_code < 300:
            logger.info("Deleted Ollama model %s", target)
            return True
        raise RuntimeError(f"Ollama /api/delete HTTP {resp.status_code}: {getattr(resp, 'text', '')[:200]}")

    def health(self) -> dict[str, Any]:
        try:
            models = self.list_models()
            return {"ok": True, "provider": "ollama", "url": self.base_url, "models": models}
        except Exception as exc:
            return {"ok": False, "provider": "ollama", "url": self.base_url, "error": str(exc)}

    def close(self) -> None:
        if self._owns_session:
            try:
                self._session.close()
            except Exception:
                pass


class OpenAICompatProvider(LLMProvider):
    """OpenAI-compatible chat completions provider (llama-server, LM Studio, etc.)."""

    def __init__(
        self,
        base_url: str,
        api_key: str = "",
        session: requests.Session | None = None,
    ) -> None:
        self.base_url = validate_integration_url(base_url)
        # Allow callers to pass either http://host:port or http://host:port/v1
        if self.base_url.endswith("/v1"):
            self._api_base = self.base_url
        else:
            self._api_base = f"{self.base_url}/v1"
        self.api_key = api_key or ""
        self._owns_session = session is None
        self._session = session or requests.Session()

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def chat(
        self,
        system: str,
        user: str,
        model: str,
        temperature: float = 0.0,
        num_ctx: int = 8192,
        timeout: int = 120,
    ) -> str:
        payload: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": float(temperature),
            "stream": False,
        }
        resp = self._session.post(
            f"{self._api_base}/chat/completions",
            json=payload,
            headers=self._headers(),
            timeout=timeout,
            allow_redirects=False,
        )
        if resp.status_code != 200:
            raise RuntimeError(
                f"OpenAI-compat HTTP {resp.status_code}: {getattr(resp, 'text', '')[:200]}"
            )
        data = resp.json()
        choices = data.get("choices", [])
        if not choices:
            return ""
        return str(choices[0].get("message", {}).get("content", "")).strip()

    def list_models(self) -> list[str]:
        resp = self._session.get(
            f"{self._api_base}/models",
            headers=self._headers(),
            timeout=5,
            allow_redirects=False,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"OpenAI-compat /v1/models HTTP {resp.status_code}")
        return [str(m["id"]) for m in resp.json().get("data", []) if "id" in m]

    def unload(self, model: str) -> None:
        # llama-server / LM Studio manage model lifecycle externally.
        return None

    def health(self) -> dict[str, Any]:
        try:
            models = self.list_models()
            return {"ok": True, "provider": "openai_compat", "url": self.base_url, "models": models}
        except Exception as exc:
            return {"ok": False, "provider": "openai_compat", "url": self.base_url, "error": str(exc)}

    def close(self) -> None:
        if self._owns_session:
            try:
                self._session.close()
            except Exception:
                pass


def create_provider(
    cfg: ProviderConfig,
    session: requests.Session | None = None,
) -> LLMProvider:
    """Instantiate the configured LLM provider driver."""
    if cfg.kind == "openai_compat":
        return OpenAICompatProvider(cfg.base_url, api_key=cfg.api_key, session=session)
    if cfg.kind == "ollama":
        return OllamaProvider(cfg.base_url, session=session)
    raise ValueError(f"Unsupported provider kind: {cfg.kind!r}")
