# Third-Party Notices & License Separation — WITNESS (`v1.0.0`)

WITNESS separates core identity software from replaceable inference runtimes, model weights, and audio checkpoints. Their licenses differ:

## Included in This Repository

| Component | License | Attribution |
|---|---|---|
| WITNESS CORE (`identity/`, `memory/`, `models/`, `voice/`, `avatar/`, `game_context/`, `runtime/`, `interfaces/ps5-ui/`, `distribution/`, `docs/`) | Apache 2.0 | La Vie Tech LTD via AVD Studios |
| Sample Persona Cartridges (`elden_ring_tarnished.wcart`, `night_city_tactical.wcart`) | MIT | La Vie Tech LTD / AVD Studios |
| Official WITNESS Brand Assets (`見` cyan/dark glyph, `witness_banner.png`, `Witness.icns`) | All rights reserved / WITNESS brand identity | La Vie Tech LTD / AVD Studios (from Witness v1.7.1) |
| Avatar portrait assets (`interfaces/ps5-ui/assets/avatar/*.jpg`, `depth.png`, `witness_bust.glb`) | Original generated assets for WITNESS | La Vie Tech LTD / AVD Studios |

## External / Optional Components (NOT Bundled)

| Component | Role | License | Notes |
|---|---|---|---|
| `llama.cpp` | Local LLM runtime (`ggml-vulkan` on PS5 Linux) | MIT | Install or build separately with `-DGGML_VULKAN=ON`. |
| `Qwen3` (`4B`/`8B`/`14B`) & `qwen3.5:4b` | Recommended LLM weights | Apache 2.0 | Permissive; verify exact HF card before redistributing. |
| `Phi-4-mini` | Compact alternative LLM | MIT | Permissive. |
| `Gemma 3` (`4B`/`12B`) | Optional user-supplied LLM | Custom *Gemma Terms of Use* | Do **not** treat as Apache 2.0; acceptable-use flow-down applies. |
| `Kokoro TTS` (82M) | Recommended PS5 Linux TTS | Apache 2.0 | Permissive code & weights. |
| `Ollama Phonon` (`phonon:latest`, 43.5M) | Dev-host neural TTS | Apache 2.0 + `gradium/phonon-voices` | Local synthesis via Ollama `/v1/audio/speech`. |
| `Piper TTS` | Optional lightweight CPU TTS | **GPL-3.0-or-later** (engine) | Audit each individual voice `MODEL_CARD` before redistribution! |
| `whisper.cpp` | Optional offline STT | MIT | Recommended offline ASR replacing browser fallback. |
| `Silero VAD` | Optional ~2 MB ONNX VAD | MIT | Permissive. |
| `garlic-llm/garlic-llm-ps4` | Architectural reference only (PS4-only) | Open source (Leonardo Alegría) | **Not bundled & not PS5-compatible.** Referenced for PS4 GoldHEN comparison and engineering lessons. |
