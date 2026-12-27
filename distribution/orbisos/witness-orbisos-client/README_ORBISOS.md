# WITNESS — OrbisOS Thin Client (FW 14.00–14.42 Experimental)

> **Status:** **UNTESTED ON REAL PS5 HARDWARE.** Provided as an experimental, zero-OOM-risk folder-based homebrew client for **El Nino** / **kstuff** / **ShadowMount Plus** / **NanoDNS** setups.

## Why Thin-Client Only in OrbisOS? (16,384 MB Memory Math)

| Pool | Allocation | Notes |
|---|---|---|
| Total PS5 Unified GDDR6 | **16,384 MB** | Shared CPU + RDNA 2 GPU |
| OrbisOS + Shell + Jailbreak Payloads (`kstuff`, `ShadowMount Plus`, `NanoDNS`, `NexHEN`) | **~2,500–3,200 MB** | System + payload overhead |
| Active Commercial PS5 Game | **~10,500–12,500 MB** | Game engine, textures, framebuffers |
| **Safe Residual Headroom** | **~680–3,384 MB** | Must remain free to avoid OOM/kernel panic |
| **WITNESS OrbisOS Thin Client** | **~72 MB** | WebView UI only; **0 MB** LLM weights in OrbisOS |

By keeping all LLM (`llama.cpp` / Ollama), TTS, and SQLite memory on your LAN companion host (or booting **PS5 Linux** when no game is running), OrbisOS never risks an out-of-memory crash or kernel panic.

## Installation (USB or `PS5 Upload`)
1. Copy the `witness-orbisos-client/` folder to the root of your exFAT USB drive (or drag-and-drop it into **PS5 Upload**).
2. Ensure `kstuff` + `ShadowMount Plus` are active (and `NanoDNS` on `127.0.0.1` if connected to LAN).
3. On your Mac/PC/Mini-PC on the same LAN, start WITNESS:
   ```bash
   python3 runtime/launch.py --host 0.0.0.0 --port 8788
   ```
4. Launch the client and enter `http://<your-host-ip>:8788`.
