"""Honest, modular game-context tracker for WITNESS."""

from __future__ import annotations

from dataclasses import dataclass, asdict, field
from typing import Any

from memory.provenance import utc_now_iso

VALID_SOURCES = (
    "none",
    "manual_user",
    "screenshot_upload",
    "trophy_import",
    "local_hook",
)
VALID_SPOILER_LEVELS = ("off", "gentle", "strict")

KNOWN_GAME_PROFILES: dict[str, dict[str, str]] = {
    "elden-ring": {
        "title": "Elden Ring",
        "genre": "Action RPG / Soulslike",
        "tone_hint": "dry, observant, understated encouragement after repeated defeats; never patronising",
        "spoiler_default": "strict",
    },
    "cyberpunk-2077": {
        "title": "Cyberpunk 2077",
        "genre": "Open-World Action RPG",
        "tone_hint": "tactical, crisp, sharp-eyed without theatrical cyberpunk slang clichés",
        "spoiler_default": "strict",
    },
    "returnal": {
        "title": "Returnal",
        "genre": "Roguelike Third-Person Shooter",
        "tone_hint": "calm pattern-recognition after cycle resets; keep lines short during combat",
        "spoiler_default": "strict",
    },
    "demons-souls": {
        "title": "Demon's Souls",
        "genre": "Action RPG / Soulslike",
        "tone_hint": "quiet, dryly amused at gravity and hubris",
        "spoiler_default": "strict",
    },
    "god-of-war-ragnarok": {
        "title": "God of War Ragnarök",
        "genre": "Narrative Action-Adventure",
        "tone_hint": "respectful of story pacing and quiet during cutscenes",
        "spoiler_default": "strict",
    },
    "competitive-fps": {
        "title": "Competitive Match",
        "genre": "Competitive Multiplayer",
        "tone_hint": "minimal chatter; prefer silence over distraction",
        "spoiler_default": "off",
    },
}


@dataclass
class GameContextState:
    active: bool = False
    game_id: str | None = None
    title: str | None = None
    genre: str | None = None
    source: str = "none"
    confidence: float = 0.0
    spoiler_level: str = "strict"
    quiet_mode: bool = False
    tone_hint: str = "grounded"
    defeat_count: int = 0
    trophy_count: int = 0
    last_event: str | None = None
    notes: str | None = None
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class GameContextManager:
    """Tracks user-reported or verified local game context with spoiler and silence guards."""

    def __init__(self) -> None:
        self.state = GameContextState()

    def list_profiles(self) -> list[dict[str, str]]:
        return [{"game_id": gid, **meta} for gid, meta in KNOWN_GAME_PROFILES.items()]

    def set_game(
        self,
        *,
        game_id: str | None,
        title: str | None = None,
        genre: str | None = None,
        source: str = "manual_user",
        confidence: float = 1.0,
        notes: str | None = None,
    ) -> dict[str, Any]:
        if source not in VALID_SOURCES:
            raise ValueError(f"Unsupported game context source: {source!r}")
        if not game_id:
            self.state = GameContextState(
                spoiler_level=self.state.spoiler_level,
                quiet_mode=self.state.quiet_mode,
            )
            return self.state.to_dict()

        profile = KNOWN_GAME_PROFILES.get(game_id)
        self.state = GameContextState(
            active=True,
            game_id=game_id,
            title=title or (profile["title"] if profile else game_id),
            genre=genre or (profile["genre"] if profile else "Unknown"),
            source=source,
            confidence=max(0.0, min(1.0, float(confidence))),
            spoiler_level=self.state.spoiler_level,
            quiet_mode=self.state.quiet_mode or (game_id == "competitive-fps"),
            tone_hint=profile["tone_hint"] if profile else "grounded, observant",
            defeat_count=0,
            trophy_count=0,
            last_event="session_started",
            notes=notes.strip()[:400] if notes else None,
            updated_at=utc_now_iso(),
        )
        return self.state.to_dict()

    def record_event(self, event_type: str, detail: str | None = None, source: str = "manual_user") -> dict[str, Any]:
        if source not in VALID_SOURCES:
            raise ValueError(f"Unsupported event source: {source!r}")
        if event_type == "defeat":
            self.state.defeat_count += 1
        elif event_type == "trophy":
            self.state.trophy_count += 1
        self.state.last_event = f"{event_type}: {detail}" if detail else event_type
        self.state.source = source
        self.state.updated_at = utc_now_iso()
        return self.state.to_dict()

    def set_spoiler_level(self, level: str) -> dict[str, Any]:
        if level not in VALID_SPOILER_LEVELS:
            raise ValueError(f"Invalid spoiler_level: {level!r}")
        self.state.spoiler_level = level
        self.state.updated_at = utc_now_iso()
        return self.state.to_dict()

    def set_quiet_mode(self, enabled: bool) -> dict[str, Any]:
        self.state.quiet_mode = bool(enabled)
        self.state.updated_at = utc_now_iso()
        return self.state.to_dict()

    def get_state(self) -> dict[str, Any]:
        return self.state.to_dict()
