"""CLI launcher for WITNESS — The Portable Intelligence (PS5 Embodiment)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

WITNESS_ROOT = Path(__file__).resolve().parent.parent
if str(WITNESS_ROOT) not in sys.path:
    sys.path.insert(0, str(WITNESS_ROOT))

from runtime.orchestrator import WitnessOrchestrator
from runtime.server import create_server


def main() -> int:
    parser = argparse.ArgumentParser(description="WITNESS — The Portable Intelligence (AVD Studios)")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default loopback for offline safety)")
    parser.add_argument("--port", type=int, default=8765, help="HTTP server port")
    parser.add_argument("--backend", choices=("auto", "ollama", "llamacpp", "fallback"), default="auto")
    parser.add_argument("--model", default="qwen3.5:4b", help="Model ID for active backend")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--llamacpp-url", default="http://127.0.0.1:8080")
    parser.add_argument("--verify-only", action="store_true", help="Verify identity & cartridges then exit")
    parser.add_argument("--benchmark", action="store_true", help="Run real local benchmark then exit")
    args = parser.parse_args()

    orch = WitnessOrchestrator(
        WITNESS_ROOT,
        backend=args.backend,
        model_id=args.model,
        ollama_url=args.ollama_url,
        llamacpp_url=args.llamacpp_url,
    )

    if args.verify_only:
        report = {
            "identity": orch.identity.verify_integrity().to_dict(),
            "cartridges": orch.cartridges.discover(),
            "status": orch.status(),
        }
        print(json.dumps(report, indent=2))
        return 0 if report["identity"]["valid"] else 1

    if args.benchmark:
        print(json.dumps(orch.run_benchmark(), indent=2))
        return 0

    server = create_server(orch, host=args.host, port=args.port)
    print(f"LA VIE TECH LTD via AVD STUDIOS — WITNESS")
    print(f"  Embodiment: PS5 Model / Offline Companion")
    print(f"  Backend:    {orch.adapter.backend_name} ({orch.adapter.model_id})")
    print(f"  Interface:  http://{args.host}:{args.port}/")
    print(f"  Press Ctrl+C to shut down cleanly.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nWITNESS shutting down.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
