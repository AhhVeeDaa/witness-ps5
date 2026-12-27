<p align="center">
  <img src="interfaces/ps5-ui/assets/brand/witness_banner.png" alt="WITNESS — Your AI companion for the PS5 ecosystem." width="100%">
</p>

# WITNESS — Your AI Companion for the PS5 Ecosystem

> *“I've been waiting for you to press start. I'm WITNESS. And this is only one way I can exist.”*

**La Vie Tech LTD via AVD Studios**  
An AI companion built around personality, memory and local-first intelligence.  
*Deeper brand philosophy:* **見 (To See / To Witness) — One Intelligence. Many Embodiments. One Continuous Identity.** (`AVD is the system. WITNESS is the identity.`)

Signature brand mark: official `見` glyph (`#00E5FF` cyan on deep obsidian `#05080D`) shared with **Witness for macOS v1.7.1**.

---

## Two Doors Into WITNESS

- **GitHub (`AhhVeeDaa/witness-ps5`):** Source code, WITNESS CORE identity specs, runtime adapters, tests, and contributor workflow.
- **Hugging Face ([`AhhVeeDaa/WITNESS-PS5-v1`](https://huggingface.co/AhhVeeDaa/WITNESS-PS5-v1)):** Offline distributions (`WITNESS_PS5_USB.tar.gz`, `WITNESS_PS5_BD.iso`), Model Card, SHA-256 verification manifests, and the experimental FW `14.00–14.42` OrbisOS client.

> **Download Distinction:** Neither repository bundles commercial game files, PS5 exploits, inference engines (`Ollama` / `llama.cpp`), or multi-GB model weights. Those runtimes and weights are installed separately so you stay in full control of hardware and licensing.

---

## 1. For Gamers — What It Does & Why It Matters

- **Presence & Co-Pilot Modes:** Switch seamlessly between rich face-to-face conversation and lightweight co-pilot guidance.
- **10-Foot TV UI & DualSense Bridge:** Navigate every view with **L1 / R1 / D-Pad**, steer WITNESS's gaze with the **Right Stick**, trigger voice with **Touchpad**, and pulse `#00E5FF` lightbar feedback.
- **Game Bay, Spoiler Protection & Quiet Mode:** Explicit game profiles (*Elden Ring*, *Cyberpunk 2077*, *Returnal*, etc.) with strict spoiler guards and one-line focus caps — honest game context, zero fake screen telemetry.
- **Three Console Deployment Paths:**
  1. **External Companion Mode (Recommended for commercial games):** Run on macOS / Linux / Mini-PC over your offline LAN (`0 MB` PS5 RAM impact, zero FPS loss).
  2. **OrbisOS Experimental Thin Client (`FW 14.00–14.42`, Untested on Hardware):** Folder-based WebView client in `distribution/orbisos/witness-orbisos-client/` (`~72 MB` RAM cap, `0 MB` local LLM weights in OrbisOS to eliminate OOM/kernel-panic risk).
  3. **PS5 Linux (`ps5-linux-loader`, Oberon / Oberon Plus):** Primary direct console GPU target using `llama.cpp` (`ggml-vulkan`).

---

## 2. For AI Enthusiasts — Identity, Voice & Memory Architecture

- **Identity Before Model (`identity/`):** Versioned persona rules (`witness-core-v1.md` sealed in snapshot `1.1.0`, `1.0.0` preserved for rollback) separated from the LLM backend. Swap weights without losing WITNESS.
- **Local SQLite WAL Memory (`memory/`):** Inspectable, provenance-tracked facts (`confirmed` vs `inferred`), `.wmem` portable import/export, and clean shutdown checkpoints (`PRAGMA wal_checkpoint(TRUNCATE)`).
- **Modular Local Voice & Procedural Avatar (`voice/`, `avatar/`):** Supports local **Ollama `phonon:latest`**, Kokoro/Piper specs, interruptible half-duplex barge-in, 2.5D depth-parallax portraits, and Blender 5.3 / UE 5.9 LiveLink assets.
- **Persona Cartridges (`.wcart`):** Sandboxed lore, custom voices, and game tone overlays verified by SHA-256 without overriding core safety or permissions.

---

## 3. For Developers — Customise, Extend & Contribute

### Project Structure

```text
witness/
├── identity/           # Portable WITNESS CORE manifest, values, rules, SHA-256 sealing & snapshots
├── memory/             # SQLite WAL engine, provenance, .wmem import/export
├── models/             # Model-agnostic adapters (Ollama, llama.cpp Vulkan, OpenAI-compatible LAN)
├── voice/              # Local TTS (Ollama Phonon), Kokoro/Piper/Whisper/Silero specs, barge-in state
├── avatar/             # Expression controller decoupled from renderer (Blender 5.3 / UE 5.9 / VRM)
├── game_context/       # Honest game-context tracker, spoiler protection & quiet mode
├── cartridges/         # .wcart Persona Cartridge spec, validator, sandbox & sample cartridges
├── runtime/            # Orchestrator, permissions, DualSense bridge, resource governor, HTTP server
├── interfaces/ps5-ui/  # Zero-CDN offline AAA console UI (WebGL parallax, lip-sync, Gamepad API)
├── distribution/       # USB & Blu-ray staging builder, OrbisOS thin client & Hugging Face card
├── docs/               # ADR-001, PS5 Feasibility Report, Hardware Test Plan, Field Manual
└── tests/              # Automated unit, security & HTTP integration tests
```

### Quick Start

```bash
cd witness
python3 distribution/build_packages.py
python3 runtime/launch.py --verify-only
python3 runtime/launch.py --host 0.0.0.0 --port 8788
```

Open `http://127.0.0.1:8788/` (or your LAN IP from a companion device). Run tests cleanly with `python3 -W default tests/test_witness.py`.

## Documentation

- [ADR-001 Architecture & Feasibility](docs/ADR-001-architecture-and-feasibility.md)
- [PS5 Technical Feasibility Report (with 16 GB OOM Math)](docs/ps5-feasibility-report.md)
- [OrbisOS FW 14.00–14.42 Experimental Thin Client](distribution/orbisos/witness-orbisos-client/README_ORBISOS.md)
- [Real PS5 Hardware Test Plan](docs/hardware-test-plan.md)
- [Field Manual](docs/field-manual.md)
- [Persona Cartridge Spec (`.wcart`)](cartridges/README_WCART_SPEC.md)
- [Unreal Engine 5.9 MetaHuman & LiveLink Guide](avatar/unreal/UE5_9_METAHUMAN_GUIDE.md)
- [Blender 5.3 Morphable Bust & Depth Map Script](avatar/blender/build_witness_bust.py)
- [License (Apache 2.0)](LICENSE) & [Third-Party Notices](THIRD_PARTY_NOTICES.md)

## Known Gaps (Honest Status)

1. Original `witness-core-v1.md` (Oct 30, 2025) is linked and sealed in snapshot `1.1.0`; canonical `.wmem` conversation archive and custom voice checkpoint remain pending.
2. Target PS5 Linux hardware validation (`vulkaninfo`, Oberon `ggml-vulkan` `llama-bench`, `hid-playstation` LEDs/audio, `ps5-fan` thermals) is pending real PS5 hardware.
3. Full concurrent LLM inference in OrbisOS alongside commercial PS5 games is unproven/unsupported (use **External Companion Mode** or the `~72 MB` OrbisOS LAN thin client).
4. Related embodiment: [AVD-AI-macOS](https://github.com/AhhVeeDaa/AVD-AI-macOS) (Witness local AI assistant for macOS).
