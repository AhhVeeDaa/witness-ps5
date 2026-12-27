"""Zero-dependency offline HTTP server for WITNESS PS5 Companion UI and REST API."""

from __future__ import annotations

import json
import mimetypes
import threading
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from runtime.orchestrator import WitnessOrchestrator

STATIC_MIME_MAP = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".ico": "image/x-icon",
    ".wav": "audio/wav",
    ".glb": "model/gltf-binary",
}


class WitnessRequestHandler(BaseHTTPRequestHandler):
    orchestrator: WitnessOrchestrator
    static_dir: Path

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        del format, args  # Quiet local console logs

    def _send_json(self, status: int, payload: Any) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; "
            "frame-ancestors 'none';",
        )
        self.end_headers()
        self.wfile.write(raw)

    def _send_bytes(self, status: int, data: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or "0")
        if length <= 0:
            return {}
        if length > 10 * 1024 * 1024:
            raise ValueError("Payload exceeds 10 MB safety limit")
        raw = self.rfile.read(length)
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("JSON request body must be an object")
        return data

    def _serve_static(self, rel_path: str) -> None:
        root = self.static_dir.resolve()
        cleaned = "index.html" if rel_path in ("", "/") else rel_path.lstrip("/")
        target = (root / cleaned).resolve()
        if root != target and root not in target.parents:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Path traversal denied"})
            return
        if not target.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Asset not found: {cleaned}"})
            return
        ctype = STATIC_MIME_MAP.get(target.suffix.lower()) or mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        self._send_bytes(HTTPStatus.OK, target.read_bytes(), ctype)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        orch = self.orchestrator

        try:
            if path == "/api/status":
                self._send_json(HTTPStatus.OK, orch.status())
            elif path == "/api/identity":
                bundle = orch.identity.load_bundle()
                integrity = orch.identity.verify_integrity().to_dict()
                self._send_json(
                    HTTPStatus.OK,
                    {**bundle, "integrity": integrity, "snapshots": orch.identity.list_snapshots()},
                )
            elif path == "/api/models":
                self._send_json(HTTPStatus.OK, orch.list_models())
            elif path == "/v1/models":
                info = orch.list_models()
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "object": "list",
                        "data": [
                            {
                                "id": info["active_model"],
                                "object": "model",
                                "owned_by": "la-vie-tech-avd-witness",
                                "backend": info["active_backend"],
                            }
                        ],
                    },
                )
            elif path == "/api/memories":
                tier = qs.get("tier", [None])[0]
                category = qs.get("category", [None])[0]
                query = qs.get("q", [None])[0]
                limit = int(qs.get("limit", ["120"])[0])
                items = orch.memory.list_memories(tier=tier, category=category, query=query, limit=limit)
                self._send_json(HTTPStatus.OK, {"memories": items, "stats": orch.memory.stats()})
            elif path == "/api/memories/export":
                include_eph = qs.get("include_ephemeral", ["false"])[0].lower() == "true"
                self._send_json(HTTPStatus.OK, orch.export_memories(include_ephemeral=include_eph))
            elif path == "/api/game":
                self._send_json(
                    HTTPStatus.OK,
                    {"state": orch.game_context.get_state(), "profiles": orch.game_context.list_profiles()},
                )
            elif path == "/api/permissions":
                self._send_json(
                    HTTPStatus.OK,
                    {"permissions": orch.permissions.snapshot(), "indicators": orch.permissions.indicators()},
                )
            elif path == "/api/cartridges":
                self._send_json(
                    HTTPStatus.OK,
                    {"cartridges": orch.cartridges.discover(), "active_id": orch.cartridges.active_cartridge_id},
                )
            elif path == "/api/voice":
                self._send_json(
                    HTTPStatus.OK,
                    {"state": orch.voice.state.to_dict(), "engines": orch.voice.available_engines()},
                )
            elif path == "/api/dualsense":
                self._send_json(HTTPStatus.OK, orch.dualsense.status())
            elif path == "/api/audit":
                limit = int(qs.get("limit", ["60"])[0])
                self._send_json(HTTPStatus.OK, {"events": orch.memory.list_audit_log(limit=limit)})
            elif not path.startswith("/api/"):
                self._serve_static(path)
            else:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown API endpoint: {path}"})
        except Exception as exc:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

    def do_POST(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        orch = self.orchestrator

        try:
            body = self._read_json_body()
            if path == "/api/chat":
                result = orch.chat(
                    str(body.get("message", "")),
                    mode=body.get("mode"),
                    think=bool(body.get("think", False)),
                    image_b64=body.get("image_b64"),
                )
                self._send_json(HTTPStatus.OK, result)
            elif path == "/api/chat/stream":
                gen = orch.chat_stream(
                    str(body.get("message", "")),
                    mode=body.get("mode"),
                    think=bool(body.get("think", False)),
                    image_b64=body.get("image_b64"),
                )
                try:
                    first = next(gen)
                except PermissionError as exc:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                    return
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                try:
                    for event in (first, *()):
                        chunk = f"data: {json.dumps(event, ensure_ascii=False)}\n\n".encode("utf-8")
                        self.wfile.write(chunk)
                        self.wfile.flush()
                    for event in gen:
                        chunk = f"data: {json.dumps(event, ensure_ascii=False)}\n\n".encode("utf-8")
                        self.wfile.write(chunk)
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
            elif path == "/api/session/clear":
                self._send_json(HTTPStatus.OK, orch.clear_session())
            elif path == "/api/mode":
                snap = orch.governor.set_mode(str(body.get("mode", "face_to_face")))
                self._send_json(HTTPStatus.OK, snap)
            elif path == "/api/identity/verify":
                self._send_json(HTTPStatus.OK, orch.identity.verify_integrity().to_dict())
            elif path == "/api/identity/snapshot":
                version = str(body.get("version", "")).strip()
                note = str(body.get("note", "Manual identity snapshot")).strip()
                dest = orch.identity.create_snapshot(version, note)
                orch.memory.log_audit(actor="user", action="identity.snapshot", target=version, outcome="allowed")
                self._send_json(HTTPStatus.OK, {"snapshot": str(dest.name), "snapshots": orch.identity.list_snapshots()})
            elif path == "/api/identity/rollback":
                version = str(body.get("version", "")).strip()
                report = orch.identity.rollback(version).to_dict()
                orch.memory.log_audit(actor="user", action="identity.rollback", target=version, outcome="allowed")
                self._send_json(HTTPStatus.OK, report)
            elif path == "/api/memories":
                created = orch.memory.add_memory(
                    content=str(body.get("content", "")),
                    tier=str(body.get("tier", "long_term")),
                    category=str(body.get("category", "preference")),
                    source_embodiment=str(body.get("source_embodiment", "ps5")),
                    source_kind=str(body.get("source_kind", "user_explicit")),
                    confidence=float(body.get("confidence", 1.0)),
                    confirmed=body.get("confirmed"),
                    game_id=body.get("game_id"),
                    tags=body.get("tags") if isinstance(body.get("tags"), list) else [],
                    sensitivity=str(body.get("sensitivity", "normal")),
                    actor="user",
                )
                self._send_json(HTTPStatus.CREATED, created)
            elif path == "/api/memories/import":
                package = body.get("package", body)
                trust = bool(body.get("trust_confirmed", False))
                result = orch.import_memories(package, trust_confirmed=trust)
                self._send_json(HTTPStatus.OK, result)
            elif path == "/api/game":
                state = orch.game_context.set_game(
                    game_id=body.get("game_id"),
                    title=body.get("title"),
                    genre=body.get("genre"),
                    source=str(body.get("source", "manual_user")),
                    confidence=float(body.get("confidence", 1.0)),
                    notes=body.get("notes"),
                )
                if "spoiler_level" in body:
                    state = orch.game_context.set_spoiler_level(str(body["spoiler_level"]))
                if "quiet_mode" in body:
                    state = orch.game_context.set_quiet_mode(bool(body["quiet_mode"]))
                self._send_json(HTTPStatus.OK, state)
            elif path == "/api/game/event":
                state = orch.game_context.record_event(
                    str(body.get("event_type", "note")),
                    detail=body.get("detail"),
                    source=str(body.get("source", "manual_user")),
                )
                self._send_json(HTTPStatus.OK, state)
            elif path == "/api/permissions":
                res = orch.set_permission(str(body.get("key", "")), bool(body.get("enabled", False)))
                self._send_json(HTTPStatus.OK, res)
            elif path == "/api/models/select":
                res = orch.select_model(
                    backend=str(body.get("backend", "auto")),
                    model_id=str(body.get("model_id", "qwen3.5:4b")),
                )
                self._send_json(HTTPStatus.OK, res)
            elif path == "/api/models/unload":
                self._send_json(HTTPStatus.OK, orch.unload_model())
            elif path == "/api/system/extra-memory":
                self._send_json(HTTPStatus.OK, orch.set_extra_memory(bool(body.get("enabled", False))))
            elif path == "/api/runtime/shutdown":
                res = orch.graceful_shutdown()
                self._send_json(HTTPStatus.OK, res)
                threading.Thread(target=self.server.shutdown, daemon=True).start()
            elif path == "/v1/chat/completions":
                self._send_json(HTTPStatus.OK, orch.openai_chat_completions(body))
            elif path == "/api/cartridges/activate":
                cid = body.get("cartridge_id")
                overlay = orch.cartridges.activate(str(cid) if cid else None)
                orch.memory.log_audit(
                    actor="user",
                    action="cartridge.activate",
                    target=str(cid or "none"),
                    outcome="allowed",
                )
                self._send_json(HTTPStatus.OK, {"active": overlay, "cartridges": orch.cartridges.discover()})
            elif path == "/api/voice/select":
                voice = orch.voice.set_voice(str(body.get("voice", "Hugh")))
                self._send_json(HTTPStatus.OK, {"active_voice": voice})
            elif path == "/api/voice/interrupt":
                self._send_json(HTTPStatus.OK, orch.voice.mark_interrupt())
            elif path == "/api/voice/synthesize":
                text = str(body.get("text", "")).strip()
                voice = body.get("voice")
                speed = float(body.get("speed", 1.0))
                audio, ctype, latency_ms = orch.voice.synthesize(text, voice=voice, speed=speed)
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(audio)))
                self.send_header("X-Witness-TTS-Latency-Ms", f"{latency_ms:.1f}")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(audio)
            elif path == "/api/dualsense/lightbar":
                res = orch.dualsense.set_lightbar(body.get("r", 168), body.get("g", 197), body.get("b", 232))
                self._send_json(HTTPStatus.OK, res)
            elif path == "/api/dualsense/pulse":
                self._send_json(HTTPStatus.OK, orch.dualsense.pulse_ack(str(body.get("label", "attention"))))
            elif path == "/api/benchmark":
                self._send_json(HTTPStatus.OK, orch.run_benchmark())
            else:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown API endpoint: {path}"})
        except PermissionError as exc:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
        except (ValueError, KeyError, FileNotFoundError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception as exc:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

    def do_PATCH(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        if not parsed.path.startswith("/api/memories/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        memory_id = parsed.path.split("/api/memories/", 1)[1].strip("/")
        try:
            body = self._read_json_body()
            updated = self.orchestrator.memory.update_memory(
                memory_id,
                content=body.get("content"),
                category=body.get("category"),
                confirmed=body.get("confirmed"),
                confidence=float(body["confidence"]) if "confidence" in body else None,
                tags=body.get("tags"),
                sensitivity=body.get("sensitivity"),
                actor="user",
            )
            self._send_json(HTTPStatus.OK, updated)
        except KeyError as exc:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

    def do_DELETE(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        if not parsed.path.startswith("/api/memories/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        memory_id = parsed.path.split("/api/memories/", 1)[1].strip("/")
        qs = urllib.parse.parse_qs(parsed.query)
        hard = qs.get("hard", ["false"])[0].lower() == "true"
        removed = self.orchestrator.memory.delete_memory(memory_id, hard=hard, actor="user")
        if not removed:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Memory not found: {memory_id}"})
            return
        self._send_json(HTTPStatus.OK, {"deleted": True, "id": memory_id, "hard": hard})


def create_server(
    orchestrator: WitnessOrchestrator,
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
    static_dir: Path | None = None,
) -> ThreadingHTTPServer:
    resolved_static = static_dir or (orchestrator.root_dir / "interfaces" / "ps5-ui")

    class BoundHandler(WitnessRequestHandler):
        pass

    BoundHandler.orchestrator = orchestrator
    BoundHandler.static_dir = resolved_static
    return ThreadingHTTPServer((host, port), BoundHandler)
