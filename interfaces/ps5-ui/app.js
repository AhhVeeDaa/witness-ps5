/* WITNESS PS5 Companion — Zero-dependency offline UI, procedural avatar, Web Audio lip-sync & Gamepad API */
(() => {
  "use strict";

  const EMOTIONS = {
    neutral: { rgb: [0, 229, 255], gazeX: 0, gazeY: 0, tilt: 0, aperture: 1.0, brow: 0, pulse: 0.25 },
    listening: { rgb: [126, 214, 198], gazeX: 0, gazeY: 0.06, tilt: -0.06, aperture: 1.12, brow: 0.14, pulse: 0.65 },
    thinking: { rgb: [146, 174, 240], gazeX: 0.34, gazeY: -0.2, tilt: 0.075, aperture: 0.86, brow: -0.1, pulse: 0.9 },
    amused: { rgb: [232, 204, 148], gazeX: 0, gazeY: 0.02, tilt: -0.04, aperture: 0.9, brow: 0.22, pulse: 0.5 },
    skeptical: { rgb: [224, 168, 128], gazeX: -0.16, gazeY: 0.04, tilt: 0.095, aperture: 0.72, brow: -0.28, pulse: 0.35 },
    surprised: { rgb: [220, 232, 255], gazeX: 0, gazeY: -0.05, tilt: -0.025, aperture: 1.28, brow: 0.35, pulse: 1.2 },
    concentrated: { rgb: [118, 168, 224], gazeX: 0, gazeY: -0.04, tilt: 0.02, aperture: 0.82, brow: -0.22, pulse: 0.45 },
    silent: { rgb: [96, 108, 124], gazeX: 0, gazeY: 0.12, tilt: 0, aperture: 0.38, brow: 0, pulse: 0.12 },
  };

  const VIEW_ORDER = ["presence", "memory", "game", "cartridges", "identity", "system"];
  const state = {
    view: "presence",
    mode: "face_to_face",
    emotion: "neutral",
    speaking: false,
    autoSpeak: true,
    lipSync: 0,
    attachedImage: null,
    memTierFilter: "",
    status: null,
    audioCtx: null,
    audioSource: null,
    analyser: null,
    recognition: null,
    listening: false,
    lastGamepadNav: 0,
  };

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  function toast(message, kind = "info") {
    const region = $("#toast-region");
    const el = document.createElement("div");
    el.className = "toast";
    if (kind === "error") el.style.borderColor = "rgba(226, 143, 136, 0.55)";
    if (kind === "ok") el.style.borderColor = "rgba(126, 214, 198, 0.45)";
    el.textContent = message;
    region.appendChild(el);
    setTimeout(() => el.remove(), 3400);
  }

  async function api(path, options = {}) {
    const resp = await fetch(path, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    const text = await resp.text();
    let data = {};
    try { data = text ? JSON.parse(text) : {}; } catch { data = { raw: text }; }
    if (!resp.ok) throw new Error(data.error || `Request failed (${resp.status})`);
    return data;
  }

  function applyAccent(rgb) {
    document.documentElement.style.setProperty("--accent-rgb", `${rgb[0]}, ${rgb[1]}, ${rgb[2]}`);
    window.WitnessDualSense?.sendLightbar?.(rgb[0], rgb[1], rgb[2], {
      micMuteLed: state.status?.indicators?.mic_live ? 0 : 1,
    });
  }

  function setEmotion(emotion) {
    const normalized = EMOTIONS[emotion] ? emotion : "neutral";
    state.emotion = normalized;
    $("#expr-label").textContent = normalized;
    const rgb = (state.status?.active_cartridge?.avatar_accent_rgb) || EMOTIONS[normalized].rgb;
    applyAccent(rgb);
    $$(".expr-pill").forEach((b) => b.classList.toggle("is-active", b.dataset.emotion === normalized));
  }

  function switchView(viewId) {
    if (!VIEW_ORDER.includes(viewId)) return;
    state.view = viewId;
    $$(".nav-btn").forEach((btn) => btn.classList.toggle("is-active", btn.dataset.view === viewId));
    $$(".view").forEach((sec) => sec.classList.toggle("is-active", sec.id === `view-${viewId}`));
    if (viewId === "memory") loadMemories();
    if (viewId === "game") loadGame();
    if (viewId === "cartridges") loadCartridges();
    if (viewId === "identity") loadIdentity();
    if (viewId === "system") loadSystem();
  }

  function addMessage(role, text, meta = "") {
    const log = $("#transcript");
    const el = document.createElement("div");
    el.className = `msg msg-${role}`;
    if (meta && role !== "system") {
      const m = document.createElement("div");
      m.className = "msg-meta";
      m.textContent = meta;
      el.appendChild(m);
    }
    const body = document.createElement("div");
    body.textContent = text;
    el.appendChild(body);
    log.appendChild(el);
    log.scrollTop = log.scrollHeight;
  }

  /* Photoreal Cinema-Lit WITNESS Living Persona Engine (2.5D parallax, natural blink & audio lip-sync) */
  const avatarStage = $("#avatar-stage");
  const personaRig = $("#persona-rig");
  const liveBadgeText = $("#live-badge-text");
  const voiceBarEls = $$("#voice-bars span");
  const frames = {
    listening: $("#pf-listening"),
    thinking: $("#pf-thinking"),
    amused: $("#pf-amused"),
    skeptical: $("#pf-skeptical"),
    blink: $("#pf-blink"),
    speaking: $("#pf-speaking"),
  };
  const personaGLCanvas = $("#persona-gl");
  const personaGL = window.WitnessPersonaGL?.create?.(personaGLCanvas) || null;
  let glActivated = false;

  const anim = {
    t: 0,
    lastFrame: performance.now(),
    pointerX: 0,
    pointerY: 0,
    curX: 0,
    curY: 0,
    curTilt: 0,
    curScale: 1.03,
    saccadeX: 0,
    saccadeY: 0,
    saccadeTimer: 2.0,
    wListening: 0,
    wThinking: 0,
    wAmused: 0,
    wSkeptical: 0,
    blinkTimer: 3.1,
    blinkPhase: 0,
    rgb: [0, 229, 255],
  };

  function lerp(a, b, f) { return a + (b - a) * f; }

  avatarStage?.addEventListener("pointermove", (e) => {
    const rect = avatarStage.getBoundingClientRect();
    anim.pointerX = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
    anim.pointerY = ((e.clientY - rect.top) / rect.height - 0.5) * 2;
  });
  avatarStage?.addEventListener("pointerleave", () => {
    anim.pointerX = 0;
    anim.pointerY = 0;
  });

  function renderAvatar(now) {
    const dt = Math.min(0.05, (now - anim.lastFrame) / 1000);
    anim.lastFrame = now;
    anim.t += dt;

    const target = EMOTIONS[state.emotion] || EMOTIONS.neutral;
    const accent = (state.status?.active_cartridge?.avatar_accent_rgb) || target.rgb;
    const k = Math.min(1, dt * 5.2);
    anim.rgb = anim.rgb.map((v, i) => lerp(v, accent[i], k));

    // Real-time audio analyser envelope for Phonon WAV lip-sync
    if (state.speaking && state.analyser) {
      const bins = new Uint8Array(state.analyser.frequencyBinCount);
      state.analyser.getByteTimeDomainData(bins);
      let sum = 0;
      for (let i = 0; i < bins.length; i++) {
        const d = (bins[i] - 128) / 128;
        sum += d * d;
      }
      const rms = Math.sqrt(sum / bins.length);
      state.lipSync = lerp(state.lipSync, Math.min(1, rms * 6.0), 0.42);
    } else {
      const fake = state.speaking ? Math.max(0, Math.sin(anim.t * 15) * 0.48 + Math.sin(anim.t * 7.3) * 0.35 + 0.15) : 0;
      state.lipSync = lerp(state.lipSync, fake, 0.25);
    }

    // Natural eye micro-saccades + breathing + DualSense Right-Stick / mouse parallax
    anim.saccadeTimer -= dt;
    if (anim.saccadeTimer <= 0) {
      anim.saccadeTimer = 1.6 + Math.random() * 2.8;
      anim.saccadeX = state.emotion === "thinking" ? 0.14 + Math.random() * 0.12 : (Math.random() - 0.5) * 0.09;
      anim.saccadeY = state.emotion === "thinking" ? -0.10 - Math.random() * 0.06 : (Math.random() - 0.5) * 0.05;
    }

    const stick = window.WitnessDualSense?.getGazeOverride?.();
    const lookX = (stick?.active ? stick.x : anim.pointerX) + anim.saccadeX;
    const lookY = (stick?.active ? stick.y : anim.pointerY) + anim.saccadeY;
    const breathWave = Math.sin(anim.t * 1.18);
    const breathY = breathWave * 3.2;
    const breathScale = 1.036 + breathWave * 0.008;
    const swayX = Math.sin(anim.t * 0.43) * 2.6;
    const targetTilt = (target.tilt * 16) + Math.sin(anim.t * 0.37) * 0.6 - lookX * 2.0;
    const targetScale =
      state.emotion === "concentrated" ? breathScale + 0.025 :
      state.emotion === "surprised" ? breathScale + 0.015 :
      breathScale + state.lipSync * 0.012;

    anim.curX = lerp(anim.curX, lookX, k);
    anim.curY = lerp(anim.curY, lookY, k);
    anim.curTilt = lerp(anim.curTilt, targetTilt, k);
    anim.curScale = lerp(anim.curScale, targetScale, k);
    anim.wListening = lerp(anim.wListening, state.emotion === "listening" ? 1 : 0, k * 0.9);
    anim.wThinking = lerp(anim.wThinking, state.emotion === "thinking" ? 1 : 0, k * 0.9);
    anim.wAmused = lerp(anim.wAmused, state.emotion === "amused" ? 1 : 0, k * 0.9);
    anim.wSkeptical = lerp(anim.wSkeptical, state.emotion === "skeptical" ? 1 : 0, k * 0.9);

    const brightness =
      state.emotion === "silent" ? 0.78 :
      state.emotion === "surprised" ? 1.08 :
      1.0 + state.lipSync * 0.04;
    const contrast = state.emotion === "concentrated" ? 1.08 : 1.03;

    // Natural blink cycle
    anim.blinkTimer -= dt;
    if (anim.blinkTimer <= 0 && anim.blinkPhase === 0 && state.emotion !== "silent") {
      anim.blinkPhase = 0.001;
      anim.blinkTimer = 3.0 + Math.random() * 4.4;
    }
    let blinkOpacity = 0;
    if (state.emotion === "silent") {
      blinkOpacity = 0.62;
    } else if (anim.blinkPhase > 0) {
      anim.blinkPhase += dt * 11.5;
      if (anim.blinkPhase >= Math.PI) {
        anim.blinkPhase = 0;
      } else {
        blinkOpacity = Math.sin(anim.blinkPhase);
      }
    }

    const speakBlend = state.speaking
      ? Math.min(1, Math.max(0, (state.lipSync - 0.06) * 1.55))
      : state.emotion === "surprised" ? 0.34 : 0;

    if (personaGL && personaGL.isReady()) {
      if (!glActivated) {
        glActivated = true;
        personaGLCanvas.hidden = false;
        if (personaRig) personaRig.style.visibility = "hidden";
      }
      personaGL.render({
        lookX: anim.curX + swayX * 0.025,
        lookY: anim.curY,
        scale: anim.curScale,
        tiltRad: anim.curTilt * Math.PI / 180,
        breath: breathWave * 0.0035,
        time: anim.t,
        wListening: anim.wListening,
        wThinking: anim.wThinking,
        wAmused: anim.wAmused,
        wSkeptical: anim.wSkeptical,
        wBlink: blinkOpacity,
        wSpeaking: speakBlend,
        rgb: anim.rgb,
        brightness,
        contrast,
        rimStrength: state.speaking ? 1.25 : 0.9,
      });
    } else if (personaRig) {
      personaRig.style.transform =
        `translate3d(${(anim.curX * 10 + swayX).toFixed(2)}px, ${(anim.curY * 7 + breathY).toFixed(2)}px, 0) ` +
        `rotateY(${(lookX * 5.2).toFixed(2)}deg) rotateX(${(-lookY * 3.6).toFixed(2)}deg) ` +
        `rotateZ(${anim.curTilt.toFixed(2)}deg) scale(${anim.curScale.toFixed(4)})`;
      personaRig.style.filter = `brightness(${brightness.toFixed(3)}) contrast(${contrast.toFixed(3)})`;
      if (frames.listening) frames.listening.style.opacity = anim.wListening.toFixed(3);
      if (frames.thinking) frames.thinking.style.opacity = anim.wThinking.toFixed(3);
      if (frames.amused) frames.amused.style.opacity = anim.wAmused.toFixed(3);
      if (frames.skeptical) frames.skeptical.style.opacity = anim.wSkeptical.toFixed(3);
      if (frames.speaking) frames.speaking.style.opacity = speakBlend.toFixed(3);
      if (frames.blink) frames.blink.style.opacity = blinkOpacity.toFixed(3);
    }

    // Subtle acoustic badge & voice waveform bars
    if (liveBadgeText) {
      liveBadgeText.textContent = state.speaking ? "SPEAKING" : state.listening ? "LISTENING" : state.emotion.toUpperCase();
    }
    voiceBarEls.forEach((bar, i) => {
      const dist = 1 - Math.abs(i - 3) / 3.8;
      const wave = Math.sin(anim.t * 14 + i * 1.05) * 0.5 + 0.5;
      const h = state.speaking
        ? 4 + state.lipSync * 14 * dist * (0.4 + wave * 0.6)
        : state.listening
          ? 4 + 7 * dist * wave
          : 3.5 + 2.2 * dist * (Math.sin(anim.t * 2.2 + i * 0.7) * 0.5 + 0.5);
      bar.style.height = `${h.toFixed(1)}px`;
      bar.style.opacity = state.speaking ? "0.95" : state.listening ? "0.8" : "0.42";
    });

    requestAnimationFrame(renderAvatar);
  }

  /* Sentence-queued streaming audio playback & AbortController barge-in interruption */
  const ttsQueue = [];
  let ttsDraining = false;
  let activeChatAbort = null;

  function stopSpeech(markServer = false) {
    ttsQueue.length = 0;
    if (activeChatAbort && markServer) {
      activeChatAbort.abort();
      activeChatAbort = null;
    }
    if (state.audioSource) {
      try { state.audioSource.stop(); } catch { /* already stopped */ }
      state.audioSource = null;
    }
    if ("speechSynthesis" in window) {
      try { window.speechSynthesis.cancel(); } catch { /* ignore */ }
    }
    state.speaking = false;
    state.lipSync = 0;
    if (markServer) {
      api("/api/voice/interrupt", { method: "POST", body: "{}" })
        .then((v) => {
          $("#m-interrupts").textContent = String(v.interrupted_count || 0);
          setEmotion("listening");
        })
        .catch(() => {});
    }
  }

  function playSentenceNow(text) {
    return new Promise(async (resolve) => {
      if (!state.autoSpeak || !text || state.emotion === "silent") return resolve();
      try {
        const resp = await fetch("/api/voice/synthesize", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text }),
        });
        if (!resp.ok) throw new Error("Phonon unavailable");
        const arrayBuf = await resp.arrayBuffer();
        if (!state.audioCtx) state.audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        if (state.audioCtx.state === "suspended") await state.audioCtx.resume();
        const decoded = await state.audioCtx.decodeAudioData(arrayBuf);
        const source = state.audioCtx.createBufferSource();
        const analyser = state.audioCtx.createAnalyser();
        analyser.fftSize = 256;
        source.buffer = decoded;
        source.connect(analyser);
        analyser.connect(state.audioCtx.destination);
        state.audioSource = source;
        state.analyser = analyser;
        state.speaking = true;
        source.onended = () => {
          if (state.audioSource === source) {
            state.audioSource = null;
            state.speaking = false;
            state.lipSync = 0;
          }
          resolve();
        };
        source.start(0);
      } catch {
        if ("speechSynthesis" in window) {
          const u = new SpeechSynthesisUtterance(text);
          u.onstart = () => { state.speaking = true; };
          u.onend = () => { state.speaking = false; resolve(); };
          u.onerror = () => { state.speaking = false; resolve(); };
          window.speechSynthesis.speak(u);
        } else {
          resolve();
        }
      }
    });
  }

  async function drainTtsQueue() {
    if (ttsDraining) return;
    ttsDraining = true;
    while (ttsQueue.length > 0 && state.autoSpeak) {
      const next = ttsQueue.shift();
      await playSentenceNow(next);
    }
    ttsDraining = false;
  }

  function queueSpeech(text) {
    const clean = (text || "").trim();
    if (!clean || !state.autoSpeak || state.emotion === "silent") return;
    ttsQueue.push(clean);
    drainTtsQueue();
  }

  async function speakText(text) {
    stopSpeech(false);
    queueSpeech(text);
  }

  /* Microphone permission toggle, device scan & push-to-talk */
  let micStream = null;
  let selectedMicId = "";

  async function refreshMicDevices() {
    if (!navigator.mediaDevices?.enumerateDevices) return [];
    const devices = await navigator.mediaDevices.enumerateDevices();
    const inputs = devices.filter((d) => d.kind === "audioinput");
    const sel = $("#sel-mic-device");
    if (sel) {
      sel.innerHTML = "";
      if (!inputs.length) {
        const opt = document.createElement("option");
        opt.value = "";
        opt.textContent = "No audio input detected";
        sel.appendChild(opt);
      } else {
        inputs.forEach((d, idx) => {
          const opt = document.createElement("option");
          opt.value = d.deviceId;
          opt.textContent = d.label || `Microphone ${idx + 1}`;
          if (d.deviceId === selectedMicId) opt.selected = true;
          sel.appendChild(opt);
        });
      }
    }
    const padMic = inputs.find((d) => /dualsense|wireless controller|playstation/i.test(d.label));
    const note = $("#mic-hw-note");
    if (note) {
      note.textContent = padMic
        ? `DualSense USB mic detected: ${padMic.label}`
        : "Bluetooth DualSense does not expose its built-in mic on macOS/Linux — connect via USB-C for the pad mic, or speak via your MacBook Pro Microphone.";
    }
    return inputs;
  }

  function releaseMicStream() {
    if (micStream) {
      micStream.getTracks().forEach((t) => t.stop());
      micStream = null;
    }
  }

  async function enableMicPermission() {
    await api("/api/permissions", { method: "POST", body: JSON.stringify({ key: "microphone", enabled: true }) });
    await refreshStatus();
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error("Browser getUserMedia unavailable.");
    }
    releaseMicStream();
    const constraints = selectedMicId
      ? { audio: { deviceId: { exact: selectedMicId } } }
      : { audio: true };
    micStream = await navigator.mediaDevices.getUserMedia(constraints);
    const inputs = await refreshMicDevices();
    const padMic = inputs.find((d) => /dualsense|wireless controller/i.test(d.label));
    const activeTrack = micStream.getAudioTracks()[0];
    const activeName = activeTrack?.label || "Default Microphone";
    window.WitnessDualSense?.sendLightbar?.(126, 214, 198, { micMuteLed: 0 });
    toast(
      padMic
        ? `Mic live via DualSense: ${activeName}`
        : `Mic live (${activeName}). Plug DualSense via USB-C to use the pad mic.`,
      "ok"
    );
  }

  async function toggleMicPermission() {
    const live = Boolean(state.status?.permissions?.microphone);
    if (live) {
      if (state.recognition && state.listening) state.recognition.stop();
      releaseMicStream();
      await api("/api/permissions", { method: "POST", body: JSON.stringify({ key: "microphone", enabled: false }) });
      await refreshStatus();
      window.WitnessDualSense?.sendLightbar?.(0, 229, 255, { micMuteLed: 1 });
      toast("Microphone disabled and released.");
    } else {
      try {
        await enableMicPermission();
      } catch (err) {
        await api("/api/permissions", { method: "POST", body: JSON.stringify({ key: "microphone", enabled: false }) }).catch(() => {});
        await refreshStatus();
        toast(`Mic access denied: ${err.message}`, "error");
      }
    }
  }

  async function toggleMic() {
    if (!state.status?.permissions?.microphone) {
      try {
        await enableMicPermission();
      } catch (err) {
        toast(`Mic access denied: ${err.message}`, "error");
        return;
      }
    }
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
      toast("Mic is LIVE, but Speech Recognition is unavailable in this browser. whisper.cpp is required for offline ASR.", "error");
      return;
    }
    if (state.listening && state.recognition) {
      state.recognition.stop();
      return;
    }
    stopSpeech(true);
    const rec = new SR();
    rec.lang = "en-US";
    rec.interimResults = false;
    rec.onstart = () => {
      state.listening = true;
      $("#btn-mic").classList.add("is-listening");
      setEmotion("listening");
      toast("Listening… (note: browser SpeechRecognition may use OS/browser service; whisper.cpp handles offline ASR).");
    };
    rec.onresult = (evt) => {
      const transcript = evt.results[0][0].transcript;
      $("#chat-input").value = transcript;
      sendChat(transcript);
    };
    rec.onerror = (evt) => toast(`Mic error: ${evt.error}`, "error");
    rec.onend = () => {
      state.listening = false;
      $("#btn-mic").classList.remove("is-listening");
    };
    state.recognition = rec;
    rec.start();
  }

  /* Core Status & Views */
  async function refreshStatus() {
    try {
      const st = await api("/api/status");
      state.status = st;
      state.mode = st.resources.active.mode;
      $("#rail-model").textContent = st.active_model;
      $("#rail-cartridge").textContent = st.active_cartridge ? st.active_cartridge.name : "Base Core";
      $("#m-memories").textContent = String(st.memory_stats.total);
      $("#m-interrupts").textContent = String(st.voice.interrupted_count);

      const idPill = $("#pill-identity");
      idPill.classList.toggle("is-ok", st.identity.integrity_valid);
      idPill.classList.toggle("is-warn", !st.identity.integrity_valid);
      $("#pill-identity-label").textContent = st.identity.integrity_valid ? "CORE SEALED" : "CORE MISMATCH";

      const micPill = $("#pill-mic");
      micPill.classList.toggle("is-live", st.indicators.mic_live);
      $("#pill-mic-label").textContent = st.indicators.mic_live ? "MIC LIVE" : "MIC OFF";

      const g = st.game_context;
      $("#badge-game").textContent = g.active ? `${g.title}${g.quiet_mode ? " · Quiet" : ""}` : "No live game";
      $$(".mode-btn").forEach((b) => b.classList.toggle("is-active", b.dataset.mode === state.mode));
      $("#ds-backend-badge").textContent = st.dualsense.backend;
      window.__dsBackendConnected = Boolean(st.dualsense.hardware_connected);
      const padPill = $("#pill-gamepad");
      const padLabel = $("#pill-gamepad-label");
      if (st.dualsense.hardware_connected && padPill && padLabel) {
        padPill.classList.add("is-ok");
        if (!window.WitnessDualSense?.getTelemetry?.().connected) {
          padLabel.textContent = st.dualsense.transport === "Bluetooth" ? "BT PAD" : "DUALSENSE";
        }
      }
      const hwSum = $("#ds-hw-summary");
      if (hwSum) {
        hwSum.textContent = st.dualsense.note;
      }
    } catch (err) {
      toast(`Status sync failed: ${err.message}`, "error");
    }
  }

  async function sendChat(overrideText = null) {
    const input = $("#chat-input");
    const message = (overrideText !== null ? overrideText : input.value).trim();
    if (!message) return;
    stopSpeech(false);
    addMessage("user", message, state.attachedImage ? "You · image attached" : "You");
    input.value = "";
    $("#btn-send").disabled = true;
    setEmotion("thinking");

    const log = $("#transcript");
    const bubble = document.createElement("div");
    bubble.className = "msg msg-witness";
    const metaEl = document.createElement("div");
    metaEl.className = "msg-meta";
    metaEl.textContent = "WITNESS · thinking…";
    const bodyEl = document.createElement("div");
    bodyEl.textContent = "";
    bubble.append(metaEl, bodyEl);
    log.appendChild(bubble);
    log.scrollTop = log.scrollHeight;

    const controller = new AbortController();
    activeChatAbort = controller;
    let sentenceBuf = "";
    let streamedText = "";

    try {
      const payload = {
        message,
        mode: state.mode,
        think: $("#chk-think").checked,
        image_b64: state.attachedImage,
      };
      const resp = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });
      if (!resp.ok) {
        const errData = await resp.json().catch(() => ({ error: `HTTP ${resp.status}` }));
        throw new Error(errData.error || `Request failed (${resp.status})`);
      }

      state.attachedImage = null;
      $("#attached-img-chip").hidden = true;

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let sseBuffer = "";
      let gotDone = false;

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        sseBuffer += decoder.decode(value, { stream: true });
        const events = sseBuffer.split("\n\n");
        sseBuffer = events.pop() || "";

        for (const rawEvt of events) {
          const line = rawEvt.split("\n").find((l) => l.startsWith("data:"));
          if (!line) continue;
          const evt = JSON.parse(line.slice(5).trim());
          if (evt.type === "emotion") {
            setEmotion(evt.emotion);
            metaEl.textContent = `WITNESS · ${evt.emotion} · streaming…`;
          } else if (evt.type === "delta" && evt.text) {
            const chunkText = streamedText.length === 0 ? evt.text.trimStart() : evt.text;
            streamedText += chunkText;
            sentenceBuf += chunkText;
            bodyEl.textContent = streamedText;
            log.scrollTop = log.scrollHeight;
            // Push completed sentences immediately to Phonon TTS queue
            const match = sentenceBuf.match(/^([\s\S]*?[.!?])(\s+|$)/);
            if (match && match[1].trim().length >= 8) {
              queueSpeech(match[1].trim());
              sentenceBuf = sentenceBuf.slice(match[0].length);
            }
          } else if (evt.type === "done") {
            gotDone = true;
            setEmotion(evt.emotion);
            bodyEl.textContent = evt.reply;
            const m = evt.metrics;
            metaEl.textContent = `WITNESS · ${evt.emotion} · ${m.model_id} · ${m.latency_ms}ms${m.tokens_per_second ? ` · ${m.tokens_per_second} tok/s` : ""}${m.is_fallback ? " · FALLBACK" : ""}`;
            $("#m-latency").textContent = `${Math.round(m.latency_ms)}ms`;
            $("#m-tps").textContent = m.tokens_per_second ? `${m.tokens_per_second} t/s` : "stub";
            if (sentenceBuf.trim()) queueSpeech(sentenceBuf.trim());
            await refreshStatus();
          }
        }
      }
      if (!gotDone && !streamedText) bubble.remove();
    } catch (err) {
      if (err.name === "AbortError") {
        metaEl.textContent = "WITNESS · interrupted";
      } else {
        bubble.remove();
        setEmotion("skeptical");
        addMessage("system", err.message);
        toast(err.message, "error");
      }
    } finally {
      if (activeChatAbort === controller) activeChatAbort = null;
      $("#btn-send").disabled = false;
    }
  }

  /* Memory Vault */
  async function loadMemories() {
    const q = encodeURIComponent($("#mem-search").value.trim());
    const tier = encodeURIComponent(state.memTierFilter);
    const data = await api(`/api/memories?tier=${tier}&q=${q}`);
    const list = $("#memory-list");
    list.innerHTML = "";
    if (!data.memories.length) {
      list.innerHTML = `<div class="empty-state">No memories match this filter. WITNESS only stores what matters — add one above or talk in Presence.</div>`;
      return;
    }
    data.memories.forEach((mem) => {
      const row = document.createElement("div");
      row.className = "memory-row";
      const left = document.createElement("div");
      const badges = document.createElement("div");
      badges.className = "memory-badges";
      badges.innerHTML = `
        <span class="chip chip-subtle">${mem.tier}</span>
        <span class="chip chip-subtle">${mem.category}</span>
        <span class="chip ${mem.confirmed ? "chip-ok" : "chip-warn"}">${mem.confirmed ? "Confirmed" : `Inferred ${(mem.confidence * 100).toFixed(0)}%`}</span>
        <span class="chip chip-subtle">${mem.source_embodiment}</span>
      `;
      const p = document.createElement("p");
      p.textContent = mem.content;
      left.append(badges, p);

      const actions = document.createElement("div");
      actions.className = "memory-actions";
      if (!mem.confirmed) {
        const confirmBtn = document.createElement("button");
        confirmBtn.type = "button";
        confirmBtn.className = "btn btn-ghost btn-sm";
        confirmBtn.textContent = "Confirm";
        confirmBtn.onclick = async () => {
          await api(`/api/memories/${mem.id}`, { method: "PATCH", body: JSON.stringify({ confirmed: true, confidence: 1.0 }) });
          toast("Memory confirmed.", "ok");
          loadMemories();
          refreshStatus();
        };
        actions.appendChild(confirmBtn);
      }
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn btn-danger btn-sm";
      delBtn.textContent = "Delete";
      delBtn.onclick = async () => {
        await api(`/api/memories/${mem.id}`, { method: "DELETE" });
        toast("Memory removed.");
        loadMemories();
        refreshStatus();
      };
      actions.appendChild(delBtn);
      row.append(left, actions);
      list.appendChild(row);
    });
  }

  /* Game Bay */
  async function loadGame() {
    const data = await api("/api/game");
    const st = data.state;
    $("#game-source-badge").textContent = `source: ${st.source}`;
    $("#sel-spoiler").value = st.spoiler_level;
    $("#btn-quiet-mode").setAttribute("aria-pressed", String(st.quiet_mode));
    $("#btn-quiet-mode").textContent = st.quiet_mode ? "On" : "Off";
    $("#cnt-defeats").textContent = String(st.defeat_count);
    $("#cnt-trophies").textContent = String(st.trophy_count);
    $("#game-note").value = st.notes || "";

    const grid = $("#game-profiles");
    grid.innerHTML = "";
    data.profiles.forEach((p) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `item-card${st.game_id === p.game_id ? " is-active" : ""}`;
      btn.innerHTML = `<strong>${p.title}</strong><span class="muted">${p.genre}</span><span class="muted">${p.tone_hint}</span>`;
      btn.onclick = async () => {
        await api("/api/game", { method: "POST", body: JSON.stringify({ game_id: p.game_id, source: "manual_user" }) });
        toast(`Context set: ${p.title} (manual user)`, "ok");
        await loadGame();
        await refreshStatus();
      };
      grid.appendChild(btn);
    });
  }

  /* Cartridges */
  async function loadCartridges() {
    const data = await api("/api/cartridges");
    const grid = $("#cartridge-grid");
    grid.innerHTML = "";
    if (!data.cartridges.length) {
      grid.innerHTML = `<div class="empty-state span-2">No .wcart Persona Cartridges found in cartridges/. Drop USB cartridges there and click Rescan Bay.</div>`;
      return;
    }
    data.cartridges.forEach((c) => {
      const card = document.createElement("div");
      card.className = "card";
      const badgeCls = c.valid ? (c.active ? "chip-ok" : "chip-subtle") : "chip-danger";
      const badgeTxt = c.valid ? (c.active ? "Active" : "SHA-256 Verified") : "Rejected (Security/Hash)";
      const errs = c.errors.length ? `<p class="muted" style="color:var(--danger)">${c.errors.join(" · ")}</p>` : "";
      card.innerHTML = `
        <div class="card-head">
          <h3>${c.name}</h3>
          <span class="chip ${badgeCls}">${badgeTxt}</span>
        </div>
        <p class="muted">${c.manifest.description || "Offline Persona Cartridge extension."}</p>
        <p class="muted tabular" style="margin-top:6px">id: ${c.cartridge_id} · v${c.manifest.version || "?"} · ${c.manifest.license || "unlicensed"}</p>
        ${errs}
      `;
      if (c.valid) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `btn btn-sm ${c.active ? "btn-ghost" : "btn-primary"}`;
        btn.style.marginTop = "12px";
        btn.textContent = c.active ? "Eject Cartridge" : "Activate Cartridge";
        btn.onclick = async () => {
          try {
            await api("/api/cartridges/activate", { method: "POST", body: JSON.stringify({ cartridge_id: c.active ? null : c.cartridge_id }) });
            toast(c.active ? "Cartridge ejected." : `Activated ${c.name}`, "ok");
            await loadCartridges();
            await refreshStatus();
          } catch (err) {
            toast(err.message, "error");
          }
        };
        card.appendChild(btn);
      }
      grid.appendChild(card);
    });
  }

  /* Identity */
  async function loadIdentity() {
    const data = await api("/api/identity");
    const emb = $("#embodiment-list");
    emb.innerHTML = "";
    Object.values(data.core.embodiments).forEach((item) => {
      const div = document.createElement("div");
      div.className = "row-item";
      div.innerHTML = `<div><strong>${item.label}</strong><p class="muted">${item.role}</p></div><span class="chip chip-subtle">${item.status}</span>`;
      emb.appendChild(div);
    });

    const chip = $("#id-verify-chip");
    chip.className = `chip ${data.integrity.valid ? "chip-ok" : "chip-danger"}`;
    chip.textContent = data.integrity.valid ? `Verified v${data.integrity.version}` : "Integrity Mismatch";

    const prov = $("#identity-provenance");
    const missing = (data.continuity_manifest.missing_original_materials || []).map((m) => `<li>${m}</li>`).join("");
    prov.innerHTML = `
      <div class="row-item"><span>Provenance</span><span class="chip chip-warn">${data.continuity_manifest.provenance_status}</span></div>
      <div class="row-item"><span>Sealed Files</span><span class="tabular">${Object.keys(data.continuity_manifest.files || {}).length}</span></div>
      <div class="muted"><strong>Pending original instance exports (not fabricated):</strong><ul>${missing}</ul></div>
    `;

    const vals = $("#values-grid");
    vals.innerHTML = "";
    data.values.core_values.forEach((v) => {
      const d = document.createElement("div");
      d.className = "row-item";
      d.innerHTML = `<div><strong>${v.id.replace(/_/g, " ")}</strong><p class="muted">${v.statement}</p></div>`;
      vals.appendChild(d);
    });

    const snaps = $("#snapshot-list");
    snaps.innerHTML = "";
    if (!data.snapshots.length) {
      snaps.innerHTML = `<div class="empty-state">No snapshots yet. Create a version snapshot before making any approved identity edits.</div>`;
    } else {
      data.snapshots.forEach((ver) => {
        const row = document.createElement("div");
        row.className = "row-item";
        row.innerHTML = `<strong class="tabular">${ver}</strong>`;
        const rb = document.createElement("button");
        rb.type = "button";
        rb.className = "btn btn-ghost btn-sm";
        rb.textContent = "Rollback";
        rb.onclick = async () => {
          await api("/api/identity/rollback", { method: "POST", body: JSON.stringify({ version: ver }) });
          toast(`Rolled back identity to ${ver}`, "ok");
          loadIdentity();
          refreshStatus();
        };
        row.appendChild(rb);
        snaps.appendChild(row);
      });
    }
  }

  /* System */
  async function loadSystem() {
    const [models, perms, voice, audit] = await Promise.all([
      api("/api/models"),
      api("/api/permissions"),
      api("/api/voice"),
      api("/api/audit?limit=40"),
    ]);

    $("#sys-active-backend").textContent = `${models.active_backend} · ${models.active_model}`;
    const mList = $("#model-list");
    mList.innerHTML = "";
    (models.backends.ollama.models || []).forEach((m) => {
      const row = document.createElement("div");
      row.className = "row-item";
      const gb = (m.size_bytes / 1e9).toFixed(1);
      row.innerHTML = `<div><strong>${m.id}</strong><p class="muted tabular">${m.parameter_size || "?"} · ${m.quantization || "?"} · ${gb} GB</p></div>`;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `btn btn-sm ${models.active_model === m.id && models.active_backend === "ollama" ? "btn-primary" : "btn-ghost"}`;
      btn.textContent = models.active_model === m.id && models.active_backend === "ollama" ? "Active" : "Load";
      btn.onclick = async () => {
        await api("/api/models/select", { method: "POST", body: JSON.stringify({ backend: "ollama", model_id: m.id }) });
        toast(`Switched substrate to ${m.id}`, "ok");
        loadSystem();
        refreshStatus();
      };
      row.appendChild(btn);
      mList.appendChild(row);
    });
    const fb = document.createElement("div");
    fb.className = "row-item";
    fb.innerHTML = `<div><strong>llama.cpp Vulkan (PS5 Linux)</strong><p class="muted">${models.backends.llama_cpp_vulkan.available ? "Server online" : "Not running on localhost:8080"}</p></div>`;
    mList.appendChild(fb);

    const pList = $("#permission-list");
    pList.innerHTML = "";
    const labels = {
      microphone: "Microphone Input",
      camera: "Camera Input",
      screen_vision: "Screen Vision Attachments",
      game_context: "Game Context Awareness",
      dualsense_lightbar: "DualSense Lightbar",
      dualsense_haptics: "DualSense Haptics",
      persistent_memory_write: "Session Memory Logging",
      network_egress: "Network Egress (Locked)",
      allow_core_identity_write: "Core Identity Write (Locked)",
      allow_shell_exec: "Shell Execution (Locked)",
    };
    Object.entries(perms.permissions).forEach(([key, val]) => {
      const locked = ["network_egress", "allow_core_identity_write", "allow_shell_exec"].includes(key);
      const row = document.createElement("div");
      row.className = "row-item";
      row.innerHTML = `<span>${labels[key] || key}</span>`;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `btn btn-sm ${val ? "btn-primary" : "btn-ghost"}`;
      btn.textContent = locked ? "Locked Off" : (val ? "Enabled" : "Disabled");
      btn.disabled = locked;
      btn.onclick = async () => {
        try {
          await api("/api/permissions", { method: "POST", body: JSON.stringify({ key, enabled: !val }) });
          toast(`${labels[key]}: ${!val ? "enabled" : "disabled"}`);
          loadSystem();
          refreshStatus();
        } catch (err) {
          toast(err.message, "error");
        }
      };
      row.appendChild(btn);
      pList.appendChild(row);
    });

    const vSel = $("#sel-voice");
    vSel.innerHTML = "";
    const phonon = voice.engines.tts.find((t) => t.id === "ollama-phonon");
    (phonon?.voices || ["Hugh"]).forEach((v) => {
      const opt = document.createElement("option");
      opt.value = v;
      opt.textContent = v;
      if (v === voice.state.active_voice) opt.selected = true;
      vSel.appendChild(opt);
    });
    $("#voice-note").textContent = `${voice.engines.duplex_note} Phonon local: ${phonon?.available ? "ONLINE" : "OFFLINE"}.`;

    const res = state.status?.resources;
    if (res) {
      const pct = Math.min(100, (res.estimated_component_gb / 12) * 100);
      const emBtn = $("#btn-extra-memory");
      if (emBtn) {
        const on = Boolean(res.active.extra_memory_mode);
        emBtn.setAttribute("aria-pressed", String(on));
        emBtn.textContent = on ? "Extra Memory: 8K" : "Extra Memory: Off";
      }
      $("#budget-panel").innerHTML = `
        <div class="row-item"><span>Host RAM (${res.host.machine})</span><strong class="tabular">${res.host.total_unified_ram_gb} GB</strong></div>
        <div class="row-item"><span>Context Window (KV Reuse)</span><strong class="tabular">${res.active.context_tokens} tokens</strong></div>
        <div>
          <div class="card-head" style="margin:0"><span class="muted">Active Mode Hypothesis</span><strong class="tabular">${res.estimated_component_gb} / ${res.ps5_target_budget.target_memory_gb} GB</strong></div>
          <div class="budget-bar"><div class="budget-fill" style="width:${pct}%"></div></div>
        </div>
        <p class="muted">${res.ps5_target_budget.label} — ${res.ps5_target_budget.recommended_model}. Commercial PS5 concurrent game AI remains unverified/unsupported on OrbisOS.</p>
      `;
    }

    const tbody = $("#audit-tbody");
    tbody.innerHTML = "";
    audit.events.forEach((ev) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${ev.timestamp.replace("T", " ").replace("Z", "")}</td><td>${ev.actor}</td><td>${ev.action}</td><td>${ev.target || "—"}</td><td>${ev.outcome}</td>`;
      tbody.appendChild(tr);
    });
  }

  function toggleTvMode() {
    const active = document.body.classList.toggle("ps5-tv-mode");
    const btn = $("#btn-tv-mode");
    if (btn) btn.setAttribute("aria-pressed", String(active));
    toast(active ? "PS5 10-Foot TV Mode enabled." : "Desktop framing restored.");
  }

  function setupDualSense() {
    window.WitnessDualSense?.init({
      onConnected: (pad) => {
        toast(`Controller active: ${pad.id}`, "ok");
        window.WitnessDualSense.pulse(0.28, 0.14, 70, { bypassPermission: true });
      },
      onDisconnected: () => toast("Controller disconnected."),
      onNextView: () => switchView(VIEW_ORDER[(VIEW_ORDER.indexOf(state.view) + 1) % VIEW_ORDER.length]),
      onPrevView: () => switchView(VIEW_ORDER[(VIEW_ORDER.indexOf(state.view) - 1 + VIEW_ORDER.length) % VIEW_ORDER.length]),
      onConfirm: () => { if (state.view === "presence") $("#chat-input")?.focus(); },
      onBack: () => {
        const memForm = $("#add-mem-form");
        if (memForm && !memForm.hidden) { memForm.hidden = true; return; }
        if (state.view !== "presence") switchView("presence");
      },
      onToggleMode: async () => {
        const next = state.mode === "face_to_face" ? "game_copilot" : "face_to_face";
        await api("/api/mode", { method: "POST", body: JSON.stringify({ mode: next }) });
        toast(`Mode: ${next === "face_to_face" ? "Face-to-Face" : "Game Co-Pilot"}`);
        await refreshStatus();
      },
      onInterrupt: () => {
        if (state.speaking) {
          stopSpeech(true);
          toast("Speech interrupted (△).");
        } else {
          toggleMic();
        }
      },
      onCycleExpression: () => {
        const keys = Object.keys(EMOTIONS);
        const next = keys[(keys.indexOf(state.emotion) + 1) % keys.length];
        setEmotion(next);
      },
      onToggleTvMode: () => toggleTvMode(),
      onToggleQuiet: async () => {
        const next = !(state.status?.game_context?.quiet_mode);
        await api("/api/game", { method: "POST", body: JSON.stringify({ game_id: state.status?.game_context?.game_id || null, quiet_mode: next }) });
        toast(`Quiet mode: ${next ? "ON" : "OFF"}`);
        await refreshStatus();
      },
      onToggleVoice: () => $("#btn-autospeak")?.click(),
      onHidStatus: (info) => {
        const badge = $("#ds-hid-badge");
        if (badge) {
          badge.className = "chip chip-ok";
          badge.textContent = `WebHID: ${info.transport.toUpperCase()}`;
        }
        toast(`DualSense lightbar paired (${info.transport}).`, "ok");
      },
      isHapticsAllowed: () => Boolean(state.status?.permissions?.dualsense_haptics),
      isLightbarAllowed: () => state.status?.permissions?.dualsense_lightbar !== false,
    });
  }

  function wireEvents() {
    $$(".nav-btn").forEach((b) => b.onclick = () => switchView(b.dataset.view));
    $$(".mode-btn").forEach((b) => b.onclick = async () => {
      await api("/api/mode", { method: "POST", body: JSON.stringify({ mode: b.dataset.mode }) });
      toast(`Switched to ${b.dataset.mode === "face_to_face" ? "Face-to-Face" : "Game Co-Pilot"} mode.`);
      await refreshStatus();
      if (state.view === "system") loadSystem();
    });

    const exprPills = $("#expr-pills");
    Object.keys(EMOTIONS).forEach((em) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `expr-pill${em === "neutral" ? " is-active" : ""}`;
      btn.dataset.emotion = em;
      btn.textContent = em;
      btn.onclick = () => setEmotion(em);
      exprPills.appendChild(btn);
    });

    $("#chat-form").onsubmit = (e) => { e.preventDefault(); sendChat(); };
    $("#chat-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendChat(); }
    });
    $("#btn-mic").onclick = toggleMic;
    $("#pill-mic").onclick = toggleMicPermission;
    $("#sel-mic-device").onchange = (e) => {
      selectedMicId = e.target.value;
      toast("Preferred audio input updated.");
    };
    $("#btn-refresh-mics").onclick = async () => {
      const inputs = await refreshMicDevices();
      toast(`Found ${inputs.length} audio input(s).`);
    };
    $("#btn-interrupt").onclick = () => { stopSpeech(true); toast("Speech interrupted."); };
    $("#btn-autospeak").onclick = (e) => {
      state.autoSpeak = !state.autoSpeak;
      e.currentTarget.setAttribute("aria-pressed", String(state.autoSpeak));
      e.currentTarget.textContent = `Voice: ${state.autoSpeak ? "On" : "Off"}`;
      if (!state.autoSpeak) stopSpeech(false);
    };
    $("#btn-clear-session").onclick = async () => {
      const res = await api("/api/session/clear", { method: "POST", body: "{}" });
      $("#transcript").innerHTML = "";
      addMessage("system", `Session cleared (${res.purged_ephemeral} ephemeral turns purged). Long-term identity and confirmed memories untouched.`);
      refreshStatus();
    };

    $("#file-screenshot").onchange = (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => {
        state.attachedImage = String(reader.result || "");
        $("#attached-img-chip").hidden = false;
      };
      reader.readAsDataURL(file);
    };
    $("#btn-clear-img").onclick = () => {
      state.attachedImage = null;
      $("#file-screenshot").value = "";
      $("#attached-img-chip").hidden = true;
    };

    /* Memory */
    $("#btn-toggle-add-mem").onclick = () => { $("#add-mem-form").hidden = !$("#add-mem-form").hidden; };
    $("#btn-cancel-add-mem").onclick = () => { $("#add-mem-form").hidden = true; };
    $("#add-mem-form").onsubmit = async (e) => {
      e.preventDefault();
      await api("/api/memories", {
        method: "POST",
        body: JSON.stringify({
          content: $("#mem-content").value,
          tier: $("#mem-tier").value,
          category: $("#mem-category").value,
          sensitivity: $("#mem-sensitivity").value,
          tags: $("#mem-tags").value.split(",").map((s) => s.trim()).filter(Boolean),
          confirmed: true,
        }),
      });
      $("#mem-content").value = "";
      $("#mem-tags").value = "";
      $("#add-mem-form").hidden = true;
      toast("Confirmed memory saved.", "ok");
      loadMemories();
      refreshStatus();
    };
    $$("#mem-tier-filters .filter-btn").forEach((b) => b.onclick = () => {
      state.memTierFilter = b.dataset.tier;
      $$("#mem-tier-filters .filter-btn").forEach((x) => x.classList.toggle("is-active", x === b));
      loadMemories();
    });
    $("#mem-search").oninput = () => loadMemories();
    $("#btn-export-mem").onclick = async () => {
      const pkg = await api("/api/memories/export");
      const blob = new Blob([JSON.stringify(pkg, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `witness-memories-${pkg.identity_version}.wmem.json`;
      a.click();
      URL.revokeObjectURL(url);
      toast(`Exported ${pkg.record_count} memories.`, "ok");
    };
    $("#file-import-mem").onchange = async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      try {
        const parsed = JSON.parse(await file.text());
        const res = await api("/api/memories/import", { method: "POST", body: JSON.stringify({ package: parsed }) });
        toast(`Imported ${res.imported}, skipped ${res.skipped}, rejected ${res.rejected}.`, "ok");
        loadMemories();
        refreshStatus();
      } catch (err) {
        toast(`Import rejected: ${err.message}`, "error");
      }
      e.target.value = "";
    };

    /* Game Bay */
    $("#btn-clear-game").onclick = async () => {
      await api("/api/game", { method: "POST", body: JSON.stringify({ game_id: null, source: "none" }) });
      await loadGame();
      await refreshStatus();
    };
    $("#sel-spoiler").onchange = async (e) => {
      await api("/api/game", { method: "POST", body: JSON.stringify({ game_id: state.status?.game_context?.game_id || null, spoiler_level: e.target.value }) });
      toast(`Spoiler protection: ${e.target.value}`);
    };
    $("#btn-quiet-mode").onclick = async () => {
      const next = !(state.status?.game_context?.quiet_mode);
      await api("/api/game", { method: "POST", body: JSON.stringify({ game_id: state.status?.game_context?.game_id || null, quiet_mode: next }) });
      await loadGame();
      await refreshStatus();
    };
    $("#btn-log-defeat").onclick = async () => {
      await api("/api/game/event", { method: "POST", body: JSON.stringify({ event_type: "defeat", detail: "manual log" }) });
      loadGame();
    };
    $("#btn-log-trophy").onclick = async () => {
      await api("/api/game/event", { method: "POST", body: JSON.stringify({ event_type: "trophy", detail: "manual log" }) });
      loadGame();
    };
    $("#btn-save-game-note").onclick = async () => {
      await api("/api/game", { method: "POST", body: JSON.stringify({ game_id: state.status?.game_context?.game_id || "custom", notes: $("#game-note").value }) });
      toast("Game context note updated.", "ok");
      loadGame();
    };
    $$("[data-ds-rgb]").forEach((b) => b.onclick = async () => {
      const [r, g, bl] = b.dataset.dsRgb.split(",").map(Number);
      applyAccent([r, g, bl]);
      const hidRes = await window.WitnessDualSense?.sendLightbar?.(r, g, bl);
      const res = await api("/api/dualsense/lightbar", { method: "POST", body: JSON.stringify({ r, g, b: bl }) });
      if (hidRes?.sent) {
        toast(`DualSense lightbar set via WebHID (${hidRes.transport}).`, "ok");
      } else {
        toast(res.applied_hardware ? "DualSense lightbar updated." : `Lightbar previewed (${res.reason}).`);
      }
    });
    $("#btn-ds-webhid").onclick = async () => {
      try {
        await window.WitnessDualSense.pairWebHID();
        const rgb = EMOTIONS[state.emotion]?.rgb || [0, 229, 255];
        await window.WitnessDualSense.sendLightbar(rgb[0], rgb[1], rgb[2]);
      } catch (err) {
        toast(err.message, "error");
      }
    };
    $("#btn-ds-rumble").onclick = () => {
      const fired = window.WitnessDualSense?.pulse(0.45, 0.3, 180, { bypassPermission: true });
      toast(
        fired
          ? "Sent DualSense rumble test pulse."
          : "Press any button on your DualSense first so Web Gamepad activates.",
        fired ? "ok" : "error"
      );
    };
    $("#btn-tv-mode").onclick = () => toggleTvMode();
    $("#btn-ds-ack").onclick = async () => {
      const fired = window.WitnessDualSense?.pulse(0.35, 0.2, 95);
      const res = await api("/api/dualsense/pulse", { method: "POST", body: JSON.stringify({ label: "attention" }) });
      toast(fired ? "Haptic ack pulsed on DualSense." : (res.applied_hardware ? "Haptic pulse sent." : `Haptic status: ${res.reason}`));
    };

    /* Cartridges */
    $("#btn-refresh-cartridges").onclick = () => loadCartridges();
    $("#btn-eject-cartridge").onclick = async () => {
      await api("/api/cartridges/activate", { method: "POST", body: JSON.stringify({ cartridge_id: null }) });
      toast("Returned to base WITNESS CORE.");
      loadCartridges();
      refreshStatus();
    };

    /* Identity */
    $("#btn-verify-identity").onclick = async () => {
      const res = await api("/api/identity/verify", { method: "POST", body: "{}" });
      toast(res.valid ? "WITNESS CORE SHA-256 verified." : `Mismatch: ${res.mismatches.join(", ")}`, res.valid ? "ok" : "error");
      loadIdentity();
    };
    $("#btn-snapshot-identity").onclick = async () => {
      const version = `1.0.${Date.now().toString().slice(-4)}`;
      await api("/api/identity/snapshot", { method: "POST", body: JSON.stringify({ version, note: "UI snapshot" }) });
      toast(`Created snapshot ${version}`, "ok");
      loadIdentity();
    };

    /* System */
    $("#sel-voice").onchange = async (e) => {
      await api("/api/voice/select", { method: "POST", body: JSON.stringify({ voice: e.target.value }) });
      toast(`Voice set to ${e.target.value}`);
    };
    $("#btn-test-voice").onclick = () => speakText("AVD is the system. WITNESS is the identity. Ready when you are.");
    $("#btn-extra-memory").onclick = async () => {
      const next = !(state.status?.resources?.active?.extra_memory_mode);
      await api("/api/system/extra-memory", { method: "POST", body: JSON.stringify({ enabled: next }) });
      toast(next ? "Extra Memory enabled (8K context budget)." : "Standard memory mode (4K context).");
      await refreshStatus();
      loadSystem();
    };
    $("#btn-unload-model").onclick = async () => {
      const res = await api("/api/models/unload", { method: "POST", body: "{}" });
      toast(res.released ? "LLM weights released from memory." : "No active Ollama weights to unload.");
      refreshStatus();
    };
    $("#btn-quit-witness").onclick = async () => {
      if (!confirm("Release model weights, flush SQLite WAL, and shut down WITNESS cleanly?")) return;
      try {
        await api("/api/runtime/shutdown", { method: "POST", body: "{}" });
        toast("WITNESS shut down cleanly. You can close this tab.", "ok");
      } catch (err) {
        toast(`Shutdown failed: ${err.message}`, "error");
      }
    };
    $("#btn-run-benchmark").onclick = async () => {
      $("#benchmark-output").textContent = "Running real host benchmark…";
      try {
        const res = await api("/api/benchmark", { method: "POST", body: "{}" });
        $("#benchmark-output").textContent = JSON.stringify(res, null, 2);
        toast("Benchmark complete.", "ok");
        loadSystem();
      } catch (err) {
        $("#benchmark-output").textContent = `Benchmark error: ${err.message}`;
      }
    };
    $("#btn-refresh-audit").onclick = () => loadSystem();

    /* Keyboard shortcuts */
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { stopSpeech(true); return; }
      const typing = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName || "");
      if (!typing && e.key >= "1" && e.key <= "6") {
        switchView(VIEW_ORDER[Number(e.key) - 1]);
      } else if (!typing && (e.key === "t" || e.key === "T")) {
        toggleTvMode();
      }
    });
  }

  function updateClock() {
    const d = new Date();
    $("#header-clock").textContent = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  async function init() {
    wireEvents();
    updateClock();
    setInterval(updateClock, 15000);
    const params = new URLSearchParams(window.location.search);
    const startView = params.get("view");
    if (params.get("tv") === "1") toggleTvMode();
    addMessage(
      "system",
      "WITNESS CORE v1.1.0 online (source seed witness-core-v1.md linked · offline-first, zero telemetry). DualSense Bluetooth ready — press any button to wake Web Gamepad, Options for TV Mode, or visit Game Bay → Live Input Lab."
    );
    await refreshStatus();
    if (startView && VIEW_ORDER.includes(startView)) switchView(startView);
    setupDualSense();
    requestAnimationFrame(renderAvatar);
  }

  init();
})();
