"""Validated importer for cross-embodiment WITNESS memory bundles (.wmem JSON)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .memory_manager import MemoryManager, VALID_CATEGORIES, VALID_SENSITIVITIES, VALID_TIERS


def validate_import_package(package: dict[str, Any]) -> tuple[bool, list[str]]:
    errors: list[str] = []
    if not isinstance(package, dict):
        return False, ["Bundle root must be a JSON object"]
    if package.get("format") != "witness.memory.bundle":
        errors.append("Unsupported bundle format (expected witness.memory.bundle)")
    if package.get("identity_id") != "witness.core.avd":
        errors.append(f"Unexpected identity_id: {package.get('identity_id')!r}")
    memories = package.get("memories")
    if not isinstance(memories, list):
        errors.append("Field 'memories' must be a list")
        return False, errors
    expected_hash = package.get("sha256")
    if expected_hash:
        actual_hash = hashlib.sha256(
            json.dumps(memories, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        if actual_hash != expected_hash:
            errors.append("SHA-256 checksum mismatch; bundle may be corrupted or modified")
    return len(errors) == 0, errors


def import_memory_package(
    manager: MemoryManager,
    package: dict[str, Any],
    *,
    source_embodiment_override: str | None = None,
    trust_confirmed_flag: bool = False,
) -> dict[str, Any]:
    """Import memories without overwriting existing IDs or silently upgrading inferences."""
    ok, errors = validate_import_package(package)
    if not ok:
        manager.log_audit(
            actor="import",
            action="memory.import",
            target=str(package.get("exported_from_embodiment", "unknown")),
            outcome="denied",
            details={"errors": errors},
        )
        raise ValueError(f"Invalid memory bundle: {'; '.join(errors)}")

    imported = 0
    skipped = 0
    rejected = 0

    for item in package["memories"]:
        if not isinstance(item, dict) or not str(item.get("content", "")).strip():
            rejected += 1
            continue
        mem_id = item.get("id")
        if mem_id and manager.get_memory(str(mem_id), include_deleted=True) is not None:
            skipped += 1
            continue

        tier = item.get("tier", "episodic")
        category = item.get("category", "cross_device_sync")
        sensitivity = item.get("sensitivity", "normal")
        if tier not in VALID_TIERS or category not in VALID_CATEGORIES or sensitivity not in VALID_SENSITIVITIES:
            rejected += 1
            continue

        # Imported memories remain unconfirmed unless explicitly trusted by the user.
        confirmed = bool(item.get("confirmed", False)) if trust_confirmed_flag else False
        source_embodiment = source_embodiment_override or "imported"
        confidence = float(item.get("confidence", 0.7))
        confidence = max(0.0, min(1.0, confidence))

        manager.add_memory(
            content=str(item["content"]),
            tier=tier,
            category=category,
            source_embodiment=source_embodiment,
            source_kind="imported_archive",
            confidence=confidence,
            confirmed=confirmed,
            summary=item.get("summary"),
            game_id=item.get("game_id"),
            session_id=item.get("session_id"),
            tags=item.get("tags") if isinstance(item.get("tags"), list) else [],
            sensitivity=sensitivity,
            actor="user" if trust_confirmed_flag else "import",
            memory_id=str(mem_id) if mem_id else None,
        )
        imported += 1

    result = {"imported": imported, "skipped": skipped, "rejected": rejected}
    manager.log_audit(
        actor="user",
        action="memory.import",
        target=str(package.get("exported_from_embodiment", "unknown")),
        outcome="allowed",
        details=result,
    )
    return result


def import_memories_from_file(
    manager: MemoryManager,
    input_path: Path,
    *,
    trust_confirmed_flag: bool = False,
) -> dict[str, Any]:
    path = Path(input_path)
    with path.open("r", encoding="utf-8") as handle:
        package = json.load(handle)
    return import_memory_package(
        manager,
        package,
        trust_confirmed_flag=trust_confirmed_flag,
    )
