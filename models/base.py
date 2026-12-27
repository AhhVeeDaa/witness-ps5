"""Model-agnostic adapter interface for WITNESS."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class ModelMessage:
    role: str  # 'system' | 'user' | 'assistant'
    content: str
    images: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"role": self.role, "content": self.content}
        if self.images:
            payload["images"] = self.images
        return payload


@dataclass(frozen=True)
class ModelResponse:
    text: str
    model_id: str
    backend: str
    latency_ms: float
    prompt_tokens: int = 0
    completion_tokens: int = 0
    tokens_per_second: float = 0.0
    is_fallback: bool = False
    raw_meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "model_id": self.model_id,
            "backend": self.backend,
            "latency_ms": round(self.latency_ms, 2),
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "tokens_per_second": round(self.tokens_per_second, 2),
            "is_fallback": self.is_fallback,
            "raw_meta": self.raw_meta,
        }


class ModelAdapter(Protocol):
    backend_name: str
    model_id: str

    def is_available(self) -> bool:
        ...

    def generate(
        self,
        messages: list[ModelMessage],
        *,
        max_tokens: int = 220,
        temperature: float = 0.7,
        think: bool = False,
    ) -> ModelResponse:
        ...

    def stream_generate(
        self,
        messages: list[ModelMessage],
        *,
        max_tokens: int = 220,
        temperature: float = 0.7,
        think: bool = False,
    ) -> Iterator[tuple[str, dict[str, Any] | None]]:
        ...
