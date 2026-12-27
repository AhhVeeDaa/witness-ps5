"""Export portable WITNESS memory bundles (.wmem JSON) with SHA-256 integrity."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .memory_manager import MemoryManager
from .provenance import utc_now_iso

WMEM_FORMAT_VERSION = "1.0.0"


def build_export_package(
    manager: MemoryManager,
    *,
    embodiment: str = "ps5",
    include_ephemeral: bool = False,
    identity_id: str = "witness.core.avd",
    identity_version: str = "1.0.0",
) -> dict[str, Any]:
    """Build a signed portable .wmem dictionary exchangeable across embodiments."""
    all_memories = manager.list_memories(limit=500)
    memories = [
        mem for mem in all_memories if include_ephemeral or mem["tier"] != "ephemeral"
    ]
    payload_bytes = json.dumps(memories, sort_keys=True, ensure_ascii=False).encode("utf-8")
    digest = hashlib.sha256(payload_bytes).hexdigest()
    return {
        "format": "witness.memory.bundle",
        "format_version": WMEM_FORMAT_VERSION,
        "identity_id": identity_id,
        "identity_version": identity_version,
        "exported_from_embodiment": embodiment,
        "exported_at": utc_now_iso(),
        "record_count": len(memories),
        "sha256": digest,
        "memories": memories,
    }


def export_memories_to_file(
    manager: MemoryManager,
    output_path: Path,
    *,
    embodiment: str = "ps5",
    include_ephemeral: bool = False,
) -> dict[str, Any]:
    package = build_export_package(
        manager,
        embodiment=embodiment,
        include_ephemeral=include_ephemeral,
    )
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as handle:
        json.dump(package, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    manager.log_audit(
        actor="user",
        action="memory.export",
        target=str(out.name),
        outcome="allowed",
        details={"record_count": package["record_count"], "sha256": package["sha256"]},
    )
    return package
