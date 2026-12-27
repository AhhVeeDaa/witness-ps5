<p align="center">
  <img src="interfaces/ps5-ui/assets/brand/witness_banner.png" alt="WITNESS — Identity before model. Governed agency. Offline intelligence." width="100%">
</p>

# WITNESS — The Portable Intelligence (PS5 Embodiment)

**La Vie Tech LTD via AVD Studios**  
*見 (To See / To Witness) — One Intelligence. Many Embodiments. One Continuous Identity.*  
*AVD is the system. WITNESS is the identity.*

Signature brand mark: official `見` glyph (`#00E5FF` cyan on deep obsidian `#05080D`) shared with **Witness for macOS v1.7.1**.

Offline-first, identity-driven AI companion and game-aware co-pilot built with a zero-dependency Python standard-library core and an offline AAA console-grade web interface.

## Project Structure

```text
witness/
├── identity/           # Portable WITNESS CORE manifest, values, rules, SHA-256 sealing & snapshots
├── memory/             # SQLite WAL engine, provenance, .wmem import/export
├── models/             # Model-agnostic adapters (Ollama, llama.cpp Vulkan, offline fallback)
├── voice/              # Local TTS (Ollama Phonon), Kokoro/Piper/Whisper/Silero specs, barge-in state
├── avatar/             # Expression controller decoupled from renderer (VRM/ARKit/robot mapping)
├── game_context/       # Honest game-context tracker, spoiler protection & quiet mode
├── cartridges/         # .wcart Persona Cartridge spec, validator, sandbox & sample cartridges
├── runtime/            # Orchestrator, permissions, DualSense bridge, resource governor, HTTP server
├── interfaces/ps5-ui/  # Zero-CDN offline AAA console UI (procedural avatar, lip-sync, Gamepad API)
├── distribution/       # USB & Blu-ray staging builder + Hugging Face model card
├── docs/               # ADR-001, PS5 Feasibility Report, Field Manual
└── tests/              # Automated unit, security & HTTP integration tests
```

## Quick Start

```bash
cd witness
python3 distribution/build_packages.py
python3 runtime/launch.py --verify-only
python3 runtime/launch.py --port 8765
```

Open `http://127.0.0.1:8765/`.

## Documentation

- [ADR-001 Architecture & Feasibility](docs/ADR-001-architecture-and-feasibility.md)
- [PS5 Technical Feasibility Report](docs/ps5-feasibility-report.md)
- [Real PS5 Hardware Test Plan](docs/hardware-test-plan.md)
- [Field Manual](docs/field-manual.md)
- [Persona Cartridge Spec (`.wcart`)](cartridges/README_WCART_SPEC.md)
- [Unreal Engine 5.9 MetaHuman & LiveLink Guide](avatar/unreal/UE5_9_METAHUMAN_GUIDE.md)
- [Blender 5.3 Morphable Bust & Depth Map Script](avatar/blender/build_witness_bust.py)
- [Hugging Face Model Card](distribution/huggingface/README.md)
- [License (Apache 2.0)](LICENSE) & [Third-Party Notices](THIRD_PARTY_NOTICES.md)

## Known Gaps (Honest Status)

1. Original `witness-core-v1.md` (Oct 30, 2025) is now linked and sealed in identity snapshot `1.1.0` (with `1.0.0` preserved for rollback); canonical `.wmem` conversation archive and voice reference checkpoint remain pending.
2. Target PS5 hardware validation (`vulkaninfo`, Oberon `ggml-vulkan` `llama-bench`, `hid-playstation` LEDs/audio, `ps5-fan` thermals) is pending real PS5 hardware.
3. Commercial PS5 concurrent background AI on OrbisOS is unproven and unsupported; use **External Companion Mode** for active commercial games.
4. Related embodiment: [AVD-AI-macOS](https://github.com/AhhVeeDaa/AVD-AI-macOS) (Witness local AI assistant for macOS).
