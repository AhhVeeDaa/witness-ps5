/* WITNESS PS5 DualSense Controller Engine — Web Gamepad 10-foot nav, right-stick gaze, rumble & WebHID RGB lightbar */
(() => {
  "use strict";

  const SONY_VENDOR = 0x054c;
  const DUALSENSE_PIDS = [0x0ce6, 0x0df2];

  // IEEE CRC-32 lookup table for Sony DualSense Bluetooth output report 0x31 (seed 0xA2)
  const CRC_TABLE = new Uint32Array(256);
  for (let i = 0; i < 256; i++) {
    let c = i;
    for (let j = 0; j < 8; j++) {
      c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
    }
    CRC_TABLE[i] = c >>> 0;
  }

  function crc32WithSeed(seedByte, reportId, bodyBytes, len) {
    let crc = 0xffffffff;
    crc = CRC_TABLE[(crc ^ seedByte) & 0xff] ^ (crc >>> 8);
    crc = CRC_TABLE[(crc ^ reportId) & 0xff] ^ (crc >>> 8);
    for (let i = 0; i < len; i++) {
      crc = CRC_TABLE[(crc ^ bodyBytes[i]) & 0xff] ^ (crc >>> 8);
    }
    return (~crc) >>> 0;
  }

  function buildCommonReport(r, g, b, { playerLed = 0x04, micMuteLed = 0, brightness = 0x00 } = {}) {
    // Matches struct dualsense_output_report_common (47 bytes) in Linux drivers/hid/hid-playstation.c
    const common = new Uint8Array(47);
    common[0] = 0x00; // valid_flag0
    common[1] = 0x01 | 0x04 | 0x10; // mic mute LED | lightbar RGB | player LEDs
    common[8] = micMuteLed;
    common[38] = 0x02; // valid_flag2: lightbar setup control enable
    common[41] = 0x02; // lightbar_setup: apply custom RGB immediately
    common[42] = brightness;
    common[43] = playerLed; // 0x04 = Player 1 center pip
    common[44] = Math.max(0, Math.min(255, Math.round(r)));
    common[45] = Math.max(0, Math.min(255, Math.round(g)));
    common[46] = Math.max(0, Math.min(255, Math.round(b)));
    return common;
  }

  const ds = {
    hidDevice: null,
    hidSeq: 0,
    hidTransport: null,
    activePad: null,
    prevButtons: [],
    lastDirMove: 0,
    lastViewNav: 0,
    focusedEl: null,
    callbacks: null,
    gazeOverride: { x: 0, y: 0, active: false },
    lastTelemetry: { connected: false, id: "", axes: [0, 0, 0, 0], l2: 0, r2: 0 },
  };

  function clearFocus() {
    if (ds.focusedEl) {
      ds.focusedEl.classList.remove("ps-focus");
      ds.focusedEl = null;
    }
  }

  function focusableElements() {
    const activeView = document.querySelector(".view.is-active");
    if (!activeView) return [];
    const selector = [
      "button:not(:disabled)",
      "a[href]",
      "select:not(:disabled)",
      "input:not([type='hidden']):not(:disabled)",
      "textarea:not(:disabled)",
    ].join(",");
    return Array.from(activeView.querySelectorAll(selector)).filter((el) => {
      const r = el.getBoundingClientRect();
      return r.width > 4 && r.height > 4 && getComputedStyle(el).visibility !== "hidden";
    });
  }

  function setFocus(el) {
    clearFocus();
    if (!el) return;
    ds.focusedEl = el;
    el.classList.add("ps-focus");
    el.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "nearest" });
  }

  function moveSpatialFocus(dx, dy) {
    const items = focusableElements();
    if (!items.length) return;
    if (!ds.focusedEl || !items.includes(ds.focusedEl)) {
      setFocus(items[0]);
      pulse(0.18, 0.0, 28);
      return;
    }
    const curRect = ds.focusedEl.getBoundingClientRect();
    const cx = curRect.left + curRect.width / 2;
    const cy = curRect.top + curRect.height / 2;

    let best = null;
    let bestScore = Infinity;
    for (const el of items) {
      if (el === ds.focusedEl) continue;
      const r = el.getBoundingClientRect();
      const vx = (r.left + r.width / 2) - cx;
      const vy = (r.top + r.height / 2) - cy;
      if (dx > 0 && vx <= 6) continue;
      if (dx < 0 && vx >= -6) continue;
      if (dy > 0 && vy <= 6) continue;
      if (dy < 0 && vy >= -6) continue;
      const primary = Math.abs(dx !== 0 ? vx : vy);
      const perp = Math.abs(dx !== 0 ? vy : vx);
      const score = primary + perp * 2.25;
      if (score < bestScore) {
        bestScore = score;
        best = el;
      }
    }
    if (best) {
      setFocus(best);
      pulse(0.14, 0.0, 22);
    }
  }

  function pulse(weak = 0.25, strong = 0.12, duration = 65, { bypassPermission = false } = {}) {
    if (!bypassPermission && !ds.callbacks?.isHapticsAllowed?.()) return false;
    const pad = ds.activePad;
    if (!pad?.vibrationActuator?.playEffect) return false;
    try {
      pad.vibrationActuator.playEffect("dual-rumble", {
        startDelay: 0,
        duration,
        weakMagnitude: Math.max(0, Math.min(1, weak)),
        strongMagnitude: Math.max(0, Math.min(1, strong)),
      });
      return true;
    } catch {
      return false;
    }
  }

  function isBluetoothHid(device) {
    const collection = device.collections?.[0];
    if (!collection?.outputReports) return true;
    const has02 = collection.outputReports.some((rep) => rep.reportId === 0x02);
    const has31 = collection.outputReports.some((rep) => rep.reportId === 0x31);
    return has31 || !has02;
  }

  async function pairWebHID() {
    if (!("hid" in navigator)) {
      throw new Error("WebHID is not supported in this browser (use Chrome/Chromium/Edge for RGB lightbar).");
    }
    const devices = await navigator.hid.requestDevice({
      filters: DUALSENSE_PIDS.map((productId) => ({ vendorId: SONY_VENDOR, productId })),
    });
    if (!devices.length) throw new Error("No DualSense controller selected.");
    const dev = devices[0];
    if (!dev.opened) await dev.open();
    ds.hidDevice = dev;
    ds.hidTransport = isBluetoothHid(dev) ? "bluetooth" : "usb";
    ds.callbacks?.onHidStatus?.({
      paired: true,
      name: dev.productName || "DualSense Wireless Controller",
      transport: ds.hidTransport,
    });
    return { name: dev.productName, transport: ds.hidTransport };
  }

  async function sendLightbar(r, g, b, { micMuteLed = 0 } = {}) {
    if (!ds.hidDevice?.opened) return { sent: false, reason: "webhid_not_paired" };
    if (!ds.callbacks?.isLightbarAllowed?.()) return { sent: false, reason: "permission_disabled" };
    const common = buildCommonReport(r, g, b, { micMuteLed });
    try {
      if (ds.hidTransport === "bluetooth") {
        const body = new Uint8Array(77);
        ds.hidSeq = (ds.hidSeq + 1) & 0x0f;
        body[0] = (ds.hidSeq << 4);
        body[1] = 0x10;
        body.set(common, 2);
        const crc = crc32WithSeed(0xa2, 0x31, body, 73);
        body[73] = crc & 0xff;
        body[74] = (crc >>> 8) & 0xff;
        body[75] = (crc >>> 16) & 0xff;
        body[76] = (crc >>> 24) & 0xff;
        await ds.hidDevice.sendReport(0x31, body);
      } else {
        await ds.hidDevice.sendReport(0x02, common);
      }
      return { sent: true, transport: ds.hidTransport, rgb: [r, g, b] };
    } catch (err) {
      return { sent: false, reason: String(err?.message || err) };
    }
  }

  function updateVisualizer(pad, axes, l2, r2) {
    const svg = document.getElementById("ds-visualizer");
    if (!svg) return;
    const setActive = (id, on) => {
      const el = svg.querySelector(`[data-ds-btn="${id}"]`);
      if (el) el.classList.toggle("is-pressed", Boolean(on));
    };
    const mapping = [
      ["cross", 0], ["circle", 1], ["square", 2], ["triangle", 3],
      ["l1", 4], ["r1", 5], ["l2", 6], ["r2", 7],
      ["create", 8], ["options", 9], ["l3", 10], ["r3", 11],
      ["up", 12], ["down", 13], ["left", 14], ["right", 15],
      ["ps", 16], ["touchpad", 17],
    ];
    for (const [name, idx] of mapping) {
      setActive(name, pad?.buttons?.[idx]?.pressed);
    }
    const ls = svg.querySelector("#ds-stick-left");
    const rs = svg.querySelector("#ds-stick-right");
    if (ls) ls.setAttribute("transform", `translate(${(axes[0] * 10).toFixed(1)}, ${(axes[1] * 10).toFixed(1)})`);
    if (rs) rs.setAttribute("transform", `translate(${(axes[2] * 10).toFixed(1)}, ${(axes[3] * 10).toFixed(1)})`);

    const l2Bar = document.getElementById("ds-l2-fill");
    const r2Bar = document.getElementById("ds-r2-fill");
    if (l2Bar) l2Bar.style.width = `${Math.round(l2 * 100)}%`;
    if (r2Bar) r2Bar.style.width = `${Math.round(r2 * 100)}%`;

    const readout = document.getElementById("ds-live-readout");
    if (readout) {
      if (!pad) {
        readout.textContent = "Press any button on your Bluetooth DualSense controller to activate Web Gamepad.";
      } else {
        const pressedNames = mapping.filter(([, idx]) => pad.buttons?.[idx]?.pressed).map(([n]) => n.toUpperCase());
        readout.textContent =
          `${pad.id}\n` +
          `Buttons: ${pressedNames.length ? pressedNames.join(" + ") : "none"}\n` +
          `L-Stick: ${axes[0].toFixed(2)}, ${axes[1].toFixed(2)}  |  R-Stick: ${axes[2].toFixed(2)}, ${axes[3].toFixed(2)}  |  L2: ${(l2 * 100).toFixed(0)}%  R2: ${(r2 * 100).toFixed(0)}%`;
      }
    }
  }

  function justPressed(pad, idx) {
    return Boolean(pad.buttons?.[idx]?.pressed) && !Boolean(ds.prevButtons[idx]);
  }

  function scrollActiveRegion(deltaY) {
    if (Math.abs(deltaY) < 1) return;
    const view = document.querySelector(".view.is-active");
    if (!view) return;
    const target = view.querySelector(".transcript") || document.querySelector(".stage");
    if (target) target.scrollTop += deltaY;
  }

  function poll(now) {
    const pads = navigator.getGamepads ? Array.from(navigator.getGamepads()) : [];
    const pad = pads.find((p) => p && p.connected && p.id.toLowerCase().includes("dualsense"))
      || pads.find((p) => p && p.connected)
      || null;
    ds.activePad = pad;

    const pill = document.getElementById("pill-gamepad");
    const label = document.getElementById("pill-gamepad-label");

    if (pad) {
      const axes = [0, 1, 2, 3].map((i) => {
        const v = pad.axes?.[i] || 0;
        return Math.abs(v) < 0.12 ? 0 : v;
      });
      const l2 = pad.buttons?.[6]?.value || 0;
      const r2 = pad.buttons?.[7]?.value || 0;

      if (pill) pill.classList.add("is-ok");
      if (label) label.textContent = pad.id.toLowerCase().includes("dualsense") ? "DUALSENSE" : "GAMEPAD";

      ds.gazeOverride.active = Math.abs(axes[2]) > 0.01 || Math.abs(axes[3]) > 0.01;
      ds.gazeOverride.x = axes[2];
      ds.gazeOverride.y = axes[3];

      if (r2 > 0.15) scrollActiveRegion(r2 * 14);
      if (l2 > 0.15) scrollActiveRegion(-l2 * 14);

      if (now - ds.lastViewNav > 210) {
        if (justPressed(pad, 5)) {
          ds.callbacks?.onNextView?.();
          pulse(0.2, 0.05, 35);
          ds.lastViewNav = now;
        } else if (justPressed(pad, 4)) {
          ds.callbacks?.onPrevView?.();
          pulse(0.2, 0.05, 35);
          ds.lastViewNav = now;
        }
      }

      if (now - ds.lastDirMove > 175) {
        if (justPressed(pad, 12) || axes[1] < -0.62) {
          moveSpatialFocus(0, -1);
          ds.lastDirMove = now;
        } else if (justPressed(pad, 13) || axes[1] > 0.62) {
          moveSpatialFocus(0, 1);
          ds.lastDirMove = now;
        } else if (justPressed(pad, 14) || axes[0] < -0.62) {
          moveSpatialFocus(-1, 0);
          ds.lastDirMove = now;
        } else if (justPressed(pad, 15) || axes[0] > 0.62) {
          moveSpatialFocus(1, 0);
          ds.lastDirMove = now;
        }
      }

      if (justPressed(pad, 0)) {
        if (ds.focusedEl) {
          ds.focusedEl.click();
          pulse(0.32, 0.12, 48);
        } else {
          ds.callbacks?.onConfirm?.();
        }
      }
      if (justPressed(pad, 1)) {
        clearFocus();
        ds.callbacks?.onBack?.();
        pulse(0.16, 0.0, 30);
      }
      if (justPressed(pad, 2)) {
        ds.callbacks?.onToggleMode?.();
        pulse(0.25, 0.1, 45);
      }
      if (justPressed(pad, 3)) {
        ds.callbacks?.onInterrupt?.();
        pulse(0.4, 0.25, 70);
      }
      if (justPressed(pad, 8)) {
        ds.callbacks?.onCycleExpression?.();
      }
      if (justPressed(pad, 9)) {
        ds.callbacks?.onToggleTvMode?.();
        pulse(0.3, 0.2, 60);
      }
      if (justPressed(pad, 10)) {
        ds.callbacks?.onToggleQuiet?.();
      }
      if (justPressed(pad, 11)) {
        ds.gazeOverride = { x: 0, y: 0, active: false };
      }
      if (justPressed(pad, 17)) {
        ds.callbacks?.onToggleVoice?.();
        pulse(0.22, 0.08, 40);
      }

      ds.prevButtons = pad.buttons.map((b) => Boolean(b.pressed));
      ds.lastTelemetry = { connected: true, id: pad.id, axes, l2, r2 };
      updateVisualizer(pad, axes, l2, r2);
    } else {
      ds.gazeOverride.active = false;
      ds.prevButtons = [];
      ds.lastTelemetry = { connected: false, id: "", axes: [0, 0, 0, 0], l2: 0, r2: 0 };
      if (pill && !ds.hidDevice && !window.__dsBackendConnected) pill.classList.remove("is-ok");
      if (label && !ds.hidDevice && !window.__dsBackendConnected) label.textContent = "PAD READY";
      updateVisualizer(null, [0, 0, 0, 0], 0, 0);
    }

    requestAnimationFrame(poll);
  }

  window.WitnessDualSense = {
    init(callbacks) {
      ds.callbacks = callbacks;
      window.addEventListener("gamepadconnected", (e) => callbacks?.onConnected?.(e.gamepad));
      window.addEventListener("gamepaddisconnected", () => {
        clearFocus();
        callbacks?.onDisconnected?.();
      });
      requestAnimationFrame(poll);
    },
    pairWebHID,
    sendLightbar,
    pulse,
    clearFocus,
    isHidPaired: () => Boolean(ds.hidDevice?.opened),
    getGazeOverride: () => ds.gazeOverride,
    getTelemetry: () => ds.lastTelemetry,
  };
})();
