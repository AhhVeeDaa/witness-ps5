"""Model abstraction package for WITNESS."""

from .base import ModelAdapter, ModelMessage, ModelResponse
from .adapters import DeterministicOfflineAdapter, LlamaCppVulkanAdapter, OllamaAdapter

__all__ = [
    "ModelAdapter",
    "ModelMessage",
    "ModelResponse",
    "OllamaAdapter",
    "LlamaCppVulkanAdapter",
    "DeterministicOfflineAdapter",
]
