# WITNESS — PS5 Technical Feasibility & Compatibility Report

**Project:** La Vie Tech LTD via AVD Studios — WITNESS (The Portable Intelligence)  
**Date:** 2026-12-27  
**Verification Status:** Literature & community baseline verified; **real PS5 hardware validation pending**.

## 1. Hardware Reality Check (PlayStation 5)

| Subsystem | Specification | Engineering Implication for WITNESS |
|---|---|---|
| CPU | AMD Zen 2, 8 cores / 16 threads | Solid for VAD, Whisper small/base, Kokoro/Piper CPU TTS, SQLite, UI server. |
| GPU | Semi-custom AMD RDNA 2 (*Oberon* / *Oberon Plus*) | Use **Vulkan (`ggml-vulkan`)** via Mesa RADV. **No CUDA.** Do not hardcode `gfx1030`; probe actual device with `vulkaninfo` (typically mapped close to `gfx1010`/`gfx1013` under community PS5 Linux kernels). |
| Memory | 16 GB unified GDDR6 (~448 GB/s) | Memory bandwidth favors `llama.cpp` Vulkan decode speed (~55 tok/s reported by community on 8B–9B Q4_K_M; ~20 tok/s on 27B low-bit quants; prefill significantly slower). Not all 16 GB is free to AI. |
| Storage | Internal NVMe + external USB 3.x (exFAT/ext4) | Fast model loading from SSD/USB 3.2; avoid loading multi-GB GGUFs directly over optical Blu-ray during runtime. |
| Controller | DualSense (USB / Bluetooth) | Linux `hid-playstation` supports gamepad, trackpad, gyro, LEDs, lightbar RGB. Advanced audio-channel haptics & adaptive triggers require specialized userspace support. |
| Firmware / Security | No permanent CFW / coldboot | Semi-untethered exploit vectors only; console updates break legacy entry windows. |

## 2. Operating Mode Feasibility & Memory Budgets

Previous concept estimates (**~10.5 GB foreground**, **~3.0 GB background**) are tracked as **hypotheses**, not guaranteed allocations:

| Mode | Environment | Hypothesis Budget | Verified Status | Practical Reality |
|---|---|---|---|---|
| **Mode 1: Face-to-Face** | PS5 Linux (dedicated boot, GTT ~11–12 GB) | ~8.5–10.5 GB total (model + KV + STT + TTS + UI) | Feasible on PS5 Linux (needs target hardware benchmark) | `Qwen3-8B Q4_K_M` (~4.8 GB) + KV cache (~1.0–1.5 GB) + Kokoro/Piper (~0.2–0.5 GB) + Whisper tiny/base (~0.2–0.4 GB) + OS/UI (~2.5–3.5 GB) fits comfortably with headroom! `Qwen3-14B Q4_K_M` (~8.5 GB) is tight and risks OOM with STT+TTS+browser. |
| **Mode 2: Game Co-Pilot (On-Console Concurrent)** | Native OrbisOS alongside commercial PS5 game | ~3.0 GB hypothesis | **UNSUPPORTED / UNPROVEN** | Commercial PS5 games dominate OrbisOS memory pools (`10.5–12.5 GB` + `2.5–3.2 GB` OS/`kstuff`/`ShadowMount Plus`/`NanoDNS`, leaving only `~0.68–3.38 GB` headroom); running a local LLM + STT + TTS concurrently risks game frame drops, OOM kills, or kernel panics. |
| **Mode 2: Game Co-Pilot (OrbisOS Thin Client — Experimental)** | Native OrbisOS (FW 14.00–14.42 El Nino / `kstuff` / `ShadowMount Plus`) | **~72 MB** (`0 MB` LLM weights) | **EXPERIMENTAL / UNTESTED ON HARDWARE** | Folder-based WebView client (`distribution/orbisos/witness-orbisos-client/`) connecting to a LAN WITNESS host (`:8788`). Zero OOM or kernel-panic risk. |
| **Mode 2: Game Co-Pilot (Standalone / Low-Power PS5 Linux)** | PS5 Linux playing light/retro/emulated titles or inter-session | ~3.5–4.5 GB total | Feasible | `Qwen3-4B Q4_K_M` (~2.5 GB) or `Phi-4-mini Q4_K_M` (~2.3 GB) + compact UI + voice. |
| **Mode 2: Game Co-Pilot (External Companion)** | Mac / PC / Mini-PC / Pi running WITNESS on local LAN (offline router) | Host-dependent | **SUPPORTED & RECOMMENDED** for active commercial PS5 gaming | Zero impact on PS5 RAM, frame rate, or stability. Full voice, memory continuity, spoiler guard, and manual/capture-card context. |

## 3. Blu-ray Distribution Reality (`WITNESS_PS5_BD.iso`)

- **What it IS:** A durable, collector-grade, offline archival medium carrying documentation, runtime scripts, manifests, cartridges, SHA-256 verification lists, and (where licensing permits) model weights and voice assets.
- **What it is NOT:** A universal auto-installer or automatic execution disc across all jailbroken PS5s.
- **Key Hardware Constraints:**
  - PS5 Slim / Pro detachable optical drives require cryptographic pairing (often triggering forced FW updates if unpaired).
  - BD-J / BD-JB compatibility is firmware-dependent and semi-untethered (cold boots lose state).
  - Optical read speeds are slow for real-time LLM weight loading; copy assets to internal storage or fast USB before running.

## 4. Open-Weight Model & Audio Component Licensing Matrix

| Component | Role | Approx. Size | License | Redistribution Notes |
|---|---|---|---|---|
| **Qwen3-4B** (`Q4_K_M`) | Mode 2 / lightweight LLM | ~2.5 GB | Apache 2.0 | Permissive; include NOTICE/LICENSE. |
| **Qwen3-8B** (`Q4_K_M`) | Mode 1 recommended LLM | ~4.7–4.9 GB | Apache 2.0 | Permissive; ideal PS5 Linux sweet spot. |
| **Qwen3-14B** (`Q4_K_M`) | Optional high-memory LLM | ~8.5–9.0 GB | Apache 2.0 | Tight on 16 GB unified; disable heavy UI/STT or use `Q3_K_M`. |
| **Phi-4-mini** (`Q4_K_M`) | Compact alternative LLM | ~2.3–2.5 GB | MIT | Permissive. |
| **Gemma 3** (4B / 12B) | Optional user-supplied LLM | ~2.5–7.0 GB | Custom *Gemma Terms of Use* | **Verify terms before bundling**; acceptable-use flow-down applies. |
| **qwen3.5:4b** (local dev host) | Dev/vision model (verified here) | ~4.0 GB (Ollama nvfp4) | Apache 2.0 | Active on this Mac dev host; includes vision & thinking. |
| **phonon:latest** (local dev host) | Dev neural TTS (verified here) | ~112 MB (43.49M) | Apache 2.0 + `gradium/phonon-voices` | Active on this Mac via Ollama `/v1/audio/speech`. |
| **Kokoro TTS** | Recommended PS5 Linux TTS | ~82M params (~300 MB) | Apache 2.0 | Permissive code + weights. |
| **Piper TTS** | Lightweight CPU TTS | ~15–65 MB per voice | **GPL-3.0-or-later** (engine) | **Audit each voice checkpoint `MODEL_CARD` separately!** Some datasets forbid commercial redistribution. |
| **Silero VAD** | Speech gating / VAD | ~2 MB (ONNX) | MIT | Permissive, ultra-fast single-thread CPU. |
| **whisper.cpp** | Offline STT | ~75 MB (tiny) – 466 MB (small) | MIT | Supports Vulkan / CPU quantization. |
| **llama.cpp** | Local LLM runtime | Small C++ binary | MIT | Use `ggml-vulkan` build on PS5 Linux. |

## 5. Comparison & Lessons from `garlic-llm/garlic-llm-ps4` (v1.23)

Garlic LLM (`v1.23`, Leonardo Alegría, GoldHEN `.pkg`) is a landmark **PS4-only** homebrew achievement — **not a drop-in PS5 backend**:

| Dimension | Garlic LLM v1.23 (**PS4**) | WITNESS PS5 (**PS5 Linux / Companion**) |
|---|---|---|
| Target GPU / Memory | 2013 AMD **GCN** + 8 GB shared **GDDR5** (*Garlic/Onion* pools) | AMD **RDNA 2** (*Oberon*) + 16 GB unified **GDDR6** |
| Compute Path | Bare-metal **PM4 command buffers** + custom OpenCL C / LLVM kernels | `llama.cpp` **`ggml-vulkan`** (Mesa RADV) or native PS5 efforts like **`PS5LM`** |
| Shipping Format | Standalone PS4 GoldHEN `.pkg` (`9B` ~6 GB, `27B` ~6.8 GB, dual ~12.1 GB) | Portable Python core + offline WebGL UI + USB/ISO staging |
| Notable Models / Audio | `Qwen3.5-9B` (31–43+ tok/s), `Ternary Bonsai 2.5 27B` (~17 tok/s), **Parakeet TDT** STT, **Chatterbox** TTS, speculative decoding (MTP) | `Qwen3-4B/8B` (Apache 2.0), `Phi-4-mini` (MIT), `Kokoro` / `Phonon` TTS, `whisper.cpp` / `Silero VAD` |

**Concrete Garlic v1.23 lessons integrated into WITNESS:**
1. **Clean exit / manual Quit (`POST /api/runtime/shutdown`):** Unloads weights, flushes SQLite WAL (`PRAGMA wal_checkpoint(TRUNCATE)`), logs `runtime.shutdown`, and stops cleanly to avoid console hangs or USB database corruption.
2. **OpenAI-compatible local API (`GET /v1/models`, `POST /v1/chat/completions`):** Lets external tools, Unreal Engine 5.9, and LAN companion devices speak directly through WITNESS CORE.
3. **Incremental KV/prompt prefix caching (`cache_prompt: true` on `llama.cpp`, `keep_alive: "10m"` on Ollama):** Prevents re-prefilling the entire system prompt on every multi-step turn.
4. **Explicit "Extra Memory" switch (`POST /api/system/extra-memory`):** Opt-in `4K → 8K` context guard instead of risking silent OOM/kernel panics on tight consoles.

## 6. Missing Items Requiring Real PS5 Hardware or Original Assets

1. Exact `vulkaninfo` device name, heap budgets, and `ggml-vulkan` compile flags on the target PS5 Linux kernel.
2. Sustained thermal/fan curve measurements under `ps5-fan` during 15+ minute inference sessions.
3. Measured `llama-bench` prefill (`pp512`) and decode (`tg128`) tok/s + peak RSS/VRAM on actual Oberon / Oberon Plus silicon (plus evaluating `Qwen3.5-9B` & `Ternary Bonsai` / MTP quants).
4. DualSense `hid-playstation` lightbar/LED/mic permissions and audio routing stability via PipeWire/ALSA.
5. Original WITNESS instance identity export and authentic historical memories (none supplied in workspace).
