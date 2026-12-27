# WITNESS — Real PS5 Hardware Test Plan (`v1.0.0`)

Use this checklist on an actual prepared PlayStation 5 running community **PS5 Linux** (`ps5-linux-loader`) before signing off a final Collector's Edition `WITNESS_PS5_BD.iso`.

## 1. GPU, Driver & Memory Carve-Out
- [ ] Run `vulkaninfo --summary` — record exact Oberon / Oberon Plus device name, Mesa RADV version, and heap budgets (**do not assume `gfx1030`**).
- [ ] Inspect kernel command line (`cat /proc/cmdline`) and `free -h` — record actual `amdgpu.gttsize` carve-out and usable RAM/VRAM pool.
- [ ] Record baseline idle RAM usage of Linux desktop + Chromium/WebView + PipeWire before loading LLM weights.

## 2. `llama.cpp` Vulkan Inference Benchmarks
- [ ] Build `llama.cpp` with `-DGGML_VULKAN=ON` (zero CUDA/ROCm flags).
- [ ] Run real benchmarks on `Qwen3-4B-Q4_K_M` (Mode 2) and `Qwen3-8B-Q4_K_M` (Mode 1):
  ```bash
  ./llama-bench -m models/Qwen3-8B-Q4_K_M.gguf -ngl 99 -p 512 -n 128
  ```
- [ ] Record model load time, `pp512` (prefill tok/s), `tg128` (decode tok/s), and peak RSS/GTT allocation.
- [ ] Run 15-minute sustained conversation soak test while logging `ps5-fan` temperatures and APU throttling events.

## 3. Audio, Voice & Interruption
- [ ] Confirm PipeWire/ALSA mic & output devices (including USB headset / DualSense audio where supported).
- [ ] Benchmark local Kokoro 82M (Apache 2.0) or Piper (GPL-3.0 engine; verify voice `MODEL_CARD`) synthesis latency and memory footprint.
- [ ] Test **Interrupt / Barge-In** (`Esc` / DualSense `Triangle`): confirm SSE generation aborts AND audio stops within <200 ms.
- [ ] Verify offline recovery when no microphone is attached.

## 4. DualSense (`hid-playstation`)
- [ ] Confirm `/sys/class/leds/*playstation*` exists and verify user permissions for writing `multi_intensity` (lightbar RGB).
- [ ] Test USB and Bluetooth reconnect mid-session without crashing WITNESS.
- [ ] Verify `L1/R1`, `D-Pad`, `Left Stick`, `Right Stick` gaze, `×`/`○`/`□`/`△`, `Options` (TV mode), `Touchpad` (voice mute).

## 5. Offline Security, Integrity & Packaging
- [ ] Disconnect Ethernet/Wi-Fi completely; confirm WITNESS launches, talks, recalls SQLite memories, and speaks with zero network requests.
- [ ] Run `python3 runtime/launch.py --verify-only` against USB copy; verify `SHA256SUMS.txt` matches every file (`sha256sum -c SHA256SUMS.txt`).
- [ ] Attempt activating a tampered `.wcart` cartridge and importing a tampered `.wmem` bundle — confirm both are blocked and logged in the Audit Log.
- [ ] Test copying from burned `WITNESS_PS5_BD.iso` onto internal/USB storage on target hardware (remember: Blu-ray is archival media, not a universal auto-installer).
