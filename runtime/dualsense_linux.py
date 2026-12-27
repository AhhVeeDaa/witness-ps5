"""Optional DualSense hardware bridge (Linux `hid-playstation` + macOS IOHID probe).

Uses standard Linux sysfs LEDs on PS5 Linux and read-only `ioreg` detection on macOS
when a Sony DualSense / DualSense Edge is paired over Bluetooth or USB. Never fails
or crashes when no controller is attached.
"""

from __future__ import annotations

import platform
import re
import subprocess
import time
from pathlib import Path
from typing import Any

SONY_VENDOR_ID = 0x054C  # 1356
DUALSENSE_PIDS = {
    0x0CE6: "DualSense Wireless Controller",
    0x0DF2: "DualSense Edge Wireless Controller",
}


class DualSenseController:
    """Safe, optional DualSense hardware bridge across PS5 Linux and macOS dev host."""

    LED_ROOT = Path("/sys/class/leds")
    INPUT_ROOT = Path("/dev/input")

    def __init__(self, *, enabled_lightbar: bool = True, enabled_haptics: bool = False) -> None:
        self.enabled_lightbar = enabled_lightbar
        self.enabled_haptics = enabled_haptics
        self.last_rgb: tuple[int, int, int] = (0, 229, 255)
        self.last_event: str = "initialized"
        self.driver_path: str | None = self._probe_led_device()
        self._mac_cache_at: float = 0.0
        self._mac_device: dict[str, Any] | None = self._probe_macos_hid(force=True)

    def _probe_led_device(self) -> str | None:
        if platform.system() != "Linux" or not self.LED_ROOT.is_dir():
            return None
        for entry in sorted(self.LED_ROOT.iterdir()):
            if "playstation" in entry.name.lower() or "dualsense" in entry.name.lower():
                if (entry / "multi_intensity").exists() or (entry / "brightness").exists():
                    return str(entry)
        return None

    def _probe_macos_hid(self, *, force: bool = False) -> dict[str, Any] | None:
        if platform.system() != "Darwin":
            return None
        now = time.monotonic()
        if not force and (now - self._mac_cache_at) < 3.0:
            return self._mac_device
        self._mac_cache_at = now
        try:
            raw = subprocess.check_output(
                ["ioreg", "-r", "-c", "IOHIDDevice", "-d", "3"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=2.0,
            )
        except (OSError, subprocess.SubprocessError):
            self._mac_device = None
            return None

        blocks = raw.split("+-o ")
        for block in blocks:
            if '"VendorID" = 1356' not in block:
                continue
            pid_match = re.search(r'"ProductID"\s*=\s*(\d+)', block)
            if not pid_match:
                continue
            pid = int(pid_match.group(1))
            if pid not in DUALSENSE_PIDS:
                continue
            prod_match = re.search(r'"Product"\s*=\s*"([^"]+)"', block)
            trans_match = re.search(r'"Transport"\s*=\s*"([^"]+)"', block)
            self._mac_device = {
                "device_name": prod_match.group(1) if prod_match else DUALSENSE_PIDS[pid],
                "vendor_id": f"0x{SONY_VENDOR_ID:04X}",
                "product_id": f"0x{pid:04X}",
                "transport": trans_match.group(1) if trans_match else "Unknown",
            }
            return self._mac_device
        self._mac_device = None
        return None

    def status(self) -> dict[str, Any]:
        sysfs_connected = self.driver_path is not None
        mac_dev = self._probe_macos_hid() if not sysfs_connected else None
        connected = sysfs_connected or (mac_dev is not None)
        if sysfs_connected:
            backend = "hid-playstation-sysfs"
            note = "Native Linux hid-playstation LED sysfs detected."
        elif mac_dev is not None:
            backend = "macos-iokit-hid + web-gamepad"
            note = (
                f"{mac_dev['device_name']} paired over {mac_dev['transport']} "
                f"({mac_dev['vendor_id']}:{mac_dev['product_id']}). "
                "Use Web Gamepad for navigation/rumble and optional WebHID for RGB lightbar."
            )
        else:
            backend = "web_gamepad_or_simulated"
            note = "No Linux hid-playstation sysfs node or macOS DualSense HID device detected; simulation active."

        payload: dict[str, Any] = {
            "platform": platform.system(),
            "backend": backend,
            "hardware_connected": connected,
            "driver_path": self.driver_path,
            "lightbar_enabled": self.enabled_lightbar,
            "haptics_enabled": self.enabled_haptics,
            "last_rgb": list(self.last_rgb),
            "last_event": self.last_event,
            "note": note,
        }
        if mac_dev:
            payload.update(mac_dev)
        return payload

    def set_lightbar(self, r: int, g: int, b: int) -> dict[str, Any]:
        rgb = (max(0, min(255, int(r))), max(0, min(255, int(g))), max(0, min(255, int(b))))
        self.last_rgb = rgb
        if not self.enabled_lightbar:
            self.last_event = "lightbar_muted_by_permission"
            return {"applied_hardware": False, "reason": "permission_disabled", "rgb": list(rgb)}
        if not self.driver_path:
            reason = (
                "use_webhid_on_macos"
                if self._probe_macos_hid() is not None
                else "no_hid_playstation_node"
            )
            self.last_event = f"lightbar_virtual_{rgb[0]}_{rgb[1]}_{rgb[2]}"
            return {"applied_hardware": False, "reason": reason, "rgb": list(rgb)}
        multi = Path(self.driver_path) / "multi_intensity"
        try:
            multi.write_text(f"{rgb[0]} {rgb[1]} {rgb[2]}\n", encoding="utf-8")
            self.last_event = "lightbar_applied_sysfs"
            return {"applied_hardware": True, "rgb": list(rgb)}
        except OSError as exc:
            self.last_event = f"lightbar_error: {exc}"
            return {"applied_hardware": False, "reason": str(exc), "rgb": list(rgb)}

    def pulse_ack(self, label: str = "attention") -> dict[str, Any]:
        self.last_event = f"haptic_ack:{label}"
        if not self.enabled_haptics:
            return {"applied_hardware": False, "reason": "haptics_disabled_by_permission", "label": label}
        if self._probe_macos_hid() is not None:
            return {"applied_hardware": False, "reason": "use_web_gamepad_rumble", "label": label}
        return {
            "applied_hardware": False,
            "reason": "userspace_audio_haptics_pending_ps5_hardware",
            "label": label,
        }
