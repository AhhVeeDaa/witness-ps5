# ADR-001: WITNESS — The Portable Intelligence (PS5 Embodiment Architecture)

**Author:** La Vie Tech LTD via AVD Studios  
**Status:** Accepted (Phase 1 Discovery Complete)  
**Date:** 2026-12-27  

## 1. Context

WITNESS is an existing AI identity designed to persist across four embodiments:
1. **Original WITNESS** — Source identity (personality, values, continuity).
2. **WITNESS App** — Digital desktop/mobile application.
3. **WITNESS One** — Physical mobile robot (with hardware-isolated safety controller).
4. **WITNESS Model (PS5)** — Offline-first, portable AI companion for jailbroken PlayStation 5 systems.

**Core Principle:** *AVD is the system. WITNESS is the identity.*  
The LLM, voice engine, avatar renderer, and host runtime are replaceable components.

## 2. Discovery Findings (Observed Environment)

### Development Host (This Machine)
- **Workspace:** Local dev repository (isolated from sibling projects so existing apps remain untouched).
- **Existing WITNESS materials discovered:** Authentic `witness-core-v1.md` (Oct 30, 2025) and **Witness for macOS v1.7.1** brand assets (`見` cyan/dark glyph, `witness_banner.png`, `AppIcon.icns`) were later located and linked under identity snapshot `1.1.0` (snapshot `1.0.0` preserved for rollback).
- **Project Root:** `witness/` (portable relative layout).
- **Hardware:** Apple M4, 16 GB unified memory (`17,179,869,184` bytes), 63 GB free disk.
- **Toolchains:** Python 3.15.2, Node v24.22.3, npm, bun, uv, sqlite3, ffmpeg, cmake, make, hdiutil. (`llama-cli`, `llama-server`, `cargo`, `xorriso` not installed.)
- **Local AI Runtime:** Ollama `0.40.25` running locally at `http://127.0.0.1:11434` with:
  - `qwen3.5:4b` (4.5B params, Apache 2.0, `nvfp4`, 4.0 GB on disk, supports `completion`, `vision`, `thinking`, `tools`)
  - `nemotron-bolt:latest` (7.5B params, `gemma4` arch, `Q4_K_M`, 6.2 GB on disk, supports `completion`, `tools`, `thinking`)
  - `phonon:latest` (`gradium_phonon_tts`, 43.49M params, Apache 2.0 + `gradium/phonon-voices`, 112 MB on disk, local speech synthesis via `/v1/audio/speech`)

### Target Hardware (PlayStation 5)
- **APU:** Custom AMD Oberon / Oberon Plus (Zen 2 8-core CPU + RDNA 2 GPU, 36 CU, mapped under Linux Mesa RADV near `gfx1010`/`gfx1013` — **exact PCI/ISA target must be verified on real hardware via `vulkaninfo`**, never hardcoded blindly as `gfx1030`).
- **Memory:** 16 GB unified GDDR6 (~448 GB/s theoretical bandwidth).
- **Inference API:** **Vulkan (`ggml-vulkan`) via `llama.cpp`**. No NVIDIA CUDA. Official consumer ROCm is not supported on Oberon under PS5 Linux.
- **Memory Carve-Out (PS5 Linux):** Community deployments pass kernel parameters such as `amdgpu.gttsize=12288`, exposing roughly **11–12 GB** usable for GGUF weights + KV cache. Treat previous 10.5 GB foreground / 3 GB background numbers as **engineering hypotheses** until benchmarked on target hardware.

## 3. Crucial Runtime Separation: PS5 Linux vs. Native PS5 Homebrew

| Capability | PS5 Linux (`ps5-linux-loader`) | Native PS5 Homebrew (OrbisOS / `etaHEN`) | External Companion Mode (LAN/USB host) |
|---|---|---|---|
| Full Vulkan GPU LLM (`llama.cpp`) | Supported (Mesa RADV, verified community builds) | Unverified / Not standard | Supported on companion PC/Mac/Pi |
| 11–12 GB Unified Memory Access | Supported via GTT carve-out tuning | No (OrbisOS reserves OS/game pools strictly) | Depends on companion host |
| Running concurrently with commercial PS5 game | No (Linux replaces OrbisOS while booted) | Severe constraints (OOM/crash risk) | Yes (zero PS5 FPS/RAM impact) |
| Active game title / trophy telemetry | No | Partial (overlay/homebrew APIs) | Manual / capture card / local hook |
| DualSense (`hid-playstation`) | Supported over USB/BT (`evdev`, `hidraw`, LED/lightbar) | OrbisOS native APIs | Supported via USB/BT / Web Gamepad API |
| Audio (`PipeWire`/`ALSA`) | Supported | Limited / app-scoped | Supported |

## 4. Architectural Decisions

1. **Zero-Dependency Python Core (`witness/`):** Identity, memory (SQLite + WAL), provenance, cartridge validation, permission guardrails, model routing, voice pipeline interfaces, avatar expression controller, game context, DualSense abstraction, and local HTTP/SSE API server use only the Python standard library so WITNESS runs identically on macOS, Linux, and PS5 Linux.
2. **Identity-First, Model-Agnostic Architecture:** Core identity lives in versioned JSON/Markdown files in `identity/` with SHA-256 verification and snapshot rollback. Model adapters consume compiled prompt envelopes and never own identity or memory.
3. **Strict Permission & Security Boundary:** `runtime/permissions.py` enforces hardware/sensor permissions independently of LLM output and Persona Cartridges (`.wcart`).
4. **Honest Offline Game Awareness:** `game_context/` never fabricates screen visibility or process telemetry. Every context event carries explicit `source` and `confidence`.
5. **Local-First Neural Voice + Barge-In:** Interruptible half-duplex with barge-in using Ollama `phonon:latest` locally, with pluggable Kokoro (Apache 2.0), Piper (GPL-3.0 engine; verify individual voice cards), `whisper.cpp` (MIT), and Silero VAD (MIT). Full-duplex is never claimed unless simultaneous AEC + capture + playback is verified.
6. **Three-Tier Model Selection:** Apache 2.0 `Qwen3-4B` (~2.5 GB) / `Qwen3-8B` (~4.8 GB) / optional `Qwen3-14B` (~8.5 GB); MIT `Phi-4-mini` (~2.4 GB); `Gemma 3` noted as custom *Gemma Terms of Use*. Dev host runs `qwen3.5:4b` (Apache 2.0, vision + thinking).
7. **AAA Console-Grade Web Interface (`interfaces/ps5-ui/`):** Self-contained offline HTML5/CSS/JS + procedural Canvas2D/WebGL-grade expressive avatar + Web Audio API + Web Gamepad API. Zero external CDNs, zero telemetry.
8. **Exploit Boundary:** No firmware exploits, jailbreak payloads, or bypasses are included. Blu-ray ISO is a distribution medium, not a universal auto-installer.
