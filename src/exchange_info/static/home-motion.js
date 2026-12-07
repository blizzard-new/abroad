/* Scroll tells the homepage story; it never changes a student's actual progress.
   No scroll interception, timers, dependency or initially hidden content. */
(() => {
  "use strict";
  const root = document.querySelector("#home-landing");
  if (!root || window.UniWayHomeMotion || !("IntersectionObserver" in window)) return;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const desktop = matchMedia("(min-width: 701px)");
  const hero = root.querySelector(".pr-hero");
  const collage = root.querySelector(".pr-collage");
  const map = root.querySelector(".pr-map-band");
  const journey = root.querySelector(".pr-journey");
  const stages = [...root.querySelectorAll(".pr-stages > li")];
  const route = root.querySelector(".hm-route-trace");
  const plane = root.querySelector(".hm-route-plane");
  const index = root.querySelector(".hm-route-index");
  const title = root.querySelector(".hm-route-title");
  const revealTargets = [...root.querySelectorAll(
    ".pr-hero-copy, .pr-collage-mascot, .pr-stage-window, .pr-editorial .pr-section-head, .pr-guide-card, .pr-seo-card, .pr-features .pr-section-head, .pr-tile, .pr-map-band-copy, .pr-faq-aside, .pr-faq-list, .pr-forum-preview .pr-section-head, .pr-board, .pr-social-banner"
  )];
  const stageSteps = [...root.querySelectorAll(".hm-stage-step[data-stage-jump]")];
  const breather = root.querySelector(".pr-breather");
  const seen = new WeakSet();
  const animations = new Map();
  let active = false, frame = 0, reading = -1, destroyed = false, mapPlayed = false, mapRevealFrame = 0;
  const clamp = value => Math.min(1, Math.max(0, value));
  const visible = () => !document.hidden && !root.closest("[hidden]") && root.getClientRects().length > 0;
  const ready = () => visible() && !document.getElementById("boot-splash");
  const set = (element, key, value) => element?.style.setProperty(key, value);

  function cancelAnimations() {
    animations.forEach(animation => animation.cancel());
    animations.clear();
  }
  function reveal(element) {
    if (!ready() || reduce.matches || seen.has(element) || typeof element.animate !== "function") return;
    seen.add(element);
    // Children in the same row arrive in reading order; long columns never accrue delays.
    const siblings = [...element.parentElement.children].filter(child => revealTargets.includes(child));
    const delay = Math.min(siblings.indexOf(element), 2) * 80;
    const animation = element.animate([
      { opacity: .18, transform: "translateY(28px) scale(.985)" },
      { opacity: 1, transform: "translateY(0) scale(1)" },
    ], { duration: 760, delay: Math.max(0, delay), easing: "cubic-bezier(.22,1,.36,1)", fill: "backwards" });
    animation.id = "uniway:home-reveal";
    animations.set(element, animation);
    animation.finished.then(() => {
      if (animations.get(element) === animation) animations.delete(element);
      animation.cancel();
    }, () => {});
  }
  const entrances = new IntersectionObserver(entries => {
    if (!active) return;
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        reveal(entry.target);
        if (seen.has(entry.target)) entrances.unobserve(entry.target);
      }
    });
  }, { threshold: .08, rootMargin: "0px 0px -24px 0px" });

  function finishMapRevealImmediately() {
    cancelAnimationFrame(mapRevealFrame);
    mapRevealFrame = 0;
    if (!map) return;
    const circle = map.querySelector(".tw-reveal-circle");
    circle?.setAttribute("r", "1200");
    map.classList.add("is-map-revealed");
    map.classList.remove("is-map-animating");
  }

  function playMapExpand(force = false) {
    if (!map) return;
    const circle = map.querySelector(".tw-reveal-circle");
    if (!circle) return;
    if (reduce.matches || !ready()) {
      finishMapRevealImmediately();
      return;
    }
    if (mapPlayed && !force) return;
    mapPlayed = true;
    cancelAnimationFrame(mapRevealFrame);
    map.classList.remove("is-map-revealed");
    map.classList.add("is-map-animating");
    circle.setAttribute("r", "0");
    void map.offsetWidth;
    map.classList.add("is-map-revealed");
    const started = performance.now();
    const duration = 1650;
    const step = (now) => {
      if (destroyed || reduce.matches) { finishMapRevealImmediately(); return; }
      const t = clamp((now - started) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      circle.setAttribute("r", (eased * 1200).toFixed(1));
      if (t < 1) {
        mapRevealFrame = requestAnimationFrame(step);
      } else {
        mapRevealFrame = 0;
        map.classList.remove("is-map-animating");
      }
    };
    mapRevealFrame = requestAnimationFrame(step);
  }

  function update() {
    frame = 0;
    if (!active || !ready()) return;
    // Read geometry together, then write only compositor/SVG properties.
    const heroBox = hero.getBoundingClientRect();
    const mapBox = map.getBoundingClientRect();
    const stageBoxes = stages.map(stage => stage.getBoundingClientRect());
    const focus = innerHeight * .52;
    const heroProgress = clamp(-heroBox.top / Math.max(heroBox.height, 1));
    set(collage, "--hm-hero-offset", `${desktop.matches ? -heroProgress * 56 : 0}px`);
    if (mapBox.bottom > 0 && mapBox.top < innerHeight) {
      const progress = clamp((innerHeight - mapBox.top) / (innerHeight + mapBox.height));
      set(map, "--hm-map-offset", `${desktop.matches ? (progress - .5) * -32 : 0}px`);
      set(map, "--hm-map-scale", `${desktop.matches ? 1.01 + progress * .025 : 1}`);
      set(map, "--hm-arc-offset", `${1 - clamp((innerHeight * .9 - mapBox.top) / Math.min(mapBox.height, innerHeight * .65))}`);
      if (!mapPlayed && mapBox.top < innerHeight * 0.82) playMapExpand(false);
    }
    if (!stages.length) return;
    const first = stageBoxes[0], last = stageBoxes.at(-1);
    const progress = clamp((focus - (first.top + first.height / 2)) /
      Math.max(1, last.top + last.height / 2 - first.top - first.height / 2));
    const next = stageBoxes.reduce((closest, box, i) =>
      Math.abs(box.top + box.height / 2 - focus) <
      Math.abs(stageBoxes[closest].top + stageBoxes[closest].height / 2 - focus) ? i : closest, 0);
    set(journey, "--hm-route-progress", progress.toFixed(4));
    // Physical card-deck stacking (--hm-stack-y + multi-layer --hm-covered) on desktop viewports.
    if (desktop.matches) {
      const pinBase = Math.max(82, Math.min(102, Math.round(innerHeight * 0.1)));
      const step = 26;
      const slides = stageBoxes.map((box, i) => {
        if (i === stages.length - 1) return 0;
        const pinTop = pinBase + i * step;
        const deckTopAtEnd = last.top - (stages.length - 1 - i) * step;
        const maxSlide = Math.max(0, deckTopAtEnd - box.top);
        return Math.min(Math.max(0, pinTop - box.top), maxSlide);
      });
      const visualTops = stageBoxes.map((box, i) => box.top + slides[i]);
      stages.forEach((stage, i) => {
        set(stage, "--hm-stack-y", `${slides[i].toFixed(1)}px`);
        if (i === stages.length - 1) {
          set(stage, "--hm-covered", "0");
          return;
        }
        const h = Math.max(180, stageBoxes[i].height);
        const span = Math.max(100, h - step);
        let depth = clamp((h - (visualTops[i + 1] - visualTops[i])) / span);
        for (let j = i + 2; j < stages.length; j += 1) {
          const overlap = clamp((h - (visualTops[j] - visualTops[i])) / span);
          depth += overlap * 0.45;
        }
        set(stage, "--hm-covered", Math.min(2.2, depth).toFixed(3));
      });
    } else {
      stages.forEach(stage => {
        set(stage, "--hm-stack-y", "0px");
        set(stage, "--hm-covered", "0");
      });
    }
    if (desktop.matches && route && plane) {
      const point = route.getPointAtLength(progress * route.getTotalLength());
      plane.setAttribute("transform", `translate(${point.x.toFixed(2)} ${point.y.toFixed(2)})`);
    }
    if (next !== reading) {
      reading = next;
      stages.forEach((stage, i) => stage.toggleAttribute("data-reading", i === next));
      stageSteps.forEach((stepBtn, i) => stepBtn.classList.toggle("is-active", i === next));
      index.textContent = `${String(next + 1).padStart(2, "0")} / 04`;
      title.textContent = stages[next].querySelector("h3").textContent;
    }
  }
  function schedule() {
    if (active && !frame) frame = requestAnimationFrame(update);
  }
  function reset() {
    [root, collage, map, journey, ...stages].forEach(element => {
      ["--hm-hero-offset", "--hm-map-offset", "--hm-map-scale", "--hm-arc-offset", "--hm-route-progress", "--hm-stack-y", "--hm-covered"]
        .forEach(key => element?.style.removeProperty(key));
    });
    finishMapRevealImmediately();
    stages.forEach(stage => stage.removeAttribute("data-reading"));
    stageSteps.forEach((stepBtn, i) => stepBtn.classList.toggle("is-active", i === 0));
    reading = -1;
    plane?.setAttribute("transform", "translate(50 185)");
    index.textContent = "01 — 04";
    title.textContent = "從選校到出發，一步一步來";
  }
  function sync() {
    if (destroyed) return;
    const enabled = ready() && !reduce.matches;
    if (enabled !== active) {
      active = enabled;
      if (active) {
        window.addEventListener("scroll", schedule, { passive: true });
        revealTargets.forEach(element => { if (!seen.has(element)) entrances.observe(element); });
      } else {
        window.removeEventListener("scroll", schedule);
        entrances.disconnect();
        cancelAnimationFrame(frame); frame = 0;
        cancelAnimations();
      }
    }
    if (reduce.matches) reset();
    schedule();
  }
  // The map is rendered again when a visitor changes schools.
  function prepareArcs() {
    map.querySelectorAll(".arcs path").forEach(path => path.setAttribute("pathLength", "1"));
    if (reduce.matches) {
      finishMapRevealImmediately();
    } else if (mapPlayed) {
      playMapExpand(true);
    } else {
      const box = map.getBoundingClientRect();
      if (box.top < innerHeight * 0.85 && box.bottom > 0) playMapExpand(false);
    }
    schedule();
  }
  const mapObserver = new MutationObserver(prepareArcs);
  mapObserver.observe(map.querySelector("[data-home-map]"), { childList: true });
  prepareArcs();
  const visibility = new MutationObserver(sync);
  for (let node = root; node; node = node.parentElement) {
    visibility.observe(node, { attributes: true, attributeFilter: ["hidden"] });
  }
  // Boot removes its overlay. Don't let the first entrance finish behind it.
  const bootObserver = new MutationObserver(() => {
    if (!document.getElementById("boot-splash")) { bootObserver.disconnect(); sync(); }
  });
  if (document.getElementById("boot-splash")) bootObserver.observe(document.body, { childList: true });
  const sizeObserver = typeof ResizeObserver === "function" ? new ResizeObserver(sync) : null;
  sizeObserver?.observe(root);
  function focusChanged(event) {
    for (const [element, animation] of animations) {
      if (element.contains(event.target)) { animation.cancel(); animations.delete(element); }
    }
  }
  function discover() {
    root.querySelector(".pr-editorial").scrollIntoView({ behavior: reduce.matches ? "instant" : "smooth", block: "start" });
  }
  function onStageJump(event) {
    const button = event.target.closest("[data-stage-jump]");
    if (!button) return;
    const idx = Number(button.dataset.stageJump);
    const target = stages[idx];
    if (!target) return;
    target.scrollIntoView({ behavior: reduce.matches ? "instant" : "smooth", block: "center" });
  }
  function onReplayMap() {
    playMapExpand(true);
  }
  function onBreatherPointer(event) {
    if (!breather || reduce.matches || !desktop.matches) return;
    const rect = breather.getBoundingClientRect();
    set(breather, "--lens-x", `${(event.clientX - rect.left).toFixed(1)}px`);
    set(breather, "--lens-y", `${(event.clientY - rect.top).toFixed(1)}px`);
  }
  function suspend() {
    window.removeEventListener("scroll", schedule);
    active = false;
    cancelAnimationFrame(frame); frame = 0;
    cancelAnimationFrame(mapRevealFrame); mapRevealFrame = 0;
    cancelAnimations();
    entrances.disconnect();
  }
  root.addEventListener("focusin", focusChanged);
  root.addEventListener("click", onStageJump);
  root.querySelector("[data-home-discover]")?.addEventListener("click", discover);
  root.querySelector("[data-home-discover]")?.removeAttribute("hidden");
  root.querySelector("[data-home-map-replay]")?.addEventListener("click", onReplayMap);
  breather?.addEventListener("pointermove", onBreatherPointer, { passive: true });
  reduce.addEventListener("change", sync);
  desktop.addEventListener("change", sync);
  document.addEventListener("visibilitychange", sync);
  window.addEventListener("resize", sync, { passive: true });
  window.addEventListener("pagehide", suspend);
  window.addEventListener("pageshow", sync);
  sync();
  window.UniWayHomeMotion = Object.freeze({
    destroy() {
      destroyed = true;
      suspend(); reset();
      visibility.disconnect(); bootObserver.disconnect(); mapObserver.disconnect(); sizeObserver?.disconnect();
      root.removeEventListener("focusin", focusChanged);
      root.removeEventListener("click", onStageJump);
      root.querySelector("[data-home-discover]")?.removeEventListener("click", discover);
      root.querySelector("[data-home-discover]")?.setAttribute("hidden", "");
      root.querySelector("[data-home-map-replay]")?.removeEventListener("click", onReplayMap);
      breather?.removeEventListener("pointermove", onBreatherPointer);
      reduce.removeEventListener("change", sync); desktop.removeEventListener("change", sync);
      document.removeEventListener("visibilitychange", sync);
      window.removeEventListener("resize", sync);
      window.removeEventListener("pagehide", suspend); window.removeEventListener("pageshow", sync);
    },
  });
})();
