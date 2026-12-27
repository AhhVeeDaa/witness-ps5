/* WITNESS Real-Time WebGL 2.5D Depth-Parallax & Expression Shader (Zero Dependencies, Offline) */
(() => {
  "use strict";

  const VERT_SRC = `
    attribute vec2 aPos;
    varying vec2 vUv;
    void main() {
      vUv = vec2(aPos.x * 0.5 + 0.5, 0.5 - aPos.y * 0.5);
      gl_Position = vec4(aPos, 0.0, 1.0);
    }
  `;

  const FRAG_SRC = `
    precision mediump float;
    varying vec2 vUv;

    uniform sampler2D uNeutral;
    uniform sampler2D uListening;
    uniform sampler2D uThinking;
    uniform sampler2D uAmused;
    uniform sampler2D uSkeptical;
    uniform sampler2D uBlink;
    uniform sampler2D uSpeaking;
    uniform sampler2D uDepth;

    uniform vec2 uParallax;
    uniform vec2 uCanvasAspect;
    uniform float uScale;
    uniform float uTilt;
    uniform float uBreath;
    uniform float uTime;

    uniform float wListening;
    uniform float wThinking;
    uniform float wAmused;
    uniform float wSkeptical;
    uniform float wBlink;
    uniform float wSpeaking;

    uniform vec3 uAccent;
    uniform float uBrightness;
    uniform float uContrast;
    uniform float uRimStrength;

    vec2 coverContainUv(vec2 uv) {
      vec2 p = uv - 0.5;
      p *= uCanvasAspect;
      float c = cos(uTilt);
      float s = sin(uTilt);
      p = mat2(c, -s, s, c) * p;
      p /= uScale;
      p.y += uBreath;
      return p + 0.5;
    }

    vec4 sampleSafe(sampler2D tex, vec2 uv) {
      return texture2D(tex, clamp(uv, 0.002, 0.998));
    }

    void main() {
      vec2 baseUv = coverContainUv(vUv);
      vec3 bg = vec3(0.024, 0.035, 0.055);
      if (baseUv.x < 0.0 || baseUv.x > 1.0 || baseUv.y < 0.0 || baseUv.y > 1.0) {
        gl_FragColor = vec4(bg, 1.0);
        return;
      }

      float inX = smoothstep(0.0, 0.14, baseUv.x) * smoothstep(1.0, 0.86, baseUv.x);
      float inY = smoothstep(0.0, 0.06, baseUv.y) * smoothstep(1.0, 0.84, baseUv.y);
      float frameMask = inX * inY;

      // 2-step iterative parallax ray offset driven by Blender-exported anatomical depth.png
      float d0 = texture2D(uDepth, clamp(baseUv, 0.002, 0.998)).r;
      vec2 off1 = uParallax * (d0 - 0.28) * 0.032;
      float d1 = texture2D(uDepth, clamp(baseUv - off1, 0.002, 0.998)).r;
      vec2 pUv = baseUv - uParallax * (d1 - 0.28) * 0.034;

      // Identity-locked expression crossfades
      vec3 col = sampleSafe(uNeutral, pUv).rgb;
      col = mix(col, sampleSafe(uListening, pUv).rgb, wListening);
      col = mix(col, sampleSafe(uThinking, pUv).rgb, wThinking);
      col = mix(col, sampleSafe(uAmused, pUv).rgb, wAmused);
      col = mix(col, sampleSafe(uSkeptical, pUv).rgb, wSkeptical);

      // Masked lip-sync viseme & blink blending (eyes/hair stay razor-locked)
      float mouthMask = smoothstep(0.24, 0.0, length((pUv - vec2(0.502, 0.492)) * vec2(1.15, 2.1)));
      vec3 speakCol = sampleSafe(uSpeaking, pUv).rgb;
      col = mix(col, speakCol, clamp(wSpeaking * (0.35 + mouthMask * 0.65), 0.0, 1.0));

      float eyeMask = smoothstep(0.22, 0.0, length((pUv - vec2(0.502, 0.344)) * vec2(0.85, 2.2)));
      vec3 blinkCol = sampleSafe(uBlink, pUv).rgb;
      col = mix(col, blinkCol, clamp(wBlink * (0.28 + eyeMask * 0.72), 0.0, 1.0));

      // Depth-derived grazing rim light (zero milky wash over eyes)
      vec2 eps = vec2(0.008, 0.006);
      float dL = texture2D(uDepth, clamp(pUv - vec2(eps.x, 0.0), 0.002, 0.998)).r;
      float dR = texture2D(uDepth, clamp(pUv + vec2(eps.x, 0.0), 0.002, 0.998)).r;
      float dU = texture2D(uDepth, clamp(pUv - vec2(0.0, eps.y), 0.002, 0.998)).r;
      float dD = texture2D(uDepth, clamp(pUv + vec2(0.0, eps.y), 0.002, 0.998)).r;
      vec3 normal = normalize(vec3((dL - dR) * 4.4, (dU - dD) * 4.4, 1.0));
      vec3 viewDir = normalize(vec3(-uParallax * 0.25, 1.0));
      float fresnel = pow(clamp(1.0 - max(dot(normal, viewDir), 0.0), 0.0, 1.0), 2.3);
      vec3 lightDir = normalize(vec3(0.68 + uParallax.x * 0.38, -0.35, 0.55));
      float rim = fresnel * clamp(dot(normal, lightDir), 0.0, 1.0) * smoothstep(0.06, 0.30, d1) * uRimStrength;
      col += uAccent * rim * 0.44;

      col = (col - 0.5) * uContrast + 0.5;
      col *= uBrightness;

      // Fine cinema film grain to keep deep obsidian gradients velvety
      float grain = fract(sin(dot(vUv * 720.0 + uTime * 3.1, vec2(12.9898, 78.233))) * 43758.5453);
      col += (grain - 0.5) * 0.011;

      col = mix(bg, clamp(col, 0.0, 1.0), frameMask);
      float bottomFade = smoothstep(1.0, 0.78, vUv.y);
      col = mix(bg, col, 0.38 + 0.62 * bottomFade);
      gl_FragColor = vec4(col, 1.0);
    }
  `;

  function compileShader(gl, type, src) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      throw new Error(gl.getShaderInfoLog(sh) || "Shader compile failed");
    }
    return sh;
  }

  function createFallbackTexture(gl, rgba) {
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(rgba));
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    return tex;
  }

  function loadImageTexture(gl, url, unit, fallbackRgba, onLoad) {
    const tex = createFallbackTexture(gl, fallbackRgba);
    const img = new Image();
    img.onload = () => {
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      onLoad?.(url);
    };
    img.src = url;
    return tex;
  }

  window.WitnessPersonaGL = {
    create(canvas) {
      if (!canvas) return null;
      const gl = canvas.getContext("webgl", { antialias: true, alpha: false, powerPreference: "high-performance" });
      if (!gl) return null;

      let program;
      try {
        const vs = compileShader(gl, gl.VERTEX_SHADER, VERT_SRC);
        const fs = compileShader(gl, gl.FRAGMENT_SHADER, FRAG_SRC);
        program = gl.createProgram();
        gl.attachShader(program, vs);
        gl.attachShader(program, fs);
        gl.linkProgram(program);
        if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
          throw new Error(gl.getProgramInfoLog(program) || "Program link failed");
        }
      } catch {
        return null;
      }

      gl.useProgram(program);
      const quad = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, quad);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
      const aPos = gl.getAttribLocation(program, "aPos");
      gl.enableVertexAttribArray(aPos);
      gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0);

      let loaded = 0;
      const assets = [
        ["uNeutral", "/assets/avatar/neutral.jpg", 0, [10, 14, 22, 255]],
        ["uListening", "/assets/avatar/listening.jpg", 1, [10, 14, 22, 255]],
        ["uThinking", "/assets/avatar/thinking.jpg", 2, [10, 14, 22, 255]],
        ["uAmused", "/assets/avatar/amused.jpg", 3, [10, 14, 22, 255]],
        ["uSkeptical", "/assets/avatar/skeptical.jpg", 4, [10, 14, 22, 255]],
        ["uBlink", "/assets/avatar/blink.jpg", 5, [10, 14, 22, 255]],
        ["uSpeaking", "/assets/avatar/speaking_a.jpg", 6, [10, 14, 22, 255]],
        ["uDepth", "/assets/avatar/depth.png", 7, [90, 90, 90, 255]],
      ];

      const textures = assets.map(([name, url, unit, fb]) => {
        const tex = loadImageTexture(gl, url, unit, fb, () => { loaded += 1; });
        gl.uniform1i(gl.getUniformLocation(program, name), unit);
        return tex;
      });

      const uniforms = {
        parallax: gl.getUniformLocation(program, "uParallax"),
        canvasAspect: gl.getUniformLocation(program, "uCanvasAspect"),
        scale: gl.getUniformLocation(program, "uScale"),
        tilt: gl.getUniformLocation(program, "uTilt"),
        breath: gl.getUniformLocation(program, "uBreath"),
        time: gl.getUniformLocation(program, "uTime"),
        wListening: gl.getUniformLocation(program, "wListening"),
        wThinking: gl.getUniformLocation(program, "wThinking"),
        wAmused: gl.getUniformLocation(program, "wAmused"),
        wSkeptical: gl.getUniformLocation(program, "wSkeptical"),
        wBlink: gl.getUniformLocation(program, "wBlink"),
        wSpeaking: gl.getUniformLocation(program, "wSpeaking"),
        accent: gl.getUniformLocation(program, "uAccent"),
        brightness: gl.getUniformLocation(program, "uBrightness"),
        contrast: gl.getUniformLocation(program, "uContrast"),
        rimStrength: gl.getUniformLocation(program, "uRimStrength"),
      };

      const PORTRAIT_ASPECT = 864 / 1152;

      function resize() {
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        const w = Math.max(2, Math.floor(canvas.clientWidth * dpr));
        const h = Math.max(2, Math.floor(canvas.clientHeight * dpr));
        if (canvas.width !== w || canvas.height !== h) {
          canvas.width = w;
          canvas.height = h;
          gl.viewport(0, 0, w, h);
        }
        const viewAspect = w / h;
        const ax = viewAspect > PORTRAIT_ASPECT ? viewAspect / PORTRAIT_ASPECT : 1.0;
        const ay = viewAspect < PORTRAIT_ASPECT ? PORTRAIT_ASPECT / viewAspect : 1.0;
        gl.uniform2f(uniforms.canvasAspect, ax, ay);
      }

      return {
        isReady: () => loaded >= 2,
        render(p) {
          resize();
          gl.useProgram(program);
          textures.forEach((tex, i) => {
            gl.activeTexture(gl.TEXTURE0 + i);
            gl.bindTexture(gl.TEXTURE_2D, tex);
          });
          gl.uniform2f(uniforms.parallax, p.lookX, p.lookY);
          gl.uniform1f(uniforms.scale, p.scale);
          gl.uniform1f(uniforms.tilt, p.tiltRad);
          gl.uniform1f(uniforms.breath, p.breath);
          gl.uniform1f(uniforms.time, p.time);
          gl.uniform1f(uniforms.wListening, p.wListening);
          gl.uniform1f(uniforms.wThinking, p.wThinking);
          gl.uniform1f(uniforms.wAmused, p.wAmused);
          gl.uniform1f(uniforms.wSkeptical, p.wSkeptical);
          gl.uniform1f(uniforms.wBlink, p.wBlink);
          gl.uniform1f(uniforms.wSpeaking, p.wSpeaking);
          gl.uniform3f(uniforms.accent, p.rgb[0] / 255, p.rgb[1] / 255, p.rgb[2] / 255);
          gl.uniform1f(uniforms.brightness, p.brightness);
          gl.uniform1f(uniforms.contrast, p.contrast);
          gl.uniform1f(uniforms.rimStrength, p.rimStrength);
          gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        },
      };
    },
  };
})();
