---
license: apache-2.0
tags:
  - witness
  - avd-studios
  - offline-ai
  - playstation-5
  - local-llm
  - llama-cpp
  - vulkan
  - companion
language:
  - en
---

<p align="center">
  <img src="brand/witness_banner.png" alt="WITNESS — Identity before model. Governed agency. Offline intelligence." width="100%">
</p>

# `LaVieTech-AVD/WITNESS-PS5-v1`

**LA VIE TECH LTD VIA AVD STUDIOS PRESENTS**

# WITNESS — The Portable Intelligence

**One Intelligence. Many Embodiments. One Continuous Identity.**

> **AVD is the system. WITNESS is the identity.**  
> This repository packages the portable identity architecture, memory engine, UI, cartridge validator, and offline distribution scripts for the PlayStation 5 embodiment of WITNESS.

## What Is Included (and What Is Not)

| Component | Included | License |
|---|---|---|
| WITNESS CORE (`identity/`, `memory/`, `runtime/`, `interfaces/ps5-ui/`) | Yes | Apache 2.0 (La Vie Tech LTD / AVD Studios) |
| Sample `.wcart` persona cartridges | Yes | MIT |
| Inference runtime (`llama.cpp` Vulkan / Ollama) | No (build/install separately) | MIT (`llama.cpp`) |
| LLM weights (recommended: Qwen3-4B / Qwen3-8B `Q4_K_M`, Phi-4-mini) | No (download separately) | Apache 2.0 (Qwen3) / MIT (Phi-4-mini) |
| Voice weights (recommended: Kokoro 82M / Ollama Phonon) | No (download separately) | Apache 2.0 (Piper engine is GPL-3.0; verify voice cards!) |
| PS5 firmware exploits / jailbreak payloads | **Never** | N/A |

## Supported Hardware & Environments

- **PS5 Linux (`ps5-linux-loader`, Oberon / Oberon Plus):** Primary local GPU inference target via `llama.cpp` + `ggml-vulkan` (Mesa RADV). No CUDA. Probe actual device with `vulkaninfo`; do not assume `gfx1030`.
- **External Companion Mode (Recommended for commercial PS5 gaming):** Run on macOS / Linux / Mini-PC over an offline LAN or desk setup for zero PS5 RAM/FPS impact.
- **Native PS5 Homebrew (OrbisOS):** Separate target; concurrent full-LLM inference alongside commercial games is **unproven / unsupported**.

## Quick Offline Start

```bash
python3 runtime/launch.py --verify-only
python3 runtime/launch.py --port 8765
# Open http://127.0.0.1:8765/
```

## Local API & Console Safety (v1.0.0)

- **OpenAI-compatible Local API:** `GET /v1/models` and `POST /v1/chat/completions` (routes external tools/UE5.9 through WITNESS CORE with `cache_prompt: true` KV-prefix reuse on `llama.cpp`).
- **Clean Shutdown & WAL Flush:** `POST /api/runtime/shutdown` (and **System → Quit**) unloads weights and checkpoints SQLite WAL before exit.
- **Extra Memory Guard:** `POST /api/system/extra-memory` switches KV budget explicitly between `4K` and `8K`.
- **PS4 vs PS5 Note:** Do **not** install PS4 `garlic-llm-ps4` `.pkg` builds expecting GPU execution on PS5 — Garlic targets PS4's 2013 GCN GPU + GDDR5 via bare-metal PM4/OpenCL, whereas PS5 targets RDNA 2 (*Oberon*) + GDDR6 via PS5 Linux `ggml-vulkan` (or native PS5 projects like `PS5LM`).

## Known Limitations

- Authentic `witness-core-v1.md` (Oct 30, 2025) is now linked and sealed in identity snapshot `1.1.0` (with `1.0.0` preserved for rollback); canonical `.wmem` conversation archive and voice reference checkpoint remain pending.
- Real PS5 Oberon Vulkan `llama-bench` metrics and DualSense hardware audio-haptics require testing on target PS5 hardware.
- Blu-ray ISO (`WITNESS_PS5_BD.iso`) is an archival distribution medium, not a universal auto-installer.
