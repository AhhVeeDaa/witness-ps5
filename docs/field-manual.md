# WITNESS Field Manual — PS5 Embodiment (`v1.0.0`)

**La Vie Tech LTD via AVD Studios**  
*One Intelligence. Many Embodiments. One Continuous Identity.*

## 1. Quick Start (Offline)

1. Ensure Python 3.10+ is installed (zero extra pip packages required).
2. Verify identity integrity and cartridges:
   ```bash
   python3 witness/runtime/launch.py --verify-only
   ```
3. Start your local model backend:
   - **PS5 Linux:** `llama-server -m models/Qwen3-8B-Q4_K_M.gguf --host 127.0.0.1 --port 8080 -ngl 99` (built with `ggml-vulkan`).
   - **Desktop / Dev Host:** Ollama locally with `qwen3.5:4b` and `phonon:latest`.
4. Launch WITNESS:
   ```bash
   python3 witness/runtime/launch.py --port 8765
   ```
5. Open `http://127.0.0.1:8765/` (or pass `--host 0.0.0.0` on a private offline LAN if using a phone/tablet companion).

## 2. Operating Modes

- **Mode 1 — Face-to-Face:** Animated presence, full conversational pacing, optional neural voice & screenshot vision (when permitted). Target budget hypothesis on PS5 Linux: ~10.5 GB total.
- **Mode 2 — Game Co-Pilot:** Crisp 1–2 line responses, quiet mode support, avatar suspended to lower resource footprint. Recommended on an external companion host when playing commercial PS5 titles.

## 3. Speaking, Interruption & DualSense Controls

- Toggle **Voice: On/Off** in Presence (or press DualSense `Touchpad`).
- Press **Interrupt** (or `Esc` / DualSense `Triangle`) anytime to stop speech immediately (interruptible half-duplex barge-in).
- Enable **Microphone Input** in **System → Privacy** before using push-to-talk.

### PS5 DualSense Mapping (Bluetooth / USB)
| Control | Action |
|---|---|
| `L1` / `R1` | Switch sections (Presence → Memory → Game Bay → Cartridges → Identity → System) |
| `D-Pad` / `Left Stick` | Spatial focus navigation inside the active view |
| `×` (Cross) | Select / activate focused control |
| `○` (Circle) | Close modal / return to Presence |
| `□` (Square) | Toggle **Face-to-Face** ↔ **Game Co-Pilot** |
| `△` (Triangle) | Interrupt speech (barge-in) or toggle mic when idle |
| `R-Stick` | Live 2.5D head gaze / camera parallax on WITNESS avatar (`R3` re-centers) |
| `L2` / `R2` | Smooth analog scroll |
| `Options` (or `T` key) | Toggle **PS5 10-Foot TV Mode** |
| `Create` / `Share` | Cycle avatar expressions |
| `L3` | Toggle Quiet Mode |
| `Touchpad` click | Toggle Voice On/Off |

Open **Game Bay → DualSense Live Input Lab** to see live button/stick telemetry, test rumble, or click **Pair Lightbar (WebHID)** in Chromium to drive physical DualSense RGB LEDs via Report `0x31` (`0xA2` CRC-32) over Bluetooth or Report `0x02` over USB.

## 4. Managing Memory (`.wmem`)

- Open **Memory (2)** to inspect, filter, search, confirm inferred entries, add confirmed memories, or delete entries.
- Click **Export .wmem** to produce a SHA-256-verified JSON bundle portable to **WITNESS App** and **WITNESS One**.
- Click **Import .wmem** to merge memories safely (tampered bundles are rejected; unverified imports default to unconfirmed).

## 5. Installing Persona Cartridges (`.wcart`)

1. Copy a `.wcart/` folder from USB into `witness/cartridges/`.
2. Open **Cartridges (4)** and click **Rescan Bay**.
3. Cartridges with missing manifests, bad SHA-256 hashes, path traversal, or forbidden override keys are automatically rejected.

## 6. Troubleshooting

- **Backend shows `offline_fallback`:** Neither `llama-server` (`127.0.0.1:8080`) nor Ollama (`127.0.0.1:11434`) is reachable. Start one locally and reselect in **System (6)**.
- **CORE MISMATCH badge:** Run `Identity → Rollback` to restore snapshot `1.0.0`, or verify against `SHA256SUMS.txt`.
- **DualSense shows `simulated`:** Expected on macOS or without Linux `hid-playstation` sysfs nodes. Browser Gamepad API works automatically when a DualSense is paired/plugged in.
- **Real PS5 Hardware Test Plan:** Verify `vulkaninfo` device ID, GTT carve-out (`amdgpu.gttsize`), `llama-bench` `pp512`/`tg128`, fan curves (`ps5-fan`), and PipeWire mic/speaker routing before burning a final Blu-ray release ISO.
