"""Build verified .wcart sample cartridges and offline USB / Blu-ray distribution staging packages."""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from identity.identity_manager import IdentityManager  # noqa: E402


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def write_sample_cartridges(cartridges_dir: Path) -> None:
    samples = [
        {
            "dir": "elden_ring_tarnished.wcart",
            "manifest": {
                "id": "avd.cart.elden-ring",
                "name": "Lands Between Observer",
                "version": "1.0.0",
                "author": "La Vie Tech LTD / AVD Studios",
                "license": "MIT",
                "compatible_core_version": ">=1.0.0",
                "game_id": "elden-ring",
                "description": "Dry, measured Soulslike companion overlay with spoiler-safe defeat commentary.",
                "recommended_voice": "Hugh",
                "avatar_accent_rgb": [224, 194, 138],
                "permissions": ["persona_overlay", "knowledge_read", "game_tips"],
            },
            "tone": (
                "Keep reactions calm, sparse, and faintly amused after repeated boss attempts. "
                "Celebrate patience and dodge discipline rather than screaming hype."
            ),
            "tips": (
                "Remind players about stamina recovery, reading wind-ups before rolling, "
                "and stepping away to explore when a wall stops being fun. Avoid naming late-game bosses."
            ),
        },
        {
            "dir": "night_city_tactical.wcart",
            "manifest": {
                "id": "avd.cart.cyberpunk",
                "name": "Night City Tactical",
                "version": "1.0.0",
                "author": "La Vie Tech LTD / AVD Studios",
                "license": "MIT",
                "compatible_core_version": ">=1.0.0",
                "game_id": "cyberpunk-2077",
                "description": "Crisp tactical RPG overlay without tired neon clichés.",
                "recommended_voice": "Delia",
                "avatar_accent_rgb": [126, 214, 198],
                "permissions": ["persona_overlay", "knowledge_read", "game_tips"],
            },
            "tone": (
                "Adopt a sharp, composed tactical register. Offer concise load-out and "
                "positioning tradeoffs without slang overkill."
            ),
            "tips": (
                "Think in lines of sight, breach order, cooldown synergy, and exit routes. "
                "Preserve story reveals under strict spoiler protection."
            ),
        },
    ]

    for spec in samples:
        cdir = cartridges_dir / spec["dir"]
        for sub in ("persona", "knowledge", "models", "voice", "avatar", "assets"):
            (cdir / sub).mkdir(parents=True, exist_ok=True)
        tone_file = cdir / "persona" / "tone.txt"
        tips_file = cdir / "knowledge" / "tips.txt"
        tone_file.write_text(spec["tone"] + "\n", encoding="utf-8")
        tips_file.write_text(spec["tips"] + "\n", encoding="utf-8")
        manifest = {
            **spec["manifest"],
            "checksums": {
                "persona/tone.txt": sha256_file(tone_file),
                "knowledge/tips.txt": sha256_file(tips_file),
            },
        }
        (cdir / "cartridge.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def write_sha256_manifest(target_dir: Path, out_file: Path) -> int:
    lines: list[str] = []
    for path in sorted(p for p in target_dir.rglob("*") if p.is_file() and p != out_file):
        rel = path.relative_to(target_dir).as_posix()
        lines.append(f"{sha256_file(path)}  {rel}")
    out_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def copy_runtime_tree(dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for folder in ("identity", "memory", "models", "voice", "avatar", "game_context", "runtime", "interfaces", "cartridges", "docs"):
        src = ROOT / folder
        if src.is_dir():
            shutil.copytree(
                src,
                dest / folder,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.db*", ".DS_Store"),
            )
    brand_src = ROOT / "distribution" / "brand"
    if brand_src.is_dir():
        shutil.copytree(brand_src, dest / "brand")
    shutil.copy2(ROOT / "README.md", dest / "README.md")
    for doc_src in (ROOT / "LICENSE", ROOT / "THIRD_PARTY_NOTICES.md"):
        if doc_src.is_file():
            shutil.copy2(doc_src, dest / doc_src.name)
    for script_src in (ROOT / "start_witness.sh", ROOT / "distribution" / "ps5_linux_start.sh"):
        if script_src.is_file():
            shutil.copy2(script_src, dest / script_src.name)
    hf_src = ROOT / "distribution" / "huggingface" / "README.md"
    if hf_src.is_file():
        shutil.copy2(hf_src, dest / "HUGGINGFACE_MODEL_CARD.md")


def build_usb_and_bd_staging() -> dict[str, object]:
    dist_dir = ROOT / "distribution"
    usb_dir = dist_dir / "WITNESS_PS5_USB"
    bd_dir = dist_dir / "WITNESS_PS5_BD_STAGING"

    copy_runtime_tree(usb_dir / "witness")
    (usb_dir / "witness" / "data").mkdir(parents=True, exist_ok=True)
    (usb_dir / "INSTALL_USB.txt").write_text(
        "WITNESS — exFAT USB Offline Package (La Vie Tech LTD via AVD Studios)\n"
        "=====================================================================\n\n"
        "1. Verify integrity:  python3 witness/runtime/launch.py --verify-only\n"
        "2. Place licensed GGUF weights (e.g. Qwen3-4B-Q4_K_M / Qwen3-8B-Q4_K_M)\n"
        "   into witness/models/ (verify licence before redistribution).\n"
        "3. Start llama-server (ggml-vulkan on PS5 Linux) OR Ollama locally.\n"
        "4. Launch WITNESS:    python3 witness/runtime/launch.py --port 8765\n"
        "5. Open http://127.0.0.1:8765/ in a local browser.\n\n"
        "Recovery: if identity verification reports a mismatch, roll back using\n"
        "witness/identity/snapshots/ or re-copy identity/ from SHA256SUMS.txt.\n",
        encoding="utf-8",
    )
    usb_files = write_sha256_manifest(usb_dir, usb_dir / "SHA256SUMS.txt")

    copy_runtime_tree(bd_dir / "WITNESS")
    (bd_dir / "README_BLURAY.txt").write_text(
        "WITNESS Collector's Edition Archival Disc Staging\n"
        "=================================================\n\n"
        "Notice: A Blu-ray disc is an offline archival distribution medium.\n"
        "It is NOT a universal auto-installer across all jailbroken PS5 systems.\n"
        "Copy the WITNESS directory to internal storage or fast USB 3.x before running.\n"
        "No firmware exploit or jailbreak payload is included in this package.\n",
        encoding="utf-8",
    )
    bd_files = write_sha256_manifest(bd_dir, bd_dir / "SHA256SUMS.txt")

    return {"usb_files": usb_files, "bd_files": bd_files, "usb_dir": str(usb_dir), "bd_dir": str(bd_dir)}


def main() -> int:
    idm = IdentityManager(ROOT / "identity")
    idm.seal_manifest()
    if "1.0.0" not in idm.list_snapshots():
        idm.create_snapshot("1.0.0", "Initial sealed WITNESS CORE baseline", author="AVD Studios")
    write_sample_cartridges(ROOT / "cartridges")
    summary = build_usb_and_bd_staging()
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
