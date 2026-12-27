"""Central runtime orchestrator connecting WITNESS CORE to replaceable embodiments."""

from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from avatar.controller import ExpressionState, parse_expression_tag, state_for_emotion
from cartridges.cartridge_manager import CartridgeManager
from game_context.context_manager import GameContextManager
from identity.identity_manager import IdentityManager
from memory.memory_export import build_export_package
from memory.memory_import import import_memory_package
from memory.memory_manager import MemoryManager
from models.adapters import DeterministicOfflineAdapter, LlamaCppVulkanAdapter, OllamaAdapter
from models.base import ModelAdapter, ModelMessage
from runtime.dualsense_linux import DualSenseController
from runtime.permissions import PermissionGuard
from runtime.resource_governor import ResourceGovernor
from voice.pipeline import VoicePipeline


class WitnessOrchestrator:
    """Owns WITNESS CORE, memory, permissions, and swappable model/voice/hardware adapters."""

    def __init__(
        self,
        root_dir: Path,
        *,
        data_dir: Path | None = None,
        backend: str = "auto",
        model_id: str = "qwen3.5:4b",
        ollama_url: str = "http://127.0.0.1:11434",
        llamacpp_url: str = "http://127.0.0.1:8080",
    ) -> None:
        self.root_dir = Path(root_dir)
        self.data_dir = Path(data_dir) if data_dir else self.root_dir / "data"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

        self.identity = IdentityManager(self.root_dir / "identity")
        manifest_hashes = self.identity._read_json("continuity_manifest.json").get("files", {})
        if not manifest_hashes:
            self.identity.seal_manifest()

        self.memory = MemoryManager(self.data_dir / "witness_memory.db")
        self.permissions = PermissionGuard()
        self.game_context = GameContextManager()
        self.dualsense = DualSenseController(
            enabled_lightbar=self.permissions.is_allowed("dualsense_lightbar"),
            enabled_haptics=self.permissions.is_allowed("dualsense_haptics"),
        )
        self.governor = ResourceGovernor()
        self.cartridges = CartridgeManager(self.root_dir / "cartridges", self.permissions)
        self.voice = VoicePipeline(ollama_url=ollama_url)

        self.ollama_url = ollama_url
        self.llamacpp_url = llamacpp_url
        self.ollama = OllamaAdapter(model_id=model_id, base_url=ollama_url)
        self.llamacpp = LlamaCppVulkanAdapter(model_id=model_id, base_url=llamacpp_url)
        self.fallback = DeterministicOfflineAdapter()
        self.preferred_backend = backend
        self.adapter: ModelAdapter = self._select_adapter(backend=backend, model_id=model_id)

        self.session_id = f"sess_{uuid.uuid4().hex[:12]}"
        self.conversation: list[dict[str, Any]] = []
        self.expression: ExpressionState = state_for_emotion("neutral")
        self.last_metrics: dict[str, Any] = {}
        self.started_at = time.time()

        self.memory.record_session(
            session_id=self.session_id,
            embodiment="ps5",
            mode=self.governor.state.mode,
            model_id=self.adapter.model_id,
        )
        self.memory.log_audit(
            actor="system",
            action="runtime.start",
            target=self.session_id,
            outcome="info",
            details={"backend": self.adapter.backend_name, "model_id": self.adapter.model_id},
        )

    def _select_adapter(self, *, backend: str, model_id: str) -> ModelAdapter:
        if backend == "fallback":
            return self.fallback
        if backend == "ollama":
            self.ollama.model_id = model_id
            return self.ollama if self.ollama.is_available() else self.fallback
        if backend == "llamacpp":
            self.llamacpp.model_id = model_id
            return self.llamacpp if self.llamacpp.is_available() else self.fallback
        self.llamacpp.model_id = model_id
        if self.llamacpp.is_available():
            return self.llamacpp
        self.ollama.model_id = model_id
        if self.ollama.is_available():
            return self.ollama
        return self.fallback

    def list_models(self) -> dict[str, Any]:
        ollama_models = self.ollama.list_local_models() if self.ollama.is_available() else []
        return {
            "active_backend": self.adapter.backend_name,
            "active_model": self.adapter.model_id,
            "backends": {
                "ollama": {
                    "available": self.ollama.is_available(),
                    "url": self.ollama_url,
                    "models": ollama_models,
                },
                "llama_cpp_vulkan": {
                    "available": self.llamacpp.is_available(),
                    "url": self.llamacpp_url,
                },
                "offline_fallback": {"available": True},
            },
            "ps5_recommended": [
                {
                    "id": "Qwen3-4B-Q4_K_M",
                    "size_gb": 2.5,
                    "license": "Apache 2.0",
                    "role": "Mode 2 — Game Co-Pilot / low-memory host",
                },
                {
                    "id": "Qwen3-8B-Q4_K_M",
                    "size_gb": 4.8,
                    "license": "Apache 2.0",
                    "role": "Mode 1 — Face-to-Face recommended sweet spot",
                },
                {
                    "id": "Phi-4-mini-Q4_K_M",
                    "size_gb": 2.4,
                    "license": "MIT",
                    "role": "Compact alternative LLM",
                },
                {
                    "id": "Qwen3-14B-Q4_K_M",
                    "size_gb": 8.5,
                    "license": "Apache 2.0",
                    "role": "Optional high-memory PS5 Linux (GTT >= 12 GB)",
                },
            ],
        }

    def select_model(self, *, backend: str, model_id: str) -> dict[str, Any]:
        with self._lock:
            self.preferred_backend = backend
            self.adapter = self._select_adapter(backend=backend, model_id=model_id)
            self.governor.set_component("llm_loaded", self.adapter.backend_name != "offline_fallback")
            self.memory.log_audit(
                actor="user",
                action="model.select",
                target=f"{self.adapter.backend_name}:{self.adapter.model_id}",
                outcome="allowed",
            )
            return self.list_models()

    def set_extra_memory(self, enabled: bool) -> dict[str, Any]:
        with self._lock:
            snap = self.governor.set_component("extra_memory_mode", bool(enabled))
            self.memory.log_audit(
                actor="user",
                action="runtime.extra_memory",
                target=f"ctx:{snap['active']['context_tokens']}",
                outcome="allowed",
                details={"enabled": bool(enabled)},
            )
            return snap

    def graceful_shutdown(self) -> dict[str, Any]:
        """Release model weights, flush SQLite WAL frames, and log exit (prevents console/USB corruption)."""
        with self._lock:
            released = self.ollama.unload() if self.adapter.backend_name == "ollama" else False
            self.governor.set_component("llm_loaded", False)
            self.memory.log_audit(
                actor="user",
                action="runtime.shutdown",
                target=self.session_id,
                outcome="info",
                details={"weights_released": released},
            )
            self.memory.checkpoint()
            return {"shutting_down": True, "weights_released": released, "wal_checkpointed": True}

    def openai_chat_completions(self, body: dict[str, Any]) -> dict[str, Any]:
        """OpenAI-compatible local completion endpoint (routes external tools/UE5.9/Cline through WITNESS CORE)."""
        raw_messages = body.get("messages") or []
        if not isinstance(raw_messages, list) or not raw_messages:
            raise ValueError("Field 'messages' must be a non-empty list")
        user_text = ""
        for msg in reversed(raw_messages):
            if isinstance(msg, dict) and msg.get("role") == "user":
                user_text = str(msg.get("content", "")).strip()
                break
        if not user_text:
            raise ValueError("No user message found in 'messages'")
        res = self.chat(user_text, think=bool(body.get("think", False)))
        m = res["metrics"]
        return {
            "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": m["model_id"],
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": res["reply"]},
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": m["prompt_tokens"],
                "completion_tokens": m["completion_tokens"],
                "total_tokens": m["prompt_tokens"] + m["completion_tokens"],
            },
            "witness": {"emotion": res["emotion"], "mode": res["mode"], "backend": m["backend"]},
        }

    def unload_model(self) -> dict[str, Any]:
        with self._lock:
            released = self.ollama.unload() if self.adapter.backend_name == "ollama" else False
            self.governor.set_component("llm_loaded", False)
            self.memory.log_audit(
                actor="user",
                action="model.unload",
                target=self.adapter.model_id,
                outcome="allowed",
                details={"released": released},
            )
            return {"released": released, "resources": self.governor.snapshot()}

    def status(self) -> dict[str, Any]:
        integrity = self.identity.verify_integrity()
        core = self.identity._read_json("witness_core.json")
        return {
            "identity": {
                "id": core["identity_id"],
                "display_name": core["display_name"],
                "studio": core["studio"],
                "positioning": core["positioning"],
                "version": integrity.version,
                "integrity_valid": integrity.valid,
                "mismatches": integrity.mismatches,
            },
            "session_id": self.session_id,
            "uptime_s": round(time.time() - self.started_at, 1),
            "active_backend": self.adapter.backend_name,
            "active_model": self.adapter.model_id,
            "expression": self.expression.to_dict(),
            "permissions": self.permissions.snapshot(),
            "indicators": self.permissions.indicators(),
            "game_context": self.game_context.get_state(),
            "dualsense": self.dualsense.status(),
            "resources": self.governor.snapshot(),
            "voice": self.voice.state.to_dict(),
            "memory_stats": self.memory.stats(),
            "active_cartridge": self.cartridges.get_active_overlay(),
            "last_metrics": self.last_metrics,
        }

    def _prepare_chat(
        self,
        user_text: str,
        *,
        mode: str | None = None,
        image_b64: str | None = None,
    ) -> tuple[str, str, dict[str, Any] | None, list[dict[str, Any]], dict[str, Any] | None, list[ModelMessage], int]:
        cleaned_input = (user_text or "").strip()
        if not cleaned_input:
            raise ValueError("Message cannot be empty")
        active_mode = mode or self.governor.state.mode
        if active_mode != self.governor.state.mode:
            self.governor.set_mode(active_mode)

        images: list[str] = []
        if image_b64:
            if not self.permissions.is_allowed("screen_vision"):
                self.memory.log_audit(
                    actor="runtime",
                    action="vision.attach",
                    target="screenshot",
                    outcome="denied",
                    details={"reason": "screen_vision permission disabled"},
                )
                raise PermissionError(
                    "Screen Vision permission is OFF. Enable it in Privacy Controls before attaching an image."
                )
            stripped = image_b64.split(",", 1)[-1].strip()
            if stripped:
                images.append(stripped)

        game_state = self.game_context.get_state() if self.permissions.is_allowed("game_context") else None
        memories = self.memory.recall_relevant(
            cleaned_input,
            game_id=game_state.get("game_id") if game_state else None,
            limit=8,
        )
        cartridge_overlay = self.cartridges.get_active_overlay()
        system_prompt = self.identity.compile_system_prompt(
            mode=active_mode,
            memories=memories,
            game_context=game_state,
            cartridge_persona=cartridge_overlay,
            permissions=self.permissions.snapshot(),
            quiet_mode=self.game_context.state.quiet_mode,
            spoiler_level=self.game_context.state.spoiler_level,
        )
        self.expression = state_for_emotion("thinking")
        messages: list[ModelMessage] = [ModelMessage(role="system", content=system_prompt)]
        for turn in self.conversation[-10:]:
            messages.append(ModelMessage(role=turn["role"], content=turn["content"]))
        messages.append(ModelMessage(role="user", content=cleaned_input, images=images))
        max_tokens = 96 if active_mode == "game_copilot" or self.game_context.state.quiet_mode else 260
        return cleaned_input, active_mode, game_state, memories, cartridge_overlay, messages, max_tokens

    def _finalize_chat(
        self,
        *,
        cleaned_input: str,
        raw_text: str,
        active_mode: str,
        game_state: dict[str, Any] | None,
        memories: list[dict[str, Any]],
        cartridge_overlay: dict[str, Any] | None,
        metrics: dict[str, Any],
    ) -> dict[str, Any]:
        emotion, reply_text = parse_expression_tag(raw_text)
        if not reply_text:
            reply_text = raw_text.strip() or "..."
        self.expression = state_for_emotion(emotion)
        accent = (cartridge_overlay or {}).get("avatar_accent_rgb") or self.expression.accent_rgb or [168, 197, 232]
        self.dualsense.enabled_lightbar = self.permissions.is_allowed("dualsense_lightbar")
        self.dualsense.enabled_haptics = self.permissions.is_allowed("dualsense_haptics")
        self.dualsense.set_lightbar(accent[0], accent[1], accent[2])

        self.conversation.append({"role": "user", "content": cleaned_input, "ts": time.time()})
        self.conversation.append(
            {
                "role": "assistant",
                "content": reply_text,
                "emotion": emotion,
                "model_id": metrics.get("model_id", self.adapter.model_id),
                "ts": time.time(),
            }
        )
        if self.permissions.is_allowed("persistent_memory_write"):
            self.memory.add_memory(
                content=f"User: {cleaned_input[:160]} | WITNESS: {reply_text[:200]}",
                tier="ephemeral",
                category="conversation_turn",
                source_embodiment="ps5",
                source_kind="session_log",
                confidence=0.8,
                confirmed=False,
                game_id=game_state.get("game_id") if game_state else None,
                session_id=self.session_id,
                actor="system",
                model_id=metrics.get("model_id", self.adapter.model_id),
            )
        self.last_metrics = metrics
        return {
            "reply": reply_text,
            "raw": raw_text,
            "emotion": emotion,
            "expression": self.expression.to_dict(),
            "mode": active_mode,
            "recalled_memories": [
                {
                    "id": m["id"],
                    "tier": m["tier"],
                    "category": m["category"],
                    "content": m["content"],
                    "confirmed": m["confirmed"],
                    "confidence": m["confidence"],
                }
                for m in memories
            ],
            "metrics": self.last_metrics,
            "dualsense": self.dualsense.status(),
        }

    def chat(
        self,
        user_text: str,
        *,
        mode: str | None = None,
        think: bool = False,
        image_b64: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            cleaned_input, active_mode, game_state, memories, cartridge_overlay, messages, max_tokens = self._prepare_chat(
                user_text, mode=mode, image_b64=image_b64
            )
            response = self.adapter.generate(
                messages, max_tokens=max_tokens, temperature=0.68, think=think
            )
            metrics = {
                "latency_ms": round(response.latency_ms, 2),
                "prompt_tokens": response.prompt_tokens,
                "completion_tokens": response.completion_tokens,
                "tokens_per_second": round(response.tokens_per_second, 2),
                "model_id": response.model_id,
                "backend": response.backend,
                "is_fallback": response.is_fallback,
            }
            return self._finalize_chat(
                cleaned_input=cleaned_input,
                raw_text=response.text,
                active_mode=active_mode,
                game_state=game_state,
                memories=memories,
                cartridge_overlay=cartridge_overlay,
                metrics=metrics,
            )

    def chat_stream(
        self,
        user_text: str,
        *,
        mode: str | None = None,
        think: bool = False,
        image_b64: str | None = None,
    ) -> Iterator[dict[str, Any]]:
        with self._lock:
            cleaned_input, active_mode, game_state, memories, cartridge_overlay, messages, max_tokens = self._prepare_chat(
                user_text, mode=mode, image_b64=image_b64
            )
            yield {
                "type": "start",
                "mode": active_mode,
                "model_id": self.adapter.model_id,
                "backend": self.adapter.backend_name,
            }
            raw_acc = ""
            tag_resolved = False
            final_metrics: dict[str, Any] = {
                "model_id": self.adapter.model_id,
                "backend": self.adapter.backend_name,
                "latency_ms": 0.0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "tokens_per_second": 0.0,
                "is_fallback": self.adapter.backend_name == "offline_fallback",
            }
            for delta, meta in self.adapter.stream_generate(
                messages, max_tokens=max_tokens, temperature=0.68, think=think
            ):
                if meta:
                    final_metrics = meta
                    continue
                if not delta:
                    continue
                raw_acc += delta
                if not tag_resolved:
                    if "]" in raw_acc:
                        emotion, remainder = parse_expression_tag(raw_acc)
                        self.expression = state_for_emotion(emotion)
                        yield {"type": "emotion", "emotion": emotion, "expression": self.expression.to_dict()}
                        if remainder:
                            yield {"type": "delta", "text": remainder}
                        tag_resolved = True
                    elif len(raw_acc) >= 24 or not raw_acc.lstrip().startswith("["):
                        yield {"type": "emotion", "emotion": "neutral", "expression": state_for_emotion("neutral").to_dict()}
                        yield {"type": "delta", "text": raw_acc}
                        tag_resolved = True
                else:
                    yield {"type": "delta", "text": delta}

            if not tag_resolved and raw_acc:
                yield {"type": "delta", "text": raw_acc}
            result = self._finalize_chat(
                cleaned_input=cleaned_input,
                raw_text=raw_acc,
                active_mode=active_mode,
                game_state=game_state,
                memories=memories,
                cartridge_overlay=cartridge_overlay,
                metrics=final_metrics,
            )
            yield {"type": "done", **result}

    def clear_session(self) -> dict[str, Any]:
        with self._lock:
            self.conversation.clear()
            purged = self.memory.purge_ephemeral(session_id=self.session_id)
            self.expression = state_for_emotion("neutral")
            return {"cleared": True, "purged_ephemeral": purged}

    def set_permission(self, key: str, enabled: bool) -> dict[str, Any]:
        with self._lock:
            try:
                perms = self.permissions.set_permission(key, enabled, actor="user")
            except (KeyError, PermissionError) as exc:
                self.memory.log_audit(
                    actor="user",
                    action="permission.set",
                    target=key,
                    outcome="denied",
                    details={"enabled": enabled, "error": str(exc)},
                )
                raise
            self.dualsense.enabled_lightbar = perms["dualsense_lightbar"]
            self.dualsense.enabled_haptics = perms["dualsense_haptics"]
            self.memory.log_audit(
                actor="user",
                action="permission.set",
                target=key,
                outcome="allowed",
                details={"enabled": enabled},
            )
            return {"permissions": perms, "indicators": self.permissions.indicators()}

    def export_memories(self, include_ephemeral: bool = False) -> dict[str, Any]:
        version = self.identity._read_json("identity_version.json").get("current_version", "1.0.0")
        return build_export_package(
            self.memory,
            embodiment="ps5",
            include_ephemeral=include_ephemeral,
            identity_version=version,
        )

    def import_memories(self, package: dict[str, Any], *, trust_confirmed: bool = False) -> dict[str, Any]:
        return import_memory_package(self.memory, package, trust_confirmed_flag=trust_confirmed)

    def run_benchmark(self) -> dict[str, Any]:
        """Measure actual local latency on identity verification, SQLite memory, and model inference."""
        t0 = time.perf_counter()
        integrity = self.identity.verify_integrity()
        identity_verify_ms = (time.perf_counter() - t0) * 1000.0

        t1 = time.perf_counter()
        bench_mem = self.memory.add_memory(
            content="Benchmark probe — ephemeral read/write check.",
            tier="ephemeral",
            category="conversation_turn",
            source_embodiment="system",
            source_kind="session_log",
            confidence=1.0,
            actor="benchmark",
            session_id=self.session_id,
        )
        _ = self.memory.recall_relevant("benchmark probe", limit=5)
        self.memory.delete_memory(bench_mem["id"], hard=True, actor="benchmark")
        sqlite_cycle_ms = (time.perf_counter() - t1) * 1000.0

        t2 = time.perf_counter()
        resp = self.adapter.generate(
            [
                ModelMessage(role="system", content="You are WITNESS. Reply with one crisp sentence."),
                ModelMessage(role="user", content="State your operational status briefly."),
            ],
            max_tokens=48,
            temperature=0.3,
            think=False,
        )
        llm_wall_ms = (time.perf_counter() - t2) * 1000.0

        result = {
            "host": self.governor.snapshot()["host"],
            "identity_valid": integrity.valid,
            "identity_verify_ms": round(identity_verify_ms, 3),
            "sqlite_write_recall_delete_ms": round(sqlite_cycle_ms, 3),
            "llm_backend": resp.backend,
            "llm_model": resp.model_id,
            "llm_is_fallback": resp.is_fallback,
            "llm_wall_ms": round(llm_wall_ms, 2),
            "llm_prompt_tokens": resp.prompt_tokens,
            "llm_completion_tokens": resp.completion_tokens,
            "llm_tokens_per_second": round(resp.tokens_per_second, 2),
            "llm_sample_reply": resp.text[:160],
        }
        self.memory.log_audit(
            actor="benchmark",
            action="runtime.benchmark",
            target=resp.model_id,
            outcome="info",
            details=result,
        )
        return result
