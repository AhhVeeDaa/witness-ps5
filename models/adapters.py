"""Concrete local LLM adapters: Ollama, llama.cpp Vulkan (PS5 Linux), and offline fallback."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator
from typing import Any

from .base import ModelMessage, ModelResponse


def _assert_loopback(base_url: str, allow_lan: bool = False) -> None:
    parsed = urllib.parse.urlparse(base_url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Unsupported scheme for local model backend: {parsed.scheme!r}")
    if not allow_lan and host not in ("127.0.0.1", "localhost", "::1"):
        raise PermissionError(
            f"Blocked non-loopback model endpoint {host!r} while offline_only is enforced."
        )


def _post_json(url: str, payload: dict[str, Any], timeout: float = 90.0) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _get_json(url: str, timeout: float = 3.0) -> dict[str, Any]:
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


class OllamaAdapter:
    """Local Ollama adapter supporting completion, vision, and toggleable thinking."""

    backend_name = "ollama"

    def __init__(
        self,
        model_id: str = "qwen3.5:4b",
        base_url: str = "http://127.0.0.1:11434",
        allow_lan: bool = False,
    ) -> None:
        _assert_loopback(base_url, allow_lan=allow_lan)
        self.model_id = model_id
        self.base_url = base_url.rstrip("/")

    def list_local_models(self) -> list[dict[str, Any]]:
        try:
            data = _get_json(f"{self.base_url}/api/tags", timeout=2.5)
            models = data.get("models", [])
            return [
                {
                    "id": m.get("name", ""),
                    "size_bytes": m.get("size", 0),
                    "family": (m.get("details") or {}).get("family", ""),
                    "parameter_size": (m.get("details") or {}).get("parameter_size", ""),
                    "quantization": (m.get("details") or {}).get("quantization_level", ""),
                }
                for m in models
                if not str(m.get("name", "")).endswith(":cloud")
                and "cloud" not in str(m.get("name", "")).lower()
            ]
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
            return []

    def is_available(self) -> bool:
        try:
            _get_json(f"{self.base_url}/api/version", timeout=2.0)
            return True
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
            return False

    def unload(self) -> bool:
        """Ask Ollama to release model weights from unified memory immediately."""
        try:
            _post_json(
                f"{self.base_url}/api/generate",
                {"model": self.model_id, "keep_alive": 0, "prompt": ""},
                timeout=10.0,
            )
            return True
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
            return False

    def generate(
        self,
        messages: list[ModelMessage],
        *,
        max_tokens: int = 220,
        temperature: float = 0.7,
        think: bool = False,
    ) -> ModelResponse:
        start = time.perf_counter()
        payload: dict[str, Any] = {
            "model": self.model_id,
            "messages": [m.to_dict() for m in messages],
            "stream": False,
            "think": bool(think),
            "keep_alive": "10m",
            "options": {
                "temperature": float(temperature),
                "num_predict": int(max_tokens),
                "num_ctx": 4096,
            },
        }
        data = _post_json(f"{self.base_url}/api/chat", payload, timeout=120.0)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        content = str((data.get("message") or {}).get("content", "")).strip()
        eval_count = int(data.get("eval_count") or 0)
        prompt_count = int(data.get("prompt_eval_count") or 0)
        eval_duration_ns = int(data.get("eval_duration") or 0)
        tps = (eval_count / (eval_duration_ns / 1e9)) if eval_duration_ns > 0 else 0.0
        return ModelResponse(
            text=content,
            model_id=self.model_id,
            backend=self.backend_name,
            latency_ms=elapsed_ms,
            prompt_tokens=prompt_count,
            completion_tokens=eval_count,
            tokens_per_second=tps,
            is_fallback=False,
            raw_meta={
                "total_duration_ms": round(int(data.get("total_duration") or 0) / 1e6, 2),
                "load_duration_ms": round(int(data.get("load_duration") or 0) / 1e6, 2),
            },
        )

    def stream_generate(
        self,
        messages: list[ModelMessage],
        *,
        max_tokens: int = 220,
        temperature: float = 0.7,
        think: bool = False,
    ) -> Iterator[tuple[str, dict[str, Any] | None]]:
        start = time.perf_counter()
        payload: dict[str, Any] = {
            "model": self.model_id,
            "messages": [m.to_dict() for m in messages],
            "stream": True,
            "think": bool(think),
            "keep_alive": "10m",
            "options": {"temperature": float(temperature), "num_predict": int(max_tokens), "num_ctx": 4096},
        }
        req = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120.0) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="ignore").strip()
                if not line:
                    continue
                chunk = json.loads(line)
                delta = str((chunk.get("message") or {}).get("content", ""))
                if delta:
                    yield delta, None
                if chunk.get("done"):
                    elapsed_ms = (time.perf_counter() - start) * 1000.0
                    eval_count = int(chunk.get("eval_count") or 0)
                    prompt_count = int(chunk.get("prompt_eval_count") or 0)
                    eval_duration_ns = int(chunk.get("eval_duration") or 0)
                    tps = (eval_count / (eval_duration_ns / 1e9)) if eval_duration_ns > 0 else 0.0
                    yield "", {
                        "model_id": self.model_id,
                        "backend": self.backend_name,
                        "latency_ms": round(elapsed_ms, 2),
                        "prompt_tokens": prompt_count,
                        "completion_tokens": eval_count,
                        "tokens_per_second": round(tps, 2),
                        "is_fallback": False,
                    }
                    return


class LlamaCppVulkanAdapter:
    """OpenAI-compatible llama.cpp server adapter (primary PS5 Linux ggml-vulkan target)."""

    backend_name = "llama_cpp_vulkan"

    def __init__(
        self,
        model_id: str = "qwen3-8b-q4_k_m.gguf",
        base_url: str = "http://127.0.0.1:8080",
        allow_lan: bool = False,
    ) -> None:
        _assert_loopback(base_url, allow_lan=allow_lan)
        self.model_id = model_id
        self.base_url = base_url.rstrip("/")

    def is_available(self) -> bool:
        try:
            _get_json(f"{self.base_url}/health", timeout=1.5)
            return True
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
            return False

    def generate(
        self,
        messages: list[ModelMessage],
        *,
        max_tokens: int = 220,
        temperature: float = 0.7,
        think: bool = False,
    ) -> ModelResponse:
        del think  # llama.cpp thinking depends on model template flags
        start = time.perf_counter()
        payload = {
            "model": self.model_id,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "max_tokens": int(max_tokens),
            "temperature": float(temperature),
            "cache_prompt": True,  # Incremental KV-cache reuse (avoids full prompt re-prefill)
            "stream": False,
        }
        data = _post_json(f"{self.base_url}/v1/chat/completions", payload, timeout=120.0)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        choice = (data.get("choices") or [{}])[0]
        content = str((choice.get("message") or {}).get("content", "")).strip()
        usage = data.get("usage") or {}
        timings = data.get("timings") or {}
        return ModelResponse(
            text=content,
            model_id=self.model_id,
            backend=self.backend_name,
            latency_ms=elapsed_ms,
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            tokens_per_second=float(timings.get("predicted_per_second") or 0.0),
            is_fallback=False,
            raw_meta={"timings": timings},
        )

    def stream_generate(
        self,
        messages: list[ModelMessage],
        *,
        max_tokens: int = 220,
        temperature: float = 0.7,
        think: bool = False,
    ) -> Iterator[tuple[str, dict[str, Any] | None]]:
        del think
        start = time.perf_counter()
        payload = {
            "model": self.model_id,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "max_tokens": int(max_tokens),
            "temperature": float(temperature),
            "cache_prompt": True,  # Incremental KV-cache reuse (avoids full prompt re-prefill)
            "stream": True,
        }
        req = urllib.request.Request(
            f"{self.base_url}/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        completion_tokens = 0
        with urllib.request.urlopen(req, timeout=120.0) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="ignore").strip()
                if not line.startswith("data:"):
                    continue
                body = line[5:].strip()
                if body == "[DONE]":
                    break
                chunk = json.loads(body)
                delta = str(((chunk.get("choices") or [{}])[0].get("delta") or {}).get("content", ""))
                if delta:
                    completion_tokens += 1
                    yield delta, None
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        tps = completion_tokens / (elapsed_ms / 1000.0) if elapsed_ms > 0 else 0.0
        yield "", {
            "model_id": self.model_id,
            "backend": self.backend_name,
            "latency_ms": round(elapsed_ms, 2),
            "prompt_tokens": 0,
            "completion_tokens": completion_tokens,
            "tokens_per_second": round(tps, 2),
            "is_fallback": False,
        }


class DeterministicOfflineAdapter:
    """Explicit non-LLM offline fallback used only when no inference server is running."""

    backend_name = "offline_fallback"
    model_id = "witness-deterministic-fallback"

    def is_available(self) -> bool:
        return True

    def generate(
        self,
        messages: list[ModelMessage],
        *,
        max_tokens: int = 220,
        temperature: float = 0.7,
        think: bool = False,
    ) -> ModelResponse:
        del max_tokens, temperature, think
        start = time.perf_counter()
        user_text = next((m.content for m in reversed(messages) if m.role == "user"), "").strip()
        lower = user_text.lower()
        if any(w in lower for w in ("hello", "hi ", "hey", "witness")):
            reply = (
                "[expr:neutral] I'm here. No local LLM server is attached right now, so you're "
                "talking to the deterministic offline stub — identity core and SQLite memory are live."
            )
        elif "see" in lower or "screen" in lower or "playing" in lower:
            reply = (
                "[expr:skeptical] I can't see your screen or read live game state in this mode. "
                "Set a game context or upload a screenshot with vision enabled if you want real commentary."
            )
        elif any(w in lower for w in ("died", "defeat", "boss", "again")):
            reply = (
                "[expr:amused] Noted. Same pattern, fresh attempt? Take one breath before diving back in."
            )
        elif "quiet" in lower or "silence" in lower:
            reply = "[expr:silent] Understood. Keeping quiet."
        else:
            reply = (
                "[expr:thinking] Local model backend is offline, so I won't pretend to improvise "
                "a full answer. Start Ollama or llama-server (Vulkan) and I'll pick straight back up."
            )
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return ModelResponse(
            text=reply,
            model_id=self.model_id,
            backend=self.backend_name,
            latency_ms=elapsed_ms,
            is_fallback=True,
        )

    def stream_generate(
        self,
        messages: list[ModelMessage],
        *,
        max_tokens: int = 220,
        temperature: float = 0.7,
        think: bool = False,
    ) -> Iterator[tuple[str, dict[str, Any] | None]]:
        resp = self.generate(messages, max_tokens=max_tokens, temperature=temperature, think=think)
        words = resp.text.split(" ")
        for i, word in enumerate(words):
            suffix = " " if i < len(words) - 1 else ""
            yield word + suffix, None
        yield "", {
            "model_id": resp.model_id,
            "backend": resp.backend,
            "latency_ms": round(resp.latency_ms, 2),
            "prompt_tokens": 0,
            "completion_tokens": len(words),
            "tokens_per_second": 0.0,
            "is_fallback": True,
        }
