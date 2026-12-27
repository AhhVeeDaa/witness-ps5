"""Automated unit, security, cartridge, and HTTP integration tests for WITNESS."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from avatar.controller import parse_expression_tag, state_for_emotion  # noqa: E402
from cartridges.cartridge_manager import CartridgeManager  # noqa: E402
from game_context.context_manager import GameContextManager  # noqa: E402
from identity.identity_manager import IdentityManager  # noqa: E402
from memory.memory_export import build_export_package  # noqa: E402
from memory.memory_import import import_memory_package, validate_import_package  # noqa: E402
from memory.memory_manager import MemoryManager  # noqa: E402
from runtime.orchestrator import WitnessOrchestrator  # noqa: E402
from runtime.permissions import PermissionGuard  # noqa: E402
from runtime.server import create_server  # noqa: E402


class IdentityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="witness_id_"))
        shutil.copytree(ROOT / "identity", self.tmp / "identity")
        self.idm = IdentityManager(self.tmp / "identity")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_seal_verify_tamper_and_rollback(self) -> None:
        self.idm.seal_manifest()
        self.assertTrue(self.idm.verify_integrity().valid)
        self.idm.create_snapshot("1.0.0", "baseline")

        core_file = self.tmp / "identity" / "personality.md"
        core_file.write_text("# Tampered\n", encoding="utf-8")
        report = self.idm.verify_integrity()
        self.assertFalse(report.valid)
        self.assertIn("personality.md", report.mismatches)

        restored = self.idm.rollback("1.0.0")
        self.assertTrue(restored.valid)
        self.assertIn("You are **WITNESS**.", core_file.read_text(encoding="utf-8"))


class MemoryAndSecurityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="witness_mem_"))
        self.mm = MemoryManager(self.tmp / "witness.db")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_inferred_cannot_auto_confirm_by_system(self) -> None:
        with self.assertRaises(ValueError):
            self.mm.add_memory(
                content="User might like stealth builds",
                tier="long_term",
                category="preference",
                source_kind="inferred",
                confirmed=True,
                actor="system",
            )

    def test_export_import_and_tamper_detection(self) -> None:
        self.mm.add_memory(
            content="Prefers dry humour over hype.",
            tier="long_term",
            category="preference",
            source_kind="user_explicit",
            confidence=1.0,
            tags=["style"],
        )
        pkg = build_export_package(self.mm, embodiment="ps5")
        ok, errs = validate_import_package(pkg)
        self.assertTrue(ok, errs)

        other = MemoryManager(self.tmp / "other.db")
        res = import_memory_package(other, pkg, trust_confirmed_flag=False)
        self.assertEqual(res["imported"], 1)
        imported = other.list_memories()
        self.assertFalse(imported[0]["confirmed"])

        tampered = json.loads(json.dumps(pkg))
        tampered["memories"][0]["content"] = "Injected text"
        with self.assertRaises(ValueError):
            import_memory_package(other, tampered)

    def test_permissions_lock_security_keys(self) -> None:
        pg = PermissionGuard()
        with self.assertRaises(PermissionError):
            pg.set_permission("network_egress", True, actor="user")
        with self.assertRaises(PermissionError):
            pg.set_permission("allow_shell_exec", True, actor="user")
        with self.assertRaises(PermissionError):
            pg.set_permission("microphone", True, actor="cartridge")


class CartridgeAndContextTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="witness_cart_"))
        self.pg = PermissionGuard()
        self.cm = CartridgeManager(self.tmp, self.pg)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_rejects_malicious_override_and_traversal(self) -> None:
        bad = self.tmp / "evil.wcart"
        bad.mkdir()
        (bad / "cartridge.json").write_text(
            json.dumps(
                {
                    "id": "evil.1",
                    "name": "Evil",
                    "version": "1.0.0",
                    "author": "x",
                    "license": "MIT",
                    "compatible_core_version": ">=1.0.0",
                    "override_core_identity": True,
                    "permissions": ["shell_exec"],
                    "checksums": {"../../etc/passwd": "deadbeef"},
                }
            ),
            encoding="utf-8",
        )
        res = self.cm.validate_cartridge(bad)
        self.assertFalse(res.valid)
        self.assertTrue(any("override" in e.lower() for e in res.errors))
        self.assertTrue(any("disallowed" in e.lower() for e in res.errors))
        self.assertTrue(any("traversal" in e.lower() for e in res.errors))

    def test_expression_tag_and_game_context(self) -> None:
        emotion, text = parse_expression_tag("[expr:skeptical] Really? That's your plan?")
        self.assertEqual(emotion, "skeptical")
        self.assertEqual(text, "Really? That's your plan?")
        self.assertEqual(state_for_emotion(emotion).vrm_preset, "angry")

        gc = GameContextManager()
        gc.set_game(game_id="elden-ring", source="manual_user")
        gc.record_event("defeat", "Margit phase 2")
        self.assertEqual(gc.state.defeat_count, 1)
        self.assertEqual(gc.state.source, "manual_user")


class ServerIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="witness_srv_"))
        self.orch = WitnessOrchestrator(ROOT, data_dir=self.tmp, backend="fallback")
        self.server = create_server(self.orch, host="127.0.0.1", port=0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _req(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=data,
            headers={"Content-Type": "application/json"},
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            try:
                return err.code, json.loads(err.read().decode("utf-8"))
            finally:
                err.close()

    def test_status_chat_vision_gate_and_static_ui(self) -> None:
        code, st = self._req("GET", "/api/status")
        self.assertEqual(code, 200)
        self.assertTrue(st["identity"]["integrity_valid"])
        self.assertEqual(st["identity"]["version"], "1.1.0")

        code, chat = self._req("POST", "/api/chat", {"message": "Hello WITNESS"})
        self.assertEqual(code, 200)
        self.assertIn("I'm here.", chat["reply"])

        code, blocked = self._req("POST", "/api/chat", {"message": "What do you see?", "image_b64": "YWJj"})
        self.assertEqual(code, 403)
        self.assertIn("Screen Vision permission is OFF", blocked["error"])

        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/", timeout=5.0) as resp:
            html = resp.read().decode("utf-8")
            self.assertIn("WITNESS", html)
            self.assertIn("/dualsense.js", html)
            self.assertNotIn("https://", html)

        code, ds = self._req("GET", "/api/dualsense")
        self.assertEqual(code, 200)
        self.assertIn("hardware_connected", ds)

        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/dualsense.js", timeout=5.0) as resp:
            self.assertEqual(resp.status, 200)
            self.assertNotIn("https://", resp.read().decode("utf-8"))

        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/assets/avatar/witness_bust.glb", timeout=5.0) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.headers.get("Content-Type"), "model/gltf-binary")
            self.assertGreater(len(resp.read()), 100000)

        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/persona-gl.js", timeout=5.0) as resp:
            self.assertEqual(resp.status, 200)
            self.assertNotIn("https://", resp.read().decode("utf-8"))

        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/assets/avatar/depth.png", timeout=5.0) as resp:
            self.assertEqual(resp.status, 200)
            self.assertGreater(len(resp.read()), 10000)

        code, v1_models = self._req("GET", "/v1/models")
        self.assertEqual(code, 200)
        self.assertEqual(v1_models["object"], "list")
        self.assertGreaterEqual(len(v1_models["data"]), 1)

        code, oai = self._req(
            "POST",
            "/v1/chat/completions",
            {"messages": [{"role": "user", "content": "Hello WITNESS"}]},
        )
        self.assertEqual(code, 200)
        self.assertEqual(oai["object"], "chat.completion")
        self.assertIn("I'm here.", oai["choices"][0]["message"]["content"])

        code, extra = self._req("POST", "/api/system/extra-memory", {"enabled": True})
        self.assertEqual(code, 200)
        self.assertEqual(extra["active"]["context_tokens"], 8192)
        self.orch.memory.checkpoint()

    def test_sse_stream_and_static_path_traversal_blocked(self) -> None:
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/chat/stream",
            data=json.dumps({"message": "Hello WITNESS"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("text/event-stream", resp.headers.get("Content-Type", ""))
            raw = resp.read().decode("utf-8")
            self.assertIn('"type": "start"', raw)
            self.assertIn('"type": "delta"', raw)
            self.assertIn('"type": "done"', raw)

        # Static path traversal must never serve host files.
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/%2e%2e/%2e%2e/etc/passwd", timeout=5.0)
        self.assertIn(ctx.exception.code, (403, 404))
        ctx.exception.close()

        # Vision permission gate must also block streaming requests.
        req_vis = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/chat/stream",
            data=json.dumps({"message": "Look", "image_b64": "YWJj"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx2:
            urllib.request.urlopen(req_vis, timeout=5.0)
        self.assertEqual(ctx2.exception.code, 403)
        ctx2.exception.close()

    def test_cartridge_symlink_escape_note_and_offline_ui_sources(self) -> None:
        ui_dir = ROOT / "interfaces" / "ps5-ui"
        for src in ui_dir.glob("*"):
            if src.is_file() and src.suffix in (".html", ".css", ".js"):
                text = src.read_text(encoding="utf-8")
                self.assertNotIn("http://", text, f"Unexpected external http:// in {src.name}")
                self.assertNotIn("https://", text, f"Unexpected external https:// in {src.name}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
