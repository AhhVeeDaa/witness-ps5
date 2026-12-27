"""SQLite-backed persistent memory engine for WITNESS with provenance and audit logging."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from .provenance import build_provenance, parse_provenance, utc_now_iso

VALID_TIERS = ("long_term", "episodic", "game_session", "ephemeral")
VALID_CATEGORIES = (
    "preference",
    "episodic",
    "game_history",
    "inside_joke",
    "project",
    "interest",
    "cross_device_sync",
    "conversation_turn",
)
VALID_SENSITIVITIES = ("normal", "private", "pinned")


def _row_to_memory(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "tier": row["tier"],
        "category": row["category"],
        "content": row["content"],
        "summary": row["summary"],
        "source_embodiment": row["source_embodiment"],
        "source_kind": row["source_kind"],
        "provenance": parse_provenance(row["provenance_json"]),
        "confidence": float(row["confidence"]),
        "confirmed": bool(row["confirmed"]),
        "game_id": row["game_id"],
        "session_id": row["session_id"],
        "tags": json.loads(row["tags_json"] or "[]"),
        "sensitivity": row["sensitivity"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "expires_at": row["expires_at"],
        "deleted": bool(row["deleted"]),
    }


class MemoryManager:
    """Thread-safe local SQLite memory store separating identity from memories."""

    def __init__(self, db_path: Path, schema_path: Path | None = None) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.schema_path = Path(schema_path) if schema_path else Path(__file__).parent / "memory_schema.sql"
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def checkpoint(self) -> None:
        """Flush SQLite WAL frames into the main database file for safe USB/console shutdown."""
        with self._connect() as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def _init_db(self) -> None:
        schema_sql = self.schema_path.read_text(encoding="utf-8")
        with self._connect() as conn:
            conn.executescript(schema_sql)

    def add_memory(
        self,
        *,
        content: str,
        tier: str = "long_term",
        category: str = "episodic",
        source_embodiment: str = "ps5",
        source_kind: str = "user_explicit",
        confidence: float = 1.0,
        confirmed: bool | None = None,
        summary: str | None = None,
        game_id: str | None = None,
        session_id: str | None = None,
        tags: list[str] | None = None,
        sensitivity: str = "normal",
        expires_at: str | None = None,
        actor: str = "user",
        model_id: str | None = None,
        memory_id: str | None = None,
    ) -> dict[str, Any]:
        cleaned = content.strip()
        if not cleaned:
            raise ValueError("Memory content cannot be empty")
        if tier not in VALID_TIERS:
            raise ValueError(f"Invalid memory tier: {tier!r}")
        if category not in VALID_CATEGORIES:
            raise ValueError(f"Invalid memory category: {category!r}")
        if sensitivity not in VALID_SENSITIVITIES:
            raise ValueError(f"Invalid sensitivity: {sensitivity!r}")
        if not (0.0 <= confidence <= 1.0):
            raise ValueError(f"Confidence must be between 0.0 and 1.0, got {confidence}")

        # Inferred memories must never be auto-confirmed unless explicitly approved.
        is_confirmed = (
            bool(confirmed)
            if confirmed is not None
            else source_kind in ("user_explicit", "user_approved")
        )
        if source_kind == "inferred" and confirmed is True and actor != "user":
            raise ValueError("Only the user may confirm an inferred memory")

        record_id = memory_id or f"mem_{uuid.uuid4().hex[:16]}"
        now = utc_now_iso()
        prov = build_provenance(
            content=cleaned,
            source_embodiment=source_embodiment,
            source_kind=source_kind,
            actor=actor,
            context_ref=session_id or game_id,
            verified_by_user=is_confirmed and actor == "user",
            model_id=model_id,
        )
        clean_tags = [str(t).strip()[:40] for t in (tags or []) if str(t).strip()]

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO memories (
                    id, tier, category, content, summary, source_embodiment, source_kind,
                    provenance_json, confidence, confirmed, game_id, session_id,
                    tags_json, sensitivity, created_at, updated_at, expires_at, deleted
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (
                    record_id,
                    tier,
                    category,
                    cleaned,
                    summary.strip()[:240] if summary else None,
                    source_embodiment,
                    source_kind,
                    prov.to_json(),
                    float(confidence),
                    1 if is_confirmed else 0,
                    game_id,
                    session_id,
                    json.dumps(clean_tags),
                    sensitivity,
                    now,
                    now,
                    expires_at,
                ),
            )
            self._log_audit_conn(
                conn,
                actor=actor,
                action="memory.add",
                target=record_id,
                outcome="allowed",
                details={"tier": tier, "category": category, "source_kind": source_kind},
            )
        result = self.get_memory(record_id)
        assert result is not None
        return result

    def get_memory(self, memory_id: str, include_deleted: bool = False) -> dict[str, Any] | None:
        sql = "SELECT * FROM memories WHERE id = ?"
        params: list[Any] = [memory_id]
        if not include_deleted:
            sql += " AND deleted = 0"
        with self._connect() as conn:
            row = conn.execute(sql, params).fetchone()
        return _row_to_memory(row) if row else None

    def list_memories(
        self,
        *,
        tier: str | None = None,
        category: str | None = None,
        game_id: str | None = None,
        confirmed: bool | None = None,
        query: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit), 500))
        clauses = ["deleted = 0"]
        params: list[Any] = []
        if tier:
            clauses.append("tier = ?")
            params.append(tier)
        if category:
            clauses.append("category = ?")
            params.append(category)
        if game_id:
            clauses.append("game_id = ?")
            params.append(game_id)
        if confirmed is not None:
            clauses.append("confirmed = ?")
            params.append(1 if confirmed else 0)
        if query and query.strip():
            like = f"%{query.strip()}%"
            clauses.append("(content LIKE ? OR COALESCE(summary, '') LIKE ? OR tags_json LIKE ?)")
            params.extend([like, like, like])
        params.append(safe_limit)
        sql = (
            f"SELECT * FROM memories WHERE {' AND '.join(clauses)} "
            "ORDER BY CASE sensitivity WHEN 'pinned' THEN 0 ELSE 1 END, "
            "confirmed DESC, confidence DESC, updated_at DESC LIMIT ?"
        )
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [_row_to_memory(row) for row in rows]

    def update_memory(
        self,
        memory_id: str,
        *,
        content: str | None = None,
        category: str | None = None,
        confirmed: bool | None = None,
        confidence: float | None = None,
        tags: list[str] | None = None,
        sensitivity: str | None = None,
        actor: str = "user",
    ) -> dict[str, Any]:
        existing = self.get_memory(memory_id)
        if not existing:
            raise KeyError(f"Memory not found: {memory_id}")
        updates: list[str] = ["updated_at = ?"]
        params: list[Any] = [utc_now_iso()]

        if content is not None:
            cleaned = content.strip()
            if not cleaned:
                raise ValueError("Memory content cannot be empty")
            updates.append("content = ?")
            params.append(cleaned)
        if category is not None:
            if category not in VALID_CATEGORIES:
                raise ValueError(f"Invalid category: {category!r}")
            updates.append("category = ?")
            params.append(category)
        if confirmed is not None:
            updates.append("confirmed = ?")
            params.append(1 if confirmed else 0)
        if confidence is not None:
            if not (0.0 <= confidence <= 1.0):
                raise ValueError("Confidence must be between 0.0 and 1.0")
            updates.append("confidence = ?")
            params.append(float(confidence))
        if tags is not None:
            clean_tags = [str(t).strip()[:40] for t in tags if str(t).strip()]
            updates.append("tags_json = ?")
            params.append(json.dumps(clean_tags))
        if sensitivity is not None:
            if sensitivity not in VALID_SENSITIVITIES:
                raise ValueError(f"Invalid sensitivity: {sensitivity!r}")
            updates.append("sensitivity = ?")
            params.append(sensitivity)

        params.append(memory_id)
        with self._connect() as conn:
            conn.execute(f"UPDATE memories SET {', '.join(updates)} WHERE id = ?", params)
            self._log_audit_conn(
                conn,
                actor=actor,
                action="memory.update",
                target=memory_id,
                outcome="allowed",
                details={"fields": [u.split(" = ")[0] for u in updates[1:]]},
            )
        result = self.get_memory(memory_id)
        assert result is not None
        return result

    def delete_memory(self, memory_id: str, *, hard: bool = False, actor: str = "user") -> bool:
        with self._connect() as conn:
            if hard:
                cursor = conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            else:
                cursor = conn.execute(
                    "UPDATE memories SET deleted = 1, updated_at = ? WHERE id = ? AND deleted = 0",
                    (utc_now_iso(), memory_id),
                )
            removed = cursor.rowcount > 0
            self._log_audit_conn(
                conn,
                actor=actor,
                action="memory.delete_hard" if hard else "memory.delete",
                target=memory_id,
                outcome="allowed" if removed else "info",
                details={"removed": removed},
            )
        return removed

    def purge_ephemeral(self, session_id: str | None = None, actor: str = "user") -> int:
        with self._connect() as conn:
            if session_id:
                cursor = conn.execute(
                    "DELETE FROM memories WHERE tier = 'ephemeral' AND session_id = ?",
                    (session_id,),
                )
            else:
                cursor = conn.execute("DELETE FROM memories WHERE tier = 'ephemeral'")
            count = cursor.rowcount
            self._log_audit_conn(
                conn,
                actor=actor,
                action="memory.purge_ephemeral",
                target=session_id or "all",
                outcome="allowed",
                details={"purged": count},
            )
        return count

    def recall_relevant(
        self,
        prompt: str,
        *,
        game_id: str | None = None,
        limit: int = 8,
    ) -> list[dict[str, Any]]:
        """Lightweight offline token-overlap scorer with recency & confirmation weighting."""
        candidates = self.list_memories(limit=200)
        tokens = {t.lower().strip(".,!?;:\"'()") for t in prompt.split() if len(t) >= 3}

        def score(mem: dict[str, Any]) -> float:
            if mem["tier"] == "ephemeral":
                return -1.0
            base = 0.25
            if mem["sensitivity"] == "pinned":
                base += 1.5
            if mem["confirmed"]:
                base += 0.45
            base += mem["confidence"] * 0.35
            if game_id and mem.get("game_id") == game_id:
                base += 0.9
            haystack = f"{mem['content']} {' '.join(mem.get('tags', []))}".lower()
            hits = sum(1 for tok in tokens if tok in haystack)
            return base + hits * 0.6

        ranked = sorted(
            (m for m in candidates if score(m) >= 0.0),
            key=score,
            reverse=True,
        )
        return ranked[:limit]

    def record_session(
        self,
        *,
        session_id: str,
        embodiment: str,
        mode: str,
        game_id: str | None = None,
        active_cartridge: str | None = None,
        model_id: str | None = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO sessions (
                    id, embodiment, mode, game_id, active_cartridge, model_id, started_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (session_id, embodiment, mode, game_id, active_cartridge, model_id, utc_now_iso()),
            )

    def _log_audit_conn(
        self,
        conn: sqlite3.Connection,
        *,
        actor: str,
        action: str,
        target: str | None,
        outcome: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        conn.execute(
            """
            INSERT INTO audit_log (timestamp, actor, action, target, outcome, details_json)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (utc_now_iso(), actor, action, target, outcome, json.dumps(details or {}, ensure_ascii=False)),
        )

    def log_audit(
        self,
        *,
        actor: str,
        action: str,
        target: str | None = None,
        outcome: str = "info",
        details: dict[str, Any] | None = None,
    ) -> None:
        with self._connect() as conn:
            self._log_audit_conn(
                conn,
                actor=actor,
                action=action,
                target=target,
                outcome=outcome,
                details=details,
            )

    def list_audit_log(self, limit: int = 80) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit), 300))
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, timestamp, actor, action, target, outcome, details_json "
                "FROM audit_log ORDER BY id DESC LIMIT ?",
                (safe_limit,),
            ).fetchall()
        return [
            {
                "id": row["id"],
                "timestamp": row["timestamp"],
                "actor": row["actor"],
                "action": row["action"],
                "target": row["target"],
                "outcome": row["outcome"],
                "details": json.loads(row["details_json"] or "{}"),
            }
            for row in rows
        ]

    def stats(self) -> dict[str, Any]:
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM memories WHERE deleted = 0").fetchone()[0]
            confirmed = conn.execute(
                "SELECT COUNT(*) FROM memories WHERE deleted = 0 AND confirmed = 1"
            ).fetchone()[0]
            inferred = conn.execute(
                "SELECT COUNT(*) FROM memories WHERE deleted = 0 AND confirmed = 0"
            ).fetchone()[0]
            by_tier = {
                row["tier"]: row["c"]
                for row in conn.execute(
                    "SELECT tier, COUNT(*) AS c FROM memories WHERE deleted = 0 GROUP BY tier"
                ).fetchall()
            }
            audit_count = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
        return {
            "total": total,
            "confirmed": confirmed,
            "inferred": inferred,
            "by_tier": by_tier,
            "audit_events": audit_count,
            "db_path": str(self.db_path),
            "db_size_bytes": self.db_path.stat().st_size if self.db_path.exists() else 0,
        }
