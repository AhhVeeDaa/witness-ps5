"""WITNESS modular voice pipeline: local TTS, STT/VAD specs, and interruptible turn state."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, asdict
from typing import Any

PHONON_VOICES = (
    "Hugh",
    "Delia",
    "Maeve",
    "Edwin",
    "Imogen",
    "Juniper",
    "Miles",
    "Preston",
    "Russell",
    "Hadley",
    "Harper",
    "Micah",
    "Bryony",
    "Alfie",
    "Lottie",
    "Pippa",
    "Spencer",
    "Zoey",
)


@dataclass
class VoiceTurnState:
    duplex_mode: str = "interruptible_half_duplex"
    speaking: bool = False
    listening: bool = False
    interrupted_count: int = 0
    active_tts_engine: str = "phonon"
    active_stt_engine: str = "browser_web_speech_or_whisper_cpp"
    active_vad_engine: str = "energy_vad_or_silero_onnx"
    active_voice: str = "Delia"
    last_interrupt_at: float | None = None
    last_tts_latency_ms: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class OllamaPhononTTS:
    """Local neural TTS adapter backed by Ollama `phonon:latest` (Apache 2.0)."""

    engine_id = "ollama-phonon"

    def __init__(self, base_url: str = "http://127.0.0.1:11434", voice: str = "Delia") -> None:
        self.base_url = base_url.rstrip("/")
        self.voice = voice

    def is_available(self) -> bool:
        try:
            req = urllib.request.Request(f"{self.base_url}/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return any(
                str(m.get("name", "")).startswith("phonon")
                for m in data.get("models", [])
            )
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
            return False

    def synthesize(self, text: str, *, voice: str | None = None, speed: float = 1.0) -> tuple[bytes, str, float]:
        """Return (audio_bytes, content_type, latency_ms) from local Phonon TTS."""
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("Cannot synthesize empty text")
        chosen_voice = voice if voice in PHONON_VOICES else self.voice
        payload = json.dumps(
            {
                "model": "phonon",
                "input": cleaned,
                "voice": chosen_voice,
                "response_format": "wav",
                "speed": max(0.6, min(1.8, float(speed))),
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/v1/audio/speech",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        start = time.perf_counter()
        with urllib.request.urlopen(req, timeout=30.0) as resp:
            audio_bytes = resp.read()
            content_type = resp.headers.get("Content-Type", "audio/wav")
        latency_ms = (time.perf_counter() - start) * 1000.0
        return audio_bytes, content_type, latency_ms


class VoicePipeline:
    """Coordinates voice capabilities, engine selection, and honest turn-taking state."""

    def __init__(self, ollama_url: str = "http://127.0.0.1:11434") -> None:
        self.phonon = OllamaPhononTTS(base_url=ollama_url)
        self.state = VoiceTurnState()

    def available_engines(self) -> dict[str, Any]:
        phonon_ready = self.phonon.is_available()
        return {
            "duplex_mode": "interruptible_half_duplex",
            "duplex_note": (
                "Supports live barge-in interruption of TTS playback. "
                "True acoustic full-duplex requires hardware AEC on the target host."
            ),
            "tts": [
                {
                    "id": "ollama-phonon",
                    "label": "Ollama Phonon (43.5M neural TTS)",
                    "license": "Apache 2.0 / gradium/phonon-voices",
                    "available": phonon_ready,
                    "voices": list(PHONON_VOICES),
                    "target": "dev_host_and_desktop",
                },
                {
                    "id": "kokoro-onnx",
                    "label": "Kokoro TTS (82M ONNX)",
                    "license": "Apache 2.0",
                    "available": False,
                    "voices": ["af_heart", "bm_george", "bf_emma"],
                    "target": "ps5_linux_recommended",
                },
                {
                    "id": "piper-gpl",
                    "label": "Piper TTS (VITS ONNX)",
                    "license": "GPL-3.0-or-later (audit each voice MODEL_CARD separately)",
                    "available": False,
                    "voices": [],
                    "target": "ps5_linux_lightweight",
                },
                {
                    "id": "browser-speech",
                    "label": "Host Web Speech Synthesis (fallback)",
                    "license": "OS provided",
                    "available": True,
                    "voices": [],
                    "target": "fallback",
                },
            ],
            "stt": [
                {
                    "id": "whisper-cpp",
                    "label": "whisper.cpp (tiny/base/small ggml)",
                    "license": "MIT",
                    "available": False,
                    "target": "ps5_linux_and_desktop",
                },
                {
                    "id": "browser-stt",
                    "label": "Browser Speech Recognition (where supported)",
                    "license": "OS/browser provided",
                    "available": True,
                    "target": "dev_host_fallback",
                },
            ],
            "vad": [
                {
                    "id": "silero-vad-onnx",
                    "label": "Silero VAD (~2 MB ONNX)",
                    "license": "MIT",
                    "available": False,
                    "target": "ps5_linux_recommended",
                },
                {
                    "id": "web-energy-vad",
                    "label": "Local Web Audio RMS Energy VAD",
                    "license": "WITNESS Core",
                    "available": True,
                    "target": "browser_barge_in",
                },
            ],
        }

    def mark_interrupt(self) -> dict[str, Any]:
        self.state.speaking = False
        self.state.interrupted_count += 1
        self.state.last_interrupt_at = time.time()
        return self.state.to_dict()

    def set_voice(self, voice: str) -> str:
        if voice not in PHONON_VOICES:
            raise ValueError(f"Unsupported Phonon voice: {voice!r}")
        self.state.active_voice = voice
        self.phonon.voice = voice
        return voice

    def synthesize(self, text: str, *, voice: str | None = None, speed: float = 1.0) -> tuple[bytes, str, float]:
        self.state.speaking = True
        try:
            audio, ctype, latency_ms = self.phonon.synthesize(text, voice=voice or self.state.active_voice, speed=speed)
            self.state.last_tts_latency_ms = round(latency_ms, 2)
            return audio, ctype, latency_ms
        finally:
            self.state.speaking = False
