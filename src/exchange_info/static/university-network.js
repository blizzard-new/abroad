/* UniWay home network: Taiwan universities at the centre, dotted lines spreading out to partner schools.
 *
 * The layout is not decorative: each partner is placed by its real bearing and great-circle distance from Taipei,
 * so Europe sits to the north-west, Japan and Korea to the north-east, North America to the left and Oceania below.
 * Lines grow outwards in distance order when the band scrolls into view, then keep a slow march so the field reads
 * as "still connecting". Nothing here is needed to read the page: without JS, on a slow device or with reduced
 * motion, the band renders the finished picture in one frame.
 *
 *   const field = UniWayUniversityNetwork.mount(host, { theme: "light" });
 *   field.setData({ hub: "臺灣", schools: [...], partners: [...] });
 *   field.replay();
 */
window.UniWayUniversityNetwork = (() => {
  "use strict";

  const ORIGIN = { lat: 25.03, lon: 121.56 };       // 臺北
  const EARTH_RADIUS = 6371;
  const TAU = Math.PI * 2;

  // Region tones. Each is a real UniWay region so the colour carries meaning instead of decorating.
  const REGION_TONE = {
    "east-asia": { light: "#3f6ea8", dark: "#9cc4ff" },
    "southeast-asia": { light: "#2f8f7a", dark: "#7fdcc4" },
    "south-asia": { light: "#b7791f", dark: "#f2c56b" },
    "middle-east": { light: "#a2572d", dark: "#f0b08a" },
    "west-asia": { light: "#a2572d", dark: "#f0b08a" },
    "western-europe": { light: "#7051a2", dark: "#c9b0f5" },
    "northern-europe": { light: "#4b6bb5", dark: "#a9c1ff" },
    "eastern-europe": { light: "#8a6f3c", dark: "#e3cd9a" },
    "southern-europe": { light: "#be4c48", dark: "#ffb5a6" },
    "north-america": { light: "#2c6e8f", dark: "#96d6f0" },
    "latin-america": { light: "#a6557d", dark: "#f0aec9" },
    "oceania": { light: "#5b7f2c", dark: "#c3e08a" },
    "africa": { light: "#9a5b2c", dark: "#f0b98a" },
    "other": { light: "#6b7789", dark: "#aeb9c9" },
  };

  const REGION_LABEL = {
    "east-asia": "東亞", "southeast-asia": "東南亞", "south-asia": "南亞", "middle-east": "中東", "west-asia": "西亞",
    "western-europe": "西歐", "northern-europe": "北歐", "eastern-europe": "東歐", "southern-europe": "南歐",
    "north-america": "北美", "latin-america": "拉美", "oceania": "大洋洲", "africa": "非洲", "other": "其他",
  };

  const PALETTE = {
    light: {
      ink: "#23324a", muted: "#586579", paper: "#f3f5f8",
      line: "35,50,74", ring: "35,50,74", glow: "35,50,74",
      hubFill: "#23324a", hubInk: "#ffffff", nodeRing: "#ffffff", tooltipFill: "#23324a", tooltipInk: "#ffffff",
    },
    dark: {
      ink: "#e5effa", muted: "#b3c5d7", paper: "#101c2e",
      line: "187,211,228", ring: "187,211,228", glow: "120,170,220",
      hubFill: "#eef0f4", hubInk: "#11151c", nodeRing: "#101c2e", tooltipFill: "#eef0f4", tooltipInk: "#11151c",
    },
  };

  // The faint world outline is pre-projected: every coastline point already carries the same bearing and
  // sqrt(distance) the field uses, so the map and the dots cannot drift apart.
  const WORLD_URL = "/static/assets/home/network-world.json";
  let worldData = null, worldPromise = null;
  function loadWorld() {
    worldPromise ||= fetch(WORLD_URL, { cache: "force-cache" })
      .then((response) => (response.ok ? response.json() : null))
      .then((data) => { worldData = data; return data; })
      .catch(() => { worldPromise = null; return null; });
    return worldPromise;
  }

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const FONT_STACK = '"Poppins", "GenJyuu Gothic", "Noto Sans TC", "PingFang TC", "Microsoft JhengHei", system-ui, sans-serif';

  const easeOutCubic = (t) => 1 - Math.pow(1 - t, 3);
  const easeOutBack = (t) => 1 + 2.2 * Math.pow(t - 1, 3) + 1.2 * Math.pow(t - 1, 2);
  const clamp01 = (t) => (t < 0 ? 0 : t > 1 ? 1 : t);

  function bearingAndDistance(lat, lon) {
    const toRad = Math.PI / 180;
    const dLat = (lat - ORIGIN.lat) * toRad;
    const dLon = (lon - ORIGIN.lon) * toRad;
    const a = Math.sin(dLat / 2) ** 2
      + Math.cos(ORIGIN.lat * toRad) * Math.cos(lat * toRad) * Math.sin(dLon / 2) ** 2;
    const distance = 2 * EARTH_RADIUS * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
    const y = Math.sin(dLon) * Math.cos(lat * toRad);
    const x = Math.cos(ORIGIN.lat * toRad) * Math.sin(lat * toRad)
      - Math.sin(ORIGIN.lat * toRad) * Math.cos(lat * toRad) * Math.cos(dLon);
    const bearing = Math.atan2(y, x); // 0 = north, clockwise
    return { bearing, distance };
  }

  // Deterministic jitter so two schools in the same city do not sit on top of each other.
  function hash(text) {
    let h = 2166136261;
    for (let i = 0; i < text.length; i += 1) { h ^= text.charCodeAt(i); h = Math.imul(h, 16777619); }
    return ((h >>> 0) % 1000) / 1000;
  }

  function mount(host, options = {}) {
    if (!host) return null;
    const canvas = document.createElement("canvas");
    canvas.className = "unw-canvas";
    canvas.setAttribute("aria-hidden", "true");
    host.appendChild(canvas);
    const ctx = canvas.getContext("2d");

    const tooltip = document.createElement("div");
    tooltip.className = "unw-tooltip";
    tooltip.hidden = true;
    host.appendChild(tooltip);

    let data = { hub: "臺灣", schools: [], partners: [] };
    // A band that is dark in both themes passes theme: "dark", lockTheme: true and keeps one palette.
    const locked = Boolean(options.lockTheme && options.theme);
    let theme = options.theme || (document.documentElement.dataset.theme === "dark" ? "dark" : "light");
    let palette = PALETTE[theme];

    let width = 0, height = 0, dpr = 1, compact = 1;
    let nodes = [];            // { x, y, r, label, short, kind, region, color, delay, appear, partner }
    let mesh = [];             // partner ↔ partner dotted links
    let worldImage = null, worldRadius = 0, worldKey = "";
    let layoutRx = 0, layoutRy = 0;
    let edges = [];            // { a, b, progress, delay, dur, color, curve, phase, length }
    let elapsedBase = 0, resumeAt = 0, running = false, raf = 0, visible = false;
    let pointer = { x: -999, y: -999, inside: false };
    let hover = null, parallax = { x: 0, y: 0 }, target = { x: 0, y: 0 };
    let lastFrame = 0, completed = false;

    function colors() { return palette; }
    function regionColor(region) {
      const tone = REGION_TONE[region] || REGION_TONE["east-asia"];
      return tone[theme];
    }

    function measure() {
      const rect = host.getBoundingClientRect();
      const nextW = Math.max(320, Math.round(rect.width));
      const nextH = Math.max(320, Math.round(rect.height));
      dpr = Math.min(2, window.devicePixelRatio || 1);
      if (nextW === width && nextH === height && canvas.width === Math.round(nextW * dpr)) return false;
      width = nextW; height = nextH;
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      return true;
    }

    // ── layout ────────────────────────────────────────────────────────────────
    function layout() {
      measure();
      // A phone gets a tighter, smaller field rather than the desktop picture squeezed into 320px.
      compact = Math.min(1, Math.max(0.72, width / 700));
      const cx = width / 2;
      const cy = height * 0.54;
      const rx = Math.min(width * 0.48, 600);
      const ry = Math.min(height * 0.52, 340);
      layoutRx = rx; layoutRy = ry;

      nodes = []; edges = [];
      const schools = data.schools.slice(0, 7);
      const partners = data.partners.filter((p) => Number.isFinite(p.lat) && Number.isFinite(p.lon));
      // With no verified partners yet the hub and its schools still stand, so the band never reads as broken.

      const maxDist = partners.reduce((m, p) => Math.max(m, bearingAndDistance(p.lat, p.lon).distance), 1);

      // Centre: the hub chip, then the Taiwan schools in a tight ring around it.
      const hub = {
        x: cx, y: cy, r: 0, kind: "hub", label: data.hub || "臺灣", short: "", region: "hub",
        color: palette.hubFill, delay: 0, appear: 0,
      };
      nodes.push(hub);

      const ringR = (schools.length > 3 ? 112 : 96) * compact;
      schools.forEach((school, i) => {
        const a = -Math.PI / 2 + (i / schools.length) * TAU + 0.12;
        nodes.push({
          x: cx + Math.cos(a) * ringR * 1.16,
          y: cy + Math.sin(a) * ringR * 0.78,
          r: 26 * compact, kind: "school", label: school.name, short: school.short || school.name.slice(0, 2),
          color: palette.hubFill, delay: 120 + i * 90, appear: 0, school,
        });
      });
      const schoolNodes = nodes.filter((n) => n.kind === "school");

      // Partners: real bearing → angle, sqrt(distance) → radius, so the near neighbours stay close.
      partners.forEach((partner, i) => {
        const { bearing, distance } = bearingAndDistance(partner.lat, partner.lon);
        const t = Math.sqrt(distance / maxDist);
        const jitterAngle = (hash(partner.name) - 0.5) * 0.2;
        const jitterRadius = (hash(`${partner.name}r`) - 0.5) * 0.10;
        const angle = bearing + jitterAngle;
        const radius = 0.20 + t * 0.80 + jitterRadius;
        const x = cx + Math.sin(angle) * rx * radius;
        const y = cy - Math.cos(angle) * ry * radius;
        const source = schoolNodes.length ? schoolNodes[i % schoolNodes.length] : hub;
        nodes.push({
          x, y,
          r: (8.5 + Math.min(3.8, Math.sqrt(partner.weight || 1) * 2.2)) * compact,
          kind: "partner", label: partner.name, short: partner.short || "", country: partner.country || "",
          region: partner.region || "east-asia", color: regionColor(partner.region), partner,
          delay: 320 + t * 2500 + (hash(`${partner.name}d`) * 300), appear: 0, appearAt: 0,
          source,
        });
      });

      // Relax: keep chips and dots from colliding without destroying the real bearings.
      const partnerNodes = nodes.filter((n) => n.kind === "partner");
      const movable = [...partnerNodes, ...schoolNodes];
      for (let step = 0; step < 420; step += 1) {
        for (let i = 0; i < movable.length; i += 1) {
          for (let j = i + 1; j < movable.length; j += 1) {
            const a = movable[i], b = movable[j];
            const min = (a.r || 10) + (b.r || 10) + 40 * compact;
            let dx = b.x - a.x, dy = b.y - a.y;
            let d = Math.hypot(dx, dy);
            if (d < 0.01) { dx = (hash(a.label) - 0.5); dy = (hash(b.label) - 0.5); d = Math.hypot(dx, dy) || 1; }
            if (d < min) {
              const push = (min - d) / d * 0.5;
              a.x -= dx * push; a.y -= dy * push;
              b.x += dx * push; b.y += dy * push;
            }
          }
        }
        // Keep everything inside the band and outside the hub.
        movable.forEach((n) => {
          const pad = n.r + 14;
          n.x = Math.min(width - pad, Math.max(pad, n.x));
          n.y = Math.min(height - pad, Math.max(pad + 8, n.y));
          const dx = n.x - cx, dy = (n.y - cy) * 1.35;
          const d = Math.hypot(dx, dy);
          const floor = (n.kind === "school" ? 74 : 118) * compact;
          if (d < floor) {
            const k = floor / (d || 1);
            n.x = cx + dx * k;
            n.y = cy + dy * k / 1.35;
          }
        });
      }

      // Fit: a real bearing can push the far side past the edge. Shrink the whole field about the hub
      // rather than clipping a continent off the picture.
      let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
      movable.forEach((n) => {
        minX = Math.min(minX, n.x - n.r); maxX = Math.max(maxX, n.x + n.r);
        minY = Math.min(minY, n.y - n.r); maxY = Math.max(maxY, n.y + n.r);
      });
      const pad = 22;
      const fit = Math.min(1,
        (width - pad * 2) / Math.max(1, maxX - minX),
        (height - pad * 2) / Math.max(1, maxY - minY));
      if (fit < 0.995) {
        movable.forEach((n) => {
          n.x = cx + (n.x - cx) * fit;
          n.y = cy + (n.y - cy) * fit;
        });
        // The ring around the hub cannot shrink past the chip, so hold it open after the fit.
        movable.forEach((n) => {
          const dx = n.x - cx, dy = (n.y - cy) * 1.35;
          const d = Math.hypot(dx, dy) || 1;
          const floor = (n.kind === "school" ? 96 : 104) * compact;
          if (d < floor) {
            n.x = cx + dx * (floor / d);
            n.y = cy + dy * (floor / d) / 1.35;
          }
        });
      }

      // Mesh: each partner reaches its two nearest neighbours, so the field reads as a web instead of a starburst.
      mesh = [];
      partnerNodes.forEach((a) => {
        partnerNodes
          .filter((b) => b !== a)
          .map((b) => ({ b, d: Math.hypot(b.x - a.x, b.y - a.y) }))
          .sort((m, n) => m.d - n.d)
          .slice(0, 2)
          .forEach(({ b, d }) => {
            if (d > 300 * compact) return;
            if (a.label > b.label) return;
            mesh.push({ a, b });
          });
      });

      worldRadius = 0;
      (worldData?.rings || []).forEach((ring) => {
        ring.forEach(([nx, ny]) => {
          worldRadius = Math.max(worldRadius, Math.hypot(nx * rx, ny * ry));
        });
      });
      buildWorld();

      // Edges: hub → school (short), school → its partners.
      schoolNodes.forEach((s, i) => {
        edges.push({
          a: hub, b: s, delay: 40 + i * 110, dur: 520,
          color: palette.ink, alpha: 0.42, width: 1.3, curve: 0.06, progress: 0, phase: hash(s.label) * TAU, flow: false,
        });
      });
      partnerNodes.forEach((p, i) => {
        const a = p.source || hub;
        const dx = p.x - a.x, dy = p.y - a.y;
        const len = Math.hypot(dx, dy) || 1;
        const bow = Math.min(64, len * 0.2) * (i % 2 ? 1 : -1) * 0.65;
        edges.push({
          a, b: p, delay: p.delay, dur: 720 + Math.min(620, len * 0.62),
          color: p.color, alpha: theme === "dark" ? 0.52 : 0.6, width: 1.4, curve: bow / len, progress: 0,
          phase: hash(`${p.label}e`) * TAU, flow: i % 3 === 0,
        });
      });
    }

    // ── drawing ───────────────────────────────────────────────────────────────
    function quad(a, b, c, t) {
      const u = 1 - t;
      return {
        x: u * u * a.x + 2 * u * t * c.x + t * t * b.x,
        y: u * u * a.y + 2 * u * t * c.y + t * t * b.y,
      };
    }

    function edgeControl(edge) {
      const mx = (edge.a.x + edge.b.x) / 2;
      const my = (edge.a.y + edge.b.y) / 2;
      const dx = edge.b.x - edge.a.x, dy = edge.b.y - edge.a.y;
      return { x: mx - dy * edge.curve, y: my + dx * edge.curve };
    }

    function roundedRect(x, y, w, h, r) {
      ctx.beginPath();
      ctx.moveTo(x + r, y);
      ctx.arcTo(x + w, y, x + w, y + h, r);
      ctx.arcTo(x + w, y + h, x, y + h, r);
      ctx.arcTo(x, y + h, x, y, r);
      ctx.arcTo(x, y, x + w, y, r);
      ctx.closePath();
    }

    function drawBackground() {
      const glow = ctx.createRadialGradient(width / 2, height * 0.54, 20, width / 2, height * 0.54, Math.max(width, height) * 0.42);
      glow.addColorStop(0, `rgba(${palette.glow},${theme === "dark" ? 0.07 : 0.045})`);
      glow.addColorStop(0.55, `rgba(${palette.glow},${theme === "dark" ? 0.02 : 0.015})`);
      glow.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = glow;
      ctx.fillRect(0, 0, width, height);

      // Two quiet orbit rings so the eye reads "spreading outward".
      ctx.save();
      ctx.strokeStyle = `rgba(${palette.ring},0.10)`;
      ctx.lineWidth = 1;
      ctx.setLineDash([1, 7]);
      for (let i = 1; i <= 3; i += 1) {
        ctx.beginPath();
        ctx.ellipse(width / 2, height * 0.54, width * 0.16 * i, height * 0.13 * i, 0, 0, TAU);
        ctx.stroke();
      }
      ctx.restore();
    }

    // The outline is drawn once per size and theme; each frame only blits it through a growing circular clip.
    function buildWorld() {
      if (!worldData?.rings?.length || !width || !height) { worldImage = null; return; }
      const rx = layoutRx, ry = layoutRy;
      if (!rx || !ry) return;
      const key = `${width}x${height}:${theme}:${rx.toFixed(1)}x${ry.toFixed(1)}`;
      if (key === worldKey && worldImage) return;
      worldKey = key;
      const cx = width / 2, cy = height * 0.54;
      const off = document.createElement("canvas");
      off.width = Math.round(width * dpr);
      off.height = Math.round(height * dpr);
      const g = off.getContext("2d");
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      g.strokeStyle = `rgba(${palette.line},${(theme === "dark" ? 0.2 : 0.17) * Math.min(1, 0.55 + compact * 0.45)})`;
      g.lineWidth = 1;
      g.lineJoin = "round";
      worldData.rings.forEach((ring) => {
        g.beginPath();
        ring.forEach(([nx, ny], i) => {
          const x = cx + nx * rx, y = cy + ny * ry;
          if (i === 0) g.moveTo(x, y); else g.lineTo(x, y);
        });
        g.closePath();
        g.stroke();
      });
      // Fade the far side out: the Americas wrap round the projection edge and read as a stray oval.
      const fade = g.createRadialGradient(cx, cy, Math.min(rx, ry) * 0.4, cx, cy, Math.max(rx, ry) * 0.96);
      fade.addColorStop(0, "rgba(0,0,0,0)");
      fade.addColorStop(0.6, "rgba(0,0,0,0.12)");
      fade.addColorStop(0.84, "rgba(0,0,0,0.82)");
      fade.addColorStop(1, "rgba(0,0,0,1)");
      g.globalCompositeOperation = "destination-out";
      g.fillStyle = fade;
      g.fillRect(0, 0, width, height);
      g.globalCompositeOperation = "source-over";
      worldImage = off;
    }

    function drawWorld(reveal) {
      if (!worldImage || reveal <= 0.01) return;
      const cx = width / 2, cy = height * 0.54;
      const radius = Math.max(0, worldRadius * reveal + 6);
      ctx.save();
      ctx.beginPath();
      ctx.arc(cx, cy, radius, 0, TAU);
      ctx.clip();
      ctx.globalAlpha = Math.min(1, reveal * 1.6);
      ctx.drawImage(worldImage, 0, 0, width, height);
      ctx.restore();
    }

    function drawMesh(now) {
      if (!mesh.length) return;
      ctx.save();
      ctx.strokeStyle = `rgba(${palette.line},${theme === "dark" ? 0.22 : 0.2})`;
      ctx.lineWidth = 1;
      ctx.lineCap = "round";
      ctx.setLineDash([0.1, 5.5]);
      ctx.lineDashOffset = reduceMotion.matches ? 0 : -(now * 0.012);
      mesh.forEach((link) => {
        const grow = Math.min(clamp01(link.a.appear), clamp01(link.b.appear));
        if (grow <= 0) return;
        ctx.globalAlpha = grow;
        ctx.beginPath();
        ctx.moveTo(link.a.x, link.a.y);
        ctx.lineTo(link.b.x, link.b.y);
        ctx.stroke();
      });
      ctx.restore();
    }

    function drawEdge(edge, now) {
      const p = edge.progress;
      if (p <= 0) return;
      const c = edgeControl(edge);
      const highlighted = hover && (hover === edge.b || hover === edge.a);
      const alpha = highlighted ? Math.min(0.95, edge.alpha + 0.4) : edge.alpha;

      ctx.save();
      ctx.strokeStyle = edge.color;
      ctx.globalAlpha = alpha * (highlighted ? 1 : 0.9);
      ctx.lineWidth = highlighted ? 2 : edge.width;
      ctx.lineCap = "round";
      ctx.setLineDash([0.1, 4.5]);
      // Marching dots: the dash offset drifts so the line keeps travelling outward.
      ctx.lineDashOffset = reduceMotion.matches ? 0 : -(now * 0.018 + edge.phase * 2);

      ctx.beginPath();
      ctx.moveTo(edge.a.x, edge.a.y);
      const steps = 30;
      const end = Math.ceil(steps * p);
      for (let i = 1; i <= end; i += 1) {
        const t = Math.min(p, i / steps);
        const pt = quad(edge.a, edge.b, c, t);
        ctx.lineTo(pt.x, pt.y);
      }
      ctx.stroke();
      ctx.restore();

      // A single travelling packet on every third edge, once the line is complete.
      if (edge.flow && p >= 0.999 && !reduceMotion.matches) {
        const t = ((now * 0.00016 + edge.phase / TAU) % 1);
        const pt = quad(edge.a, edge.b, c, t);
        const fade = Math.sin(t * Math.PI);
        ctx.save();
        ctx.globalAlpha = 0.85 * fade;
        ctx.fillStyle = edge.color;
        ctx.beginPath();
        ctx.arc(pt.x, pt.y, 2.1, 0, TAU);
        ctx.fill();
        ctx.restore();
      }
    }

    function drawHub(node, scale) {
      if (scale <= 0.01) return;
      const label = node.label;
      ctx.save();
      ctx.font = `600 ${(15 * compact).toFixed(1)}px ${FONT_STACK}`;
      const textW = ctx.measureText(label).width;
      const h = 50 * compact;
      const w = (18 + 30 + 12 + 20) * compact + textW;
      ctx.translate(node.x, node.y);
      ctx.scale(scale, scale);
      ctx.fillStyle = palette.hubFill;
      ctx.shadowColor = `rgba(${palette.glow},${theme === "dark" ? 0.5 : 0.3})`;
      ctx.shadowBlur = 30;
      roundedRect(-w / 2, -h / 2, w, h, 14 * compact);
      ctx.fill();
      ctx.shadowBlur = 0;
      // Mascot eyes, the same two dots as the suitcase.
      const eyeX = -w / 2 + (16 + 7) * compact;
      ctx.fillStyle = palette.hubInk;
      ctx.beginPath(); ctx.arc(eyeX, 0, 3.4 * compact, 0, TAU); ctx.fill();
      ctx.beginPath(); ctx.arc(eyeX + 13 * compact, 0, 3.4 * compact, 0, TAU); ctx.fill();
      ctx.font = `600 ${(14 * compact).toFixed(1)}px ${FONT_STACK}`;
      ctx.fillStyle = palette.hubInk;
      ctx.textBaseline = "middle";
      ctx.textAlign = "left";
      ctx.fillText(label, eyeX + 26 * compact, 0.5);
      ctx.restore();
    }

    function drawSchool(node, scale) {
      if (scale <= 0.01) return;
      ctx.save();
      ctx.font = `600 ${(12 * compact).toFixed(1)}px ${FONT_STACK}`;
      const w = Math.max(58 * compact, ctx.measureText(node.short).width + 24 * compact);
      const h = 30 * compact;
      const active = hover === node;
      ctx.translate(node.x, node.y);
      ctx.scale(scale, scale);
      ctx.fillStyle = active ? palette.hubFill : (theme === "dark" ? "#1a2c41" : "#ffffff");
      ctx.strokeStyle = active ? palette.hubFill : `rgba(${palette.line},0.22)`;
      ctx.lineWidth = 1.2;
      ctx.shadowColor = `rgba(${palette.glow},0.22)`;
      ctx.shadowBlur = active ? 18 : 8;
      roundedRect(-w / 2, -h / 2, w, h, 9);
      ctx.fill();
      ctx.stroke();
      ctx.shadowBlur = 0;
      ctx.fillStyle = active ? "#ffffff" : palette.ink;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(node.short, 0, 0.5);
      ctx.restore();
    }

    function drawPartner(node, scale) {
      if (scale <= 0.01) return;
      const active = hover === node;
      const r = node.r * (active ? 1.22 : 1);
      ctx.save();
      // A single ripple as each school arrives, so the eye can follow the spread.
      const ripple = node.rippleT;
      if (ripple !== undefined && ripple < 1 && !reduceMotion.matches) {
        ctx.globalAlpha = (1 - ripple) * 0.4;
        ctx.strokeStyle = node.color;
        ctx.lineWidth = 1.3;
        ctx.beginPath(); ctx.arc(node.x, node.y, r + 5 + ripple * 30, 0, TAU); ctx.stroke();
      }
      ctx.globalAlpha = clamp01(scale);
      ctx.translate(node.x, node.y);

      if (active) {
        ctx.fillStyle = node.color;
        ctx.globalAlpha = 0.18;
        ctx.beginPath(); ctx.arc(0, 0, r * 2.6, 0, TAU); ctx.fill();
        ctx.globalAlpha = clamp01(scale);
      }
      ctx.fillStyle = node.color;
      ctx.beginPath(); ctx.arc(0, 0, r, 0, TAU); ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = palette.nodeRing;
      ctx.stroke();

      if (node.short && (r >= 11 || active)) {
        ctx.fillStyle = theme === "dark" ? "#101c2e" : "#ffffff";
        ctx.font = `700 ${Math.round(r * 0.82)}px ${FONT_STACK}`;
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(node.short, 0, 0.5);
      }
      ctx.restore();
    }

    function drawTooltip() {
      if (!hover || hover.kind !== "partner") { tooltip.hidden = true; return; }
      const country = hover.country || REGION_LABEL[hover.region] || "";
      tooltip.innerHTML = `<b>${hover.label}</b>${country ? `<span>${country}${REGION_LABEL[hover.region] && country !== REGION_LABEL[hover.region] ? ` · ${REGION_LABEL[hover.region]}` : ""}</span>` : ""}`;
      tooltip.hidden = false;
      const box = tooltip.getBoundingClientRect();
      let x = hover.x + 16;
      let y = hover.y - box.height - 10;
      if (x + box.width > width - 8) x = hover.x - box.width - 16;
      if (y < 8) y = hover.y + 18;
      tooltip.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px)`;
    }

    function frame(now) {
      if (!running) return;
      raf = requestAnimationFrame(frame);
      // Paused time does not count, so a band that scrolls out of view resumes where it stopped.
      const elapsed = reduceMotion.matches ? 99999 : elapsedBase + (now - resumeAt);

      parallax.x += (target.x - parallax.x) * 0.06;
      parallax.y += (target.y - parallax.y) * 0.06;

      ctx.clearRect(0, 0, width, height);
      ctx.save();
      ctx.translate(parallax.x, parallax.y);

      drawBackground();

      edges.forEach((edge) => {
        edge.progress = reduceMotion.matches ? 1 : easeOutCubic(clamp01((elapsed - edge.delay) / edge.dur));
      });
      let reach = 0;
      nodes.forEach((node) => {
        const t = clamp01((elapsed - node.delay - 120) / 460);
        node.appear = reduceMotion.matches ? 1 : easeOutBack(t);
        node.rippleT = reduceMotion.matches ? 1 : clamp01((elapsed - node.delay - 120) / 820);
        if (node.kind === "partner") reach = Math.max(reach, t);
      });

      // The outline follows the dots outward: it is only drawn as far as the field has reached.
      drawWorld(reach);

      // Soft drift keeps the field alive without moving labels.
      const drift = reduceMotion.matches ? 0 : Math.sin(now * 0.0003) * 2.2;
      drawMesh(now);
      edges.forEach((edge) => drawEdge(edge, now + drift * 40));

      // Highlight order: partners first, then schools, then the hub.
      nodes.filter((n) => n.kind === "partner").forEach((n) => drawPartner(n, n.appear));
      nodes.filter((n) => n.kind === "school").forEach((n) => drawSchool(n, clamp01(n.appear)));
      const hub = nodes.find((n) => n.kind === "hub");
      if (hub) drawHub(hub, clamp01(hub.appear));

      ctx.restore();
      drawTooltip();

      // Once the field has finished growing the intro is over; the next scroll back replays it.
      if (!completed && nodes.length && edges.every((edge) => edge.progress >= 1) && nodes.every((node) => node.appear >= 1)) {
        completed = true;
      }
    }

    function start() {
      if (running) return;
      running = true;
      resumeAt = performance.now();
      lastFrame = resumeAt;
      raf = requestAnimationFrame(frame);
    }

    // One frame of the finished field, for a band that has already played.
    function settle() {
      running = true;
      resumeAt = performance.now();
      elapsedBase = 20000;
      frame(resumeAt);
      running = false;
    }

    function stop() {
      if (running) elapsedBase += performance.now() - resumeAt;
      running = false;
      cancelAnimationFrame(raf);
      raf = 0;
    }

    // ── pointer ───────────────────────────────────────────────────────────────
    function pick(x, y) {
      let best = null, bestD = Infinity;
      nodes.forEach((n) => {
        if (n.appear < 0.6) return;
        const d = Math.hypot(n.x - x, n.y - y);
        const reach = n.kind === "partner" ? Math.max(16, n.r + 8) : n.kind === "hub" ? 34 : 24;
        if (d < reach && d < bestD) { best = n; bestD = d; }
      });
      return best;
    }

    function onPointerMove(event) {
      const rect = host.getBoundingClientRect();
      pointer.x = event.clientX - rect.left;
      pointer.y = event.clientY - rect.top;
      pointer.inside = true;
      hover = pick(pointer.x - parallax.x, pointer.y - parallax.y);
      host.classList.toggle("is-hovering", Boolean(hover));
      target.x = ((pointer.x / width) - 0.5) * -14;
      target.y = ((pointer.y / height) - 0.5) * -10;
    }

    function onPointerLeave() {
      pointer.inside = false;
      hover = null;
      target.x = 0; target.y = 0;
      host.classList.remove("is-hovering");
    }

    function onClick() {
      if (hover && hover.kind === "partner" && typeof options.onSelect === "function") {
        options.onSelect(hover.partner);
      }
    }

    // ── lifecycle ─────────────────────────────────────────────────────────────
    const observer = "IntersectionObserver" in window
      ? new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
          visible = entry.isIntersecting;
          // Every arrival replays the intro from the hub outwards; leaving the band parks it.
          if (visible) replay();
          else stop();
        });
      }, { threshold: 0.08 })
      : null;

    function replay() {
      completed = false;
      layout();
      stop();
      elapsedBase = 0;
      if (reduceMotion.matches) { settle(); return; }
      if (visible) start();
    }

    function setData(next) {
      data = {
        hub: next.hub || "臺灣",
        schools: (next.schools || []).map((s) => ({
          name: s.name || s.school_name || "",
          short: s.short || s.short_name || (s.name || s.school_name || "").slice(0, 4),
        })),
        partners: (next.partners || []).map((p) => ({
          name: p.name || p.school_name || "",
          short: p.short || p.short_name || "",
          country: p.country || "",
          region: p.region || "east-asia",
          lat: Number(p.lat ?? p.location?.latitude),
          lon: Number(p.lon ?? p.location?.longitude),
          weight: Number(p.weight ?? p.partner_count ?? 1),
          href: p.href || "",
        })),
      };
      replay();
    }

    // A repaint after a re-layout: the finished picture if the field has already grown, otherwise resume.
    function repaint() {
      if (reduceMotion.matches) { settle(); return; }
      if (completed) settle();
      else if (visible) start();
    }

    function setTheme(next) {
      theme = next === "dark" ? "dark" : "light";
      palette = PALETTE[theme];
      layout();
      repaint();
    }

    let resizeTimer = 0;
    function onResize() {
      window.clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(() => {
        if (!layout()) return;
        // measure() cleared the canvas, so a resized band has to be drawn again or it goes blank.
        repaint();
      }, 160);
    }

    host.addEventListener("pointermove", onPointerMove);
    host.addEventListener("pointerleave", onPointerLeave);
    host.addEventListener("click", onClick);
    window.addEventListener("resize", onResize);
    const themeObserver = new MutationObserver(() => {
      const next = document.documentElement.dataset.theme === "dark" ? "dark" : "light";
      if (next !== theme) setTheme(next);
    });
    if (!locked) themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });

    layout();
    loadWorld().then((data) => { if (data) { worldKey = ""; layout(); repaint(); } });
    if (observer) observer.observe(host);

    return {
      setData,
      setTheme,
      destroy() {
        stop();
        observer?.disconnect();
        themeObserver.disconnect();
        window.removeEventListener("resize", onResize);
        canvas.remove();
        tooltip.remove();
      },
      get nodeCount() { return nodes.length; },
    };
  }

  return { mount, REGION_LABEL };
})();
