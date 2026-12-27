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
  <img src="brand/witness_banner.png" alt="WITNESS — Your AI companion for the PS5 ecosystem." width="100%">
</p>

# `AhhVeeDaa/WITNESS-PS5-v1`

**LA VIE TECH LTD VIA AVD STUDIOS PRESENTS**

# WITNESS — Your AI Companion for the PS5 Ecosystem

> *“I've been waiting for you to press start. I'm WITNESS. And this is only one way I can exist.”*

An AI companion built around personality, memory and local-first intelligence.  
*One Intelligence. Many Embodiments. One Continuous Identity.* (`AVD is the system. WITNESS is the identity.`)

- **AI Distributions & Assets (Here on Hugging Face):** `WITNESS_PS5_USB.tar.gz`, Collector Blu-ray `WITNESS_PS5_BD.iso`, `RELEASE_SHA256SUMS.txt`, and `orbisos/witness-orbisos-client/`.
- **Source Code & Developer Journey (GitHub):** [github.com/AhhVeeDaa/witness-ps5](https://github.com/AhhVeeDaa/witness-ps5)

---

## 1. For Gamers — Supported Console Modes

- **External Companion Mode (Recommended for commercial PS5 gaming):** Run WITNESS on a Mac, Linux PC, or Mini-PC on your local offline LAN (`--host 0.0.0.0 --port 8788`). Zero PS5 RAM or FPS impact; DualSense USB-C/Bluetooth input & 10-foot TV UI included.
- **OrbisOS Experimental Thin Client (`FW 14.00–14.42`, Untested on Real Hardware):** Located in `orbisos/witness-orbisos-client/`. Folder-based WebView client for `El Nino` / `kstuff` / `ShadowMount Plus` / `NanoDNS` (`~72 MB` RAM footprint, `0 MB` local LLM weights in OrbisOS to eliminate OOM crashes and kernel panics).
- **PS5 Linux (`ps5-linux-loader`, Oberon / Oberon Plus):** Primary direct console GPU inference target via `llama.cpp` + `ggml-vulkan` (Mesa RADV). No CUDA. Probe actual device with `vulkaninfo`; do not assume `gfx1030`.
- **Native Concurrent Full-LLM in OrbisOS:** Unproven and unsupported alongside commercial PS5 games.

---

## 2. For AI Enthusiasts — Identity, Voice & Memory Architecture

- **Portable `WITNESS CORE`:** Sealed identity snapshot `1.1.0` (`1.0.0` preserved for rollback) separated cleanly from whichever LLM weights you load.
- **Local SQLite WAL Memory:** Provenance-tracked long-term & episodic facts, `.wmem` portable import/export, and clean shutdown checkpointing (`PRAGMA wal_checkpoint(TRUNCATE)`).
- **Modular Voice & Expressive Avatar:** Compatible with local Ollama `phonon:latest` neural TTS, Kokoro/Piper specs, 2.5D depth-parallax portraits, and `.wcart` Persona Cartridges.

---

## 3. For Developers — What Is Included vs. Downloaded Separately

| Component | Included Here | Where to Get It / License |
|---|---|---|
| WITNESS CORE (`identity/`, `memory/`, `runtime/`, `interfaces/ps5-ui/`) | **Yes** | Bundled in `WITNESS_PS5_USB.tar.gz` & `WITNESS_PS5_BD.iso` (Apache 2.0) |
| Sample `.wcart` Persona Cartridges & OrbisOS Thin Client | **Yes** | MIT / Apache 2.0 (`orbisos/witness-orbisos-client/`) |
| Inference Runtimes (`llama.cpp` Vulkan / `Ollama`) | **No** | Install separately for your target OS (MIT / Apache 2.0) |
| Model Weights (`Qwen3-4B`, `Qwen3-8B Q4_K_M`, `Phi-4-mini`, etc.) | **No** | Download separately from Hugging Face / Ollama |
| Voice Checkpoints (`Phonon`, `Kokoro 82M`, `Piper`) | **No** | Download separately (audit Piper voice cards individually) |
| PS5 Exploits / Jailbreak Payloads | **Never** | Not distributed; assumes user-prepared hardware |

### Quick Offline Launch

```bash
tar -xzf WITNESS_PS5_USB.tar.gz
cd WITNESS_PS5_USB
python3 runtime/launch.py --verify-only
python3 runtime/launch.py --host 0.0.0.0 --port 8788
```

Open `http://127.0.0.1:8788/` (or connect from your PS5 / phone / tablet on the same offline LAN).

### Console Safety & Local OpenAI API (`v1.1.0`)

- **OpenAI-compatible Local API:** `GET /v1/models` and `POST /v1/chat/completions` (`cache_prompt: true` KV-prefix reuse on `llama.cpp`).
- **Clean Quit & WAL Flush:** `POST /api/runtime/shutdown` unloads weights and checkpoints SQLite WAL cleanly.
- **Explicit Memory Guard:** `POST /api/system/extra-memory` switches KV cache budget explicitly (`4K ↔ 8K`).
- **PS4 vs PS5 Architecture Note:** Do **not** run PS4 `garlic-llm-ps4` `.pkg` builds expecting PS5 GPU execution (PS4 targets 2013 GCN + GDDR5 via bare-metal PM4/OpenCL; PS5 Linux targets RDNA 2 *Oberon* + GDDR6 via `ggml-vulkan`).

## Known Limitations

- Authentic `witness-core-v1.md` is sealed in snapshot `1.1.0`; canonical `.wmem` archive and custom voice reference remain pending.
- Real PS5 Oberon Vulkan `llama-bench` metrics and DualSense hardware audio-haptics require testing on target PS5 hardware.
- Blu-ray ISO (`WITNESS_PS5_BD.iso`) is an archival collector medium, not a universal auto-installer.
