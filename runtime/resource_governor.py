"""Resource-aware operating mode governor comparing host specs vs PS5 Linux budgets."""

from __future__ import annotations

import os
import platform
import subprocess
from dataclasses import dataclass, asdict
from typing import Any


@dataclass
class ComponentState:
    llm_loaded: bool = True
    tts_loaded: bool = True
    stt_loaded: bool = False
    avatar_enabled: bool = True
    vision_enabled: bool = False
    extra_memory_mode: bool = False
    context_tokens: int = 4096
    mode: str = "face_to_face"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


PS5_BUDGET_HYPOTHESES = {
    "face_to_face": {
        "label": "Mode 1 — Face-to-Face WITNESS (PS5 Linux)",
        "target_memory_gb": 10.5,
        "recommended_model": "Qwen3-8B Q4_K_M (~4.8 GB)",
        "kv_cache_gb": 1.2,
        "voice_and_vad_gb": 0.6,
        "os_and_ui_gb": 2.8,
        "concurrent_commercial_game": False,
        "status": "engineering_hypothesis",
    },
    "game_copilot": {
        "label": "Mode 2 — Game Co-Pilot (Lightweight / External Companion)",
        "target_memory_gb": 3.0,
        "recommended_model": "Qwen3-4B Q4_K_M (~2.5 GB) or Phi-4-mini Q4_K_M (~2.3 GB)",
        "kv_cache_gb": 0.4,
        "voice_and_vad_gb": 0.3,
        "os_and_ui_gb": 0.5,
        "concurrent_commercial_game": False,
        "status": "external_companion_recommended_for_ps5_games",
    },
}


def detect_host_memory_gb() -> float:
    system = platform.system()
    if system == "Darwin":
        try:
            raw = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True, timeout=2.0).strip()
            return round(int(raw) / (1024 ** 3), 2)
        except (OSError, subprocess.SubprocessError, ValueError):
            return 0.0
    if system == "Linux":
        try:
            with open("/proc/meminfo", "r", encoding="utf-8") as handle:
                for line in handle:
                    if line.startswith("MemTotal:"):
                        kb = int(line.split()[1])
                        return round(kb / (1024 ** 2), 2)
        except (OSError, ValueError):
            return 0.0
    return 0.0


class ResourceGovernor:
    """Manages active WITNESS mode and component toggles under memory constraints."""

    def __init__(self) -> None:
        self.state = ComponentState()
        self.host_memory_gb = detect_host_memory_gb()
        self.host_cpu_count = os.cpu_count() or 1

    def set_mode(self, mode: str) -> dict[str, Any]:
        if mode not in ("face_to_face", "game_copilot"):
            raise ValueError(f"Invalid mode: {mode!r}")
        self.state.mode = mode
        if mode == "game_copilot":
            self.state.avatar_enabled = False
            self.state.vision_enabled = False
        else:
            self.state.avatar_enabled = True
        return self.snapshot()

    def set_component(self, component: str, enabled: bool) -> dict[str, Any]:
        allowed = ("llm_loaded", "tts_loaded", "stt_loaded", "avatar_enabled", "vision_enabled", "extra_memory_mode")
        if component not in allowed:
            raise KeyError(f"Unknown component: {component!r}")
        setattr(self.state, component, bool(enabled))
        if component == "extra_memory_mode":
            self.state.context_tokens = 8192 if enabled else 4096
        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        budget = PS5_BUDGET_HYPOTHESES[self.state.mode]
        estimated_gb = (
            (4.0 if (self.state.llm_loaded and self.state.mode == "face_to_face") else 2.5 if self.state.llm_loaded else 0.0)
            + (0.3 if self.state.tts_loaded else 0.0)
            + (0.35 if self.state.stt_loaded else 0.0)
            + (0.25 if self.state.avatar_enabled else 0.0)
            + (0.45 if self.state.vision_enabled else 0.0)
        )
        return {
            "active": self.state.to_dict(),
            "estimated_component_gb": round(estimated_gb + (0.9 if self.state.extra_memory_mode else 0.0), 2),
            "ps5_target_budget": budget,
            "host": {
                "platform": platform.system(),
                "machine": platform.machine(),
                "cpu_threads": self.host_cpu_count,
                "total_unified_ram_gb": self.host_memory_gb,
            },
        }
