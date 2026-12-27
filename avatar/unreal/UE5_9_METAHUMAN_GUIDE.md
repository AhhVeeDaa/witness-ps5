# Unreal Engine 5.9 MetaHuman & LiveLink Integration Guide — WITNESS

**Host Verified:** `/Users/Shared/Epic Games/UE_5.9` (plus `Twinmotion2027.1` & `AliceUnrealTools`)  
**Purpose:** Optional high-end cinema companion embodiment running on a workstation/PC alongside WITNESS CORE — separate from the lightweight PS5 Linux / offline web UI.

## Mapping `WITNESS ExpressionState` → UE 5.9 MetaHuman Control Rig / ARKit Curves

The WITNESS runtime (`avatar/controller.py` and `GET /api/status`) outputs deterministic emotion tags and lip-sync amplitude independent of the renderer:

| WITNESS Emotion | Primary ARKit / MetaHuman Curves | Eye Gaze / Head Pose |
|---|---|---|
| `neutral` | Relaxed basis | `[0.0, 0.0]`, tilt `0°` |
| `listening` | `browInnerUp: 0.25`, `mouthSmileLeft/Right: 0.14` | `[0.0, 0.06]`, tilt `-3.5°` |
| `thinking` | `browDownLeft/Right: 0.18`, `eyeLookUpRight: 0.35` | `[0.35, 0.22]`, tilt `+4.2°` |
| `amused` | `mouthSmileLeft: 0.42`, `mouthSmileRight: 0.24`, `cheekSquintLeft/Right: 0.28` | `[0.0, 0.02]`, tilt `-2.5°` |
| `skeptical` | `browOuterUpRight: 0.55`, `browDownLeft: 0.38`, `mouthPressLeft: 0.22` | `[-0.14, 0.04]`, tilt `+5.5°` |
| `surprised` | `eyeWideLeft/Right: 0.52`, `browInnerUp: 0.55`, `jawOpen: 0.18` | `[0.0, -0.04]`, tilt `-1.5°` |
| `concentrated` | `browDownLeft/Right: 0.34`, `eyeSquintLeft/Right: 0.24` | `[0.0, -0.05]`, tilt `+1.2°` |
| `silent` | `eyeBlinkLeft/Right: 0.48`, `eyeLookDownLeft/Right: 0.40` | `[0.0, -0.1]`, tilt `0°` |

## Lip-Sync & Audio

- Consume WAV audio from `POST http://127.0.0.1:8788/api/voice/synthesize` (Ollama `phonon:latest` / Kokoro) into **MetaHuman Audio2Face / LiveLink Face** or **Runtime Audio Importer** to drive `jawOpen` + full visemes at 60 fps.
- Import the starter morphable relief asset exported by Blender 5.3.1: `witness/interfaces/ps5-ui/assets/avatar/witness_bust.glb`.
- Never require UE 5.9 on the jailbroken PS5 itself — stream rendered video over an offline local LAN via WebRTC/NDI or run WITNESS's built-in photoreal multi-frame persona renderer directly on PS5 Linux.
