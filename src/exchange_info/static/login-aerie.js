(() => {
  "use strict";

  const TERMS_STORAGE_KEY = "uniway-terms-accepted";
  const REMEMBER_EMAIL_KEY = "uniway-login-remember-email";
  const STATIC_HERO_PHASE = 0.52;

  /* ------------------------------------------------------------------------
     1. Math & Dot-Matrix Geometry Helpers
     ------------------------------------------------------------------------ */

  function clamp(value, min, max) {
    return value < min ? min : value > max ? max : value;
  }

  function smoothstep(edge0, edge1, x) {
    const t = clamp((x - edge0) / (edge1 - edge0), 0, 1);
    return t * t * (3 - 2 * t);
  }

  function smin(a, b, k) {
    const h = clamp(0.5 + (0.5 * (b - a)) / k, 0, 1);
    return b * (1 - h) + a * h - k * h * (1 - h);
  }

  function sdTaperedSegment(px, py, ax, ay, bx, by, rA, rB) {
    const pax = px - ax;
    const pay = py - ay;
    const bax = bx - ax;
    const bay = by - ay;
    const denom = bax * bax + bay * bay || 1e-6;
    const h = clamp((pax * bax + pay * bay) / denom, 0, 1);
    const dx = pax - bax * h;
    const dy = pay - bay * h;
    const radius = rA + (rB - rA) * h;
    return Math.hypot(dx, dy) - radius;
  }

  function cellHash(col, row) {
    let n = Math.imul(col, 374761393) ^ Math.imul(row, 668265263);
    n = Math.imul(n ^ (n >>> 13), 1274126177);
    return ((n ^ (n >>> 16)) >>> 0) / 4294967295;
  }

  /* ------------------------------------------------------------------------
     2. Animated Dot-Matrix Soaring Bird & Drifting Clouds Canvas Engine
     ------------------------------------------------------------------------ */

  const CLOUD_BANDS = [
    { x: 0.08, y: 0.13, w: 0.24, h: 0.042, speed: 0.011, alpha: 0.22, seed: 11 },
    { x: 0.48, y: 0.19, w: 0.28, h: 0.048, speed: 0.0085, alpha: 0.18, seed: 23 },
    { x: 0.84, y: 0.14, w: 0.22, h: 0.036, speed: 0.013, alpha: 0.2, seed: 37 },
    { x: 0.22, y: 0.77, w: 0.3, h: 0.052, speed: 0.0095, alpha: 0.19, seed: 53 },
    { x: 0.66, y: 0.85, w: 0.28, h: 0.046, speed: 0.0125, alpha: 0.24, seed: 71 },
    { x: 0.94, y: 0.72, w: 0.22, h: 0.038, speed: 0.0105, alpha: 0.16, seed: 89 },
  ];

  const WAKE_PARTICLES = Array.from({ length: 16 }, (_, index) => ({
    lane: (index % 5) - 2,
    offset: ((index * 0.6180339887) % 1),
    speed: 0.22 + (index % 4) * 0.06,
    warm: index % 5 === 0,
  }));

  class AerieBirdCanvas {
    constructor(canvas) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d", { alpha: true });
      this.width = 0;
      this.height = 0;
      this.dpr = 1;
      this.cell = 11;
      this.rafId = 0;
      this.lastTimestamp = 0;
      this.elapsed = 0;
      this.inView = true;
      this.userPaused = false;
      this.reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      this.destroyed = false;

      this.boundTick = this.tick.bind(this);
      this.boundResize = this.resize.bind(this);
      this.boundVisibility = this.updateRunningState.bind(this);

      this.motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
      this.boundMotionChange = (event) => {
        this.reducedMotion = event.matches;
        this.syncMotionToggleUI();
        this.updateRunningState();
        if (this.shouldFreeze()) this.renderFrame(STATIC_HERO_PHASE, 0);
      };

      this.setupObservers();
      this.resize();
      this.syncMotionToggleUI();
      this.updateRunningState();
      if (this.shouldFreeze()) {
        this.renderFrame(STATIC_HERO_PHASE, 0);
      }
    }

    setupObservers() {
      if (typeof ResizeObserver !== "undefined") {
        this.resizeObserver = new ResizeObserver(this.boundResize);
        this.resizeObserver.observe(this.canvas);
        const reticle = this.findReticle();
        if (reticle) this.resizeObserver.observe(reticle);
      } else {
        window.addEventListener("resize", this.boundResize);
      }

      if (typeof IntersectionObserver !== "undefined") {
        this.intersectionObserver = new IntersectionObserver(
          (entries) => {
            this.inView = entries.some((entry) => entry.isIntersecting);
            this.updateRunningState();
          },
          { threshold: 0.02 }
        );
        this.intersectionObserver.observe(this.canvas);
      }

      document.addEventListener("visibilitychange", this.boundVisibility);

      if (this.motionQuery.addEventListener) {
        this.motionQuery.addEventListener("change", this.boundMotionChange);
      } else if (this.motionQuery.addListener) {
        this.motionQuery.addListener(this.boundMotionChange);
      }

      // Observe hidden attribute on #auth-dialog or any hidden ancestor
      const hiddenHost = this.canvas.closest("#auth-dialog, [role='dialog']");
      if (hiddenHost && typeof MutationObserver !== "undefined") {
        this.mutationObserver = new MutationObserver(() => {
          this.resize();
          this.updateRunningState();
          if (this.shouldFreeze() && !this.isHidden()) {
            this.renderFrame(STATIC_HERO_PHASE, 0);
          }
        });
        this.mutationObserver.observe(hiddenHost, {
          attributes: true,
          attributeFilter: ["hidden", "class", "open"],
        });
      }
    }

    findStage() {
      return this.canvas.closest(".aerie-stage, .account-dialog-shell") || this.canvas.parentElement;
    }

    findReticle() {
      const stage = this.findStage();
      return stage ? stage.querySelector("[data-aerie-reticle], .aerie-hud-frame") : null;
    }

    isHidden() {
      if (document.hidden) return true;
      if (this.canvas.closest("[hidden]")) return true;
      return this.width < 2 || this.height < 2;
    }

    shouldFreeze() {
      return this.reducedMotion || this.userPaused;
    }

    setUserPaused(paused) {
      this.userPaused = Boolean(paused);
      this.syncMotionToggleUI();
      this.updateRunningState();
      if (this.shouldFreeze()) {
        this.renderFrame(STATIC_HERO_PHASE, this.elapsed);
      }
    }

    toggleUserPaused() {
      this.setUserPaused(!this.userPaused);
    }

    syncMotionToggleUI() {
      const stage = this.findStage();
      if (!stage) return;
      const toggle = stage.querySelector("[data-aerie-motion-toggle]");
      if (!toggle) return;
      const paused = this.shouldFreeze();
      const label = paused ? "播放背景動畫" : "暫停背景動畫";
      toggle.setAttribute("aria-label", label);
      const text = toggle.querySelector("span");
      if (text) text.textContent = paused ? "播放動畫" : "暫停動畫";
      const pauseIcon = toggle.querySelector(".aerie-motion-icon-pause");
      const playIcon = toggle.querySelector(".aerie-motion-icon-play");
      if (pauseIcon) pauseIcon.toggleAttribute("hidden", paused);
      if (playIcon) playIcon.toggleAttribute("hidden", !paused);
    }

    resize() {
      const rect = this.canvas.getBoundingClientRect();
      const width = Math.max(0, Math.round(rect.width));
      const height = Math.max(0, Math.round(rect.height));
      if (width < 2 || height < 2) {
        this.width = 0;
        this.height = 0;
        return;
      }

      this.dpr = Math.min(window.devicePixelRatio || 1, 2);
      this.width = width;
      this.height = height;
      this.canvas.width = Math.round(width * this.dpr);
      this.canvas.height = Math.round(height * this.dpr);

      if (width < 640) {
        this.cell = 7;
      } else if (width < 1080) {
        this.cell = 9;
      } else {
        this.cell = 11;
      }

      if (this.shouldFreeze()) {
        this.renderFrame(STATIC_HERO_PHASE, this.elapsed);
      }
    }

    updateRunningState() {
      if (this.destroyed) return;
      const shouldRun = !this.shouldFreeze() && this.inView && !this.isHidden();
      if (shouldRun && !this.rafId) {
        this.lastTimestamp = 0;
        this.rafId = window.requestAnimationFrame(this.boundTick);
      } else if (!shouldRun && this.rafId) {
        window.cancelAnimationFrame(this.rafId);
        this.rafId = 0;
      }
    }

    tick(timestamp) {
      this.rafId = 0;
      if (this.destroyed || this.shouldFreeze() || !this.inView || this.isHidden()) {
        return;
      }
      if (!this.lastTimestamp) this.lastTimestamp = timestamp;
      const dt = Math.min((timestamp - this.lastTimestamp) / 1000, 0.05);
      this.lastTimestamp = timestamp;
      this.elapsed += dt;

      // Graceful ~3.3s soaring wingbeat cycle
      const wingPhase = STATIC_HERO_PHASE + this.elapsed * 1.9;
      this.renderFrame(wingPhase, this.elapsed);
      this.rafId = window.requestAnimationFrame(this.boundTick);
    }

    computeBirdLayout() {
      const canvasRect = this.canvas.getBoundingClientRect();
      const reticle = this.findReticle();

      if (reticle) {
        const reticleRect = reticle.getBoundingClientRect();
        if (reticleRect.width > 60 && reticleRect.height > 40) {
          const cx = reticleRect.left - canvasRect.left + reticleRect.width * 0.5;
          const cy = reticleRect.top - canvasRect.top + reticleRect.height * 0.51;
          const scale = Math.min(reticleRect.width * 0.42, reticleRect.height * 0.52);
          return { cx, cy, scale, isCompact: reticleRect.height < 140 };
        }
      }

      const isFullStage = this.canvas.dataset.aerieLayout === "full-stage";
      const isDesktop = this.width >= 900;
      if (isFullStage && isDesktop) {
        return {
          cx: this.width * 0.32,
          cy: this.height * 0.48,
          scale: clamp(Math.min(this.width * 0.16, this.height * 0.25), 110, 210),
          isCompact: false,
        };
      }

      if (!isDesktop) {
        // Compact mobile top cobalt header strip
        const headerHeight = Math.min(this.height * 0.24, 165);
        return {
          cx: this.width * 0.56,
          cy: headerHeight * 0.5,
          scale: clamp(headerHeight * 0.42, 46, 74),
          isCompact: true,
        };
      }

      return {
        cx: this.width * 0.5,
        cy: this.height * 0.48,
        scale: clamp(Math.min(this.width, this.height) * 0.34, 96, 185),
        isCompact: false,
      };
    }

    /**
     * Evaluate signed density & anatomical zone for soaring dove/swift facing right.
     * Coordinates (u, v) are normalized bird space: u right (+), v down (+).
     */
    sampleBird(u, v, wingPhase) {
      const flap = Math.sin(wingPhase);
      const midLag = Math.sin(wingPhase - 0.58);
      const tipLag = Math.sin(wingPhase - 1.12);

      // Slight aerodynamic pitch upward (~8 degrees)
      const cosA = 0.9903;
      const sinA = 0.1392;
      const x = u * cosA - v * sinA;
      const y = u * sinA + v * cosA;

      // 1. Torso & sculpted chest
      const dTorsoMain = sdTaperedSegment(x, y, 0.34, 0.01, -0.18, 0.17, 0.145, 0.088);
      const dChest = sdTaperedSegment(x, y, 0.12, 0.11, 0.42, -0.02, 0.135, 0.085);
      const dNeck = sdTaperedSegment(x, y, 0.36, -0.03, 0.58, -0.15, 0.092, 0.086);
      const dBeak = sdTaperedSegment(x, y, 0.64, -0.16, 0.87, -0.10, 0.044, 0.008);

      let dBody = smin(dTorsoMain, dChest, 0.07);
      dBody = smin(dBody, dNeck, 0.055);
      dBody = smin(dBody, dBeak, 0.024);

      // 2. Forked swift/dove tail sweeping left-downward
      const dTailRoot = sdTaperedSegment(x, y, -0.16, 0.16, -0.47, 0.27, 0.092, 0.046);
      const dTailUpper = sdTaperedSegment(x, y, -0.42, 0.24, -0.84, 0.19, 0.046, 0.013);
      const dTailLower = sdTaperedSegment(x, y, -0.40, 0.28, -0.89, 0.43, 0.05, 0.013);
      let dTail = smin(dTailRoot, dTailUpper, 0.035);
      dTail = smin(dTail, dTailLower, 0.035);

      // 3. Lower under-wing contour (frames telemetry anchor 03 smoothly)
      const dLowerCurve = sdTaperedSegment(
        x,
        y,
        0.04,
        0.13,
        -0.27,
        0.34 + flap * 0.055,
        0.105,
        0.032
      );

      // 4. Primary Near Wing — sweeping dramatically high & left-upward
      const w1x = -0.16 + flap * 0.04;
      const w1y = -0.33 - flap * 0.115;
      const w2x = -0.58 + midLag * 0.065;
      const w2y = -0.60 - midLag * 0.175;

      const dWingLead = sdTaperedSegment(x, y, 0.08, -0.02, w1x, w1y, 0.155, 0.132);
      const dWingOuter = sdTaperedSegment(x, y, w1x, w1y, w2x, w2y, 0.132, 0.064);
      const dWingCovert = sdTaperedSegment(
        x,
        y,
        -0.06,
        0.04,
        -0.40 + midLag * 0.045,
        -0.29 - midLag * 0.11,
        0.125,
        0.072
      );

      let dPrimaryWing = smin(dWingLead, dWingOuter, 0.06);
      dPrimaryWing = smin(dPrimaryWing, dWingCovert, 0.075);

      // 5 Splayed primary wingtip feathers (remiges)
      let dFeathers = 999;
      for (let i = 0; i < 5; i += 1) {
        const frac = i / 4;
        const baseX = w1x * (0.35 + frac * 0.25) + w2x * (0.65 - frac * 0.25);
        const baseY = w1y * (0.35 + frac * 0.25) + w2y * (0.65 - frac * 0.25) + frac * 0.16;
        const tipX = baseX - (0.32 - frac * 0.04) + tipLag * (0.05 - frac * 0.01);
        const tipY = baseY - (0.19 - frac * 0.14) - tipLag * (0.08 - frac * 0.015);
        const dFeather = sdTaperedSegment(x, y, baseX, baseY, tipX, tipY, 0.036, 0.009);
        dFeathers = Math.min(dFeathers, dFeather);
      }
      dPrimaryWing = smin(dPrimaryWing, dFeathers, 0.028);

      // 5. Far / Secondary Wing — ascending upward-center for perspective depth
      const f1x = 0.34 - flap * 0.035;
      const f1y = -0.37 - flap * 0.105;
      const f2x = 0.14 - midLag * 0.055;
      const f2y = -0.71 - midLag * 0.155;

      const dFarLead = sdTaperedSegment(x, y, 0.22, -0.06, f1x, f1y, 0.11, 0.084);
      const dFarTip = sdTaperedSegment(x, y, f1x, f1y, f2x, f2y, 0.084, 0.024);
      const dFarFeather1 = sdTaperedSegment(x, y, f2x + 0.03, f2y + 0.08, f2x - 0.16, f2y - 0.08 - tipLag * 0.04, 0.028, 0.008);
      const dFarFeather2 = sdTaperedSegment(x, y, f2x + 0.07, f2y + 0.16, f2x - 0.13, f2y + 0.04 - tipLag * 0.03, 0.026, 0.008);
      let dFarWing = smin(dFarLead, dFarTip, 0.045);
      dFarWing = smin(dFarWing, Math.min(dFarFeather1, dFarFeather2), 0.022);

      // Combine near silhouette
      let dNear = smin(dBody, dTail, 0.06);
      dNear = smin(dNear, dLowerCurve, 0.05);
      dNear = smin(dNear, dPrimaryWing, 0.055);

      const isFarDominant = dFarWing < dNear - 0.015;
      const dist = Math.min(dNear, dFarWing);

      // Crisp eye cutout so the bird's head reads instantly
      const eyeDist = Math.hypot(x - 0.585, y - -0.175);
      if (eyeDist < 0.033) {
        return { density: 0, isFar: false, isSunlitEdge: false };
      }

      // Convert signed distance into smooth density [0..1]
      const density = smoothstep(0.085, -0.085, dist);
      const isSunlitEdge = (dPrimaryWing < 0.055 && dPrimaryWing > -0.075) || (dFarWing < 0.045 && dFarWing > -0.055) || (dBeak < 0.035);
      return {
        density: isFarDominant ? density * 0.82 : density,
        isFar: isFarDominant,
        isSunlitEdge,
      };
    }

    drawGlyph(ctx, px, py, size, density, hash, shimmer, warmAccent) {
      const half = size * 0.5;
      const cx = px + half;
      const cy = py + half;

      if (warmAccent) {
        const warmColor = hash > 0.5 ? "#FDA4AF" : "#FDBA74";
        if (density > 0.58) {
          const inset = size * 0.14;
          ctx.fillStyle = warmColor;
          ctx.globalAlpha = clamp(0.74 + shimmer * 0.22, 0.55, 0.96);
          ctx.fillRect(px + inset, py + inset, size - inset * 2, size - inset * 2);
        } else {
          const inset = size * 0.2;
          ctx.strokeStyle = warmColor;
          ctx.lineWidth = 1.3;
          ctx.globalAlpha = clamp(0.68 + shimmer * 0.24, 0.48, 0.92);
          ctx.strokeRect(px + inset + 0.5, py + inset + 0.5, size - inset * 2 - 1, size - inset * 2 - 1);
        }
        return;
      }

      // High density core: crisp solid white squares (with subtle inner pixel texture)
      if (density > 0.72) {
        const inset = size * (hash < 0.14 ? 0.2 : 0.12);
        ctx.fillStyle = "#FFFFFF";
        ctx.globalAlpha = clamp(0.86 + density * 0.14 - shimmer * 0.06, 0.78, 1);
        ctx.fillRect(px + inset, py + inset, size - inset * 2, size - inset * 2);
        return;
      }

      // Mid density feather zone: crisp hollow square frames & medium squares
      if (density > 0.45) {
        if (hash < 0.58) {
          const inset = size * 0.17;
          ctx.strokeStyle = "#FFFFFF";
          ctx.lineWidth = 1.25;
          ctx.globalAlpha = clamp(0.58 + density * 0.34 + shimmer * 0.08, 0.45, 0.92);
          ctx.strokeRect(px + inset + 0.5, py + inset + 0.5, size - inset * 2 - 1, size - inset * 2 - 1);
        } else {
          const inset = size * 0.24;
          ctx.fillStyle = "#FFFFFF";
          ctx.globalAlpha = clamp(0.62 + density * 0.3, 0.5, 0.9);
          ctx.fillRect(px + inset, py + inset, size - inset * 2, size - inset * 2);
        }
        return;
      }

      // Soft outer plumage: crisp circles & micro blueprint crosses
      if (density > 0.24) {
        ctx.globalAlpha = clamp(0.32 + density * 0.65 + shimmer * 0.1, 0.22, 0.74);
        if (hash > 0.78) {
          const arm = Math.max(2, size * 0.26);
          ctx.strokeStyle = "#FFFFFF";
          ctx.lineWidth = 1.1;
          ctx.beginPath();
          ctx.moveTo(cx - arm, cy);
          ctx.lineTo(cx + arm, cy);
          ctx.moveTo(cx, cy - arm);
          ctx.lineTo(cx, cy + arm);
          ctx.stroke();
        } else {
          ctx.fillStyle = "#FFFFFF";
          ctx.beginPath();
          ctx.arc(cx, cy, Math.max(1.4, size * 0.22), 0, Math.PI * 2);
          ctx.fill();
        }
        return;
      }

      // Trailing fine pin-dot edge
      if (density > 0.13) {
        ctx.fillStyle = "#FFFFFF";
        ctx.globalAlpha = clamp((density - 0.1) * 2.4, 0.12, 0.34);
        ctx.beginPath();
        ctx.arc(cx, cy, Math.max(1.1, size * 0.13), 0, Math.PI * 2);
        ctx.fill();
      }
    }

    drawDriftingClouds(ctx, elapsed, cell) {
      const cols = Math.ceil(this.width / cell);
      const rows = Math.ceil(this.height / cell);

      for (let i = 0; i < CLOUD_BANDS.length; i += 1) {
        const band = CLOUD_BANDS[i];
        // Drift smoothly right-to-left seamlessly across full viewport (behind frosted card too)
        const span = 1.38;
        const rawX = (band.x - elapsed * band.speed) % span;
        const normX = rawX < -0.22 ? rawX + span : rawX;
        const centerX = normX * this.width;
        const centerY = band.y * this.height;
        const halfW = band.w * this.width * 0.5;
        const halfH = Math.max(cell * 1.4, band.h * this.height * 0.5);

        const colStart = Math.max(0, Math.floor((centerX - halfW) / cell));
        const colEnd = Math.min(cols - 1, Math.ceil((centerX + halfW) / cell));
        const rowStart = Math.max(0, Math.floor((centerY - halfH) / cell));
        const rowEnd = Math.min(rows - 1, Math.ceil((centerY + halfH) / cell));

        for (let row = rowStart; row <= rowEnd; row += 1) {
          const py = row * cell;
          const dy = (py + cell * 0.5 - centerY) / halfH;
          if (Math.abs(dy) > 1.05) continue;

          for (let col = colStart; col <= colEnd; col += 1) {
            const px = col * cell;
            const dx = (px + cell * 0.5 - centerX) / halfW;

            // Multi-lobe stylized horizontal wisp profile
            const lobe =
              Math.exp(-(dx * dx * 2.1 + dy * dy * 2.4)) +
              0.7 * Math.exp(-((dx - 0.38) * (dx - 0.38) * 3.8 + (dy + 0.12) * (dy + 0.12) * 3.0)) +
              0.65 * Math.exp(-((dx + 0.42) * (dx + 0.42) * 3.6 + (dy - 0.1) * (dy - 0.1) * 3.2));

            if (lobe < 0.28) continue;

            const h = cellHash(col + band.seed, row * 3 + band.seed);
            const alpha = clamp((lobe - 0.24) * band.alpha, 0.04, band.alpha);
            ctx.globalAlpha = alpha;

            if (lobe > 0.85 && h > 0.42) {
              const inset = cell * 0.2;
              ctx.fillStyle = "#FFFFFF";
              ctx.fillRect(px + inset, py + inset, cell - inset * 2, cell - inset * 2);
            } else if (lobe > 0.55 && h < 0.55) {
              const inset = cell * 0.22;
              ctx.strokeStyle = "#FFFFFF";
              ctx.lineWidth = 1;
              ctx.strokeRect(px + inset + 0.5, py + inset + 0.5, cell - inset * 2 - 1, cell - inset * 2 - 1);
            } else {
              ctx.fillStyle = "#FFFFFF";
              ctx.beginPath();
              ctx.arc(px + cell * 0.5, py + cell * 0.5, Math.max(1.1, cell * 0.16), 0, Math.PI * 2);
              ctx.fill();
            }
          }
        }
      }
    }

    drawSlipstream(ctx, cx, cy, scale, elapsed, cell) {
      for (let i = 0; i < WAKE_PARTICLES.length; i += 1) {
        const p = WAKE_PARTICLES[i];
        const progress = (p.offset + elapsed * p.speed) % 1;
        const worldX = cx - scale * (0.45 + progress * 0.95);
        const worldY =
          cy +
          scale * (p.lane * 0.18 + Math.sin(progress * Math.PI * 2 + i) * 0.05);

        const col = Math.floor(worldX / cell);
        const row = Math.floor(worldY / cell);
        const px = col * cell;
        const py = row * cell;
        const fade = Math.sin(progress * Math.PI);

        if (fade < 0.08) continue;
        ctx.globalAlpha = fade * (p.warm ? 0.65 : 0.36);
        ctx.fillStyle = p.warm ? (i % 2 === 0 ? "#FDA4AF" : "#FDBA74") : "#FFFFFF";
        const r = Math.max(1.2, cell * (p.warm ? 0.2 : 0.16));
        ctx.fillRect(px + (cell - r * 2) * 0.5, py + (cell - r * 2) * 0.5, r * 2, r * 2);
      }
    }

    renderFrame(wingPhase, elapsed) {
      if (!this.ctx || this.width < 2 || this.height < 2) return;
      const ctx = this.ctx;
      const cell = this.cell;

      ctx.save();
      ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
      ctx.clearRect(0, 0, this.width, this.height);

      // 1. Drifting horizontal dot-matrix sky clouds (full width, flowing behind frosted right card)
      this.drawDriftingClouds(ctx, elapsed, cell);

      // 2. Soaring bird centered precisely inside the HUD reticle / hero zone
      const layout = this.computeBirdLayout();
      const bobY = this.shouldFreeze() ? 0 : Math.sin(wingPhase * 0.5) * (layout.isCompact ? 2.5 : 6.5);
      const cx = layout.cx;
      const cy = layout.cy + bobY;
      const scale = layout.scale;

      // Subtle trailing slipstream wake sparks
      if (!layout.isCompact) {
        this.drawSlipstream(ctx, cx, cy, scale, elapsed, cell);
      }

      const minCol = Math.max(0, Math.floor((cx - scale * 1.18) / cell));
      const maxCol = Math.min(Math.ceil(this.width / cell), Math.ceil((cx + scale * 1.05) / cell));
      const minRow = Math.max(0, Math.floor((cy - scale * 1.1) / cell));
      const maxRow = Math.min(Math.ceil(this.height / cell), Math.ceil((cy + scale * 0.72) / cell));

      for (let row = minRow; row <= maxRow; row += 1) {
        const py = row * cell;
        const v = (py + cell * 0.5 - cy) / scale;
        for (let col = minCol; col <= maxCol; col += 1) {
          const px = col * cell;
          const u = (px + cell * 0.5 - cx) / scale;

          const sample = this.sampleBird(u, v, wingPhase);
          if (sample.density <= 0.13) continue;

          const hash = cellHash(col, row);
          const shimmer = 0.5 + 0.5 * Math.sin(elapsed * 2.2 + col * 0.45 - row * 0.35 + hash * 6.28);

          // Occasional warm coral (#FDA4AF) / amber (#FDBA74) accent pixels on sunlit wing edges
          const warmWave = Math.sin(elapsed * 0.9 + col * 0.25 + row * 0.2);
          const warmAccent =
            (sample.isSunlitEdge && hash > 0.875 && sample.density > 0.34) ||
            (sample.density > 0.42 && sample.density < 0.74 && hash > 0.945 && warmWave > 0.15);

          this.drawGlyph(ctx, px, py, cell, sample.density, hash, shimmer, warmAccent);
        }
      }

      ctx.restore();
    }

    destroy() {
      this.destroyed = true;
      if (this.rafId) {
        window.cancelAnimationFrame(this.rafId);
        this.rafId = 0;
      }
      this.resizeObserver?.disconnect();
      this.intersectionObserver?.disconnect();
      this.mutationObserver?.disconnect();
      document.removeEventListener("visibilitychange", this.boundVisibility);
      window.removeEventListener("resize", this.boundResize);
      if (this.motionQuery?.removeEventListener) {
        this.motionQuery.removeEventListener("change", this.boundMotionChange);
      }
    }
  }

  const canvasInstances = new WeakMap();

  function mountBirdCanvases(root = document) {
    const canvases = root.querySelectorAll("canvas.aerie-bird-canvas");
    canvases.forEach((canvas) => {
      if (canvasInstances.has(canvas)) return;
      canvasInstances.set(canvas, new AerieBirdCanvas(canvas));
    });
  }

  /* ------------------------------------------------------------------------
     3. Shared Delegated Controls (Password Eye Toggle + Motion Toggle)
        Safe in BOTH standalone login.html and #auth-dialog.aerie-auth-dialog
     ------------------------------------------------------------------------ */

  let sharedListenersBound = false;

  function resolvePasswordInput(button) {
    const controlsId = button.getAttribute("aria-controls") || button.dataset.pwTarget;
    if (controlsId) {
      const byId = document.getElementById(controlsId);
      if (byId) return byId;
    }
    const wrap = button.closest(".aerie-input-wrap, label, .aerie-field");
    return wrap ? wrap.querySelector('input[type="password"], input[data-aerie-password], input[name="password"]') : null;
  }

  function bindSharedControls() {
    if (sharedListenersBound) return;
    sharedListenersBound = true;

    document.addEventListener("click", (event) => {
      const pwButton = event.target.closest(".aerie-pw-toggle");
      if (pwButton) {
        const input = resolvePasswordInput(pwButton);
        if (!input) return;
        input.dataset.aeriePassword = "true";
        const willShow = input.type === "password";
        const start = input.selectionStart;
        const end = input.selectionEnd;
        input.type = willShow ? "text" : "password";
        pwButton.setAttribute("aria-pressed", String(willShow));
        pwButton.setAttribute("aria-label", willShow ? "隱藏密碼" : "顯示密碼");
        if (document.activeElement === input && start !== null && end !== null) {
          try {
            input.setSelectionRange(start, end);
          } catch (_) {
            // Selection restoration is optional on browsers that disallow it during type swap.
          }
        }
        return;
      }

      const motionButton = event.target.closest("[data-aerie-motion-toggle]");
      if (motionButton) {
        const stage = motionButton.closest(".aerie-stage, .account-dialog-shell") || document;
        const canvas = stage.querySelector("canvas.aerie-bird-canvas");
        const controller = canvas ? canvasInstances.get(canvas) : null;
        if (controller) controller.toggleUserPaused();
      }
    });
  }

  /* ------------------------------------------------------------------------
     4. Modern Web Guidance Post-Interaction Validation & ARIA Live Sync
        Scoped strictly to .aerie-login-page and #auth-dialog.aerie-auth-dialog
     ------------------------------------------------------------------------ */

  const validationRoots = new WeakSet();

  function getOrCreateAnnouncer() {
    let announcer = document.getElementById("aerie-live-announcer");
    if (!announcer) {
      announcer = document.createElement("div");
      announcer.id = "aerie-live-announcer";
      announcer.setAttribute("aria-live", "polite");
      announcer.className = "visually-hidden";
      document.body.appendChild(announcer);
    }
    return announcer;
  }

  function spokenText(node) {
    const copy = node.cloneNode(true);
    copy.querySelectorAll('[aria-hidden="true"]').forEach((el) => el.remove());
    copy.querySelectorAll('[role="img"][aria-label]').forEach((el) => {
      el.replaceWith(`${el.getAttribute("aria-label")}：`);
    });
    return (copy.textContent || "").replace(/\s+/g, " ").trim();
  }

  function linkErrorDescription(input, shown) {
    const errorId = input.dataset.error;
    if (!errorId) return;
    const ids = (input.getAttribute("aria-describedby") || "")
      .split(/\s+/)
      .filter((id) => id && id !== errorId);
    if (shown) ids.push(errorId);
    if (ids.length) {
      input.setAttribute("aria-describedby", ids.join(" "));
    } else {
      input.removeAttribute("aria-describedby");
    }
  }

  function initAerieValidation(root) {
    if (!root || validationRoots.has(root)) return;
    validationRoots.add(root);

    const supportsUserInvalid = typeof CSS !== "undefined" && CSS.supports && CSS.supports("selector(:user-invalid)");
    const dirtyMap = new WeakMap();
    const flagged = new WeakSet();
    const announced = new WeakSet();
    const announcer = getOrCreateAnnouncer();
    let announceTimer = 0;
    let announcedField = null;

    const announceError = (input) => {
      const errorEl = input.dataset.error ? document.getElementById(input.dataset.error) : null;
      if (!errorEl) return;
      const labelText = input.labels?.[0] ? `${spokenText(input.labels[0])}：` : "";
      window.clearTimeout(announceTimer);
      announcer.textContent = "";
      announcedField = input;
      announceTimer = window.setTimeout(() => {
        announcer.textContent = labelText + spokenText(errorEl);
      }, 500);
    };

    const isFieldInvalid = (input) => {
      if (supportsUserInvalid) {
        try {
          if (input.matches(":user-invalid")) return true;
        } catch (_) {
          // Fall through to tracked interaction check.
        }
      }
      const state = dirtyMap.get(input);
      return Boolean(state && state.hasBlurred && state.hasInteracted && !input.validity.valid);
    };

    const syncField = (input, shouldAnnounce = false) => {
      if (!input || !input.matches?.("input, select, textarea")) return;
      if (input.type === "hidden" || input.type === "checkbox" || input.type === "radio") return;

      const invalid = isFieldInvalid(input);
      const fieldWrapper = input.closest(".aerie-field");
      const state = dirtyMap.get(input);
      const userValid = Boolean(!invalid && input.value.trim() && input.validity.valid && (state?.hasBlurred || supportsUserInvalid));

      input.classList.toggle("aerie-user-invalid", invalid);
      input.classList.toggle("aerie-user-valid", userValid && !supportsUserInvalid);
      if (fieldWrapper) fieldWrapper.classList.toggle("is-invalid", invalid);

      if (invalid) {
        if (shouldAnnounce && !announced.has(input)) {
          announceError(input);
          announced.add(input);
        }
        input.setAttribute("aria-invalid", "true");
        linkErrorDescription(input, true);
        flagged.add(input);
      } else if (flagged.has(input) || input.getAttribute("aria-invalid") !== "true") {
        input.setAttribute("aria-invalid", "false");
        linkErrorDescription(input, false);
        flagged.delete(input);
        announced.delete(input);
        if (announcedField === input) {
          window.clearTimeout(announceTimer);
          announcer.textContent = "";
        }
      }
    };

    root.querySelectorAll("input, select, textarea").forEach((el) => {
      if (el.type !== "hidden" && !el.hasAttribute("aria-invalid")) {
        el.setAttribute("aria-invalid", "false");
      }
    });

    root.addEventListener(
      "blur",
      (event) => {
        const input = event.target;
        if (!input?.matches?.("input, select, textarea")) return;
        const state = dirtyMap.get(input) || { hasInteracted: false, hasBlurred: false };
        state.hasBlurred = true;
        dirtyMap.set(input, state);
        syncField(input, true);
      },
      true
    );

    root.addEventListener("input", (event) => {
      const input = event.target;
      if (!input?.matches?.("input, select, textarea")) return;
      const state = dirtyMap.get(input) || { hasInteracted: false, hasBlurred: false };
      state.hasInteracted = true;
      dirtyMap.set(input, state);
      if (state.hasBlurred || input.getAttribute("aria-invalid") === "true") {
        syncField(input, false);
      }
    });

    root.addEventListener(
      "invalid",
      (event) => {
        const input = event.target;
        if (!input?.matches?.("input, select, textarea")) return;
        dirtyMap.set(input, { hasInteracted: true, hasBlurred: true });
        announced.add(input);
        syncField(input, false);
      },
      true
    );

    root.addEventListener(
      "reset",
      (event) => {
        const form = event.target;
        window.setTimeout(() => {
          Array.from(form.elements || []).forEach((control) => {
            dirtyMap.delete(control);
            flagged.delete(control);
            announced.delete(control);
            control.classList.remove("aerie-user-invalid", "aerie-user-valid");
            const field = control.closest?.(".aerie-field");
            if (field) field.classList.remove("is-invalid");
            if (control.matches?.("input, select, textarea")) {
              control.setAttribute("aria-invalid", "false");
              linkErrorDescription(control, false);
            }
          });
        }, 0);
      },
      true
    );
  }

  /* ------------------------------------------------------------------------
     5. Standalone /login Page Controller (Strictly guarded by #aerie-login-root)
     ------------------------------------------------------------------------ */

  function resolveSafeNextUrl() {
    const params = new URLSearchParams(window.location.search);
    const raw = (params.get("next") || "").trim();
    if (!raw) return "/";
    // Only permit relative same-origin paths (block protocol-relative //, backslashes, control chars, or /login loop)
    if (!raw.startsWith("/") || raw.startsWith("//") || /[\\\r\n\t]/.test(raw)) {
      return "/";
    }
    if (raw === "/login" || raw.startsWith("/login?") || raw.startsWith("/login#")) {
      return "/";
    }
    return raw;
  }

  async function fetchApiJson(url, options = {}) {
    const response = await fetch(url, {
      credentials: "same-origin",
      ...options,
    });
    if (response.status === 204) return null;
    const contentType = response.headers.get("content-type") || "";
    let data = null;
    if (contentType.includes("application/json")) {
      try {
        data = await response.json();
      } catch (_) {
        data = null;
      }
    }
    if (!response.ok) {
      const detail =
        (data && typeof data.detail === "string" && data.detail) ||
        (Array.isArray(data?.detail) && data.detail[0]?.msg) ||
        `請求失敗（HTTP ${response.status}）`;
      const error = new Error(detail);
      error.status = response.status;
      throw error;
    }
    return data;
  }

  function initStandaloneLoginPage() {
    const root = document.getElementById("aerie-login-root");
    if (!root) return;

    const nextUrl = resolveSafeNextUrl();
    const params = new URLSearchParams(window.location.search);

    const switchPrompt = document.getElementById("aerie-switch-prompt");
    const modeToggle = document.getElementById("aerie-mode-toggle");
    const cardHeading = document.getElementById("aerie-card-heading");
    const cardSubtitle = document.getElementById("aerie-card-subtitle");

    const termsConsent = document.getElementById("login-terms-consent");
    const termsHint = document.getElementById("login-terms-hint");
    const oauthList = document.getElementById("login-oauth-list");
    const authDivider = document.getElementById("aerie-auth-divider");

    const loginForm = document.getElementById("aerie-login-form");
    const loginEmail = document.getElementById("aerie-login-email");
    const loginStatus = document.getElementById("aerie-login-status");
    const loginSubmit = document.getElementById("aerie-login-submit");
    const rememberCheck = document.getElementById("aerie-remember-me");

    const registerForm = document.getElementById("aerie-register-form");
    const regName = document.getElementById("aerie-reg-name");
    const regEmail = document.getElementById("aerie-reg-email");
    const regStatus = document.getElementById("aerie-register-status");
    const regSubmit = document.getElementById("aerie-register-submit");
    const sendCodeBtn = document.getElementById("aerie-send-code-btn");
    const otpRow = document.getElementById("aerie-otp-row");
    const otpInput = document.getElementById("aerie-otp-code");
    const confirmCodeBtn = document.getElementById("aerie-confirm-code-btn");
    const verifyTokenInput = document.getElementById("aerie-verification-token");
    const verifyStatus = document.getElementById("aerie-verify-status");

    const sessionBanner = document.getElementById("aerie-session-banner");
    const sessionText = document.getElementById("aerie-session-text");
    const sessionContinue = document.getElementById("aerie-session-continue");
    const sessionLogout = document.getElementById("aerie-session-logout");

    let currentMode = "login";
    let emailEnabled = true;
    let verifiedEmailAddress = "";
    let emailVerificationToken = "";

    function setFormStatus(el, message, tone = "") {
      if (!el) return;
      el.textContent = message || "";
      el.classList.toggle("is-error", tone === "error");
      el.classList.toggle("is-success", tone === "success");
    }

    function setVerifyStatus(message, tone = "") {
      if (!verifyStatus) return;
      verifyStatus.textContent = message || "";
      verifyStatus.classList.toggle("is-error", tone === "error");
      verifyStatus.classList.toggle("is-success", tone === "success");
    }

    function rememberAcceptedTerms(version) {
      if (!version) return;
      try {
        window.localStorage.setItem(TERMS_STORAGE_KEY, version);
      } catch (_) {
        // Private browsing fallback
      }
    }

    function syncTermsFromStorage(remind = false) {
      if (!termsConsent) return;
      const version = termsConsent.dataset.termsVersion || "";
      let saved = null;
      try {
        saved = window.localStorage.getItem(TERMS_STORAGE_KEY);
      } catch (_) {
        saved = null;
      }
      termsConsent.checked = Boolean(saved && version && saved === version);
      if (termsHint) {
        termsHint.hidden = !(remind && !termsConsent.checked);
      }
    }

    function requireTermsChecked() {
      if (!termsConsent) return true;
      if (termsConsent.checked) {
        if (termsHint) termsHint.hidden = true;
        rememberAcceptedTerms(termsConsent.dataset.termsVersion || "");
        return true;
      }
      if (termsHint) termsHint.hidden = false;
      termsConsent.focus();
      return false;
    }

    function resetVerification(clearInput = false) {
      verifiedEmailAddress = "";
      emailVerificationToken = "";
      if (verifyTokenInput) verifyTokenInput.value = "";
      if (otpInput && clearInput) otpInput.value = "";
      if (otpRow) otpRow.hidden = true;
      setVerifyStatus("需先完成 6 位數信箱驗證");
    }

    function setMode(mode, { focusInput = false } = {}) {
      currentMode = mode === "register" ? "register" : "login";
      const isRegister = currentMode === "register";

      if (cardHeading) cardHeading.textContent = isRegister ? "建立帳號" : "歡迎回來";
      if (cardSubtitle) {
        cardSubtitle.textContent = isRegister
          ? "建立帳號以同步選校清單與交換申請進度。"
          : "登入以同步你的選校清單與申請進度。";
      }
      if (switchPrompt) switchPrompt.textContent = isRegister ? "已有帳號？" : "初次使用？";
      if (modeToggle) {
        modeToggle.textContent = isRegister ? "登入" : "建立帳號";
        modeToggle.dataset.aerieTargetMode = isRegister ? "login" : "register";
      }
      document.title = isRegister
        ? "建立帳號｜UniWay 交換學生申請平台"
        : "登入｜UniWay 交換學生申請平台";

      if (loginForm) loginForm.hidden = !emailEnabled || isRegister;
      if (registerForm) registerForm.hidden = !emailEnabled || !isRegister;
      setFormStatus(loginStatus, "");
      setFormStatus(regStatus, "");

      if (focusInput && emailEnabled) {
        const target = isRegister ? regName : loginEmail;
        if (target) target.focus();
      }
    }

    function bindInvalidFocus(form) {
      if (!form) return;
      let focusScheduled = false;
      form.addEventListener(
        "invalid",
        (event) => {
          event.preventDefault();
          if (!focusScheduled) {
            focusScheduled = true;
            const firstInvalid = form.querySelector(":invalid");
            if (firstInvalid && typeof firstInvalid.focus === "function") {
              firstInvalid.focus();
            }
            window.setTimeout(() => {
              focusScheduled = false;
            }, 0);
          }
        },
        true
      );
    }

    bindInvalidFocus(loginForm);
    bindInvalidFocus(registerForm);

    // Restore remembered email if user previously opted in
    try {
      const rememberedEmail = window.localStorage.getItem(REMEMBER_EMAIL_KEY);
      if (rememberedEmail && loginEmail && !loginEmail.value) {
        loginEmail.value = rememberedEmail;
      }
    } catch (_) {
      // Ignore storage access errors
    }

    // Mode toggle pill button
    modeToggle?.addEventListener("click", () => {
      const nextMode = modeToggle.dataset.aerieTargetMode || (currentMode === "login" ? "register" : "login");
      setMode(nextMode, { focusInput: true });
    });

    // Terms consent change clears hint
    termsConsent?.addEventListener("change", () => {
      if (termsConsent.checked) {
        if (termsHint) termsHint.hidden = true;
        rememberAcceptedTerms(termsConsent.dataset.termsVersion || "");
      }
    });

    // OAuth provider clicks
    oauthList?.querySelectorAll("[data-oauth-provider]").forEach((button) => {
      button.addEventListener("click", () => {
        if (button.hidden) return;
        if (button.disabled) {
          setFormStatus(loginStatus, "目前環境尚未設定第三方 OAuth 金鑰，請使用下方電子郵件登入或於正式站使用 Google 登入。", "error");
          return;
        }
        if (!requireTermsChecked()) return;
        const provider = button.dataset.oauthProvider;
        const version = termsConsent?.dataset.termsVersion || "";
        const url = `/auth/oauth/${encodeURIComponent(provider)}/start?terms=${encodeURIComponent(version)}`;
        window.location.href = url;
      });
    });

    // Load enabled auth providers cleanly (keep Google visible so card is never blank)
    async function loadProviders() {
      let providers;
      try {
        providers = await fetchApiJson("/auth/providers");
      } catch (_) {
        // Offline / static preview fallback: keep Google and Email interactive
        return;
      }
      if (!Array.isArray(providers)) return;

      const byName = new Map(providers.map((item) => [item.provider, item]));
      const emailProvider = byName.get("email");
      emailEnabled = emailProvider ? Boolean(emailProvider.enabled) : true;
      let visibleOAuthCount = 0;

      oauthList?.querySelectorAll("[data-oauth-provider]").forEach((button) => {
        const providerKey = button.dataset.oauthProvider;
        const info = byName.get(providerKey);
        const enabled = Boolean(info && info.enabled);
        const keepGoogle = providerKey === "google";
        button.hidden = !enabled && !keepGoogle;
        button.disabled = !enabled;
        if (!enabled && keepGoogle) {
          button.title = "設定平台 Google OAuth 金鑰後啟用";
        } else {
          button.removeAttribute("title");
        }
        if (!button.hidden) visibleOAuthCount += 1;
      });

      if (oauthList) oauthList.hidden = visibleOAuthCount === 0;

      if (authDivider) authDivider.hidden = !emailEnabled || visibleOAuthCount === 0;
      if (modeToggle && switchPrompt) {
        modeToggle.hidden = !emailEnabled;
        switchPrompt.hidden = !emailEnabled;
      }
      setMode(currentMode);
    }

    // Check existing session quietly
    async function checkExistingSession() {
      if (!sessionBanner) return;
      try {
        const profile = await fetchApiJson("/auth/session");
        if (!profile) return;
        if (sessionText) {
          const name = profile.display_name || profile.email || "UniWay 使用者";
          sessionText.textContent = `目前已登入為 ${name}。`;
        }
        if (sessionContinue) sessionContinue.href = nextUrl;
        sessionBanner.hidden = false;
      } catch (_) {
        // Ignore silent session check errors
      }
    }

    sessionLogout?.addEventListener("click", async () => {
      sessionLogout.disabled = true;
      try {
        await fetchApiJson("/auth/logout", { method: "POST" });
      } catch (_) {
        // Proceed with clearing banner even if session was already expired
      } finally {
        sessionLogout.disabled = false;
        if (sessionBanner) sessionBanner.hidden = true;
      }
    });

    // Login form submission -> POST /auth/login
    loginForm?.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (!loginForm.checkValidity()) return;

      const formData = new FormData(loginForm);
      const email = String(formData.get("email") || "").trim();
      const password = String(formData.get("password") || "");

      if (loginSubmit) loginSubmit.disabled = true;
      setFormStatus(loginStatus, "正在驗證登入…");

      try {
        await fetchApiJson("/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email, password }),
        });

        try {
          if (rememberCheck?.checked) {
            window.localStorage.setItem(REMEMBER_EMAIL_KEY, email);
          } else {
            window.localStorage.removeItem(REMEMBER_EMAIL_KEY);
          }
        } catch (_) {
          // Optional local preference
        }

        if (termsConsent?.checked) {
          rememberAcceptedTerms(termsConsent.dataset.termsVersion || "");
        }
        setFormStatus(loginStatus, "登入成功，正在前往 UniWay…", "success");
        window.location.assign(nextUrl);
      } catch (error) {
        setFormStatus(loginStatus, error?.message || "登入失敗，請檢查電子郵件與密碼。", "error");
        if (loginSubmit) loginSubmit.disabled = false;
      }
    });

    // Email change invalidates any earlier verification token
    regEmail?.addEventListener("input", () => {
      const normalized = regEmail.value.trim().toLowerCase();
      if (verifiedEmailAddress && normalized !== verifiedEmailAddress) {
        resetVerification(true);
      }
    });

    // Step 1: Request 6-digit email verification code
    sendCodeBtn?.addEventListener("click", async () => {
      if (!regEmail) return;
      if (!regEmail.checkValidity()) {
        regEmail.dispatchEvent(new Event("invalid", { cancelable: true }));
        regEmail.focus();
        return;
      }

      const email = regEmail.value.trim().toLowerCase();
      resetVerification(false);
      sendCodeBtn.disabled = true;
      sendCodeBtn.setAttribute("aria-busy", "true");
      setVerifyStatus("正在寄送驗證碼…");

      try {
        const result = await fetchApiJson("/auth/email-verification/request", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email }),
        });
        verifiedEmailAddress = email;
        if (otpRow) otpRow.hidden = false;
        const message = result?.development_code
          ? `本機開發驗證碼：${result.development_code}`
          : `驗證碼已寄至 ${result?.email_hint || email}（15 分鐘內有效）`;
        setVerifyStatus(message);
        otpInput?.focus();
      } catch (error) {
        setVerifyStatus(error?.message || "驗證碼寄送失敗，請稍後再試。", "error");
      } finally {
        sendCodeBtn.disabled = false;
        sendCodeBtn.removeAttribute("aria-busy");
      }
    });

    // Step 2: Confirm 6-digit verification code
    confirmCodeBtn?.addEventListener("click", async () => {
      if (!regEmail || !otpInput) return;
      const email = regEmail.value.trim().toLowerCase();
      const code = otpInput.value.trim();

      if (!verifiedEmailAddress || email !== verifiedEmailAddress) {
        resetVerification(false);
        setVerifyStatus("電子郵件已變更，請重新寄送驗證碼。", "error");
        return;
      }
      if (!/^\d{6}$/.test(code)) {
        setVerifyStatus("請輸入 6 位數字驗證碼。", "error");
        otpInput.focus();
        return;
      }

      confirmCodeBtn.disabled = true;
      confirmCodeBtn.setAttribute("aria-busy", "true");
      setVerifyStatus("正在確認驗證碼…");

      try {
        const result = await fetchApiJson("/auth/email-verification/confirm", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email, code }),
        });
        emailVerificationToken = result?.verification_token || "";
        if (verifyTokenInput) verifyTokenInput.value = emailVerificationToken;
        if (otpRow) otpRow.hidden = true;
        setVerifyStatus("✓ 電子郵件已完成驗證", "success");
        setFormStatus(regStatus, "");
      } catch (error) {
        setVerifyStatus(error?.message || "驗證碼不正確或已過期。", "error");
      } finally {
        confirmCodeBtn.disabled = false;
        confirmCodeBtn.removeAttribute("aria-busy");
      }
    });

    // Register form submission -> POST /auth/register
    registerForm?.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (!registerForm.checkValidity()) return;
      if (!requireTermsChecked()) return;

      const email = String(regEmail?.value || "").trim().toLowerCase();
      if (!emailVerificationToken || email !== verifiedEmailAddress) {
        setFormStatus(regStatus, "請先點擊「寄送驗證碼」並完成 6 位數信箱驗證。", "error");
        (otpRow && !otpRow.hidden ? otpInput : sendCodeBtn)?.focus();
        return;
      }

      const formData = new FormData(registerForm);
      const payload = {
        display_name: String(formData.get("display_name") || "").trim(),
        email,
        password: String(formData.get("password") || ""),
        email_verification_token: emailVerificationToken,
        accept_terms: true,
      };

      if (regSubmit) regSubmit.disabled = true;
      setFormStatus(regStatus, "正在建立帳號…");

      try {
        await fetchApiJson("/auth/register", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        rememberAcceptedTerms(termsConsent?.dataset.termsVersion || "");
        setFormStatus(regStatus, "帳號已建立，正在前往 UniWay…", "success");
        window.location.assign(nextUrl);
      } catch (error) {
        setFormStatus(regStatus, error?.message || "無法建立帳號，請檢查填寫資料。", "error");
        if (regSubmit) regSubmit.disabled = false;
      }
    });

    // Initialize state from URL params/hash
    const wantsRegister = params.get("mode") === "register" || window.location.hash === "#register";
    const remindTerms = params.get("terms") === "required" || window.location.hash === "#auth=terms";
    syncTermsFromStorage(remindTerms);
    setMode(wantsRegister ? "register" : "login");
    void loadProviders();
    void checkExistingSession();
  }

  /* ------------------------------------------------------------------------
     6. Bootstrap (Works in BOTH login.html and index.html #auth-dialog)
     ------------------------------------------------------------------------ */

  function mountAuthDialogIfPresent() {
    const authDialog = document.querySelector("#auth-dialog.aerie-auth-dialog");
    if (!authDialog) return false;
    mountBirdCanvases(authDialog);
    initAerieValidation(authDialog);
    return true;
  }

  function mountAll() {
    bindSharedControls();
    mountBirdCanvases(document);

    const loginPage = document.body?.classList.contains("aerie-login-page") ? document.body : null;
    if (loginPage) initAerieValidation(loginPage);

    if (!mountAuthDialogIfPresent() && document.body && typeof MutationObserver === "function") {
      const hydrationObserver = new MutationObserver(() => {
        if (mountAuthDialogIfPresent()) {
          hydrationObserver.disconnect();
        }
      });
      hydrationObserver.observe(document.body, { childList: true, subtree: true });
    }

    initStandaloneLoginPage();
  }

  window.UniWayAerieLogin = {
    mountAll,
    mountBirdCanvases,
    initAerieValidation,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", mountAll, { once: true });
  } else {
    mountAll();
  }
})();
