"""Provenance metadata helpers shared across WITNESS embodiments."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any

VALID_EMBODIMENTS = ("original", "app", "robot", "ps5", "imported", "system")
VALID_SOURCE_KINDS = (
    "user_explicit",
    "user_approved",
    "inferred",
    "game_event",
    "session_log",
    "imported_archive",
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class ProvenanceRecord:
    source_embodiment: str
    source_kind: str
    actor: str
    captured_at: str
    context_ref: str | None = None
    verified_by_user: bool = False
    model_id: str | None = None
    digest: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, ensure_ascii=False)


def build_provenance(
    *,
    content: str,
    source_embodiment: str,
    source_kind: str,
    actor: str = "user",
    context_ref: str | None = None,
    verified_by_user: bool = False,
    model_id: str | None = None,
) -> ProvenanceRecord:
    if source_embodiment not in VALID_EMBODIMENTS:
        raise ValueError(f"Unsupported source_embodiment: {source_embodiment!r}")
    if source_kind not in VALID_SOURCE_KINDS:
        raise ValueError(f"Unsupported source_kind: {source_kind!r}")
    digest = hashlib.sha256(content.strip().encode("utf-8")).hexdigest()[:24]
    return ProvenanceRecord(
        source_embodiment=source_embodiment,
        source_kind=source_kind,
        actor=actor,
        captured_at=utc_now_iso(),
        context_ref=context_ref,
        verified_by_user=verified_by_user,
        model_id=model_id,
        digest=digest,
    )


def parse_provenance(raw: str | dict[str, Any]) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("Provenance record must decode to a JSON object")
    return parsed
