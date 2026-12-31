/* 我的申請 as the student's own space: the side menu shared by its pages, the sign-in page shown instead of them, and the
   student's own dates on its first page. */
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
    "survival-pack": "results",
    "comeback-plan": "results",
  };
  const $ = (selector, root = document) => root.querySelector(selector);
  const rail = () => $("#member-rail");
  const pageOf = (hash) => (/^#application-form=/.test(hash) ? "application-form" : String(hash || "").replace(/^#/, "").split(/[?&=]/)[0]);
  let page = null;

  // ---------- Sign-in page ----------
  function gate(hash) {
    return !state.account && MEMBER_PAGES.has(pageOf(stripHashParams(hash)));
  }

  // The picture behind it (gradient-ascii.js) is fetched for a signed-out visitor who is on this page or about to open it.
  // A gradient in its colours stands there from the first moment, so nobody waits for the picture.
  let sky = null;
  let skyScript = null;
  function loadSky() {
    skyScript ||= new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "/static/gradient-ascii.js?v=20261230-rise-1";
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
    const plain = () => { own.picture = null; host.classList.remove("is-open"); host.classList.add("is-plain"); };
    loadSky().then(() => {
      if (sky !== own) return;
      own.picture = window.UniWayGradientAscii.mount(host, { calm: () => [...document.querySelectorAll(".member-gate-main, .member-gate-open, .site-data-note")], onOpen: () => host.classList.add("is-open"), onLost: plain });
      if (own.picture) rest();
      else plain();
    }).catch(plain);
  }

  // Pointing at something that leads here is enough to fetch it: by the time of the click it is there.
  function expectGate(event) {
    if (skyScript || state.authRestoreState !== "anonymous") return;
    const link = event.target.closest?.("a[href*='#'], [data-sign-in]");
    if (link && (link.matches("[data-sign-in]") || gate(link.hash))) loadSky().catch(() => {});
  }
  ["pointerover", "pointerdown", "focusin"].forEach((type) => document.addEventListener(type, expectGate, { passive: true }));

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
    // Nothing on this page waits for the rest of the app, so the loading screen does not either.
    window.UniWaySplash?.done();
    const picked = activeSchoolSelections().size;
    const html = `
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
    if (host.firstElementChild?.gateHtml === html) return; // drawn again while the app starts: keep the focus where it is
    host.innerHTML = html;
    host.firstElementChild.gateHtml = html;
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

  // On a wide screen the menu folds to its icons and gives the page the room. The choice belongs to this device.
  const FOLD_KEY = "uniway-member-rail";
  let folded = false;
  try { folded = localStorage.getItem(FOLD_KEY) === "folded"; } catch { /* storage is blocked: the menu starts open */ }
  function renderFold() {
    document.body.classList.toggle("rail-folded", folded);
    const button = $("#rail-fold");
    button?.setAttribute("aria-expanded", String(!folded));
    button?.setAttribute("title", folded ? "展開選單" : "收起選單");
  }
  renderFold();

  function renderRail() {
    const node = rail();
    if (!node) return;
    const area = AREAS[page] || "";
    const visible = Boolean(state.account && area);
    node.hidden = !visible;
    document.body.classList.toggle("member-space", visible);
    if (!visible) return;
    node.querySelectorAll(".member-rail-list [data-member-area]").forEach((link) => {
      const current = link.dataset.memberArea === area;
      if (current) {
        link.setAttribute("aria-current", "page");
        $(".member-rail-toggle > span", node).textContent = link.textContent.trim();
      } else link.removeAttribute("aria-current");
    });
  }

  // ---------- First page ----------
  // The page shows each thing once: the plan's progress in its header, one task to do, the next dates, the checklist.
  // application-path.js draws all of it but the dates in the student's own calendar, which are read from the account here.
  let drawing = 0;
  function dates() {
    if (drawing || !$("#member-dates")) return;
    drawing = requestAnimationFrame(() => {
      drawing = 0;
      const node = $("#member-dates");
      if (!node || !state.account) return;
      const events = calendarDisplayEvents()
        .filter((event) => event.status !== "ready" && calendarDaysUntil(event.date) >= 0 && !(event.origin === "official" && event.date === node.dataset.official)) // that one is right above
        .slice(0, 3);
      const html = events.length
        ? `<h3>你的日曆</h3><ul>${events.map((event) => `<li><a href="${escapeHtml(event.workspaceTaskHref || "#calendar")}"><time datetime="${escapeHtml(event.date)}">${formatCalendarDate(event.date, { month: "numeric", day: "numeric" })}</time><strong>${escapeHtml(event.title)}</strong><small${calendarDaysUntil(event.date) <= 14 ? ' class="is-soon"' : ""}>${calendarCountdownLabel(event.date)}</small></a></li>`).join("")}</ul>`
        : "";
      if (node.memberHtml === html) return;
      node.memberHtml = html;
      node.innerHTML = html;
      node.hidden = !html;
    });
  }

  function refresh() {
    renderRail();
    renderGate();
    dates();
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
    if (event.target.closest("#rail-fold")) {
      folded = !folded;
      try { localStorage.setItem(FOLD_KEY, folded ? "folded" : "open"); } catch { /* it still folds for this visit */ }
      renderFold();
      return;
    }
    const toggle = event.target.closest(".member-rail-toggle");
    if (toggle) {
      const open = toggle.getAttribute("aria-expanded") !== "true";
      toggle.setAttribute("aria-expanded", String(open));
      rail().classList.toggle("is-open", open);
      return;
    }
    if (rail()?.classList.contains("is-open") && !event.target.closest("#member-rail")) closeMenu();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !rail()?.classList.contains("is-open")) return;
    closeMenu();
    $(".member-rail-toggle", rail()).focus();
  });

  /** Whether this address is a page of the space. */
  const owns = (hash) => Object.hasOwn(AREAS, pageOf(stripHashParams(hash)));

  return { gate, owns, show, refresh, dates };
})();
