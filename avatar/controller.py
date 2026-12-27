"""Event-driven avatar expression controller decoupled from rendering engine."""

from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from typing import Any

SUPPORTED_EMOTIONS = (
    "neutral",
    "listening",
    "thinking",
    "amused",
    "skeptical",
    "surprised",
    "concentrated",
    "silent",
)

EXPR_TAG_RE = re.compile(r"^\s*\[expr:([a-z_]+)\]\s*", re.IGNORECASE)

EMOTION_PROFILES: dict[str, dict[str, Any]] = {
    "neutral": {
        "vrm_preset": "neutral",
        "accent_rgb": [0, 229, 255],
        "head_tilt_deg": 0.0,
        "gaze": [0.0, 0.0],
        "aperture": 1.0,
        "brow_offset": 0.0,
        "pulse_hz": 0.25,
    },
    "listening": {
        "vrm_preset": "relaxed",
        "accent_rgb": [126, 214, 198],
        "head_tilt_deg": -3.5,
        "gaze": [0.0, 0.06],
        "aperture": 1.12,
        "brow_offset": 0.14,
        "pulse_hz": 0.65,
    },
    "thinking": {
        "vrm_preset": "neutral",
        "accent_rgb": [146, 174, 240],
        "head_tilt_deg": 4.2,
        "gaze": [0.35, 0.22],
        "aperture": 0.86,
        "brow_offset": -0.1,
        "pulse_hz": 0.9,
    },
    "amused": {
        "vrm_preset": "happy",
        "accent_rgb": [232, 204, 148],
        "head_tilt_deg": -2.5,
        "gaze": [0.0, 0.02],
        "aperture": 0.92,
        "brow_offset": 0.2,
        "pulse_hz": 0.55,
    },
    "skeptical": {
        "vrm_preset": "angry",
        "accent_rgb": [224, 168, 128],
        "head_tilt_deg": 5.5,
        "gaze": [-0.14, 0.04],
        "aperture": 0.72,
        "brow_offset": -0.28,
        "pulse_hz": 0.35,
    },
    "surprised": {
        "vrm_preset": "surprised",
        "accent_rgb": [220, 232, 255],
        "head_tilt_deg": -1.5,
        "gaze": [0.0, -0.04],
        "aperture": 1.28,
        "brow_offset": 0.35,
        "pulse_hz": 1.2,
    },
    "concentrated": {
        "vrm_preset": "neutral",
        "accent_rgb": [118, 168, 224],
        "head_tilt_deg": 1.2,
        "gaze": [0.0, -0.05],
        "aperture": 0.82,
        "brow_offset": -0.22,
        "pulse_hz": 0.45,
    },
    "silent": {
        "vrm_preset": "relaxed",
        "accent_rgb": [96, 108, 124],
        "head_tilt_deg": 0.0,
        "gaze": [0.0, -0.1],
        "aperture": 0.42,
        "brow_offset": 0.0,
        "pulse_hz": 0.12,
    },
}


@dataclass
class ExpressionState:
    emotion: str = "neutral"
    intensity: float = 0.75
    speaking: bool = False
    lip_sync_level: float = 0.0
    gaze_x: float = 0.0
    gaze_y: float = 0.0
    head_tilt_deg: float = 0.0
    blink: bool = False
    vrm_preset: str = "neutral"
    accent_rgb: list[int] | None = None

    def to_dict(self) -> dict[str, Any]:
        profile = EMOTION_PROFILES.get(self.emotion, EMOTION_PROFILES["neutral"])
        payload = asdict(self)
        payload["accent_rgb"] = self.accent_rgb or profile["accent_rgb"]
        payload["aperture"] = profile["aperture"]
        payload["brow_offset"] = profile["brow_offset"]
        payload["pulse_hz"] = profile["pulse_hz"]
        return payload


def parse_expression_tag(raw_text: str) -> tuple[str, str]:
    match = EXPR_TAG_RE.match(raw_text or "")
    if not match:
        return "neutral", (raw_text or "").strip()
    candidate = match.group(1).lower()
    emotion = candidate if candidate in SUPPORTED_EMOTIONS else "neutral"
    clean = raw_text[match.end():].strip()
    return emotion, clean


def state_for_emotion(emotion: str, *, speaking: bool = False, intensity: float = 0.8) -> ExpressionState:
    normalized = emotion if emotion in SUPPORTED_EMOTIONS else "neutral"
    profile = EMOTION_PROFILES[normalized]
    return ExpressionState(
        emotion=normalized,
        intensity=max(0.0, min(1.0, intensity)),
        speaking=speaking,
        gaze_x=profile["gaze"][0],
        gaze_y=profile["gaze"][1],
        head_tilt_deg=profile["head_tilt_deg"],
        vrm_preset=profile["vrm_preset"],
        accent_rgb=list(profile["accent_rgb"]),
    )
