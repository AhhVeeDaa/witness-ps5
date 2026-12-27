# WITNESS Persona Cartridge Specification (`.wcart` v1.0.0)

A **Persona Cartridge** extends WITNESS with optional specialist knowledge, tone overlays, voice hints, avatar accents, or LoRA adapters — **without ever replacing WITNESS CORE or bypassing privacy/security gates**.

## Directory Layout

```text
<name>.wcart/
├── cartridge.json        # Required manifest, version, license, allowed scopes, SHA-256 checksums
├── persona/
│   └── tone.txt          # Optional tone overlay (subordinate to WITNESS CORE)
├── knowledge/
│   └── tips.txt          # Optional offline domain/game knowledge
├── models/               # Optional compatible LoRA adapter (must declare license)
├── voice/                # Optional licensed voice asset / config
├── avatar/               # Optional VRM / GLB / Live2D asset
└── assets/               # Optional audio/visual media
```

## Allowed Permission Scopes

- `persona_overlay`
- `knowledge_read`
- `voice_asset`
- `avatar_asset`
- `game_tips`

Any cartridge requesting shell execution, network egress, core identity mutation, or privacy indicator suppression is **automatically rejected** by `runtime/permissions.py` and `cartridges/cartridge_manager.py`.

## Integrity & Path Safety

- Every entry in `checksums` is verified via SHA-256 before activation.
- Relative paths escaping the `.wcart/` root (`..`, absolute paths, symlinks outside root) are blocked.
- USB users drop verified `.wcart/` folders into `witness/cartridges/` and refresh the Cartridge Bay in the UI.
