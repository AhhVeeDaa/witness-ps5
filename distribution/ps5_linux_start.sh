#!/usr/bin/env bash
# WITNESS PS5 Linux Launcher (ggml-vulkan / Mesa RADV)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
WITNESS_DIR="${WITNESS_DIR:-$(cd "$SCRIPT_DIR/.." && pwd)}"
MODEL_PATH="${WITNESS_MODEL:-$WITNESS_DIR/models/Qwen3-8B-Q4_K_M.gguf}"
PORT="${WITNESS_PORT:-8765}"
LLAMA_PORT="${WITNESS_LLAMA_PORT:-8080}"

echo "=== LA VIE TECH LTD via AVD STUDIOS — WITNESS (PS5 Linux) ==="
if command -v vulkaninfo >/dev/null 2>&1; then
  echo "--- Vulkan Device Probe ---"
  vulkaninfo --summary 2>/dev/null | head -n 24 || true
else
  echo "Note: vulkaninfo not installed; verify Mesa RADV before benchmarking."
fi

if [[ -f "$MODEL_PATH" ]] && command -v llama-server >/dev/null 2>&1; then
  echo "Launching llama-server (ggml-vulkan) with $MODEL_PATH on 127.0.0.1:${LLAMA_PORT}..."
  llama-server -m "$MODEL_PATH" --host 127.0.0.1 --port "$LLAMA_PORT" -ngl 99 -c 4096 &
  LLAMA_PID=$!
  trap 'kill "$LLAMA_PID" 2>/dev/null || true' EXIT
  sleep 2
else
  echo "No local llama-server or GGUF at $MODEL_PATH — falling back to Ollama or offline stub."
fi

cd "$WITNESS_DIR"
python3 runtime/launch.py --host 127.0.0.1 --port "$PORT" --backend auto --llamacpp-url "http://127.0.0.1:${LLAMA_PORT}"
