"""WITNESS Persona Cartridge (.wcart) manifest validator, integrity checker, and sandbox."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

from runtime.permissions import PermissionGuard

ALLOWED_SUBDIRS = ("persona", "models", "voice", "avatar", "knowledge", "assets")
FORBIDDEN_OVERRIDE_KEYS = frozenset(
    {
        "override_core_identity",
        "override_values",
        "override_security",
        "disable_privacy_indicators",
        "grant_shell_exec",
        "enable_network_egress",
        "replace_witness_core",
    }
)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class CartridgeValidation:
    valid: bool
    cartridge_id: str
    name: str
    path: str
    errors: list[str]
    warnings: list[str]
    manifest: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class CartridgeManager:
    """Discovers, validates, sandboxes, and activates .wcart persona cartridges."""

    def __init__(self, cartridges_dir: Path, permission_guard: PermissionGuard) -> None:
        self.cartridges_dir = Path(cartridges_dir)
        self.cartridges_dir.mkdir(parents=True, exist_ok=True)
        self.permission_guard = permission_guard
        self.active_cartridge_id: str | None = None

    def _safe_resolve(self, root: Path, rel_path: str) -> Path:
        root_resolved = root.resolve()
        candidate = (root_resolved / rel_path).resolve()
        if root_resolved != candidate and root_resolved not in candidate.parents:
            raise ValueError(f"Path traversal blocked in cartridge checksum entry: {rel_path!r}")
        return candidate

    def validate_cartridge(self, cartridge_path: Path) -> CartridgeValidation:
        errors: list[str] = []
        warnings: list[str] = []
        root = Path(cartridge_path)
        manifest_file = root / "cartridge.json"

        if not root.is_dir() or not manifest_file.is_file():
            return CartridgeValidation(
                valid=False,
                cartridge_id=root.name,
                name=root.name,
                path=str(root),
                errors=["Missing cartridge.json manifest"],
                warnings=[],
                manifest={},
            )

        try:
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            return CartridgeValidation(
                valid=False,
                cartridge_id=root.name,
                name=root.name,
                path=str(root),
                errors=[f"Invalid JSON in cartridge.json: {exc}"],
                warnings=[],
                manifest={},
            )

        cid = str(manifest.get("id", "")).strip()
        name = str(manifest.get("name", root.name)).strip()
        if not cid:
            errors.append("Manifest missing required 'id'")
        for field in ("version", "author", "license", "compatible_core_version"):
            if not manifest.get(field):
                errors.append(f"Manifest missing required field '{field}'")

        for bad_key in FORBIDDEN_OVERRIDE_KEYS:
            if manifest.get(bad_key):
                errors.append(f"Security violation: forbidden override key '{bad_key}' is set")

        requested_perms = manifest.get("permissions", [])
        if not isinstance(requested_perms, list):
            errors.append("Field 'permissions' must be a list of allowed scope strings")
        else:
            perms_ok, denied_scopes = self.permission_guard.validate_cartridge_requests(
                [str(p) for p in requested_perms]
            )
            if not perms_ok:
                errors.append(f"Security violation: disallowed cartridge permissions {denied_scopes}")

        checksums = manifest.get("checksums", {})
        if not isinstance(checksums, dict) or not checksums:
            warnings.append("No SHA-256 checksums declared in manifest")
        else:
            for rel, expected in checksums.items():
                try:
                    target = self._safe_resolve(root, str(rel))
                except ValueError as exc:
                    errors.append(str(exc))
                    continue
                if not target.is_file():
                    errors.append(f"Missing checksummed file: {rel}")
                    continue
                actual = _sha256_file(target)
                if actual != str(expected):
                    errors.append(f"SHA-256 mismatch for {rel}")

        return CartridgeValidation(
            valid=len(errors) == 0,
            cartridge_id=cid or root.name,
            name=name,
            path=str(root),
            errors=errors,
            warnings=warnings,
            manifest=manifest,
        )

    def discover(self) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for entry in sorted(self.cartridges_dir.iterdir()):
            if entry.is_dir() and entry.name.endswith(".wcart"):
                validation = self.validate_cartridge(entry)
                item = validation.to_dict()
                item["active"] = validation.valid and validation.cartridge_id == self.active_cartridge_id
                results.append(item)
        return results

    def activate(self, cartridge_id: str | None) -> dict[str, Any] | None:
        if not cartridge_id:
            self.active_cartridge_id = None
            return None
        for entry in self.cartridges_dir.iterdir():
            if not (entry.is_dir() and entry.name.endswith(".wcart")):
                continue
            validation = self.validate_cartridge(entry)
            if validation.cartridge_id == cartridge_id:
                if not validation.valid:
                    raise PermissionError(
                        f"Refused to activate invalid/unsafe cartridge {cartridge_id!r}: {validation.errors}"
                    )
                self.active_cartridge_id = cartridge_id
                return self.load_persona_overlay(entry, validation.manifest)
        raise FileNotFoundError(f"Cartridge not found: {cartridge_id!r}")

    def get_active_overlay(self) -> dict[str, Any] | None:
        if not self.active_cartridge_id:
            return None
        for entry in self.cartridges_dir.iterdir():
            if not (entry.is_dir() and entry.name.endswith(".wcart")):
                continue
            validation = self.validate_cartridge(entry)
            if validation.valid and validation.cartridge_id == self.active_cartridge_id:
                return self.load_persona_overlay(entry, validation.manifest)
        return None

    def load_persona_overlay(self, root: Path, manifest: dict[str, Any]) -> dict[str, Any]:
        persona_notes = ""
        persona_file = root / "persona" / "tone.txt"
        if persona_file.is_file():
            persona_notes = persona_file.read_text(encoding="utf-8").strip()[:600]
        knowledge_notes = ""
        knowledge_file = root / "knowledge" / "tips.txt"
        if knowledge_file.is_file():
            knowledge_notes = knowledge_file.read_text(encoding="utf-8").strip()[:800]
        return {
            "id": manifest["id"],
            "name": manifest["name"],
            "version": manifest["version"],
            "tone_overlay": persona_notes,
            "knowledge_notes": knowledge_notes,
            "avatar_accent_rgb": manifest.get("avatar_accent_rgb"),
            "recommended_voice": manifest.get("recommended_voice"),
            "game_id": manifest.get("game_id"),
        }
