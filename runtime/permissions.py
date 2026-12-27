"""Explicit permission and privacy gate isolated from LLM reasoning and cartridges."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any

LOCKED_SECURITY_KEYS = frozenset({"network_egress", "allow_core_identity_write", "allow_shell_exec"})


@dataclass
class PermissionState:
    microphone: bool = False
    camera: bool = False
    screen_vision: bool = False
    game_context: bool = True
    dualsense_lightbar: bool = True
    dualsense_haptics: bool = False
    persistent_memory_write: bool = True
    network_egress: bool = False
    allow_core_identity_write: bool = False
    allow_shell_exec: bool = False

    def to_dict(self) -> dict[str, bool]:
        return asdict(self)


class PermissionGuard:
    """Enforces host-level permissions independently of prompts and persona cartridges."""

    def __init__(self) -> None:
        self._state = PermissionState()

    def snapshot(self) -> dict[str, bool]:
        return self._state.to_dict()

    def set_permission(self, key: str, enabled: bool, *, actor: str = "user") -> dict[str, bool]:
        if not hasattr(self._state, key):
            raise KeyError(f"Unknown permission key: {key!r}")
        if key in LOCKED_SECURITY_KEYS and enabled and actor != "explicit_host_override":
            raise PermissionError(
                f"Permission {key!r} is locked OFF by WITNESS offline safety policy."
            )
        if actor == "cartridge":
            raise PermissionError(
                f"Persona cartridges are forbidden from altering permission {key!r}."
            )
        setattr(self._state, key, bool(enabled))
        return self.snapshot()

    def is_allowed(self, key: str) -> bool:
        return bool(getattr(self._state, key, False))

    def validate_cartridge_requests(self, requested: list[str]) -> tuple[bool, list[str]]:
        denied: list[str] = []
        allowed_scopes = {"persona_overlay", "knowledge_read", "voice_asset", "avatar_asset", "game_tips"}
        for scope in requested:
            if scope not in allowed_scopes:
                denied.append(scope)
        return len(denied) == 0, denied

    def indicators(self) -> dict[str, Any]:
        return {
            "mic_live": self._state.microphone,
            "camera_live": self._state.camera,
            "vision_enabled": self._state.screen_vision,
            "offline_locked": not self._state.network_egress,
            "telemetry_enabled": False,
        }
