/* 我的申請 as the student's own space: the side menu shared by its pages, the sign-in page shown instead of them, and the
   dashboard on its first page. Every number is read from the account; an empty account shows 0. */
window.UniWayMemberSpace = (() => {
  "use strict";
  // One entry in the menu covers a group of pages; the pages inside a group are tabs at the top of the page itself.
  const AREAS = {
    "my-application": "progress",
    overview: "progress",
    calendar: "schedule",
    deadlines: "schedule",
    budget: "schedule",
    scholarships: "schedule",
    favorites: "selection",
    advisor: "selection",
    eligibility: "selection",
    "application-center": "documents",
    "application-form": "documents",
    "document-check": "documents",
    "writing-assistant": "documents",
    documents: "documents",
    "doc-review": "documents",
    "survival-pack": "survival-pack",
    "comeback-plan": "comeback-plan",
  };
  const $ = (selector, root = document) => root.querySelector(selector);
  const rail = () => $("#member-rail");
  const pageOf = (hash) => (/^#application-form=/.test(hash) ? "application-form" : String(hash || "").replace(/^#/, "").split(/[?&=]/)[0]);
  let page = null;
  let services = null; // { accountId, orders, bookings, pass } once read

  // ---------- Sign-in page ----------
  function gate(hash) {
    return !state.account && MEMBER_PAGES.has(pageOf(stripHashParams(hash)));
  }

  // The picture behind it (gradient-ascii.js) is fetched and drawn only while a signed-out visitor is on this page.
  let sky = null;
  let skyScript = null;
  function loadSky() {
    skyScript ||= new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "/static/gradient-ascii.js?v=20261230-sky-1";
      script.onload = resolve;
      script.onerror = () => { script.remove(); skyScript = null; reject(new Error("gradient-ascii script")); };
      document.head.append(script);
    });
    return skyScript;
  }

  function showSky(on) {
    document.body.classList.toggle("gate-sky-on", on);
    if (!on) {
      sky?.dialog.disconnect();
      sky?.picture?.dispose();
      sky?.host.remove();
      sky = null;
      return;
    }
    if (sky) return;
    const host = document.createElement("div");
    host.className = "gate-sky";
    host.setAttribute("aria-hidden", "true");
    document.body.append(host);
    const own = { host, picture: null, dialog: null };
    const authDialog = $("#auth-dialog");
    // the sign-in window blurs what is behind it, so nothing there needs to move
    const rest = () => own.picture?.pause(!authDialog.hidden);
    own.dialog = new MutationObserver(rest);
    own.dialog.observe(authDialog, { attributes: true, attributeFilter: ["hidden"] });
    sky = own;
    const plain = () => { own.picture = null; host.classList.add("is-plain"); };
    // not before the loading screen is gone: it would hide the opening, and the page comes first
    loadSky().then(() => appReady).then(() => {
      if (sky !== own) return;
      own.picture = window.UniWayGradientAscii.mount(host, { lift: 0.2, onLost: plain });
      if (own.picture) rest();
      else plain();
    }).catch(plain);
  }

  function renderGate() {
    const host = $("#member-gate");
    const shown = Boolean(host) && page === "member-gate";
    showSky(shown && state.authRestoreState === "anonymous");
    if (!shown) return;
    const target = pageOf(stripHashParams());
    const name = target === "my-application" ? "" : UNIVERSITY_PAGE_TITLES[target] || "";
    if (state.authRestoreState === "pending") {
      host.innerHTML = '<div class="member-gate is-waiting"><h1 id="member-gate-title" class="member-gate-title">正在確認登入狀態…</h1></div>';
      return;
    }
    if (state.authRestoreState === "unavailable") {
      host.innerHTML = '<div class="member-gate is-waiting"><h1 id="member-gate-title" class="member-gate-title">目前連不上伺服器</h1><p>無法確認你的登入狀態，所以先不顯示私人資料。恢復連線後會自動重試。</p></div>';
      return;
    }
    const picked = activeSchoolSelections().size;
    host.innerHTML = `
      <div class="member-gate">
        <div class="member-gate-main">
          <h1 id="member-gate-title" class="member-gate-title">${name && name !== "我的申請" ? `登入後使用${escapeHtml(name)}` : "登入後開啟我的申請"}</h1>
          <p>這裡是你自己的空間。申請進度、收藏的學校、文件和期限都存在你的帳號裡，換裝置登入也接得上。</p>
          ${picked ? `<p class="member-gate-picks">你在這台裝置選了 ${picked} 所學校，登入後會放進你的收藏。</p>` : ""}
          <div class="member-gate-actions">
            <button type="button" class="md-btn md-btn-filled md-primary" data-gate-auth="login">登入</button>
            <button type="button" class="md-btn md-btn-outline md-secondary" data-gate-auth="register">建立帳號</button>
          </div>
        </div>
        <nav class="member-gate-open" aria-labelledby="member-gate-open-title">
          <h2 id="member-gate-open-title">不用登入就能看</h2>
          <ul>
            <li><a href="#partners"><i data-lucide="search" aria-hidden="true"></i><span><strong>學校搜尋</strong><small>合作學校、名額與語言門檻</small></span></a></li>
            <li><a href="#credit-map"><i data-lucide="map" aria-hidden="true"></i><span><strong>學分抵免地圖</strong><small>其他同學的抵免結果</small></span></a></li>
            <li><a href="#deadlines"><i data-lucide="calendar-clock" aria-hidden="true"></i><span><strong>官方期限</strong><small>各校公告的截止日</small></span></a></li>
            <li><a href="#forum"><i data-lucide="messages-square" aria-hidden="true"></i><span><strong>論壇</strong><small>心得、學長姐與二手轉讓</small></span></a></li>
          </ul>
        </nav>
      </div>`;
    initIcons(host);
  }

  function gateReason() {
    const name = UNIVERSITY_PAGE_TITLES[pageOf(stripHashParams())];
    return name ? `登入後接著使用${name}。` : "";
  }

  // ---------- Menu ----------
  function closeMenu() {
    const toggle = $(".member-rail-toggle", rail());
    toggle?.setAttribute("aria-expanded", "false");
    rail()?.classList.remove("is-open");
  }

  function renderRail() {
    const node = rail();
    if (!node) return;
    const area = AREAS[page] || "";
    const visible = Boolean(state.account && area);
    node.hidden = !visible;
    document.body.classList.toggle("member-space", visible);
    if (!visible) return;
    const profile = state.account;
    const name = profile.display_name || "我的帳號";
    $(".member-rail-name", node).textContent = name;
    $(".member-rail-school", node).textContent = state.homeSchool ? activeHomeSchool() : "尚未選擇母校";
    $(".member-rail-avatar", node).innerHTML = profile.avatar_url
      ? `<img src="${escapeHtml(profile.avatar_url)}" alt="" referrerpolicy="no-referrer" />`
      : escapeHtml([...name][0] || "");
    node.querySelectorAll(".member-rail-list [data-member-area]").forEach((link) => {
      const current = link.dataset.memberArea === area;
      if (current) {
        link.setAttribute("aria-current", "page");
        $(".member-rail-toggle > span", node).textContent = link.textContent.trim();
      } else link.removeAttribute("aria-current");
    });
  }

  // ---------- First page ----------
  // Everything here is read from the signed-in account. A list that is still loading or could not be read says so; it
  // never shows 0 in place of "not known yet".
  function upcomingEvents() {
    return calendarDisplayEvents().filter((event) => event.status !== "ready" && calendarDaysUntil(event.date) >= 0);
  }

  function vaultFiles() {
    if (!state.entitlements || state.privateVaultLoading) return { state: "loading", items: [] };
    if (state.privateVaultError) return { state: "error", items: [] };
    return { state: "ready", items: state.privateVault.items || [] };
  }

  function figure({ tag = "a", attrs, icon, tone, label, value, unit, note }) {
    return `<${tag} class="member-figure" ${attrs}><span class="member-figure-icon" data-tone="${tone}"><i data-lucide="${icon}" aria-hidden="true"></i></span><span class="member-figure-label">${label}</span><strong>${value}<small>${unit}</small></strong><span class="member-figure-note">${escapeHtml(note)}</span></${tag}>`;
  }

  function figuresHtml() {
    const events = upcomingEvents();
    const favorites = activeSchoolSelections().size;
    const vault = vaultFiles();
    const unread = state.notificationUnreadCount || 0;
    const vaultNote = { loading: "讀取中", error: "暫時讀不到" }[vault.state] || (vault.items.length ? `共 ${formatVaultBytes(state.privateVault.total_bytes)}` : "還沒有上傳");
    return [
      figure({ attrs: 'href="#favorites"', icon: "heart", tone: "rose", label: "收藏學校", value: favorites, unit: "所", note: favorites ? "比較與排志願" : "還沒有收藏" }),
      figure({ attrs: 'href="#calendar"', icon: "calendar-range", tone: "blue", label: "近期日程", value: events.length, unit: "項", note: events.length ? `最近一項：${calendarCountdownLabel(events[0].date)}` : "日曆還是空的" }),
      figure({ attrs: 'href="#documents"', icon: "folder", tone: "amber", label: "文件庫", value: vault.state === "ready" ? vault.items.length : "—", unit: "份", note: vaultNote }),
      figure({ tag: "button", attrs: 'type="button" data-member-notifications', icon: "bell", tone: "violet", label: "未讀通知", value: unread, unit: "則", note: unread ? "打開通知" : "都看過了" }),
    ].join("");
  }

  // Share of the plan's tasks by state. The three parts add up to the plan's own total, the number in 準備完成.
  function donutHtml(plan) {
    const parts = [
      { id: "done", name: "已完成", value: plan.done },
      { id: "started", name: "進行中", value: plan.started },
      { id: "todo", name: "還沒開始", value: plan.total - plan.done - plan.started },
    ];
    const radius = 54;
    const around = 2 * Math.PI * radius;
    const gap = parts.filter((part) => part.value).length > 1 ? 3 : 0;
    const share = (part) => Math.round((part.value / plan.total) * 100);
    let offset = 0;
    const arcs = parts.filter((part) => part.value).map((part) => {
      const length = (part.value / plan.total) * around;
      const arc = `<circle class="member-arc" data-part="${part.id}" cx="70" cy="70" r="${radius}" stroke-dasharray="${Math.max(length - gap, 1).toFixed(2)} ${around.toFixed(2)}" stroke-dashoffset="${(-offset).toFixed(2)}"><title>${part.name} ${part.value} 項，${share(part)}%</title></circle>`;
      offset += length;
      return arc;
    }).join("");
    return `<section class="member-card member-states" aria-labelledby="member-states-title">
        <h2 id="member-states-title">項目狀態</h2>
        <div class="member-donut"><svg viewBox="0 0 140 140" aria-hidden="true">${arcs}</svg><p><span>準備項目</span><strong>${plan.total}</strong></p></div>
        <ul class="member-legend">${parts.map((part) => `<li><i data-part="${part.id}" aria-hidden="true"></i><span>${part.name}</span><span>${part.value} 項</span><b>${share(part)}%</b></li>`).join("")}</ul>
        ${plan.waiting ? `<p class="member-waiting"><i data-lucide="lock-keyhole" aria-hidden="true"></i>${plan.waiting} 項要先完成前面的步驟</p>` : ""}
      </section>`;
  }

  function stagesHtml(plan) {
    return `<section class="member-card member-stages" aria-labelledby="member-stages-title">
        <h2 id="member-stages-title">各階段進度</h2>
        <ul>${plan.stages.map((stage) => `<li><button type="button" data-open-stage="${escapeHtml(stage.title)}" aria-label="${escapeHtml(stage.title)}，完成 ${stage.done} 項，進行中 ${stage.started} 項，共 ${stage.total} 項。查看這個階段">
            <span class="member-stage-name">${escapeHtml(stage.title)}</span>
            <span class="member-bar" title="已完成 ${stage.done} 項，進行中 ${stage.started} 項，共 ${stage.total} 項">${stage.done ? `<i data-part="done" style="flex-grow:${stage.done}"></i>` : ""}${stage.started ? `<i data-part="started" style="flex-grow:${stage.started}"></i>` : ""}${stage.total > stage.done + stage.started ? `<i data-part="todo" style="flex-grow:${stage.total - stage.done - stage.started}"></i>` : ""}</span>
            <span class="member-stage-count">${stage.done} / ${stage.total}</span>
          </button></li>`).join("")}</ul>
      </section>`;
  }

  function sideCard(title, action, body) {
    return `<section class="member-card"><header><h2>${title}</h2>${action}</header>${body}</section>`;
  }

  function datesCard() {
    const events = upcomingEvents().slice(0, 4);
    const body = events.length
      ? `<ul class="member-dates">${events.map((event) => {
          const date = parseLocalDate(event.date);
          const soon = calendarDaysUntil(event.date) <= 14;
          return `<li><a href="${escapeHtml(event.workspaceTaskHref || "#calendar")}"><time datetime="${escapeHtml(event.date)}"><b>${date.getDate()}</b>${date.getMonth() + 1} 月</time><span><strong>${escapeHtml(event.title)}</strong><small${soon ? ' class="is-soon"' : ""}>${calendarCountdownLabel(event.date)}</small></span></a></li>`;
        }).join("")}</ul>`
      : '<p class="member-none">日曆還是空的。加入截止日後，最近的幾項會出現在這裡。</p>';
    return sideCard("近期日程", '<a href="#calendar">看日曆</a>', body);
  }

  function noticesCard() {
    const items = (state.notifications || []).slice(0, 4);
    const body = items.length
      ? `<ul class="member-notices">${items.map((item) => `<li${item.read_at ? "" : ' class="is-unread"'}><a href="${escapeHtml(notificationActionUrl(item))}" data-open-notification="${escapeHtml(item.id)}"><strong>${escapeHtml(item.title)}</strong><small>${item.read_at ? "" : "未讀，"}${escapeHtml(formatDateOnly(item.created_at))}</small></a></li>`).join("")}</ul>`
      : '<p class="member-none">目前沒有通知。官方規定或期限有變動時會通知你。</p>';
    return sideCard("最近通知", '<button type="button" data-member-notifications>看全部</button>', body);
  }

  function filesCard() {
    const vault = vaultFiles();
    const latest = (item) => (item.versions || []).at(-1) || {};
    const kind = (name) => (/\.([a-z0-9]{2,4})$/i.exec(name || "")?.[1] || "檔案").toUpperCase();
    const body = vault.state !== "ready"
      ? `<p class="member-none">${vault.state === "error" ? "暫時讀不到文件，請稍後再試。" : "讀取中"}</p>`
      : vault.items.length
        ? `<ul class="member-files">${vault.items.slice(0, 3).map((item) => `<li><a href="#documents"><span class="member-file-kind" aria-hidden="true">${escapeHtml(kind(latest(item).file_name))}</span><span><strong>${escapeHtml(item.label)}</strong><small>${escapeHtml(vaultCategoryLabel(item.category))}，${formatVaultBytes(latest(item).size_bytes)}</small></span></a></li>`).join("")}</ul>`
        : '<p class="member-none">還沒有文件。上傳的檔案會加密，只有你看得到。</p>';
    return sideCard("我的文件", '<a href="#documents">打開文件庫</a>', body);
  }

  function servicesCard() {
    const known = services && services.accountId === state.account?.id ? services : null;
    const count = (value, unit) => (known && value !== null ? `${value} ${unit}` : "—");
    const pass = known?.pass?.is_active ? `剩 ${Number(known.pass.days_remaining) || 0} 天` : known?.pass ? "未開通" : "—";
    return `<section class="member-card"><header><h2>找人幫忙</h2></header>
      <ul class="member-services">
        <li><a href="#doc-review"><i data-lucide="file-check-2" aria-hidden="true"></i><span><strong>文件健檢站</strong><small>專人批註，48 小時交件</small></span><b>${count(known?.orders, "筆")}</b></a></li>
        <li><button type="button" data-member-bookings><i data-lucide="calendar-check" aria-hidden="true"></i><span><strong>學長姐預約</strong><small>30 分鐘一對一</small></span><b>${count(known?.bookings, "筆")}</b></button></li>
        <li><button type="button" data-member-pass><i data-lucide="sparkles" aria-hidden="true"></i><span><strong>申請季通行證</strong><small>NT$490，一次付費用 120 天</small></span><b>${pass}</b></button></li>
      </ul></section>`;
  }

  async function loadServices({ force = false } = {}) {
    const accountId = state.account?.id;
    if (!accountId || (!force && services?.accountId === accountId)) return;
    services = { accountId, orders: null, bookings: null, pass: null };
    const read = (url) => fetchJson(url).catch(() => null);
    const size = (data) => (Array.isArray(data) ? data.length : Array.isArray(data?.items) ? data.items.length : Array.isArray(data?.bookings) ? data.bookings.length : null);
    const [orders, bookings, pass] = await Promise.all([
      read("/api/services/document-review/orders"),
      read("/api/services/mentors/bookings"),
      read("/api/services/season-pass"),
    ]);
    if (state.account?.id !== accountId) return;
    services = { accountId, orders: size(orders), bookings: size(bookings), pass };
    figures();
  }

  // Redrawn whenever one of its sources changes, but only when the result differs, so focus and hover survive.
  function draw(selector, html) {
    const node = $(selector);
    if (!node || node.hidden || node.memberHtml === html) return;
    const focused = node.contains(document.activeElement) ? [...node.querySelectorAll("a, button")].indexOf(document.activeElement) : -1;
    node.memberHtml = html;
    node.innerHTML = html;
    initIcons(node);
    if (focused >= 0) node.querySelectorAll("a, button")[focused]?.focus({ preventScroll: true });
  }

  let drawing = 0;
  function figures() {
    if (drawing || !$("#member-figures") || $("#member-figures").hidden) return;
    drawing = requestAnimationFrame(() => {
      drawing = 0;
      if (!state.account) return;
      draw("#member-figures", figuresHtml());
      draw("#member-aside", datesCard() + noticesCard() + filesCard() + servicesCard());
    });
  }

  // application-path.js calls this whenever it redraws: with the open plan's counts, or without them on the empty page.
  function overview(visible, plan = null) {
    const show = Boolean(visible && state.account);
    const charts = Boolean(show && plan?.total);
    $("#application-path #main")?.classList.toggle("is-overview", show);
    [["#member-figures", show], ["#member-aside", show], ["#member-charts", charts]].forEach(([selector, on]) => {
      const node = $(selector);
      if (node) node.hidden = !on;
    });
    if (!show) return;
    if (charts) draw("#member-charts", stagesHtml(plan) + donutHtml(plan));
    figures();
    void loadServices();
  }

  function refresh() {
    if (services && services.accountId !== state.account?.id) services = null;
    renderRail();
    renderGate();
    figures();
  }

  function show(nextPage) {
    page = nextPage;
    closeMenu();
    renderRail();
    renderGate();
  }

  document.addEventListener("click", async (event) => {
    const auth = event.target.closest("[data-gate-auth]");
    if (auth) return openAuthDialog(auth.dataset.gateAuth, { reason: gateReason() });
    const toggle = event.target.closest(".member-rail-toggle");
    if (toggle) {
      const open = toggle.getAttribute("aria-expanded") !== "true";
      toggle.setAttribute("aria-expanded", String(open));
      rail().classList.toggle("is-open", open);
      return;
    }
    if (rail()?.classList.contains("is-open") && !event.target.closest("#member-rail")) closeMenu();
    if (event.target.closest("[data-member-notifications]")) {
      event.stopPropagation();
      document.querySelector("#notification-button")?.click();
      return;
    }
    const service = event.target.closest("[data-member-bookings], [data-member-pass]");
    if (!service) return;
    service.disabled = true;
    try {
      await loadServicePanels();
      if (service.matches("[data-member-pass]")) await window.UniWayServices.openSeasonPass(serviceContext());
      else await window.UniWayServices.openBookings(serviceContext());
    } catch (_) {
      announce("沒有連上，請再試一次。", "error", true);
    } finally {
      service.disabled = false;
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !rail()?.classList.contains("is-open")) return;
    closeMenu();
    $(".member-rail-toggle", rail()).focus();
  });
  window.addEventListener("uniway:services-changed", () => void loadServices({ force: true }));

  return { gate, show, refresh, overview, figures };
})();
