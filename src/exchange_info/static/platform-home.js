/* Home landing (#home): product story, supported schools, partner map and the five tool tiles.
   Nothing on the page is a fixed sample: every school, count, date, document and amount comes from the loaded
   catalogue and, when someone is signed in, from their own saved data. app.js calls UniWayHome.render() whenever
   the school, dashboard, account or saved schools change. */
window.UniWayHome = (() => {
  "use strict";
  const LAND_URL = "/static/assets/home/world-land.json?v=20261015-redesign-1";
  const TAIWAN = [121.56, 25.04];
  const MAX_ARCS = 22;
  let land = null, landPromise = null, scheduled = 0, lastKey = "";

  const root = () => document.querySelector("#home-landing");
  const formatNumber = (value) => Number(value || 0).toLocaleString("en-US");

  function loadLand() {
    landPromise ||= fetch(LAND_URL).then((response) => {
      if (!response.ok) throw new Error("map outline unavailable");
      return response.json();
    }).then((data) => { land = data; render(); }).catch(() => { landPromise = null; });
    return landPromise;
  }

  function project(lon, lat) {
    // d3.geoNaturalEarth1, matching scripts/build_home_world_map.py.
    const shifted = ((lon - land.center + 540) % 360) - 180;
    const lam = shifted * Math.PI / 180, phi = lat * Math.PI / 180;
    const p2 = phi * phi, p4 = p2 * p2;
    const x = lam * (0.8707 - 0.131979 * p2 + p4 * (-0.013791 + p4 * (0.003971 * p2 - 0.001529 * p4)));
    const y = phi * (1.007226 + p2 * (0.015085 + p4 * (-0.044475 + 0.028874 * p2 - 0.005916 * p4)));
    return [land.width / 2 + x * land.scale, land.top - y * land.scale];
  }

  function partnerCities() {
    const dashboard = state.dashboard;
    if (!dashboard?.partner_universities) return [];
    const cities = new Map();
    for (const item of dashboard.partner_universities) {
      const place = item.location;
      if (place?.geocode_status !== "verified" || !Number.isFinite(place.latitude) || !Number.isFinite(place.longitude)) continue;
      const key = `${place.latitude.toFixed(1)},${place.longitude.toFixed(1)}`;
      const entry = cities.get(key) || { lon: place.longitude, lat: place.latitude, weight: 0 };
      entry.weight += 1;
      cities.set(key, entry);
    }
    return [...cities.values()].sort((a, b) => b.weight - a.weight);
  }

  let activeStageTab = "search", selectedStageSchool = "";

  function mapSvg(cities, { expand = false } = {}) {
    const [tx, ty] = project(...TAIWAN);
    const arcs = cities.filter((city) => city.weight >= 2).slice(0, MAX_ARCS);
    for (const city of cities) if (arcs.length < 10 && !arcs.includes(city)) arcs.push(city);
    const projectedArcs = arcs.map((city) => {
      const [x, y] = project(city.lon, city.lat);
      const dist = Math.hypot(x - tx, y - ty);
      return { city, x, y, dist };
    }).sort((a, b) => a.dist - b.dist);
    const maxDist = Math.max(1, projectedArcs.at(-1)?.dist || 1);
    const arcPaths = projectedArcs.map(({ x, y, dist }) => {
      const mx = (tx + x) / 2, my = (ty + y) / 2 - Math.min(130, dist * 0.28);
      const norm = dist / maxDist;
      const styleAttr = expand
        ? ` pathLength="1" style="--arc-delay:${(0.18 + norm * 1.15).toFixed(2)}s;--arc-dur:${(0.75 + norm * 0.55).toFixed(2)}s"`
        : "";
      return `<path d="M${tx.toFixed(1)} ${ty.toFixed(1)}Q${mx.toFixed(1)} ${my.toFixed(1)} ${x.toFixed(1)} ${y.toFixed(1)}"${styleAttr}/>`;
    }).join("");
    const dots = cities.map((city) => {
      const [x, y] = project(city.lon, city.lat);
      const dist = Math.hypot(x - tx, y - ty);
      const r = (1.6 + Math.min(city.weight, 6) * 0.9) * 1.5;
      const delayAttr = expand ? ` style="--dot-delay:${(0.45 + Math.min(1, dist / 760) * 1.25).toFixed(2)}s"` : "";
      return `<g class="city-node"${delayAttr}><circle class="halo" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${(r * 2.4).toFixed(1)}"/><circle class="dot" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r.toFixed(1)}"/></g>`;
    }).join("");
    const defs = expand
      ? `<defs><radialGradient id="pr-tw-reveal-grad"><stop offset="0%" stop-color="#fff"/><stop offset="78%" stop-color="#fff"/><stop offset="100%" stop-color="#000"/></radialGradient><mask id="pr-tw-expand-mask"><rect x="0" y="0" width="${land.width}" height="${land.height}" fill="#000"/><circle class="tw-reveal-circle" cx="${tx.toFixed(1)}" cy="${ty.toFixed(1)}" r="1200" fill="url(#pr-tw-reveal-grad)"/></mask></defs>`
      : "";
    const landMarkup = expand
      ? `<g mask="url(#pr-tw-expand-mask)"><use href="#pr-world-land"/></g><circle class="tw-expand-wave" cx="${tx.toFixed(1)}" cy="${ty.toFixed(1)}" r="8"/>`
      : `<use href="#pr-world-land"/>`;
    return `<svg viewBox="0 0 ${land.width} ${land.height}" preserveAspectRatio="xMidYMid meet" focusable="false" aria-hidden="true">
      ${defs}${landMarkup}<use href="#pr-world-taiwan"/>
      <g class="arcs">${arcPaths}</g><g class="cities">${dots}</g>
      <circle class="tw-ring" cx="${tx.toFixed(1)}" cy="${ty.toFixed(1)}" r="13"/><circle class="tw-dot" cx="${tx.toFixed(1)}" cy="${ty.toFixed(1)}" r="5.5"/>
    </svg>`;
  }

  function renderMaps(host) {
    // The globe behind the hero needs only the cities; the flat maps also wait for the land outline.
    window.UniWayGlobeBackdrop?.setMarkers(partnerCities());
    if (!land) { loadLand(); return; }
    let sprite = host.querySelector("#pr-world-sprite");
    if (!sprite) {
      host.insertAdjacentHTML("afterbegin", `<svg id="pr-world-sprite" class="pr-sprite" width="0" height="0" aria-hidden="true" focusable="false"><defs><path id="pr-world-land" d="${land.land}"/><path id="pr-world-taiwan" d="${land.taiwan}"/></defs></svg>`);
    }
    const cities = partnerCities();
    const total = cities.reduce((sum, city) => sum + city.weight, 0);
    host.querySelectorAll("[data-home-map]").forEach((node) => {
      const isBand = node.dataset.homeMap === "band";
      node.innerHTML = mapSvg(cities, { expand: isBand });
      node.setAttribute("aria-label", total
        ? `${state.dashboard.school_name || activeHomeSchool()}的合作校分布：${total} 間合作校，分布在 ${cities.length} 個城市`
        : "合作校分布地圖");
    });
  }

  // ── The network band ─────────────────────────────────────────────────────────
  // The middle is the Taiwanese schools UniWay supports; each partner sits at its real bearing and great-circle
  // distance from Taipei, so Europe lands north-west and Japan north-east instead of wherever looks pretty.
  const NETWORK_ORIGIN = { lat: 25.03, lon: 121.56 };
  let network = null, networkKey = "";

  function networkDistance(item) {
    const rad = Math.PI / 180;
    const dLat = (item.lat - NETWORK_ORIGIN.lat) * rad;
    const dLon = (item.lon - NETWORK_ORIGIN.lon) * rad;
    const a = Math.sin(dLat / 2) ** 2
      + Math.cos(NETWORK_ORIGIN.lat * rad) * Math.cos(item.lat * rad) * Math.sin(dLon / 2) ** 2;
    return 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  }

  function networkPartners() {
    const rows = state.dashboard?.partner_universities || [];
    const regions = window.UniWayRegions;
    const seen = new Set();
    const list = [];
    for (const item of rows) {
      const name = String(item.school_name || "").trim();
      const place = item.location;
      if (!name || seen.has(name)) continue;
      if (place?.geocode_status !== "verified" || !Number.isFinite(place.latitude) || !Number.isFinite(place.longitude)) continue;
      seen.add(name);
      list.push({
        name,
        country: item.country || "",
        region: regions?.regionOf ? regions.regionOf(item.country) : "other",
        lat: place.latitude,
        lon: place.longitude,
      });
    }
    // Every region keeps a share of the field, nearest first, so the band reads as a world map and not a pile of neighbours.
    const buckets = new Map();
    for (const item of list) {
      if (!buckets.has(item.region)) buckets.set(item.region, []);
      buckets.get(item.region).push(item);
    }
    const queues = [...buckets.values()].map((bucket) => bucket.sort((a, b) => networkDistance(a) - networkDistance(b)));
    const limit = window.innerWidth < 720 ? 28 : 78;
    const picked = [];
    for (let i = 0; picked.length < limit; i += 1) {
      let moved = false;
      for (const queue of queues) {
        if (i >= queue.length) continue;
        picked.push(queue[i]);
        moved = true;
        if (picked.length >= limit) break;
      }
      if (!moved) break;
    }
    return picked;
  }

  function openNetworkSchool(partner) {
    const name = partner?.name;
    if (!name) return;
    const url = new URL(window.location.href);
    url.hash = `#school=${encodeURIComponent(name)}`;
    window.UniWayNavigation?.pushState({}, "", url);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  }

  function renderNetworkLegend(host, partners) {
    const list = host.querySelector("[data-home-network-legend]");
    if (!list) return;
    const labels = window.UniWayUniversityNetwork?.REGION_LABEL || {};
    const order = ["east-asia", "southeast-asia", "south-asia", "west-asia", "western-europe", "northern-europe",
      "eastern-europe", "southern-europe", "north-america", "latin-america", "oceania", "africa"];
    const present = new Set(partners.map((item) => item.region));
    const markup = order.filter((id) => present.has(id))
      .map((id) => `<li><i data-region="${id}"></i>${html(labels[id] || "其他")}</li>`).join("");
    if (list.innerHTML !== markup) list.innerHTML = markup;
  }

  function renderNetwork(host) {
    const stage = host.querySelector("[data-home-network]");
    if (!stage || !window.UniWayUniversityNetwork) return;
    const partners = networkPartners();
    const schools = (state.supportedUniversities || []).slice(0, 8)
      .map((item) => ({ name: item.school_name, short: item.short_name }));
    const key = JSON.stringify([schools.map((item) => item.name), partners.map((item) => item.name)]);
    if (key === networkKey) return;
    networkKey = key;
    // The band sits on the page itself, so the field follows the page theme like every other section.
    if (!network) network = window.UniWayUniversityNetwork.mount(stage, { onSelect: openNetworkSchool });
    network.setData({ hub: "臺灣", schools, partners });
    stage.setAttribute("aria-label", partners.length
      ? `從臺灣出發的合作校網絡：${schools.length} 所臺灣學校，連到 ${partners.length} 間合作校`
      : "從臺灣出發的合作校網絡");
    renderNetworkLegend(host, partners);
  }

  function renderSchools(host) {
    const schools = state.supportedUniversities || [];
    const total = schools.reduce((sum, item) => sum + (item.partner_count || 0), 0);
    const count = String(schools.length || 6);
    const set = (selector, text) => { const node = host.querySelector(selector); if (node && node.textContent !== text) node.textContent = text; };
    set("#home-stat-schools", count);
    set("#home-stat-partners", total ? formatNumber(total) : "—");
    set("#home-band-total-line", total ? `看見 ${formatNumber(total)} 個選擇。` : "看見更多選擇。");
  }

  const html = (value) => escapeHtml(String(value ?? ""));
  const shortName = (name) => String(name || "").replace(/\s+[A-Za-z].*$/, "") || String(name || "");
  const monthDay = (date) => `${date.getMonth() + 1}/${String(date.getDate()).padStart(2, "0")}`;
  const icon = (name) => `<i data-lucide="${name}" aria-hidden="true"></i>`;

  // Partners of the school that is open, or of the default catalogue while none is chosen.
  function currentPartners() {
    if (!state.dashboard) return [];
    return !state.homeSchool || state.dashboard.school_name === state.homeSchool ? state.dashboard.partner_universities || [] : [];
  }

  function availabilityGroup(item) {
    const meta = partnerAvailabilityMeta(item);
    return meta.pending ? "pending" : meta.blocked ? "blocked" : "open";
  }

  // Schools worth showing first: open ones, then the nearest deadline, then the most places.
  function featured(list, limit) {
    const rank = (item) => ({ open: 0, pending: 1, blocked: 2 })[availabilityGroup(item)];
    return [...list].sort((a, b) => rank(a) - rank(b)
      || (partnerNextDeadline(a)?.getTime() ?? Infinity) - (partnerNextDeadline(b)?.getTime() ?? Infinity)
      || (partnerQuotaNumber(b) ?? -1) - (partnerQuotaNumber(a) ?? -1)).slice(0, limit);
  }

  function emptyTile(message, withPicker) {
    return `<div class="pr-tile-empty"><p>${html(message)}</p>${withPicker ? `<button type="button" class="pr-link" data-home-pick-school>選擇就讀學校${icon("arrow-right")}</button>` : ""}</div>`;
  }

  function renderSearch(host, list) {
    const rows = host.querySelector("#home-search-rows"), foot = host.querySelector("#home-search-foot");
    if (!list.length) {
      rows.innerHTML = emptyTile(state.homeSchool ? "合作校資料載入中…" : "選擇就讀學校後，這裡會列出你能申請的合作校。", !state.homeSchool);
      foot.innerHTML = "";
      return;
    }
    const profile = state.eligibilityProfile;
    rows.innerHTML = featured(list, 3).map((item) => {
      const meta = partnerAvailabilityMeta(item);
      const match = profile ? partnerMatch(item) : null;
      const ok = match ? match.tone !== "blocked" : !meta.blocked;
      const label = match ? match.label : meta.shortLabel;
      const image = schoolImageFor(item.school_name, item.country)?.local_path;
      const deadline = partnerNextDeadline(item), quota = partnerQuotaNumber(item);
      const isCgu = Boolean(window.cguDemoStorageIsolated) || activeHomeSchool() === "長庚大學";
      const deadlineFact = deadline ? (isCgu ? `合作校截止 ${monthDay(deadline)}（適用已獲提名者）` : `截止 ${monthDay(deadline)}`) : "";
      const facts = [quota ? `名額 ${quota}` : "", deadlineFact].filter(Boolean).join(" · ");
      return `<a class="pr-mini-row" href="#school=${encodeURIComponent(item.school_name)}">
        <span class="pr-mini-thumb"${image ? ` style="background-image:url('${html(image)}')"` : ""}></span>
        <span class="pr-mini-text"><strong>${html(shortName(item.school_name))}</strong><small>${html([item.country, item.location?.city].filter(Boolean).join("・"))}${facts ? ` · ${html(facts)}` : ""}</small></span>
        <span class="pr-tag ${ok ? "pr-tag-ok" : "pr-tag-warn"}">${html(label)}</span></a>`;
    }).join("");
    const countries = new Map();
    list.forEach((item) => { if (item.country) countries.set(item.country, (countries.get(item.country) || 0) + 1); });
    const top = [...countries].sort((a, b) => b[1] - a[1]).slice(0, 5);
    foot.innerHTML = `<span class="pr-mini-label">熱門國家</span>${top.map(([country, count]) => `<button type="button" class="pr-mini-chip" data-home-country="${html(country)}">${html(country)} <b>${count}</b></button>`).join("")}`;
  }

  function renderFit(host, list) {
    const body = host.querySelector("#home-tile-fit");
    if (!list.length) { body.innerHTML = emptyTile("選擇就讀學校後，這裡會依你的條件列出符合與待確認的學校。", !state.homeSchool); return; }
    const profile = state.eligibilityProfile;
    const picks = [...(state.applications || [])].map((name) => partnerByName(name)).filter(Boolean);
    if (picks.length || profile) {
      // Someone's own picks (or, with conditions filled in, the schools that suit them best) instead of school-wide counts.
      const pool = (picks.length ? picks : featured(list, 4)).slice(0, 4);
      body.innerHTML = `<small class="pr-tile-note">${picks.length ? `我的志願 · ${picks.length} 間` : "依你的條件優先看這些"}</small><div class="pr-mini-checks">${pool.map((item) => {
        const meta = partnerAvailabilityMeta(item);
        const match = profile ? partnerMatch(item) : null;
        const ok = match ? match.tone !== "blocked" : !meta.blocked;
        return `<a class="${ok ? "ok" : "warn"}" href="#school=${encodeURIComponent(item.school_name)}">${icon(ok ? "circle-check" : "clock-alert")}<span>${html(shortName(item.school_name))}</span><small>${html(match ? match.label : meta.shortLabel)}</small></a>`;
      }).join("")}</div><a class="pr-link" href="${profile ? "#eligibility" : "#advisor"}" data-requires-home-school>${profile ? "查看完整初判" : "填寫條件，看你符合哪些"}${icon("arrow-right")}</a>`;
      return;
    }
    const groups = { open: 0, pending: 0, blocked: 0 };
    list.forEach((item) => { groups[availabilityGroup(item)] += 1; });
    const row = (cls, glyph, label, count) => `<div class="${cls}">${icon(glyph)}<span>${label}</span><small>${formatNumber(count)} 間</small></div>`;
    body.innerHTML = `<small class="pr-tile-note">${html(state.homeSchool || "目前")}的合作校狀態</small><div class="pr-mini-checks">${row("ok", "circle-check", "本期可申請", groups.open)}${row("warn", "clock-alert", "名額或期間待確認", groups.pending)}${row("muted", "circle-slash", "目前不開放", groups.blocked)}</div><a class="pr-link" href="#advisor" data-requires-home-school>填寫條件，看你符合哪些${icon("arrow-right")}</a>`;
  }

  function verifiedHomePeriodEvents() {
    const today = localDateKey();
    const isCgu = Boolean(window.cguDemoStorageIsolated) || activeHomeSchool() === "長庚大學";
    return (state.dashboard?.application_periods || [])
      .filter((period) => period.scope === "home_application" && period.date_status === "verified_exact" && period.deadline_at && period.status !== "closed")
      .map((period) => {
        const parsed = new Date(period.deadline_at);
        if (Number.isNaN(parsed.getTime())) return null;
        const dateKey = parsed.toLocaleDateString("sv-SE", { timeZone: "Asia/Taipei" });
        const date = dateKey >= today ? parseLocalDate(dateKey) : null;
        if (!date) return null;
        const timeStr = parsed.toLocaleTimeString("en-GB", { timeZone: "Asia/Taipei", hour: "2-digit", minute: "2-digit", hour12: false });
        const hm = timeStr && timeStr !== "00:00" ? timeStr : "";
        return {
          date,
          timeText: hm,
          title: isCgu ? `長庚 116-1 校內申請截止${hm ? `（${hm}）` : ""}` : `${period.title}${hm ? `（${hm}）` : ""}`,
          scope: isCgu ? "長庚校內主截止日 · 2027 秋季（116-1）" : "校內申請主截止日",
          personal: false,
          primaryHome: true,
        };
      })
      .filter(Boolean);
  }

  function upcomingEvents() {
    const today = localDateKey();
    const isCgu = Boolean(window.cguDemoStorageIsolated) || activeHomeSchool() === "長庚大學";
    const list = [...verifiedHomePeriodEvents()];
    const homeDateKeys = new Set(list.map((event) => localDateKey(event.date)));
    try {
      upcomingDeadlines(40).forEach((event) => {
        if (event.date && !homeDateKeys.has(localDateKey(event.date))) {
          list.push({ date: event.date, title: event.title, scope: event.scope || "官方期限", personal: false });
        }
      });
    } catch (_) { /* no workflow loaded yet */ }
    (state.calendarEvents || []).filter((event) => event.origin !== "official" && event.title && event.date >= today).forEach((event) => {
      const date = parseLocalDate(event.date);
      if (date) list.push({ date, title: event.title, scope: "我的行程", personal: true });
    });
    if (list.length < 3) {
      // No workflow is loaded for a visitor, so fall back to the partner schools' own application deadlines.
      const byDay = new Map();
      currentPartners().forEach((item) => {
        const date = partnerNextDeadline(item);
        if (!date) return;
        const key = localDateKey(date);
        const entry = byDay.get(key) || { date, names: [], items: [] };
        entry.names.push(shortName(item.school_name));
        entry.items.push(item);
        byDay.set(key, entry);
      });
      byDay.forEach(({ date, names, items }) => {
        const month = date.getMonth() + 1;
        const springHint = month >= 9 || month <= 2 || items.some((it) => /春|spring|第\s*2\s*學期|下學期/i.test(String(it.application_deadline || "")));
        if (isCgu) {
          const termTag = springHint ? "合作校春季班截止" : "合作校申請截止";
          list.push({
            date,
            title: `${names.length > 1 ? `${names.length} 間${termTag}` : `${names[0]} ${termTag}`}（適用已獲提名者）`,
            scope: `適用已獲提名者 · ${names.length > 1 ? `${names.slice(0, 2).join("、")}等合作校時程` : "合作校參考時程"}`,
            personal: false,
          });
        } else {
          list.push({
            date,
            title: names.length > 1 ? `${names.length} 間合作校申請截止` : `${names[0]} 申請截止`,
            scope: names.length > 1 ? `${names.slice(0, 2).join("、")}等` : "合作校",
            personal: false,
          });
        }
      });
    }
    return list.sort((a, b) => Number(Boolean(b.primaryHome)) - Number(Boolean(a.primaryHome)) || a.date - b.date);
  }

  function renderCalendar(host) {
    const strip = host.querySelector("#home-week"), body = host.querySelector("#home-tile-calendar");
    const heroBanner = host.querySelector("#cgu-home-deadline-banner");
    const events = upcomingEvents();
    const primaryHome = events.find((event) => event.primaryHome);
    if (heroBanner) {
      if (primaryHome) {
        const days = calendarDaysUntil(localDateKey(primaryHome.date));
        const dayText = days === null ? "" : days === 0 ? "就是今天" : `還有 ${days} 天`;
        heroBanner.hidden = false;
        heroBanner.innerHTML = `<a class="cgu-home-deadline-pill" href="#my-application?view=schedule"><span class="cgu-dl-badge">長庚 116-1 校內截止</span><strong>${primaryHome.date.getMonth() + 1}/${String(primaryHome.date.getDate()).padStart(2, "0")}${primaryHome.timeText ? ` ${html(primaryHome.timeText)}` : ""}</strong><span>2027 秋季（116-1）校內交換／雙聯申請</span>${dayText ? `<em>· ${html(dayText)}</em>` : ""}${icon("arrow-right")}</a>`;
      } else {
        heroBanner.hidden = true;
        heroBanner.innerHTML = "";
      }
    }
    const today = new Date();
    const monday = new Date(today.getFullYear(), today.getMonth(), today.getDate() - ((today.getDay() + 6) % 7), 12);
    const marked = new Set(events.map((event) => localDateKey(event.date)));
    strip.removeAttribute("aria-hidden");
    strip.setAttribute("role", "group");
    strip.setAttribute("aria-label", "本週");
    strip.innerHTML = ["一", "二", "三", "四", "五", "六", "日"].map((name, index) => {
      const day = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + index, 12);
      const key = localDateKey(day);
      const cls = marked.has(key) ? "hot" : key === localDateKey(today) ? "today" : "";
      return `<div class="${cls}"><small>${name}</small><strong>${day.getDate()}</strong><span></span></div>`;
    }).join("");
    if (!events.length) {
      body.innerHTML = emptyTile(state.homeSchool ? "目前沒有已確認的官方期限，公告更新後會出現在這裡。" : "選擇就讀學校後，這裡會列出該校的申請期限。", !state.homeSchool);
      return;
    }
    body.innerHTML = `<ol class="pr-mini-dates">${events.slice(0, 3).map((event) => {
      const days = calendarDaysUntil(localDateKey(event.date));
      return `<li${event.primaryHome ? ' class="is-primary-home"' : ""}><span class="pr-mini-date"><small>${event.date.getMonth() + 1} 月</small><strong>${String(event.date.getDate()).padStart(2, "0")}</strong></span><span class="pr-mini-text"><strong>${html(truncate(event.title, 36))}</strong><small>${days === null ? "" : `<b>${days === 0 ? "就是今天" : `還有 ${days} 天`}</b> · `}${html(event.scope)}</small></span></li>`;
    }).join("")}</ol><a class="pr-link" href="#calendar" data-requires-home-school>開啟申請日曆${icon("arrow-right")}</a>`;
  }

  function renderDocuments(host, list) {
    const body = host.querySelector("#home-tile-documents");
    const items = list.length ? documentChecklistItems() : [];
    if (!items.length) {
      const notes = (list.length && (state.dashboard.document_explanations || state.dashboard.rule_explanations)) || [];
      if (notes.length) {
        body.innerHTML = `<small class="pr-tile-note">${html(state.homeSchool || "")}的官方文件重點 · 共 ${notes.length} 份</small>
          <ul class="pr-mini-docs">${notes.slice(0, 4).map((note) => `<li><a href="#documents" data-requires-home-school>${icon("file-text")}<span>${html(truncate(note.title, 26))}<em>${html(note.document_type || "官方文件")}</em></span></a></li>`).join("")}</ul>
          <a class="pr-link" href="#document-check" data-requires-home-school>檢查我的文件${icon("arrow-right")}</a>`;
        return;
      }
      body.innerHTML = emptyTile(state.homeSchool ? "這間學校的文件清單整理中，請先看官方公告。" : "選擇就讀學校後，這裡會列出該校要準備的文件。", !state.homeSchool);
      return;
    }
    const ready = items.filter((item) => readinessStatus(item.id) === "ready").length;
    const glyph = { ready: "circle-check", preparing: "clock", todo: "circle" };
    const label = { ready: "已備妥", preparing: "準備中", todo: "待準備" };
    body.innerHTML = `<small class="pr-tile-note">${state.account ? `${ready} / ${items.length} 已備妥` : `共 ${items.length} 份文件 · 登入後可記錄進度`}</small>
      <ul class="pr-mini-docs">${items.slice(0, 4).map((item) => {
        const status = readinessStatus(item.id);
        return `<li class="${status}">${icon(glyph[status])}<span>${html(truncate(item.title, 22))}${item.conditional ? "<em>符合身分才需要</em>" : ""}</span><small>${state.account ? label[status] : "待準備"}</small></li>`;
      }).join("")}</ul><a class="pr-link" href="#documents" data-requires-home-school>查看文件說明${icon("arrow-right")}</a>`;
  }

  function renderBudget(host, list) {
    const body = host.querySelector("#home-tile-budget");
    const school = state.homeSchool ? preferredBudgetSchool() : "";
    const plan = school ? budgetPlanForSchool(school) : null;
    if (plan) {
      const months = plan.months || 1;
      const parts = [["住宿", (plan.housing || 0) * months, "c1"], ["餐飲", (plan.food || 0) * months, "c2"], ["交通", (plan.transport || 0) * months, "c3"], ["其他", (plan.other || 0) * months, "c4"], ["一次性費用", plan.oneTime || 0, "c5"]].filter(([, amount]) => amount > 0);
      const total = parts.reduce((sum, [, amount]) => sum + amount, 0);
      const net = Math.max(0, total - (plan.scholarship || 0));
      body.innerHTML = `<small class="pr-tile-note">${html(shortName(school))} · ${months} 個月</small><div class="pr-budget-total"><strong>${html(formatBudgetAmount(net, plan.currency))}</strong><span>扣除補助後的預估總支出</span></div>
        ${total ? `<div class="pr-budget-bar">${parts.map(([, amount, cls]) => `<span class="${cls}" style="flex:${amount}"></span>`).join("")}</div>
        <ul class="pr-budget-legend">${parts.map(([name, amount, cls]) => `<li><i class="${cls}"></i>${name}<b>${html(formatBudgetAmount(amount, plan.currency))}</b></li>`).join("")}</ul>` : ""}
        <a class="pr-link" href="#budget" data-requires-home-school>調整我的預算${icon("arrow-right")}</a>`;
      return;
    }
    const sample = list.map((item) => ({ item, profile: destinationProfileForSchool(item.school_name) })).find((entry) => entry.profile?.cost_summary);
    if (!sample) { body.innerHTML = emptyTile(state.homeSchool ? "官方生活費資料整理中；你也可以直接輸入自己的估算。" : "選擇就讀學校後，這裡會顯示合作校的官方生活費資料。", !state.homeSchool); return; }
    const { item, profile } = sample;
    body.innerHTML = `<small class="pr-tile-note">官方生活費參考 · ${html(shortName(item.school_name))}</small>
      <p class="pr-budget-source"><span><i data-lucide="map-pin" aria-hidden="true"></i>${html(profile.city || profile.country || item.country || "")}</span>${html(truncate(profile.cost_summary, 96))}</p>
      <small class="pr-tile-fine">${profile.last_checked ? `最後查核 ${html(formatDate(profile.last_checked).slice(0, 10))}；` : ""}幣別依學校公告，估算前請統一換算。</small>
      <a class="pr-link" href="#budget" data-requires-home-school>開始估算我的預算${icon("arrow-right")}</a>`;
  }

  function renderStageDetail(host, list) {
    const panel = host.querySelector("#home-stage-detail");
    if (!panel) return;
    if (!list.length) {
      panel.innerHTML = `<div class="pr-stage-detail-empty"><strong>尚無已載入合作校</strong><p>${html(state.homeSchool ? "合作校資料載入中…" : "請先選擇就讀母校，這裡會顯示即時資格初判與官方來源。")}</p><button type="button" class="pr-link" data-home-pick-school>選擇就讀學校${icon("arrow-right")}</button></div>`;
      return;
    }
    const pool = featured(list, 6);
    const item = pool.find((entry) => entry.school_name === selectedStageSchool) || pool[0];
    selectedStageSchool = item.school_name;
    const meta = partnerAvailabilityMeta(item);
    const profile = state.eligibilityProfile;
    const match = profile ? partnerMatch(item) : null;
    const ok = match ? match.tone !== "blocked" : !meta.blocked;
    const statusLabel = match ? match.label : meta.shortLabel;
    const deadline = partnerNextDeadline(item);
    const quota = partnerQuotaNumber(item);
    const place = [item.country, item.location?.city].filter(Boolean).join("・");
    panel.innerHTML = `
      <div class="pr-stage-detail-top">
        <span class="pr-tile-note">合作校即時摘要</span>
        <span class="pr-tag ${ok ? "pr-tag-ok" : "pr-tag-warn"}">${html(statusLabel)}</span>
      </div>
      <h4>${html(shortName(item.school_name))}</h4>
      <p class="pr-stage-detail-sub">${html(place || "海外合作學校")}</p>
      <dl class="pr-stage-detail-facts">
        <div><dt>開放名額</dt><dd>${html(quota ? `${quota} 名` : (item.quota || "依官方公告"))}</dd></div>
        <div><dt>申請期限</dt><dd>${html(deadline ? monthDay(deadline) : (truncate(item.application_deadline || "", 18) || "依官方公告"))}</dd></div>
        <div><dt>初判界線</dt><dd>資格初判供參考，以校方認定為準</dd></div>
      </dl>
      <div class="pr-stage-detail-actions">
        <a class="pr-link" href="#school=${encodeURIComponent(item.school_name)}">查看學校詳情與官方來源${icon("arrow-up-right")}</a>
      </div>`;
  }

  function renderStage(host, list) {
    const schoolName = state.dashboard?.school_name || state.homeSchool || "";
    const heading = host.querySelector("#home-stage-school-heading");
    const meta = host.querySelector("#home-stage-school-meta");
    if (heading) heading.textContent = schoolName ? `${schoolName}・找交換學校` : "找交換學校";
    if (meta) {
      meta.textContent = list.length
        ? `已載入 ${formatNumber(list.length)} 間合作校・逐筆附官方來源與開放狀態`
        : "依就讀母校查詢官方核對合作校與本期開放狀態";
    }
    syncStageUrl(host);
    renderStageDetail(host, list);

    const planBox = host.querySelector("#home-stage-plan");
    if (planBox) {
      const picks = [...(state.applications || [])].map((name) => partnerByName(name)).filter(Boolean);
      const events = upcomingEvents();
      const nextEvent = events[0];
      const docs = list.length ? documentChecklistItems() : [];
      const readyDocs = docs.filter((item) => readinessStatus(item.id) === "ready").length;
      planBox.innerHTML = `
        <div class="pr-stage-kpis">
          <div><small>目前母校</small><strong>${html(schoolName || "尚未選擇")}</strong></div>
          <div><small>已加入志願</small><strong>${picks.length} 間</strong></div>
          <div><small>最近官方期限</small><strong>${html(nextEvent ? `${nextEvent.date.getMonth() + 1}/${String(nextEvent.date.getDate()).padStart(2, "0")}` : "依官方公告")}</strong></div>
          <div><small>已備妥文件</small><strong>${docs.length ? `${readyDocs} / ${docs.length}` : "0"}</strong></div>
        </div>
        <div class="pr-stage-plan-rows">
          <div class="pr-stage-plan-row">
            <div><strong>${html(picks.length ? `第一志願：${shortName(picks[0].school_name)}` : "尚未加入交換志願")}</strong><small>${html(picks.length ? "前往我的申請查看完整清單與下一步。" : "先選擇就讀母校並瀏覽合作校，即可把目標加入個人申請清單。")}</small></div>
            <a class="pr-link" href="${picks.length ? "#my-application" : "#partners"}"${picks.length ? " data-requires-home-school" : ""}>${picks.length ? "開啟我的申請" : "探索合作校"}${icon("arrow-right")}</a>
          </div>
          <div class="pr-stage-plan-row">
            <div><strong>${html(nextEvent ? truncate(nextEvent.title, 38) : "尚無已確認官方截止日")}</strong><small>${html(nextEvent ? nextEvent.scope : "不自動推算未公開日期，公告更新後會顯示於申請日曆。")}</small></div>
            <a class="pr-link" href="#calendar" data-requires-home-school>申請日曆${icon("arrow-right")}</a>
          </div>
        </div>`;
    }

    const toolsBox = host.querySelector("#home-stage-tools");
    if (toolsBox) {
      const quickTools = [
        { href: "/tools/ects-credit-converter", icon: "calculator", title: "ECTS 學分換算", note: "歐洲・美加・日韓學分" },
        { href: "/tools/gpa-converter", icon: "graduation-cap", title: "GPA 成績換算", note: "4.3・4.0・德國巴伐利亞公式" },
        { href: "/tools/language-score-converter", icon: "languages", title: "語言檢定選校", note: "托福・雅思・日檢直接對照" },
        { href: "/tools/exchange-budget-calculator", icon: "badge-dollar-sign", title: "交換預算試算", note: "12 國模板・匯率情境" },
      ];
      toolsBox.innerHTML = quickTools.map((tool) => `
        <a class="pr-stage-tool-item" href="${tool.href}">
          <span class="pr-chip pr-chip-blue">${icon(tool.icon)}</span>
          <span><strong>${html(tool.title)}</strong><small>${html(tool.note)}</small></span>
          ${icon("arrow-up-right")}
        </a>`).join("");
    }
  }

  function renderUniMarquee(host) {
    const body = host.querySelector("#home-tile-schools");
    if (!body) return;
    const schools = [...(state.supportedUniversities || [])]
      .filter((item) => item.school_name)
      .sort((a, b) => (b.partner_count || 0) - (a.partner_count || 0));
    if (!schools.length) {
      body.innerHTML = emptyTile("各校合作名單資料載入中…", false);
      return;
    }
    const rowA = schools.slice(0, 10);
    const rowB = schools.slice(10, 20).length ? schools.slice(10, 20) : rowA;
    const chipHtml = (item) => `<button type="button" class="pr-uni-chip" data-home-pick-school><span>${html(item.short_name || item.school_name)}</span><b>${formatNumber(item.partner_count || 0)}</b></button>`;
    body.innerHTML = `
      <div class="pr-uni-marquee" aria-label="已收錄之臺灣大學與合作校數量">
        <div class="pr-uni-track">${rowA.map(chipHtml).join("")}${rowA.map(chipHtml).join("")}</div>
        <div class="pr-uni-track is-rev">${rowB.map(chipHtml).join("")}${rowB.map(chipHtml).join("")}</div>
      </div>
      <div class="pr-uni-foot">
        <small class="pr-tile-note">共收錄 ${formatNumber(schools.length)} 所臺灣大專院校</small>
        <button type="button" class="pr-link" data-home-pick-school>選擇我的母校${icon("arrow-right")}</button>
      </div>`;
  }

  function syncStageUrl(host) {
    const urlEl = host.querySelector("#home-stage-url");
    if (!urlEl) return;
    const school = state.dashboard?.school_name || state.homeSchool || "全臺 71 校";
    const labels = {
      search: `uniway.tw/#partners · ${school}`,
      plan: `uniway.tw/#my-application · ${school}`,
      tools: "uniway.tw/tools · 免登入換算工具",
    };
    urlEl.textContent = labels[activeStageTab] || labels.search;
  }

  function switchStageTab(host, tab) {
    if (!tab || !["search", "plan", "tools"].includes(tab)) return;
    activeStageTab = tab;
    host.querySelectorAll("[data-stage-tab]").forEach((btn) => {
      btn.setAttribute("aria-selected", String(btn.dataset.stageTab === tab));
    });
    host.querySelectorAll("[data-stage-panel]").forEach((panel) => {
      panel.hidden = panel.dataset.stagePanel !== tab;
    });
    host.querySelectorAll("[data-stage-rail]").forEach((item) => {
      item.classList.toggle("is-active", item.dataset.stageRail === tab);
    });
    syncStageUrl(host);
  }

  function renderTiles(host) {
    const list = currentPartners();
    renderSearch(host, list);
    renderStage(host, list);
    renderUniMarquee(host);
    renderFit(host, list);
    renderCalendar(host);
    renderDocuments(host, list);
    renderBudget(host, list);
  }

  function render() {
    scheduled = 0;
    const host = root();
    if (!host || !state.supportedUniversities) return;
    const key = JSON.stringify([
      state.supportedUniversities.map((item) => [item.school_name, item.partner_count]), state.homeSchool,
      state.dashboard?.school_name, state.dashboard?.partner_universities?.length, Boolean(land),
      state.account?.id || "", state.account?.application_stage || "", [...(state.applications || [])], Boolean(state.eligibilityProfile),
      localDateKey(), state.calendarEvents?.length || 0, state.destinationProfiles?.length || 0, state.workflowCache?.size || 0,
      state.documentReadiness, state.budgetPlans, state.budgetSchool || "",
    ]);
    if (key === lastKey) return;
    lastKey = key;
    renderSchools(host);
    renderTiles(host);
    renderMaps(host);
    renderNetwork(host);
    const schoolCard = host.querySelector("#home-board-school-description");
    if (schoolCard) schoolCard.textContent = `${activeUniversityProfile().short_name || "校內"}學生的交換申請資訊與討論。`;
    initIcons();
  }

  function schedule() {
    if (scheduled) return;
    scheduled = window.requestAnimationFrame(render);
  }

  // The same address the explore page writes for its own filters, so back and reload behave as usual.
  function goPartners({ q = "", country = "" } = {}) {
    const url = new URL(window.location.href);
    url.hash = "#partners";
    url.searchParams.set("view", "list");
    for (const [key, value] of [["q", q], ["country", country]]) {
      if (value) url.searchParams.set(key, value);
      else url.searchParams.delete(key);
    }
    if (state.homeSchool) url.searchParams.set("home", activeHomeSchool());
    window.UniWayNavigation.pushState({}, "", url);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  }

  function openMap(event) {
    event.preventDefault();
    state.partnerView = "map";
    const url = new URL(window.location.href);
    url.hash = "#partners";
    url.searchParams.set("view", "map");
    if (state.homeSchool) url.searchParams.set("home", activeHomeSchool());
    window.UniWayNavigation.pushState({}, "", url);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  }

  document.addEventListener("click", (event) => {
    const host = root();
    if (!host || !host.contains(event.target)) return;
    const stageTab = event.target.closest("[data-stage-tab]");
    if (stageTab) { switchStageTab(host, stageTab.dataset.stageTab); return; }
    const map = event.target.closest("[data-home-open-map]");
    if (map) { openMap(event); return; }
    if (event.target.closest("[data-home-pick-school]")) { openSchoolOnboarding(); return; }
    const country = event.target.closest("[data-home-country]");
    if (country) goPartners({ country: country.dataset.homeCountry });
  });
  document.addEventListener("pointerover", (event) => {
    const host = root();
    if (!host || !host.contains(event.target)) return;
    const row = event.target.closest("#home-search-rows a.pr-mini-row");
    if (!row) return;
    const match = (row.getAttribute("href") || "").match(/^#school=(.+)$/);
    if (!match) return;
    const name = decodeURIComponent(match[1]);
    if (name && name !== selectedStageSchool) {
      selectedStageSchool = name;
      renderStageDetail(host, currentPartners());
      initIcons();
    }
  }, { passive: true });
  document.addEventListener("submit", (event) => {
    if (event.target.id !== "home-search-form") return;
    event.preventDefault();
    goPartners({ q: event.target.elements.q.value.trim() });
  });

  loadLand();
  // Schools, destination notes and a signed-in student's saved data arrive at different times; the render key makes this cheap.
  window.setInterval(() => { const host = root(); if (host && !host.hidden && !document.hidden) schedule(); }, 1500);
  return { render: schedule };
})();
