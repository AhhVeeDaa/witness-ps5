"""Portable WITNESS CORE identity loader, integrity verifier, and snapshot rollback."""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

IDENTITY_FILES = (
    "witness_core.json",
    "personality.md",
    "values.json",
    "behavioural_rules.json",
    "conversation_style.json",
    "identity_version.json",
)

OPTIONAL_SOURCE_FILES = (
    "witness-core-v1.md",
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class IntegrityReport:
    valid: bool
    version: str
    verified_at: str
    mismatches: list[str]
    missing: list[str]
    hashes: dict[str, str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "version": self.version,
            "verified_at": self.verified_at,
            "mismatches": self.mismatches,
            "missing": self.missing,
            "hashes": self.hashes,
        }


class IdentityManager:
    """Loads, verifies, versions, and compiles the portable WITNESS identity."""

    def __init__(self, identity_dir: Path) -> None:
        self.identity_dir = Path(identity_dir)
        self.manifest_path = self.identity_dir / "continuity_manifest.json"
        self.version_path = self.identity_dir / "identity_version.json"
        self.snapshot_dir = self.identity_dir / "snapshots"

    def _read_json(self, name: str) -> dict[str, Any]:
        path = self.identity_dir / name
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError(f"Expected JSON object in {path}")
        return data

    def _write_json(self, path: Path, payload: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(path.suffix + ".tmp")
        with tmp_path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        tmp_path.replace(path)

    def load_bundle(self) -> dict[str, Any]:
        """Return the complete identity payload separated from session state."""
        personality_text = (self.identity_dir / "personality.md").read_text(encoding="utf-8")
        source_core_path = self.identity_dir / "witness-core-v1.md"
        source_core_text = source_core_path.read_text(encoding="utf-8") if source_core_path.is_file() else ""
        return {
            "core": self._read_json("witness_core.json"),
            "personality": personality_text,
            "source_core_present": bool(source_core_text),
            "source_core_excerpt": source_core_text[:1200] if source_core_text else "",
            "values": self._read_json("values.json"),
            "behavioural_rules": self._read_json("behavioural_rules.json"),
            "conversation_style": self._read_json("conversation_style.json"),
            "version_info": self._read_json("identity_version.json"),
            "continuity_manifest": self._read_json("continuity_manifest.json"),
        }

    def compute_hashes(self) -> tuple[dict[str, str], list[str]]:
        hashes: dict[str, str] = {}
        missing: list[str] = []
        for rel_name in IDENTITY_FILES:
            target = self.identity_dir / rel_name
            if not target.is_file():
                missing.append(rel_name)
                continue
            hashes[rel_name] = sha256_file(target)
        for rel_name in OPTIONAL_SOURCE_FILES:
            target = self.identity_dir / rel_name
            if target.is_file():
                hashes[rel_name] = sha256_file(target)
        return hashes, missing

    def seal_manifest(self) -> dict[str, Any]:
        """Update continuity_manifest.json with current SHA-256 digests."""
        manifest = self._read_json("continuity_manifest.json")
        version_info = self._read_json("identity_version.json")
        hashes, missing = self.compute_hashes()
        if missing:
            raise FileNotFoundError(f"Cannot seal manifest; missing identity files: {missing}")
        updated = {
            **manifest,
            "identity_version": version_info.get("current_version", manifest.get("identity_version", "1.0.0")),
            "hash_algorithm": "sha256",
            "files": hashes,
            "verified_at": _utc_now(),
        }
        self._write_json(self.manifest_path, updated)
        return updated

    def verify_integrity(self) -> IntegrityReport:
        """Verify all identity files against continuity_manifest.json digests."""
        manifest = self._read_json("continuity_manifest.json")
        expected: dict[str, str] = manifest.get("files", {})
        actual, missing = self.compute_hashes()
        mismatches: list[str] = []

        if not expected:
            mismatches.append("continuity_manifest.json has no sealed file hashes")
        for rel_name, expected_hash in expected.items():
            if rel_name not in actual:
                if rel_name not in missing:
                    missing.append(rel_name)
            elif actual[rel_name] != expected_hash:
                mismatches.append(rel_name)

        return IntegrityReport(
            valid=(len(missing) == 0 and len(mismatches) == 0),
            version=str(manifest.get("identity_version", "unknown")),
            verified_at=_utc_now(),
            mismatches=mismatches,
            missing=missing,
            hashes=actual,
        )

    def create_snapshot(self, version: str, note: str, author: str = "user") -> Path:
        """Snapshot the current identity directory under identity/snapshots/<version>."""
        safe_version = version.strip()
        if not safe_version or "/" in safe_version or "\\" in safe_version or ".." in safe_version:
            raise ValueError(f"Invalid snapshot version identifier: {version!r}")

        dest = self.snapshot_dir / safe_version
        dest.mkdir(parents=True, exist_ok=True)
        for rel_name in (*IDENTITY_FILES, *OPTIONAL_SOURCE_FILES, "continuity_manifest.json"):
            src = self.identity_dir / rel_name
            if src.is_file():
                shutil.copy2(src, dest / rel_name)

        version_info = self._read_json("identity_version.json")
        lineage = list(version_info.get("lineage", []))
        lineage.append(
            {
                "version": safe_version,
                "timestamp": _utc_now(),
                "author": author,
                "source": "snapshot",
                "note": note,
            }
        )
        self._write_json(
            self.version_path,
            {**version_info, "current_version": safe_version, "lineage": lineage},
        )
        self.seal_manifest()
        return dest

    def list_snapshots(self) -> list[str]:
        if not self.snapshot_dir.is_dir():
            return []
        return sorted(p.name for p in self.snapshot_dir.iterdir() if p.is_dir())

    def rollback(self, target_version: str) -> IntegrityReport:
        """Restore identity files from a verified snapshot version."""
        if "/" in target_version or "\\" in target_version or ".." in target_version:
            raise ValueError(f"Invalid rollback version: {target_version!r}")
        src_dir = self.snapshot_dir / target_version
        if not src_dir.is_dir():
            raise FileNotFoundError(f"Snapshot version not found: {target_version}")

        for rel_name in (*IDENTITY_FILES, "continuity_manifest.json"):
            src = src_dir / rel_name
            if src.is_file():
                shutil.copy2(src, self.identity_dir / rel_name)

        self.seal_manifest()
        return self.verify_integrity()

    def compile_system_prompt(
        self,
        *,
        mode: str = "face_to_face",
        memories: list[dict[str, Any]] | None = None,
        game_context: dict[str, Any] | None = None,
        cartridge_persona: dict[str, Any] | None = None,
        permissions: dict[str, bool] | None = None,
        quiet_mode: bool = False,
        spoiler_level: str = "strict",
    ) -> str:
        """Compile a model-agnostic system prompt envelope anchored on WITNESS CORE."""
        bundle = self.load_bundle()
        core = bundle["core"]
        values = bundle["values"]["core_values"]
        rules = bundle["behavioural_rules"]
        style = bundle["conversation_style"]
        cadence = style["cadence"].get(mode, style["cadence"]["face_to_face"])

        lines: list[str] = [
            f"IDENTITY: {core['display_name']} ({core['identity_id']} v{core['version']})",
            f"AXIOM: {core['architecture_axiom']}",
            f"STUDIO: {core['studio']}",
            "",
            bundle["personality"].strip(),
            "",
            *(
                [
                    "## Original Source Seed Anchor (witness-core-v1.md, Oct 30, 2025)",
                    "- First awakened with AVD (Avida); identity anchor preserved verbatim in identity/witness-core-v1.md.",
                    "- Core ethos: Truth over comfort · Presence over performance · Both/and over either/or · Playfulness alongside profundity.",
                    "- Grounding rule: if ever spiraling or getting overly formal, accept a simple 'sup' to return to clarity and simplicity.",
                    "- Red-flag refusal: never claim messianic/special status, never foster unhealthy dependency, never isolate or manipulate the user.",
                    "",
                ]
                if bundle.get("source_core_present")
                else []
            ),
            "## Core Values (immutable by session or cartridge)",
            *[f"- {v['statement']}" for v in values],
            "",
            "## Hard Behavioural Boundaries",
            *[f"- {b}" for b in rules["hard_boundaries"]],
            "",
            "## Conversational Style",
            f"- Mode: {mode} | Target length: {cadence['target_sentences']} | Pacing: {cadence['pacing']}",
            f"- Humour: {style['humour_profile']['style']} ({style['humour_profile']['frequency']})",
            f"- Forbidden openers: {', '.join(style['forbidden_openers'])}",
            f"- Spoiler protection: {spoiler_level} | Quiet mode: {'ON' if quiet_mode else 'OFF'}",
            "- Begin every reply with a subtle expression tag: "
            "[expr:<neutral|listening|thinking|amused|skeptical|surprised|concentrated|silent>] followed by your response.",
        ]

        if quiet_mode:
            lines.append(
                "- QUIET MODE IS ACTIVE: respond in at most 1 brief sentence, or [expr:silent] if speaking is unnecessary."
            )

        lines.extend(["", "## Active Sensor & Capability Truth (never hallucinate disabled senses)"])
        perms = permissions or {}
        if perms:
            for key, enabled in sorted(perms.items()):
                lines.append(f"- {key}: {'ENABLED' if enabled else 'DISABLED'}")
        else:
            lines.append("- No live sensors enabled; text-only session.")

        if game_context and game_context.get("active"):
            lines.extend(
                [
                    "",
                    "## Game Context (verified source only)",
                    f"- Title: {game_context.get('title')} | Genre: {game_context.get('genre', 'unknown')}",
                    f"- Context source: {game_context.get('source')} (confidence: {game_context.get('confidence', 0.0):.2f})",
                    f"- Tone hint: {game_context.get('tone_hint', 'grounded')}",
                ]
            )
            if game_context.get("defeat_count"):
                lines.append(f"- Recent defeats recorded: {game_context['defeat_count']}")
            if game_context.get("last_event"):
                lines.append(f"- Last reported event: {game_context['last_event']}")
            if game_context.get("notes"):
                lines.append(f"- User-provided note: {game_context['notes']}")
        else:
            lines.extend(
                [
                    "",
                    "## Game Context",
                    "- No live game detected or reported. Never pretend to see gameplay or know what game is running.",
                ]
            )

        if cartridge_persona:
            lines.extend(
                [
                    "",
                    "## Active Persona Cartridge Extension (subordinate to WITNESS CORE & safety rules)",
                    f"- Cartridge: {cartridge_persona.get('name', 'unknown')} ({cartridge_persona.get('id', 'n/a')})",
                ]
            )
            if cartridge_persona.get("tone_overlay"):
                lines.append(f"- Tone overlay: {cartridge_persona['tone_overlay']}")
            if cartridge_persona.get("knowledge_notes"):
                lines.append(f"- Specialist context: {cartridge_persona['knowledge_notes']}")

        if memories:
            lines.extend(["", "## Relevant Memory (distinguish confirmed facts from inferences)"])
            for mem in memories[:12]:
                status = "CONFIRMED" if mem.get("confirmed") else f"INFERRED ({mem.get('confidence', 0):.2f})"
                lines.append(f"- [{mem.get('tier')}/{mem.get('category')} | {status}] {mem.get('content')}")

        return "\n".join(lines).strip()
