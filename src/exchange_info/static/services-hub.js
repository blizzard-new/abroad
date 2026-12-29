/* ==========================================================================
   UniWay Services Hub — Midone UI Client Workspace
   Clean 7-Service Platform Workspace + Modern Web Guidance Accessibility
   ========================================================================== */
(() => {
  "use strict";

  const THEME_KEY = "exchange-guide-theme";
  const VALID_MODULES = [
    "credit-map",
    "doc-review",
    "shell-market",
    "comeback-plan",
    "mentors",
    "oia-portal",
    "survival-pack",
  ];

  const MODULE_TITLES = {
    "credit-map": "學分抵免地圖",
    "doc-review": "文件健檢站",
    "shell-market": "換殼市集",
    "comeback-plan": "落選復活計畫",
    "mentors": "學長姐領航",
    "oia-portal": "國際處後台",
    "survival-pack": "落地生存包",
  };

  const DEFAULT_SCHOOLS = [
    { id: "cgu", school_name: "長庚大學", short_name: "長庚" },
    { id: "ntu", school_name: "國立臺灣大學", short_name: "臺大" },
    { id: "nccu", school_name: "國立政治大學", short_name: "政大" },
    { id: "ntpu", school_name: "國立臺北大學", short_name: "北大" },
    { id: "ncu", school_name: "國立中央大學", short_name: "中央" },
    { id: "ncku", school_name: "國立成功大學", short_name: "成大" },
    { id: "nycu", school_name: "國立陽明交通大學", short_name: "陽明交大" },
    { id: "nthu", school_name: "國立清華大學", short_name: "清大" },
    { id: "ntnu", school_name: "國立臺灣師範大學", short_name: "師大" },
    { id: "nsysu", school_name: "國立中山大學", short_name: "中山" },
    { id: "nchu", school_name: "國立中興大學", short_name: "中興" },
    { id: "ccu", school_name: "國立中正大學", short_name: "中正" },
    { id: "fju", school_name: "天主教輔仁大學", short_name: "輔大" },
    { id: "scu", school_name: "東吳大學", short_name: "東吳" },
    { id: "tku", school_name: "淡江大學", short_name: "淡江" },
    { id: "ntust", school_name: "國立臺灣科技大學", short_name: "臺科大" },
    { id: "ntut", school_name: "國立臺北科技大學", short_name: "北科大" },
    { id: "cycu", school_name: "中原大學", short_name: "中原" },
    { id: "yzu", school_name: "元智大學", short_name: "元智" },
    { id: "fcu", school_name: "逢甲大學", short_name: "逢甲" },
  ];

  const state = {
    activeModule: "credit-map",
    selectedSchoolId: "cgu",
    oiaSchoolId: "cgu",
    schools: [...DEFAULT_SCHOOLS],
    user: null,
    seasonPass: { is_active: false, status: "inactive", price_ntd: 490, duration_days: 120 },
    loadedModules: new Set(),
    creditCases: [],
    reviewOrders: [],
    lastPrecheckDraft: "",
    lastPrecheckFileName: "",
    drInputMode: "file",
    shellListings: [],
    mentors: [],
    mentorBookings: [],
    survivalPlan: null,
  };

  /* ---------- Utilities ---------- */
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  function esc(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function safeHref(url) {
    const raw = String(url || "").trim();
    if (!raw) return "";
    if (raw.startsWith("/") || raw.startsWith("https://") || raw.startsWith("http://")) {
      return raw;
    }
    return "";
  }

  function refreshIcons() {
    if (window.lucide && typeof window.lucide.createIcons === "function") {
      window.lucide.createIcons();
    }
  }

  function debounce(fn, delay = 220) {
    let timer;
    return (...args) => {
      clearTimeout(timer);
      timer = setTimeout(() => fn(...args), delay);
    };
  }

  function formatDateShort(iso) {
    if (!iso) return "—";
    const s = String(iso);
    if (/^\d{4}-\d{2}-\d{2}/.test(s)) return s.slice(0, 10);
    const d = new Date(s);
    if (Number.isNaN(d.getTime())) return s;
    return d.toISOString().slice(0, 10);
  }

  function formatNtd(amount) {
    const num = Number(amount);
    if (!Number.isFinite(num)) return "NT$0";
    return `NT$${Math.round(num).toLocaleString("zh-Hant")}`;
  }

  function formatSlaCountdown(dueIso, status) {
    if (status === "delivered") return "已交付";
    if (status === "pending_payment") return "待付款確認後起算 48h";
    if (!dueIso) return "48 小時內交件";
    const diffMs = new Date(dueIso).getTime() - Date.now();
    if (Number.isNaN(diffMs)) return formatDateShort(dueIso);
    if (diffMs <= 0) return "即將交付（已達時限）";
    const totalMins = Math.floor(diffMs / 60000);
    const hrs = Math.floor(totalMins / 60);
    const mins = totalMins % 60;
    return `剩餘 ${hrs} 小時 ${mins} 分`;
  }

  function showToast(message, tone = "default") {
    const region = $("#md-toast-region");
    if (!region) return;
    const item = document.createElement("div");
    item.className = "md-toast";
    item.dataset.tone = tone;
    item.textContent = message;
    region.appendChild(item);
    setTimeout(() => {
      item.remove();
    }, 4200);
  }

  function parseApiError(data, fallback) {
    if (!data) return fallback;
    if (typeof data.detail === "string" && data.detail.trim()) return data.detail;
    if (Array.isArray(data.detail) && data.detail.length) {
      return data.detail
        .map((err) => err.msg || err.message || String(err))
        .filter(Boolean)
        .join("；");
    }
    if (typeof data.message === "string" && data.message.trim()) return data.message;
    return fallback;
  }

  async function apiRequest(url, options = {}) {
    const opts = {
      credentials: "same-origin",
      ...options,
    };
    const res = await fetch(url, opts);
    if (res.status === 204) return null;
    let payload = null;
    const contentType = res.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      payload = await res.json().catch(() => null);
    } else {
      const text = await res.text().catch(() => "");
      payload = text ? { detail: text } : null;
    }
    if (!res.ok) {
      const err = new Error(parseApiError(payload, `請求失敗（${res.status}）`));
      err.status = res.status;
      err.payload = payload;
      throw err;
    }
    return payload;
  }

  /* ---------- Modern Web Guidance: Top-Layer Dialog Exit & Safari Light-Dismiss ---------- */
  let supportsDisplayTransition;
  function canTransitionDisplay() {
    if (supportsDisplayTransition !== undefined) return supportsDisplayTransition;
    if (!window.CSS?.supports?.("transition-behavior", "allow-discrete") || !document.body) {
      return false;
    }
    const probe = document.createElement("div");
    probe.style.cssText = "transition: display 1s allow-discrete !important; display: block;";
    document.body.appendChild(probe);
    getComputedStyle(probe).display;
    probe.style.display = "none";
    supportsDisplayTransition = getComputedStyle(probe).display === "block";
    probe.remove();
    return supportsDisplayTransition;
  }

  function supportsTopLayerExit() {
    return Boolean(window.CSS?.supports?.("overlay", "auto") && canTransitionDisplay());
  }

  async function closeDialog(dialog) {
    if (!dialog || !dialog.open) return;
    if (!supportsTopLayerExit()) {
      dialog.setAttribute("data-closing", "");
      const animations = typeof dialog.getAnimations === "function"
        ? dialog.getAnimations({ subtree: true })
        : [];
      if (animations.length > 0) {
        await Promise.race([
          Promise.allSettled(animations.map((a) => a.finished)),
          new Promise((resolve) => setTimeout(resolve, 600)),
        ]);
      }
      if (!dialog.hasAttribute("data-closing")) return;
      dialog.removeAttribute("data-closing");
    }
    dialog.close();
  }

  function openDialog(dialog) {
    if (!dialog) return;
    dialog.removeAttribute("data-closing");
    if (!dialog.open) {
      dialog.showModal();
    }
    refreshIcons();
  }

  function initDialogs() {
    const supportsClosedBy = "closedBy" in HTMLDialogElement.prototype;
    $$("dialog.md-dialog, dialog.md-sheet").forEach((dialog) => {
      // Animate native cancel (Esc / closedby light-dismiss) cleanly on fallback browsers
      dialog.addEventListener("cancel", (event) => {
        if (!supportsTopLayerExit()) {
          event.preventDefault();
          closeDialog(dialog);
        }
      });

      // Mandatory Safari fallback for <dialog closedby="any">
      if (!supportsClosedBy) {
        dialog.addEventListener("click", (event) => {
          if (event.target !== dialog) return;
          const rect = dialog.getBoundingClientRect();
          const inside =
            rect.top <= event.clientY &&
            event.clientY <= rect.top + rect.height &&
            rect.left <= event.clientX &&
            event.clientX <= rect.left + rect.width;
          if (!inside) {
            closeDialog(dialog);
          }
        });
      }

      dialog.querySelectorAll("[data-close-dialog]").forEach((btn) => {
        btn.addEventListener("click", () => closeDialog(dialog));
      });
    });
  }

  /* ---------- Modern Web Guidance: Post-Interaction Form Validation & ARIA Sync ---------- */
  function initFormValidation() {
    const announcer = document.createElement("div");
    announcer.setAttribute("aria-live", "polite");
    announcer.classList.add("visually-hidden");
    document.body.appendChild(announcer);

    let announceTimer;
    let announcedField = null;
    const flagged = new WeakSet();
    const announced = new WeakSet();
    const dirtyState = new WeakMap();
    const nativeUserInvalid = CSS.supports("selector(:user-invalid)");

    const spokenText = (node) => {
      const copy = node.cloneNode(true);
      copy.querySelectorAll('[aria-hidden="true"]').forEach((n) => n.remove());
      copy.querySelectorAll('[role="img"][aria-label]').forEach((n) => {
        n.replaceWith(`${n.getAttribute("aria-label")}：`);
      });
      return copy.textContent.replace(/\s+/g, " ").trim();
    };

    const linkError = (el, shown) => {
      const errorId = el.dataset.error;
      if (!errorId) return;
      const ids = (el.getAttribute("aria-describedby") || "")
        .split(/\s+/)
        .filter((id) => id && id !== errorId);
      if (shown) ids.push(errorId);
      if (ids.length) el.setAttribute("aria-describedby", ids.join(" "));
      else el.removeAttribute("aria-describedby");
    };

    const announceError = (el) => {
      const errorEl = el.dataset.error ? document.getElementById(el.dataset.error) : null;
      if (!errorEl) return;
      const label = el.labels?.[0] ? `${spokenText(el.labels[0])}：` : "";
      clearTimeout(announceTimer);
      announcer.textContent = "";
      announcedField = el;
      announceTimer = setTimeout(() => {
        announcer.textContent = label + spokenText(errorEl);
      }, 450);
    };

    const syncAria = (el, shouldAnnounce = false) => {
      if (!el || !el.matches?.("input, select, textarea")) return;
      const invalid = nativeUserInvalid
        ? el.matches(":user-invalid")
        : el.classList.contains("user-invalid-fallback");
      if (invalid) {
        if (shouldAnnounce && !announced.has(el)) {
          announceError(el);
          announced.add(el);
        }
        el.setAttribute("aria-invalid", "true");
        linkError(el, true);
        flagged.add(el);
      } else if (flagged.has(el) || el.getAttribute("aria-invalid") !== "true") {
        el.setAttribute("aria-invalid", "false");
        linkError(el, false);
        flagged.delete(el);
        announced.delete(el);
        if (announcedField === el) {
          clearTimeout(announceTimer);
          announcer.textContent = "";
        }
      }
    };

    $$("input, select, textarea").forEach((el) => syncAria(el));

    if (!nativeUserInvalid) {
      const updateFallback = (input) => {
        const isValid = input.validity.valid;
        input.classList.toggle("user-invalid-fallback", !isValid);
        input.classList.toggle("user-valid-fallback", isValid);
      };
      document.addEventListener("input", (e) => {
        const el = e.target;
        if (!el.checkValidity) return;
        const st = dirtyState.get(el) || { interacted: false, blurred: false };
        st.interacted = true;
        dirtyState.set(el, st);
        if (st.blurred) updateFallback(el);
      });
      document.addEventListener("blur", (e) => {
        const el = e.target;
        if (!el.checkValidity) return;
        const st = dirtyState.get(el) || { interacted: false, blurred: false };
        st.blurred = true;
        dirtyState.set(el, st);
        if (st.interacted) updateFallback(el);
      }, true);
      document.addEventListener("invalid", (e) => {
        if (!e.target.checkValidity) return;
        dirtyState.set(e.target, { interacted: true, blurred: true });
        updateFallback(e.target);
      }, true);
    }

    document.addEventListener("blur", (e) => syncAria(e.target, true), true);
    document.addEventListener("input", (e) => {
      if (e.target.hasAttribute?.("aria-invalid")) syncAria(e.target);
    });
    document.addEventListener("change", (e) => syncAria(e.target, true), true);
    document.addEventListener("invalid", (e) => {
      announced.add(e.target);
      syncAria(e.target);
    }, true);
    document.addEventListener("reset", (e) => {
      setTimeout(() => {
        Array.from(e.target.elements || []).forEach((el) => {
          dirtyState.delete(el);
          el.classList?.remove("user-invalid-fallback", "user-valid-fallback");
          syncAria(el);
        });
      });
    }, true);
  }

  /* ---------- Modern Web Guidance: Accessible Single-Row Scrolling Tabs ---------- */
  function initTablist(tablist, onSelect) {
    if (!tablist) return;
    const tabs = $$('[role="tab"]', tablist);
    const panels = tabs
      .map((tab) => {
        const id = tab.dataset.cbPanel || tab.dataset.oiaPanel || (tab.dataset.drMode ? `dr-panel-${tab.dataset.drMode}` : null);
        return id ? document.getElementById(id) : null;
      })
      .filter(Boolean);

    function selectTab(targetTab, focusTab = false) {
      tabs.forEach((tab, idx) => {
        const active = tab === targetTab;
        tab.setAttribute("aria-selected", active ? "true" : "false");
        tab.toggleAttribute("focusgroupstart", active);
        tab.tabIndex = active ? 0 : -1;
        const panel = panels[idx];
        if (panel) {
          if (active) {
            panel.removeAttribute("hidden");
          } else {
            panel.hidden = "until-found";
          }
        }
      });
      if (focusTab) targetTab.focus();
      targetTab.scrollIntoView({ block: "nearest", inline: "nearest" });
      if (typeof onSelect === "function") onSelect(targetTab);
    }

    tabs.forEach((tab, idx) => {
      tab.tabIndex = tab.getAttribute("aria-selected") === "true" ? 0 : -1;
      tab.addEventListener("click", () => selectTab(tab, false));
      tab.addEventListener("keydown", (event) => {
        let nextIdx = -1;
        if (event.key === "ArrowRight") nextIdx = (idx + 1) % tabs.length;
        else if (event.key === "ArrowLeft") nextIdx = (idx - 1 + tabs.length) % tabs.length;
        else if (event.key === "Home") nextIdx = 0;
        else if (event.key === "End") nextIdx = tabs.length - 1;
        if (nextIdx >= 0) {
          event.preventDefault();
          selectTab(tabs[nextIdx], true);
        }
      });
      const panel = panels[idx];
      if (panel) {
        panel.addEventListener("beforematch", () => selectTab(tab, false));
      }
    });

    // Edge scroll fade fallback where scroll-driven animations are unavailable
    if (!CSS.supports("animation-timeline", "scroll()") && tabs.length > 1) {
      const first = tabs[0];
      const last = tabs[tabs.length - 1];
      const observer = new IntersectionObserver(
        (entries) => {
          entries.forEach(({ target, intersectionRatio }) => {
            tablist.classList.toggle(target === first ? "more-start" : "more-end", intersectionRatio < 1);
          });
        },
        { root: tablist, threshold: 1, rootMargin: "1px" }
      );
      observer.observe(first);
      observer.observe(last);
    }
  }

  /* ---------- Theme Management (Shared with UniWay) ---------- */
  function initTheme() {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const toggleBtn = $("#md-theme-toggle");

    function getPreference() {
      try {
        return localStorage.getItem(THEME_KEY) || "light";
      } catch (_) {
        return "light";
      }
    }

    function applyTheme(pref) {
      const dark = pref === "dark" || (pref === "system" && media.matches);
      document.documentElement.dataset.theme = dark ? "dark" : "light";
      const meta = $("#theme-color");
      if (meta) meta.setAttribute("content", dark ? "#0e1017" : "#f4f7fb");
      if (toggleBtn) {
        toggleBtn.setAttribute("aria-label", dark ? "切換為淺色模式" : "切換為深色模式");
        toggleBtn.innerHTML = `<i data-lucide="${dark ? "sun" : "moon"}" aria-hidden="true"></i>`;
        refreshIcons();
      }
    }

    applyTheme(getPreference());
    media.addEventListener("change", () => applyTheme(getPreference()));
    window.addEventListener("storage", (e) => {
      if (e.key === THEME_KEY || e.key === null) applyTheme(getPreference());
    });

    if (toggleBtn) {
      toggleBtn.addEventListener("click", () => {
        const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
        try {
          localStorage.setItem(THEME_KEY, next);
        } catch (_) {}
        applyTheme(next);
      });
    }
  }

  /* ---------- Sidebar & Module Navigation ---------- */
  function initShellNavigation() {
    const shell = $("#hub-shell");
    const collapseBtn = $("#sidebar-collapse-btn");
    const mobileToggle = $("#mobile-nav-toggle");
    const backdrop = $("#sidebar-backdrop");

    function setMobileNav(open) {
      shell.dataset.mobileNav = open ? "open" : "closed";
      mobileToggle?.setAttribute("aria-expanded", open ? "true" : "false");
    }

    collapseBtn?.addEventListener("click", () => {
      const collapsed = shell.dataset.sidebarCollapsed === "true";
      shell.dataset.sidebarCollapsed = collapsed ? "false" : "true";
      collapseBtn.setAttribute("aria-expanded", collapsed ? "true" : "false");
      collapseBtn.setAttribute("aria-label", collapsed ? "收合側邊欄" : "展開側邊欄");
      collapseBtn.innerHTML = `<i data-lucide="${collapsed ? "panel-left-close" : "panel-left-open"}" aria-hidden="true"></i>`;
      refreshIcons();
    });

    mobileToggle?.addEventListener("click", () => {
      setMobileNav(shell.dataset.mobileNav !== "open");
    });

    backdrop?.addEventListener("click", () => setMobileNav(false));

    $$(".md-nav-item[data-module]").forEach((link) => {
      link.addEventListener("click", (e) => {
        e.preventDefault();
        const mod = link.dataset.module;
        if (mod) {
          switchModule(mod, true);
          setMobileNav(false);
        }
      });
    });

    window.addEventListener("hashchange", () => {
      const target = resolveInitialModule();
      if (target !== state.activeModule) {
        switchModule(target, false);
      }
    });
  }

  function resolveInitialModule() {
    const hash = window.location.hash.replace(/^#/, "").trim();
    if (VALID_MODULES.includes(hash)) return hash;
    if (window.location.pathname.startsWith("/oia")) return "oia-portal";
    return "credit-map";
  }

  function switchModule(moduleId, pushHash = false) {
    if (!VALID_MODULES.includes(moduleId)) moduleId = "credit-map";
    state.activeModule = moduleId;

    $$(".md-module[data-module-section]").forEach((sec) => {
      sec.hidden = sec.dataset.moduleSection !== moduleId;
    });

    $$(".md-nav-item[data-module]").forEach((link) => {
      if (link.dataset.module === moduleId) {
        link.setAttribute("aria-current", "page");
      } else {
        link.removeAttribute("aria-current");
      }
    });

    const titleEl = $("#topbar-module-title");
    if (titleEl) titleEl.textContent = MODULE_TITLES[moduleId] || "服務中心";

    if (pushHash && window.location.hash !== `#${moduleId}`) {
      history.replaceState(null, "", `#${moduleId}`);
    }

    ensureModuleLoaded(moduleId);
    refreshIcons();
  }

  function ensureModuleLoaded(moduleId) {
    if (moduleId === "credit-map" && !state.loadedModules.has("credit-map")) {
      state.loadedModules.add("credit-map");
      loadCreditMap();
    } else if (moduleId === "doc-review" && !state.loadedModules.has("doc-review")) {
      state.loadedModules.add("doc-review");
      if (state.user && state.user.id) loadDocumentReviewOrders();
      else renderReviewOrders([]);
    } else if (moduleId === "shell-market" && !state.loadedModules.has("shell-market")) {
      state.loadedModules.add("shell-market");
      loadShellMarket();
    } else if (moduleId === "mentors" && !state.loadedModules.has("mentors")) {
      state.loadedModules.add("mentors");
      loadMentors();
      if (state.user && state.user.id) loadMentorBookings();
    } else if (moduleId === "oia-portal" && !state.loadedModules.has("oia-portal")) {
      state.loadedModules.add("oia-portal");
      loadOiaDashboard(state.oiaSchoolId);
    }
  }

  /* ---------- Schools, Auth Session & Season Pass ---------- */
  function populateSchoolSelects() {
    const schoolOptionsHtml = state.schools
      .map((s) => `<option value="${esc(s.id)}">${esc(s.school_name)}</option>`)
      .join("");

    const singleSelectIds = [
      "#global-school-select",
      "#dr-home-school",
      "#cb-home-school",
      "#cc-home-school",
      "#drc-school",
      "#mc-home-school",
    ];
    singleSelectIds.forEach((sel) => {
      const el = $(sel);
      if (!el) return;
      el.innerHTML = schoolOptionsHtml;
      el.value = state.selectedSchoolId;
    });

    const filterSchool = $("#cm-filter-school");
    if (filterSchool) {
      const prev = filterSchool.value;
      filterSchool.innerHTML = `<option value="">全部母校</option>${schoolOptionsHtml}`;
      filterSchool.value = prev;
    }

    const oiaSelect = $("#oia-school-select");
    if (oiaSelect) {
      oiaSelect.innerHTML = state.schools
        .map((s) => {
          const suffix = s.id === "cgu" ? "（展示就緒）" : "";
          return `<option value="${esc(s.id)}">${esc(s.school_name)}${suffix}</option>`;
        })
        .join("");
      oiaSelect.value = state.oiaSchoolId;
    }
  }

  function findSchoolIdByNameOrId(val) {
    if (!val) return null;
    const target = String(val).trim().toLowerCase();
    const match = state.schools.find(
      (s) =>
        s.id.toLowerCase() === target ||
        s.school_name.toLowerCase() === target ||
        (s.short_name && s.short_name.toLowerCase() === target)
    );
    return match ? match.id : null;
  }

  function schoolNameById(id) {
    const found = state.schools.find((s) => s.id === id);
    return found ? found.school_name : id;
  }

  async function loadUniversities() {
    try {
      const list = await apiRequest("/universities");
      if (Array.isArray(list) && list.length > 0) {
        state.schools = list.map((u) => ({
          id: u.id,
          school_name: u.school_name,
          short_name: u.short_name || u.school_name,
        }));
      }
    } catch (_) {
      // Keep default major Taiwan universities list if unavailable
    }
    populateSchoolSelects();
  }

  function renderSessionUI() {
    const pill = $("#account-pill");
    const label = $("#account-pill-label");
    const verifyBadge = $("#sm-verify-badge");
    const user = state.user;

    if (user && user.id) {
      const name = user.display_name || user.email || "已登入";
      if (label) label.textContent = name;
      if (pill) pill.setAttribute("aria-label", `帳號：${name}`);
      const verifiedSchool = Boolean(user.school_email_verified || (user.email_verified && /\.(edu|org)\.tw$/i.test(user.email || "")));
      if (verifyBadge) {
        verifyBadge.className = `md-badge ${verifiedSchool ? "md-badge-success" : "md-badge-secondary"}`;
        verifyBadge.textContent = verifiedSchool ? "已驗證學校信箱" : "未驗證學校信箱";
      }
      const userSchoolId = findSchoolIdByNameOrId(user.catalog_home_university || user.home_university);
      if (userSchoolId) {
        state.selectedSchoolId = userSchoolId;
        populateSchoolSelects();
      }
    } else {
      if (label) label.textContent = "登入";
      if (pill) pill.setAttribute("aria-label", "前往登入");
      if (verifyBadge) {
        verifyBadge.className = "md-badge md-badge-secondary";
        verifyBadge.textContent = "登入並驗證學校信箱後可刊登";
      }
    }
  }

  async function loadSession() {
    try {
      state.user = await apiRequest("/auth/session");
    } catch (_) {
      state.user = null;
    }
    renderSessionUI();
  }

  function renderSeasonPassUI() {
    const sp = state.seasonPass || {};
    const active = Boolean(sp.is_active);
    const btn = $("#season-pass-btn");
    const btnLabel = $("#season-pass-btn-label");
    const cmBtn = $("#cm-pass-or-export-btn");
    const cmLabel = $("#cm-pass-or-export-label");

    if (btn) btn.dataset.active = active ? "true" : "false";
    if (btnLabel) {
      btnLabel.textContent = active
        ? `通行證生效中（剩 ${sp.days_remaining || 0} 天）`
        : "申請季通行證 NT$490";
    }
    if (cmBtn && cmLabel) {
      cmBtn.hidden = !active;
      cmLabel.textContent = "匯出抵免 CSV";
    }
  }

  async function loadSeasonPass() {
    try {
      const data = await apiRequest("/api/services/season-pass");
      if (data) state.seasonPass = data;
    } catch (_) {
      // Keep default inactive state
    }
    renderSeasonPassUI();
  }

  function openSeasonPassDialog() {
    const sp = state.seasonPass || {};
    const body = $("#season-pass-body");
    const foot = $("#season-pass-foot");
    const active = Boolean(sp.is_active);
    const benefits = Array.isArray(sp.benefits) && sp.benefits.length
      ? sp.benefits
      : [
          "學分抵免地圖：完整解鎖課綱筆記、駁回原因與 CSV 匯出",
          "申請季 4 個月（120 天）一次付費，不綁自動續扣",
          "落選復活計畫下一梯次優先續購保障",
        ];

    body.innerHTML = `
      <div style="display:flex; align-items:center; justify-content:space-between; gap:8px;">
        <div class="md-plan-price">NT$${esc(sp.price_ntd || 490)} <span style="font-size:0.84rem; font-weight:500; color:var(--md-muted);">／ 4 個月（120 天）</span></div>
        <span class="md-badge ${active ? "md-badge-success" : "md-badge-primary"}">${active ? `生效中 · 剩 ${esc(sp.days_remaining || 0)} 天` : (sp.status === "pending_payment" ? "待付款確認" : "未開通")}</span>
      </div>
      ${active && sp.expires_at ? `<div class="md-banner md-banner-success"><span class="md-banner-main"><i data-lucide="badge-check" aria-hidden="true"></i><span>有效期限至 ${esc(formatDateShort(sp.expires_at))}</span></span></div>` : ""}
      <ul class="md-plan-list">
        ${benefits.map((b) => `<li><i data-lucide="check" aria-hidden="true"></i><span>${esc(b)}</span></li>`).join("")}
      </ul>
      <form id="sp-checkout-form" class="md-field" novalidate>
        <label class="md-label" for="sp-ref-input">匯款末五碼或結帳參考號（選填）</label>
        <input id="sp-ref-input" class="md-input" type="text" maxlength="60" placeholder="例：PASS-88123（立即開通或續購 120 天）" />
      </form>
    `;

    foot.innerHTML = `
      <button type="button" class="md-btn md-btn-flat md-secondary" data-close-dialog>關閉</button>
      <button type="submit" form="sp-checkout-form" class="md-btn md-btn-filled md-primary">${active ? "續購 +120 天（NT$490）" : "開通申請季通行證 NT$490"}</button>
    `;

    foot.querySelector("[data-close-dialog]").addEventListener("click", () => closeDialog($("#season-pass-dialog")));
    $("#sp-checkout-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const ref = $("#sp-ref-input").value.trim();
      try {
        const res = await apiRequest("/api/services/season-pass/checkout", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            payment_method: "bank_transfer",
            payment_reference: ref || null,
            activate_immediately: true,
          }),
        });
        state.seasonPass = res;
        renderSeasonPassUI();
        closeDialog($("#season-pass-dialog"));
        showToast("申請季通行證已更新！", "success");
        if (state.loadedModules.has("credit-map")) loadCreditMap();
      } catch (err) {
        if (err.status === 401) {
          window.location.href = `/login?next=${encodeURIComponent(`/services#${state.activeModule}`)}`;
          return;
        }
        showToast(err.message, "danger");
      }
    });

    openDialog($("#season-pass-dialog"));
  }

  function openAccountDialog() {
    if (!state.user || !state.user.id) {
      window.location.href = `/login?next=${encodeURIComponent(`/services#${state.activeModule}`)}`;
      return;
    }
    const u = state.user;
    const verified = Boolean(u.school_email_verified);
    $("#account-dialog-body").innerHTML = `
      <div style="display:flex; flex-direction:column; gap:8px;">
        <div><strong>${esc(u.display_name || "UniWay 使用者")}</strong></div>
        <div style="color:var(--md-muted); font-size:0.86rem;">${esc(u.email || "未設定電子郵件")}</div>
        <div style="display:flex; flex-wrap:wrap; gap:6px; margin-top:4px;">
          <span class="md-badge md-badge-secondary">${esc(u.catalog_home_university || u.home_university || "未選母校")}</span>
          <span class="md-badge ${verified ? "md-badge-success" : "md-badge-warning"}">${verified ? "學校信箱已驗證" : "尚未驗證學校信箱"}</span>
        </div>
      </div>
    `;
    openDialog($("#account-dialog"));
  }

  /* ==========================================================================
     MODULE 1: 學分抵免地圖 (#credit-map)
     ========================================================================== */
  function decisionBadgeHtml(decision, label) {
    const map = {
      approved: ["md-badge-success", "核准"],
      partial: ["md-badge-warning", "部分抵免"],
      rejected: ["md-badge-danger", "駁回"],
    };
    const [cls, fallback] = map[decision] || ["md-badge-secondary", decision || "—"];
    return `<span class="md-badge ${cls}">${esc(label || fallback)}</span>`;
  }

  async function loadCreditMap() {
    const params = new URLSearchParams();
    const homeSchool = $("#cm-filter-school")?.value || "";
    const dept = $("#cm-filter-dept")?.value.trim() || "";
    const partner = $("#cm-filter-partner")?.value.trim() || "";
    const decision = $("#cm-filter-decision")?.value || "";
    const q = $("#cm-filter-q")?.value.trim() || "";

    if (homeSchool) params.set("home_school", homeSchool);
    if (dept) params.set("department", dept);
    if (partner) params.set("partner_school", partner);
    if (decision) params.set("decision", decision);
    if (q) params.set("q", q);

    try {
      const data = await apiRequest(`/api/services/credit-map?${params.toString()}`);
      const items = Array.isArray(data) ? data : (data?.items || []);
      state.creditCases = items;
      if (typeof data?.has_season_pass === "boolean") {
        state.seasonPass.is_active = data.has_season_pass;
        renderSeasonPassUI();
      }
      renderCreditMap(items, data?.empty_state_message);
    } catch (err) {
      renderCreditMap([], err.message);
    }
  }

  function renderCreditMap(items, emptyMessage) {
    const badge = $("#cm-count-badge");
    const wrap = $("#cm-table-wrap");
    const tbody = $("#cm-table-body");
    const empty = $("#cm-empty");

    if (badge) badge.textContent = `${items.length} 筆`;

    if (!items.length) {
      wrap.hidden = true;
      empty.hidden = false;
      if (emptyMessage) $("#cm-empty-title").textContent = emptyMessage;
      return;
    }

    empty.hidden = true;
    wrap.hidden = false;
    tbody.innerHTML = items
      .map((item, idx) => {
        const foreignMeta = [item.partner_school, item.foreign_course_code, `${item.foreign_credits} 學分`]
          .filter(Boolean)
          .join(" · ");
        const homeMeta = [item.home_school_name, item.home_course_code, `${item.home_credits} 學分`]
          .filter(Boolean)
          .join(" · ");
        return `
          <tr data-clickable="true" data-case-index="${idx}" tabindex="0">
            <th scope="row">
              ${esc(item.foreign_course_name)}
              <span class="md-cell-sub">${esc(foreignMeta)}</span>
            </th>
            <td data-label="母校課程">
              <div>
                <strong>${esc(item.home_course_name)}</strong>
                <span class="md-cell-sub">${esc(homeMeta)}</span>
              </div>
            </td>
            <td data-label="系所">${esc(item.home_department)}</td>
            <td data-label="核准／駁回">${decisionBadgeHtml(item.decision, item.decision_label)}</td>
            <td data-label="學期">${esc(item.exchange_term)}</td>
          </tr>
        `;
      })
      .join("");

    $$("tr[data-case-index]", tbody).forEach((row) => {
      const open = () => {
        const c = state.creditCases[Number(row.dataset.caseIndex)];
        if (c) openCreditDetail(c);
      };
      row.addEventListener("click", open);
      row.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          open();
        }
      });
    });
  }

  function openCreditDetail(item) {
    const body = $("#credit-detail-body");
    $("#credit-detail-title").textContent = `${item.foreign_course_name} → ${item.home_course_name}`;
    const locked = Boolean(item.notes_locked);

    body.innerHTML = `
      <div style="display:flex; flex-wrap:wrap; gap:6px; align-items:center;">
        ${decisionBadgeHtml(item.decision, item.decision_label)}
        <span class="md-badge md-badge-secondary">${esc(item.home_school_name)} · ${esc(item.home_department)}</span>
        <span class="md-badge md-badge-secondary">${esc(item.partner_country)} · ${esc(item.partner_school)}</span>
        <span class="md-badge md-badge-secondary">${esc(item.exchange_term)}</span>
        ${item.verified_school_email ? `<span class="md-badge md-badge-success">認證學校信箱</span>` : ""}
      </div>
      <div class="md-grid-2">
        <div class="md-box md-box-pad" style="padding:12px 14px;">
          <div class="md-stat-label">海外課程</div>
          <strong>${esc(item.foreign_course_name)}</strong>
          <div class="md-cell-sub">${esc(item.foreign_course_code || "無代碼")} · ${esc(item.foreign_credits)} 學分</div>
        </div>
        <div class="md-box md-box-pad" style="padding:12px 14px;">
          <div class="md-stat-label">母校抵免課程</div>
          <strong>${esc(item.home_course_name)}</strong>
          <div class="md-cell-sub">${esc(item.home_course_code || "無代碼")} · ${esc(item.home_credits)} 學分</div>
        </div>
      </div>
      ${
        locked
          ? `
          <div class="md-box md-box-pad" style="display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap;">
            <div>
              <strong>課綱筆記與駁回原因已鎖定</strong>
              <div class="md-cell-sub">${esc(item.lock_message || "解鎖申請季通行證（NT$490／4 個月）查看完整課綱筆記與 CSV 匯出")}</div>
            </div>
            <button type="button" id="cd-unlock-pass-btn" class="md-btn md-btn-filled md-primary md-btn-sm">解鎖通行證 NT$490</button>
          </div>`
          : `
          <div class="md-box md-box-pad" style="padding:12px 14px;">
            <div class="md-stat-label">課綱對照筆記</div>
            <p style="margin:6px 0 0;">${esc(item.syllabus_note || "（未填寫課綱筆記）")}</p>
            ${item.rejection_reason ? `<div class="md-stat-label" style="margin-top:10px;">駁回／部分抵免原因</div><p style="margin:4px 0 0; color:var(--md-danger);">${esc(item.rejection_reason)}</p>` : ""}
          </div>`
      }
    `;

    const unlockBtn = $("#cd-unlock-pass-btn", body);
    if (unlockBtn) {
      unlockBtn.addEventListener("click", () => {
        closeDialog($("#credit-detail-dialog"));
        openSeasonPassDialog();
      });
    }
    openDialog($("#credit-detail-dialog"));
  }

  function exportCreditCasesCsv() {
    if (!state.creditCases.length) {
      showToast("目前沒有可匯出的抵免案例。");
      return;
    }
    const headers = [
      "母校",
      "系所",
      "姊妹校國家",
      "姊妹校",
      "海外課程",
      "海外學分",
      "母校課程",
      "母校學分",
      "結果",
      "學期",
      "課綱筆記",
      "駁回原因",
    ];
    const csvCell = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const rows = state.creditCases.map((c) => [
      c.home_school_name,
      c.home_department,
      c.partner_country,
      c.partner_school,
      c.foreign_course_name,
      c.foreign_credits,
      c.home_course_name,
      c.home_credits,
      c.decision_label || c.decision,
      c.exchange_term,
      c.syllabus_note || "",
      c.rejection_reason || "",
    ]);
    const csv = "\uFEFF" + [headers, ...rows].map((r) => r.map(csvCell).join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "uniway-credit-transfer-map.csv";
    a.click();
    URL.revokeObjectURL(url);
    showToast("已匯出學分抵免 CSV。", "success");
  }

  function initCreditMapModule() {
    const reload = debounce(loadCreditMap, 220);
    ["#cm-filter-school", "#cm-filter-decision"].forEach((s) => $(s)?.addEventListener("change", loadCreditMap));
    ["#cm-filter-dept", "#cm-filter-partner", "#cm-filter-q"].forEach((s) => $(s)?.addEventListener("input", reload));

    $("#open-credit-sheet")?.addEventListener("click", () => {
      $("#cc-home-school").value = state.selectedSchoolId;
      openDialog($("#credit-sheet"));
    });

    $("#cm-pass-or-export-btn")?.addEventListener("click", () => {
      if (state.seasonPass?.is_active) exportCreditCasesCsv();
      else openSeasonPassDialog();
    });

    $("#credit-create-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const form = e.currentTarget;
      if (!form.reportValidity()) return;
      const payload = {
        home_school: $("#cc-home-school").value,
        home_department: $("#cc-dept").value.trim(),
        partner_country: $("#cc-country").value.trim(),
        partner_school: $("#cc-partner").value.trim(),
        foreign_course_name: $("#cc-foreign-name").value.trim(),
        foreign_credits: Number($("#cc-foreign-credits").value || 0),
        home_course_name: $("#cc-home-name").value.trim(),
        home_credits: Number($("#cc-home-credits").value || 0),
        decision: $("#cc-decision").value,
        exchange_term: $("#cc-term").value.trim(),
        syllabus_note: $("#cc-syllabus").value.trim(),
        rejection_reason: $("#cc-rejection").value.trim(),
        submitted_by_alias: state.user?.display_name || "匿名同學",
      };
      try {
        await apiRequest("/api/services/credit-map", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        form.reset();
        closeDialog($("#credit-sheet"));
        showToast("已登錄學分抵免案例！", "success");
        loadCreditMap();
      } catch (err) {
        showToast(err.message, "danger");
      }
    });
  }

  /* ==========================================================================
     MODULE 2: 文件健檢站 (#doc-review)
     ========================================================================== */
  function renderPrecheckResult(data) {
    const box = $("#dr-precheck-result");
    if (!box || !data) return;
    const base = data.base_check || {};
    const constraints = data.brochure_constraints || {};
    const score = data.brochure_compliance_score ?? 0;
    const issues = [
      ...(Array.isArray(data.brochure_issues) ? data.brochure_issues : []),
      ...(Array.isArray(base.issues) ? base.issues : []),
    ];
    const passed = Array.isArray(data.brochure_passed) ? data.brochure_passed : [];
    const wordCount = base.word_count ?? base.char_count ?? "—";
    const pages = data.estimated_a4_pages != null ? `${Number(data.estimated_a4_pages).toFixed(1)} 頁 A4` : "—";
    const scoreTone = score >= 80 ? "md-badge-success" : score >= 60 ? "md-badge-warning" : "md-badge-danger";

    box.hidden = false;
    box.innerHTML = `
      <div class="md-module-head" style="margin-bottom:10px;">
        <div class="md-module-heading">
          <strong>快篩結果 · ${esc(data.home_school_name || "")}</strong>
          <span class="md-badge ${scoreTone}">合規度 ${esc(score)} / 100</span>
          <span class="md-badge md-badge-secondary">字數 ${esc(wordCount)}</span>
          <span class="md-badge md-badge-secondary">預估 ${esc(pages)}</span>
        </div>
        ${constraints.official_limit_summary ? `<span class="md-badge md-badge-primary">${esc(constraints.official_limit_summary)}</span>` : ""}
      </div>
      ${data.summary ? `<p style="margin:0 0 10px; font-size:0.86rem; color:var(--md-ink-secondary);">${esc(data.summary)}</p>` : ""}
      <div style="display:flex; flex-wrap:wrap; gap:6px; margin-bottom:${issues.length ? "10px" : "0"};">
        ${passed.map((p) => `<span class="md-badge md-badge-success">✓ ${esc(p)}</span>`).join("")}
      </div>
      ${
        issues.length
          ? `<div style="display:flex; flex-direction:column; gap:6px;">
              ${issues
                .map(
                  (iss) => `
                  <div class="md-banner md-banner-warning">
                    <span class="md-banner-main">
                      <i data-lucide="alert-triangle" aria-hidden="true"></i>
                      <span>${esc(iss.title || iss.code || "提醒")}：${esc(iss.message || iss.detail || "")}</span>
                    </span>
                  </div>`
                )
                .join("")}
            </div>`
          : ""
      }
    `;
    refreshIcons();
  }

  function orderStatusBadge(status) {
    const map = {
      pending_payment: ["md-badge-warning", "待確認付款"],
      paid_queued: ["md-badge-primary", "已付款排隊中"],
      in_review: ["md-badge-primary", "批改進行中"],
      delivered: ["md-badge-success", "已交付批註"],
      revision_requested: ["md-badge-warning", "複檢進行中"],
    };
    const [cls, text] = map[status] || ["md-badge-secondary", status || "—"];
    return `<span class="md-badge ${cls}">${esc(text)}</span>`;
  }

  async function loadDocumentReviewOrders() {
    try {
      const data = await apiRequest("/api/services/document-review/orders");
      const list = Array.isArray(data) ? data : (data?.items || data?.orders || []);
      state.reviewOrders = list;
      renderReviewOrders(list);
    } catch (err) {
      if (err.status !== 401) {
        renderReviewOrders([]);
      }
    }
  }

  function renderReviewOrders(orders) {
    const countEl = $("#dr-orders-count");
    const wrap = $("#dr-orders-wrap");
    const tbody = $("#dr-orders-body");
    const empty = $("#dr-orders-empty");

    if (countEl) countEl.textContent = `${orders.length} 筆`;
    if (!orders.length) {
      wrap.hidden = true;
      empty.hidden = false;
      return;
    }
    empty.hidden = true;
    wrap.hidden = false;
    tbody.innerHTML = orders
      .map((o, idx) => {
        const actions = [];
        if (o.status === "pending_payment") {
          actions.push(
            `<button type="button" class="md-btn md-btn-outline md-primary md-btn-sm" data-confirm-order="${esc(o.order_id)}">確認匯款</button>`
          );
        }
        actions.push(
          `<button type="button" class="md-btn md-btn-flat md-secondary md-btn-sm" data-view-order-idx="${idx}">檢視批註</button>`
        );
        return `
          <tr>
            <th scope="row">
              ${esc(o.plan_name || o.plan_id)}
              <span class="md-cell-sub">${esc(o.order_id)} · ${formatNtd(o.price_ntd)}</span>
            </th>
            <td data-label="母校">${esc(o.home_school_name || o.home_school_id)}</td>
            <td data-label="狀態">${orderStatusBadge(o.status)}</td>
            <td data-label="48 小時交件倒數">${esc(formatSlaCountdown(o.due_at, o.status))}</td>
            <td data-label="操作"><div style="display:flex; gap:6px; justify-content:flex-end; flex-wrap:wrap;">${actions.join("")}</div></td>
          </tr>
        `;
      })
      .join("");

    $$("[data-confirm-order]", tbody).forEach((btn) => {
      btn.addEventListener("click", async () => {
        const orderId = btn.dataset.confirmOrder;
        const ref = window.prompt("請輸入轉帳末五碼或付款參考編號（例：TRF-12345）：");
        if (!ref || !ref.trim()) return;
        try {
          await apiRequest(`/api/services/document-review/orders/${encodeURIComponent(orderId)}/confirm-payment`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ payment_reference: ref.trim() }),
          });
          showToast("已確認付款，48 小時交件計時開始！", "success");
          loadDocumentReviewOrders();
        } catch (err) {
          showToast(err.message, "danger");
        }
      });
    });

    $$("[data-view-order-idx]", tbody).forEach((btn) => {
      btn.addEventListener("click", () => {
        const order = state.reviewOrders[Number(btn.dataset.viewOrderIdx)];
        if (order) openOrderAnnotations(order);
      });
    });
  }

  function openOrderAnnotations(order) {
    $("#dr-ann-title").textContent = `${order.plan_name || "健檢訂單"} · ${order.order_id}`;
    const anns = Array.isArray(order.annotations) ? order.annotations : [];
    const sevLabel = { critical: ["md-badge-danger", "關鍵修正"], suggestion: ["md-badge-primary", "建議優化"], praise: ["md-badge-success", "亮點"] };

    $("#dr-ann-body").innerHTML = `
      <div style="display:flex; flex-wrap:wrap; gap:6px; align-items:center;">
        ${orderStatusBadge(order.status)}
        <span class="md-badge md-badge-secondary">合規度 ${esc(order.brochure_compliance_score ?? "—")} / 100</span>
        <span class="md-badge md-badge-secondary">${esc(formatSlaCountdown(order.due_at, order.status))}</span>
      </div>
      ${order.summary_feedback ? `<div class="md-box md-box-pad" style="padding:12px 14px;"><div class="md-stat-label">總評建議</div><p style="margin:6px 0 0;">${esc(order.summary_feedback)}</p></div>` : ""}
      ${
        anns.length
          ? anns
              .map((a) => {
                const [cls, txt] = sevLabel[a.severity] || ["md-badge-secondary", a.severity];
                return `
                  <div class="md-box md-box-pad" style="padding:12px 14px;">
                    <div class="md-item-head" style="margin-bottom:6px;">
                      <strong>${esc(a.section)}</strong>
                      <span class="md-badge ${cls}">${esc(txt)}</span>
                    </div>
                    ${a.original_excerpt ? `<blockquote style="margin:0 0 8px; padding:6px 10px; border-inline-start:3px solid var(--md-border-strong); background:var(--md-accent); font-size:0.82rem;">${esc(a.original_excerpt)}</blockquote>` : ""}
                    <p style="margin:0; font-size:0.86rem;">${esc(a.comment)}</p>
                    ${a.suggested_rewrite ? `<div style="margin-top:8px; padding:8px 10px; border-radius:var(--md-radius-item); background:color-mix(in srgb, var(--md-success) 8%, var(--md-card)); font-size:0.84rem;"><strong>建議改寫：</strong>${esc(a.suggested_rewrite)}</div>` : ""}
                  </div>
                `;
              })
              .join("")
          : `<div class="md-empty" style="padding:20px 10px;"><p class="md-empty-title">尚未收到人工逐段批註</p><p class="md-empty-meta">付款確認後將於 48 小時內交付完整批註</p></div>`
      }
    `;
    openDialog($("#dr-annotations-dialog"));
  }

  function initDocumentReviewModule() {
    const tablist = $("#doc-review .md-tablist");
    initTablist(tablist, (tab) => {
      state.drInputMode = tab.dataset.drMode || "file";
    });

    const dropzone = $("#dr-dropzone");
    const fileInput = $("#dr-file-input");
    const fileLabel = $("#dr-file-label");

    if (dropzone && fileInput) {
      ["dragenter", "dragover"].forEach((ev) => {
        dropzone.addEventListener(ev, (e) => {
          e.preventDefault();
          dropzone.dataset.drag = "true";
        });
      });
      ["dragleave", "drop"].forEach((ev) => {
        dropzone.addEventListener(ev, (e) => {
          e.preventDefault();
          dropzone.dataset.drag = "false";
        });
      });
      dropzone.addEventListener("drop", (e) => {
        if (e.dataTransfer?.files?.length) {
          fileInput.files = e.dataTransfer.files;
          fileLabel.textContent = `已選擇：${e.dataTransfer.files[0].name}`;
        }
      });
      fileInput.addEventListener("change", () => {
        if (fileInput.files?.[0]) {
          fileLabel.textContent = `已選擇：${fileInput.files[0].name}`;
        }
      });
    }

    $("#dr-precheck-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const homeSchool = $("#dr-home-school").value;
      const docType = $("#dr-doc-type").value;
      const submitBtn = $("#dr-precheck-submit");
      submitBtn.disabled = true;

      try {
        let data;
        if (state.drInputMode === "file" && fileInput?.files?.[0]) {
          const fd = new FormData();
          fd.append("file", fileInput.files[0]);
          fd.append("home_school", homeSchool);
          fd.append("document_type", docType);
          state.lastPrecheckFileName = fileInput.files[0].name;
          data = await apiRequest("/api/services/document-review/precheck", {
            method: "POST",
            body: fd,
          });
        } else {
          const draft = $("#dr-draft-text").value.trim();
          if (!draft) {
            showToast("請上傳檔案或切換「貼上草稿」輸入文字。", "danger");
            return;
          }
          state.lastPrecheckDraft = draft;
          data = await apiRequest("/api/services/document-review/precheck", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              home_school: homeSchool,
              document_type: docType,
              draft_text: draft,
              file_name: "draft.txt",
            }),
          });
        }
        renderPrecheckResult(data);
        showToast("規則快篩完成！", "success");
      } catch (err) {
        showToast(err.message, "danger");
      } finally {
        submitBtn.disabled = false;
      }
    });

    $$("[data-order-plan]").forEach((btn) => {
      btn.addEventListener("click", () => {
        $("#drc-plan").value = btn.dataset.orderPlan;
        $("#drc-school").value = $("#dr-home-school").value || state.selectedSchoolId;
        if (!$("#drc-draft").value.trim() && state.lastPrecheckDraft) {
          $("#drc-draft").value = state.lastPrecheckDraft;
        }
        openDialog($("#dr-checkout-dialog"));
      });
    });

    $("#dr-checkout-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const form = e.currentTarget;
      if (!form.reportValidity()) return;
      const transferRef = $("#drc-transfer-ref").value.trim();
      const partner = $("#drc-partner").value.trim();

      try {
        const order = await apiRequest("/api/services/document-review/orders", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            plan_id: $("#drc-plan").value,
            home_school: $("#drc-school").value,
            target_partners: partner ? [partner] : [],
            document_type: $("#dr-doc-type").value || "study_plan",
            draft_text: $("#drc-draft").value.trim(),
            file_name: state.lastPrecheckFileName || "study-plan.txt",
            payment_method: "bank_transfer",
            payment_reference: transferRef || null,
          }),
        });
        if (transferRef && order?.order_id && order.status === "pending_payment") {
          await apiRequest(`/api/services/document-review/orders/${encodeURIComponent(order.order_id)}/confirm-payment`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ payment_reference: transferRef }),
          });
        }
        form.reset();
        closeDialog($("#dr-checkout-dialog"));
        showToast("已建立文件健檢訂單！", "success");
        loadDocumentReviewOrders();
      } catch (err) {
        if (err.status === 401) {
          window.location.href = "/login?next=%2Fservices%23doc-review";
          return;
        }
        showToast(err.message, "danger");
      }
    });
  }

  /* ==========================================================================
     MODULE 3: 換殼市集 (#shell-market)
     ========================================================================== */
  async function loadShellMarket() {
    const params = new URLSearchParams();
    const country = $("#sm-filter-country")?.value.trim() || "";
    const partner = $("#sm-filter-partner")?.value.trim() || "";
    const cat = $("#sm-filter-category")?.value || "";
    const q = $("#sm-filter-q")?.value.trim() || "";

    if (country) params.set("partner_country", country);
    if (partner) params.set("partner_school", partner);
    if (cat === "partner_housing") {
      params.set("listing_kind", "partner_housing");
    } else if (cat) {
      params.set("category", cat);
    }
    if (q) params.set("q", q);

    try {
      const data = await apiRequest(`/api/services/shell-market?${params.toString()}`);
      const items = Array.isArray(data) ? data : (data?.items || []);
      state.shellListings = items;
      renderShellMarket(items);
    } catch (err) {
      renderShellMarket([]);
      showToast(err.message, "danger");
    }
  }

  function renderShellMarket(items) {
    const badge = $("#sm-count-badge");
    const grid = $("#sm-grid");
    const empty = $("#sm-empty");

    if (badge) badge.textContent = `${items.length} 筆`;
    if (!items.length) {
      grid.hidden = true;
      empty.hidden = false;
      return;
    }

    empty.hidden = true;
    grid.hidden = false;
    grid.innerHTML = items
      .map((item) => {
        const isPartner = item.is_sponsored || item.listing_kind === "partner_housing";
        const kindBadge = isPartner
          ? `<span class="md-badge md-badge-sponsored">${esc(item.disclosure_label || "合作刊登")}</span>`
          : `<span class="md-badge md-badge-success">學生轉讓</span>`;
        const priceText = Number(item.price_amount) > 0
          ? `${esc(item.currency || "TWD")} ${Number(item.price_amount).toLocaleString("zh-Hant")}`
          : "免費轉讓";
        return `
          <article class="md-box md-box-interactive md-item-card">
            <div class="md-item-head">
              <h2 class="md-item-title">${esc(item.title)}</h2>
              ${kindBadge}
            </div>
            <div class="md-item-meta">
              <span class="md-badge md-badge-secondary">${esc(item.category_label || item.category)}</span>
              <span class="md-badge md-badge-secondary">${esc(item.partner_country)} · ${esc(item.partner_school)}</span>
              ${item.home_school_name ? `<span class="md-badge md-badge-secondary">${esc(item.home_school_name)}</span>` : ""}
            </div>
            <p style="margin:0; font-size:0.84rem; color:var(--md-ink-secondary);">${esc(item.description)}</p>
            <div class="md-item-foot">
              <div>
                <strong>${priceText}</strong>
                ${item.handover_window ? `<span class="md-cell-sub">${esc(item.handover_window)}</span>` : ""}
              </div>
              <button type="button" class="md-btn md-btn-outline md-primary md-btn-sm" data-inquire-id="${esc(item.listing_id)}" data-inquire-title="${esc(item.title)}">
                站內聯繫
              </button>
            </div>
          </article>
        `;
      })
      .join("");

    $$("[data-inquire-id]", grid).forEach((btn) => {
      btn.addEventListener("click", () => {
        $("#si-listing-id").value = btn.dataset.inquireId;
        $("#si-listing-summary").textContent = `對象：${btn.dataset.inquireTitle}`;
        openDialog($("#shell-inquire-dialog"));
      });
    });
  }

  function initShellMarketModule() {
    const reload = debounce(loadShellMarket, 220);
    $("#sm-filter-category")?.addEventListener("change", loadShellMarket);
    ["#sm-filter-country", "#sm-filter-partner", "#sm-filter-q"].forEach((s) => $(s)?.addEventListener("input", reload));

    $("#open-shell-sheet")?.addEventListener("click", () => openDialog($("#shell-sheet")));

    $("#shell-create-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const form = e.currentTarget;
      if (!form.reportValidity()) return;
      const payload = {
        listing_kind: "student_handover",
        category: $("#sc-category").value,
        partner_country: $("#sc-country").value.trim(),
        partner_school: $("#sc-partner").value.trim(),
        home_school: state.selectedSchoolId,
        title: $("#sc-title").value.trim(),
        description: $("#sc-desc").value.trim(),
        price_amount: Number($("#sc-price-amount").value || 0),
        currency: $("#sc-currency").value || "TWD",
        handover_window: $("#sc-window").value.trim(),
        posted_by_alias: state.user?.display_name || "認證交換生",
      };
      try {
        await apiRequest("/api/services/shell-market", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        form.reset();
        closeDialog($("#shell-sheet"));
        showToast("已發布換殼轉讓刊登！", "success");
        loadShellMarket();
      } catch (err) {
        showToast(err.message, "danger");
      }
    });

    $("#shell-inquire-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const form = e.currentTarget;
      if (!form.reportValidity()) return;
      const listingId = $("#si-listing-id").value;
      try {
        await apiRequest(`/api/services/shell-market/${encodeURIComponent(listingId)}/inquire`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            inquirer_school: state.selectedSchoolId,
            inquirer_alias: state.user?.display_name || "認證同學",
            message: $("#si-message").value.trim(),
          }),
        });
        form.reset();
        closeDialog($("#shell-inquire-dialog"));
        showToast("已透過站內傳送聯繫訊息！", "success");
      } catch (err) {
        showToast(err.message, "danger");
      }
    });
  }

  /* ==========================================================================
     MODULE 4: 落選復活計畫 (#comeback-plan)
     ========================================================================== */
  function addComebackLangRow(defaults = {}) {
    const container = $("#cb-lang-rows");
    if (!container) return;
    const row = document.createElement("div");
    row.className = "md-filter-bar";
    row.style.padding = "8px 10px";
    row.style.border = "1px solid var(--md-border)";
    row.style.borderRadius = "var(--md-radius-control)";
    row.innerHTML = `
      <select class="md-select cb-lang-type" aria-label="語檢類型">
        <option value="toefl_ibt">TOEFL iBT</option>
        <option value="ielts">IELTS</option>
        <option value="toeic">TOEIC 多益</option>
        <option value="jlpt">JLPT 日檢</option>
        <option value="topik">TOPIK 韓檢</option>
        <option value="delf">DELF 法檢</option>
        <option value="goethe">Goethe 德檢</option>
      </select>
      <input class="md-input cb-lang-score" type="text" placeholder="分數／級數（例：92 或 N1）" value="${esc(defaults.score || "")}" />
      <input class="md-input cb-lang-date" type="date" aria-label="考試日期" value="${esc(defaults.test_date || "")}" />
      <button type="button" class="md-btn md-btn-text md-danger md-btn-icon cb-remove-lang" aria-label="移除此語檢">
        <i data-lucide="trash-2" aria-hidden="true"></i>
      </button>
    `;
    if (defaults.test_type) row.querySelector(".cb-lang-type").value = defaults.test_type;
    row.querySelector(".cb-remove-lang").addEventListener("click", () => row.remove());
    container.appendChild(row);
    refreshIcons();
  }

  function renderComebackResult(data) {
    const result = $("#cb-result");
    if (!result || !data) return;
    result.hidden = false;

    const tracks = Array.isArray(data.recovery_tracks) ? data.recovery_tracks : [];
    const langs = Array.isArray(data.language_validity) ? data.language_validity : [];
    const docs = Array.isArray(data.reusable_documents) ? data.reusable_documents : [];

    $("#cb-tracks-grid").innerHTML = tracks
      .map((t) => {
        const isRef = Boolean(t.is_partner_referral);
        const srcUrl = safeHref(t.official_source_url);
        const steps = Array.isArray(t.action_steps) ? t.action_steps : [];
        return `
          <article class="md-box md-box-pad" style="display:flex; flex-direction:column; gap:10px;">
            <div class="md-item-head">
              <div>
                <h2 class="md-item-title">${esc(t.title)}</h2>
                <div class="md-cell-sub">${esc(t.subtitle || "")}</div>
              </div>
              ${
                isRef
                  ? `<span class="md-badge md-badge-sponsored">${esc(t.disclosure_label || "合作轉介")}</span>`
                  : `<span class="md-badge md-badge-primary">${esc(t.quota_status_label || "官方路徑")}</span>`
              }
            </div>
            <div class="md-item-meta">
              ${t.target_timeline_label ? `<span class="md-badge md-badge-secondary">${esc(t.target_timeline_label)}</span>` : ""}
              ${t.estimated_cost_note ? `<span class="md-badge md-badge-secondary">${esc(t.estimated_cost_note)}</span>` : ""}
            </div>
            <p style="margin:0; font-size:0.86rem; color:var(--md-ink-secondary);">${esc(t.summary)}</p>
            ${
              steps.length
                ? `<ul class="md-plan-list">${steps.map((s) => `<li><i data-lucide="arrow-right" aria-hidden="true"></i><span>${esc(s)}</span></li>`).join("")}</ul>`
                : ""
            }
            ${isRef && t.disclosure_note ? `<div class="md-banner md-banner-info"><span class="md-banner-main"><i data-lucide="info" aria-hidden="true"></i><span>${esc(t.disclosure_note)}</span></span></div>` : ""}
            <div class="md-item-foot">
              ${srcUrl ? `<a class="md-btn md-btn-text md-primary md-btn-sm" href="${esc(srcUrl)}" target="_blank" rel="noopener noreferrer">${esc(t.official_source_title || "官方來源")} <i data-lucide="external-link" aria-hidden="true"></i></a>` : "<span></span>"}
              ${t.season_pass_renewal ? `<button type="button" class="md-btn md-btn-outline md-primary md-btn-sm" data-open-season-pass>續購通行證 NT$${esc(t.season_pass_renewal.price_ntd || 490)}</button>` : ""}
            </div>
          </article>
        `;
      })
      .join("");

    $$("[data-open-season-pass]", $("#cb-tracks-grid")).forEach((btn) => {
      btn.addEventListener("click", openSeasonPassDialog);
    });

    $("#cb-lang-grid").innerHTML = langs.length
      ? langs
          .map((l) => {
            const validCls = l.still_valid ? "md-badge-success" : "md-badge-danger";
            const nextCls = l.reusable_for_next_cycle ? "md-badge-primary" : "md-badge-warning";
            return `
              <article class="md-box md-box-pad" style="display:flex; flex-direction:column; gap:8px;">
                <div class="md-item-head">
                  <strong>${esc(l.display_name)} · ${esc(l.score)}</strong>
                  <span class="md-badge ${validCls}">${esc(l.status_label || (l.still_valid ? "仍有效" : "已過期"))}</span>
                </div>
                <div class="md-item-meta">
                  <span class="md-badge md-badge-secondary">測驗日 ${esc(l.test_date)}</span>
                  <span class="md-badge md-badge-secondary">${l.is_permanent ? "無期限" : `到期 ${esc(l.expires_on || "—")}`}</span>
                  <span class="md-badge ${nextCls}">${l.reusable_for_next_cycle ? "下梯次可用" : "下梯次須留意效期"}</span>
                </div>
                <p style="margin:0; font-size:0.84rem; color:var(--md-ink-secondary);">${esc(l.action_advice || "")}</p>
              </article>
            `;
          })
          .join("")
      : `<div class="md-box md-empty md-span-2"><p class="md-empty-title">未輸入語檢成績</p><p class="md-empty-meta">上方新增語檢與考試日期即可自動判定 2 年／永久效期</p></div>`;

    $("#cb-docs-grid").innerHTML = docs.length
      ? docs
          .map((d) => `
            <article class="md-box md-box-pad" style="display:flex; flex-direction:column; gap:8px;">
              <div class="md-item-head">
                <strong>${esc(d.doc_type_label || d.original_title)}</strong>
                <span class="md-badge md-badge-success">${esc(d.reusable_ratio_hint || "可沿用")}</span>
              </div>
              <p style="margin:0; font-size:0.84rem; color:var(--md-ink-secondary);">${esc(d.reuse_strategy || "")}</p>
              ${
                Array.isArray(d.recommended_updates) && d.recommended_updates.length
                  ? `<ul class="md-plan-list">${d.recommended_updates.map((u) => `<li><i data-lucide="check" aria-hidden="true"></i><span>${esc(u)}</span></li>`).join("")}</ul>`
                  : ""
              }
            </article>
          `)
          .join("")
      : `<div class="md-box md-empty md-span-2"><p class="md-empty-title">未勾選已有文件</p><p class="md-empty-meta">勾選現有草稿即可自動產出沿用修改清單</p></div>`;

    refreshIcons();
  }

  function initComebackPlanModule() {
    initTablist($("#cb-tablist"));
    addComebackLangRow();
    $("#cb-add-lang")?.addEventListener("click", () => addComebackLangRow());

    const docLabelMap = {
      study_plan: "讀書計畫草稿",
      autobiography: "自傳草稿",
      cv: "英文履歷 CV",
      recommendation: "師長推薦信",
    };

    $("#comeback-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const form = e.currentTarget;
      if (!form.reportValidity()) return;

      const rejected = $("#cb-rejected")
        .value.split(/[,，\n]/)
        .map((s) => s.trim())
        .filter(Boolean);
      const regions = $("#cb-regions")
        .value.split(/[,，]/)
        .map((s) => s.trim())
        .filter(Boolean);

      const languageTests = $$("#cb-lang-rows > div")
        .map((row) => ({
          test_type: row.querySelector(".cb-lang-type")?.value,
          score: row.querySelector(".cb-lang-score")?.value.trim(),
          test_date: row.querySelector(".cb-lang-date")?.value,
        }))
        .filter((x) => x.test_type && x.score && x.test_date);

      const existingDocuments = $$('input[name="cb-doc"]:checked', form).map((cb) => ({
        doc_type: cb.value,
        title: docLabelMap[cb.value] || cb.value,
        status: "draft",
      }));

      const btn = $("#cb-submit-btn");
      btn.disabled = true;
      try {
        const res = await apiRequest("/api/services/comeback-plan/generate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            home_school: $("#cb-home-school").value,
            rejected_partners: rejected,
            language_tests: languageTests,
            existing_documents: existingDocuments,
            preferred_regions: regions,
          }),
        });
        renderComebackResult(res);
        showToast("已產生 4 條復活路徑與語檢效期判定！", "success");
      } catch (err) {
        showToast(err.message, "danger");
      } finally {
        btn.disabled = false;
      }
    });
  }

  /* ==========================================================================
     MODULE 5: 學長姐領航 (#mentors)
     ========================================================================== */
  async function loadMentors() {
    const params = new URLSearchParams();
    const partner = $("#mt-filter-partner")?.value.trim() || "";
    const country = $("#mt-filter-country")?.value.trim() || "";
    const q = $("#mt-filter-q")?.value.trim() || "";
    if (partner) params.set("partner_school", partner);
    if (country) params.set("partner_country", country);
    if (q) params.set("q", q);

    try {
      const data = await apiRequest(`/api/services/mentors?${params.toString()}`);
      const list = Array.isArray(data) ? data : (data?.items || data?.mentors || []);
      state.mentors = list;
      renderMentors(list);
    } catch (err) {
      renderMentors([]);
      showToast(err.message, "danger");
    }
  }

  function renderMentors(mentors) {
    const badge = $("#mt-count-badge");
    const grid = $("#mt-grid");
    const empty = $("#mt-empty");

    if (badge) badge.textContent = `${mentors.length} 位`;
    if (!mentors.length) {
      grid.hidden = true;
      empty.hidden = false;
      return;
    }
    empty.hidden = true;
    grid.hidden = false;
    grid.innerHTML = mentors
      .map((m, idx) => {
        const slots = Array.isArray(m.remaining_slots) && m.remaining_slots.length
          ? m.remaining_slots
          : (Array.isArray(m.available_slots) ? m.available_slots : []);
        const topics = Array.isArray(m.topics) ? m.topics : [];
        return `
          <article class="md-box md-box-interactive md-item-card">
            <div class="md-item-head">
              <div>
                <h2 class="md-item-title">${esc(m.display_name)}</h2>
                <div class="md-cell-sub">${esc(m.home_school_name || m.home_school_id)} · ${esc(m.department || "")}</div>
              </div>
              <span class="md-badge md-badge-success">校信箱認證</span>
            </div>
            <div class="md-item-meta">
              <span class="md-badge md-badge-primary">${esc(m.partner_country)} · ${esc(m.partner_school)}</span>
              <span class="md-badge md-badge-secondary">${esc(m.exchange_term)}</span>
            </div>
            <div class="md-item-meta">
              ${topics.slice(0, 4).map((t) => `<span class="md-badge md-badge-secondary">${esc(t)}</span>`).join("")}
            </div>
            ${m.bio ? `<p style="margin:0; font-size:0.83rem; color:var(--md-ink-secondary);">${esc(m.bio)}</p>` : ""}
            <div class="md-item-foot">
              <div>
                <strong>${formatNtd(m.session_fee_ntd)}</strong>
                <span class="md-cell-sub">30 分鐘 · ${slots.length} 個可預約時段</span>
              </div>
              <button type="button" class="md-btn md-btn-filled md-primary md-btn-sm" data-book-mentor-idx="${idx}" ${slots.length ? "" : "disabled"}>
                預約 30 分鐘諮詢
              </button>
            </div>
          </article>
        `;
      })
      .join("");

    $$("[data-book-mentor-idx]", grid).forEach((btn) => {
      btn.addEventListener("click", () => {
        const mentor = state.mentors[Number(btn.dataset.bookMentorIdx)];
        if (mentor) openMentorBookDialog(mentor);
      });
    });
  }

  function openMentorBookDialog(mentor) {
    const fee = Number(mentor.session_fee_ntd || 600);
    const platformFee = Math.round(fee * 0.18);
    const payout = fee - platformFee;
    const slots = Array.isArray(mentor.remaining_slots) && mentor.remaining_slots.length
      ? mentor.remaining_slots
      : (mentor.available_slots || []);

    $("#mentor-book-title").textContent = `預約 ${mentor.display_name}（30 分鐘）`;
    $("#mb-mentor-id").value = mentor.mentor_id;
    $("#mb-fee-breakdown").innerHTML = `
      <div style="display:flex; justify-content:space-between; font-size:0.86rem; margin-bottom:4px;">
        <span>30 分鐘諮詢費用（${esc(mentor.partner_school)}）</span><strong>${formatNtd(fee)}</strong>
      </div>
      <div style="display:flex; justify-content:space-between; font-size:0.8rem; color:var(--md-muted);">
        <span>透明費用拆帳：平台服務費 18%（${formatNtd(platformFee)}）· 學長姐實領 82%（${formatNtd(payout)}）</span>
      </div>
    `;
    $("#mb-slot").innerHTML = slots.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join("");
    openDialog($("#mentor-book-dialog"));
  }

  async function loadMentorBookings() {
    try {
      const data = await apiRequest("/api/services/mentors/bookings");
      const list = Array.isArray(data) ? data : (data?.items || data?.bookings || []);
      state.mentorBookings = list;
      const lbl = $("#mt-bookings-label");
      if (lbl) lbl.textContent = `我的預約 (${list.length})`;
    } catch (_) {
      // Unauthenticated or empty
    }
  }

  function openMentorBookingsDialog() {
    const list = state.mentorBookings;
    const statusMap = {
      requested: ["md-badge-warning", "待學長姐確認"],
      confirmed: ["md-badge-success", "已確認時段"],
      completed: ["md-badge-primary", "已完成諮詢"],
      cancelled: ["md-badge-secondary", "已取消"],
    };
    $("#mentor-bookings-body").innerHTML = list.length
      ? list
          .map((b) => {
            const [cls, txt] = statusMap[b.status] || ["md-badge-secondary", b.status];
            return `
              <div class="md-box md-box-pad" style="padding:12px 14px;">
                <div class="md-item-head">
                  <strong>${esc(b.mentor_display_name)} · ${esc(b.partner_school)}</strong>
                  <span class="md-badge ${cls}">${esc(txt)}</span>
                </div>
                <div class="md-cell-sub" style="margin-top:4px;">
                  時段：${esc(b.selected_slot)} · ${formatNtd(b.session_fee_ntd)}（含平台費 ${formatNtd(b.platform_fee_ntd)}）
                </div>
              </div>
            `;
          })
          .join("")
      : `<div class="md-empty" style="padding:20px 10px;"><p class="md-empty-title">目前尚無諮詢預約</p><p class="md-empty-meta">0 筆紀錄 · 依目標姊妹校搜尋跨校學長姐即可預約</p></div>`;
    openDialog($("#mentor-bookings-dialog"));
  }

  function initMentorsModule() {
    const reload = debounce(loadMentors, 220);
    ["#mt-filter-partner", "#mt-filter-country", "#mt-filter-q"].forEach((s) => $(s)?.addEventListener("input", reload));

    $("#open-mentor-sheet")?.addEventListener("click", () => {
      $("#mc-home-school").value = state.selectedSchoolId;
      openDialog($("#mentor-sheet"));
    });
    $("#open-mentor-bookings")?.addEventListener("click", () => {
      loadMentorBookings().then(openMentorBookingsDialog);
    });

    $("#mentor-create-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const form = e.currentTarget;
      if (!form.reportValidity()) return;
      const topics = $("#mc-topics").value.split(/[,，]/).map((s) => s.trim()).filter(Boolean);
      const slots = $("#mc-slots").value.split(/[,，]/).map((s) => s.trim()).filter(Boolean);
      try {
        await apiRequest("/api/services/mentors", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            display_name: $("#mc-name").value.trim(),
            home_school: $("#mc-home-school").value,
            department: $("#mc-dept").value.trim(),
            partner_country: $("#mc-country").value.trim(),
            partner_school: $("#mc-partner").value.trim(),
            exchange_term: $("#mc-term").value.trim(),
            session_fee_ntd: Number($("#mc-fee").value || 600),
            topics: topics.length ? topics : ["選課與申請"],
            available_slots: slots,
            bio: $("#mc-bio").value.trim(),
          }),
        });
        form.reset();
        closeDialog($("#mentor-sheet"));
        showToast("已登錄成為領航學長姐！", "success");
        loadMentors();
      } catch (err) {
        showToast(err.message, "danger");
      }
    });

    $("#mentor-book-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const form = e.currentTarget;
      if (!form.reportValidity()) return;
      const mentorId = $("#mb-mentor-id").value;
      try {
        await apiRequest(`/api/services/mentors/${encodeURIComponent(mentorId)}/book`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            student_alias: state.user?.display_name || "交換申請同學",
            student_home_school: schoolNameById(state.selectedSchoolId),
            selected_slot: $("#mb-slot").value,
            note: $("#mb-question").value.trim(),
            commission_rate: 0.18,
          }),
        });
        form.reset();
        closeDialog($("#mentor-book-dialog"));
        showToast("已送出 30 分鐘諮詢預約！", "success");
        loadMentors();
        loadMentorBookings();
      } catch (err) {
        showToast(err.message, "danger");
      }
    });
  }

  /* ==========================================================================
     MODULE 6: 國際處後台 (#oia-portal)
     ========================================================================== */
  async function loadOiaDashboard(schoolId) {
    state.oiaSchoolId = schoolId || "cgu";
    const schoolBadge = $("#oia-school-badge");
    if (schoolBadge) schoolBadge.textContent = schoolNameById(state.oiaSchoolId);

    try {
      const data = await apiRequest(`/api/services/oia/${encodeURIComponent(state.oiaSchoolId)}/dashboard`);
      renderOiaDashboard(data);
    } catch (err) {
      showToast(err.message, "danger");
    }
  }

  function renderOiaBars(container, items) {
    if (!container) return;
    if (!items || !items.length) {
      container.innerHTML = `<div class="md-empty" style="padding:18px 8px;"><p class="md-empty-meta">0 筆匿名訊號 · 累積達匿名門檻後將自動顯示統計</p></div>`;
      return;
    }
    const maxVal = Math.max(1, ...items.map((i) => Number(i.count || 0)));
    container.innerHTML = items
      .map((item) => {
        const pct = item.suppressed || !item.count ? 0 : Math.round((item.count / maxVal) * 100);
        return `
          <div class="md-bar-row">
            <div class="md-bar-meta">
              <span>${esc(item.label || item.category)}</span>
              <span style="color:var(--md-muted);">${esc(item.display_count ?? `${item.count ?? 0} 筆`)}</span>
            </div>
            <div class="md-bar-track">
              <div class="md-bar-fill" style="width:${pct}%"></div>
            </div>
          </div>
        `;
      })
      .join("");
  }

  function renderOiaDashboard(data) {
    if (!data) return;
    const schoolBadge = $("#oia-school-badge");
    if (schoolBadge) {
      schoolBadge.textContent = data.is_pilot_school
        ? `${data.school_name} · 試點就緒`
        : data.school_name;
    }

    const entries = Array.isArray(data.brochure_entries) ? data.brochure_entries : [];
    const base = data.effective_brochure || data.base_brochure || {};
    const rows = [];

    if (!entries.some((e) => e.entry_key === "home_brochure")) {
      rows.push({
        partner_school: `${data.school_name} 全校交換簡章（基準）`,
        partner_quota_status: "open",
        application_deadline: base.application_deadline || base.window_summary || "依官網公告",
        study_plan_limit: base.study_plan_limit || "依當期簡章",
        verified_by_oia: Boolean(base.verified_by_oia),
        updated_by_officer: base.updated_by_officer || null,
      });
    }
    entries.forEach((e) => rows.push(e));

    const quotaMap = {
      open: ["md-badge-success", "本期開放"],
      waitlist: ["md-badge-warning", "候補／二招"],
      closed: ["md-badge-danger", "已額滿"],
    };

    $("#oia-table-body").innerHTML = rows
      .map((r) => {
        const [qCls, qTxt] = quotaMap[r.partner_quota_status] || ["md-badge-secondary", r.partner_quota_status || "待確認"];
        const verifyBadge = r.verified_by_oia
          ? `<span class="md-badge md-badge-success">校方確認</span>`
          : `<span class="md-badge md-badge-secondary">公開基準</span>`;
        return `
          <tr>
            <th scope="row">
              ${esc(r.partner_school || r.entry_key)}
              ${r.official_notice_note ? `<span class="md-cell-sub">${esc(r.official_notice_note)}</span>` : ""}
            </th>
            <td data-label="名額狀態"><span class="md-badge ${qCls}">${esc(qTxt)}</span></td>
            <td data-label="截止日">${esc(r.application_deadline || "依官網公告")}</td>
            <td data-label="讀書計畫規定">${esc(r.study_plan_limit || "—")}</td>
            <td data-label="確認標章">
              ${verifyBadge}
              ${r.updated_by_officer ? `<span class="md-cell-sub">${esc(r.updated_by_officer)}</span>` : ""}
            </td>
          </tr>
        `;
      })
      .join("");

    if (data.privacy_notice) {
      $("#oia-privacy-notice").textContent = data.privacy_notice;
    }

    renderOiaBars($("#oia-faq-bars"), data.anonymous_faq_clusters || []);
    renderOiaBars($("#oia-docgap-bars"), data.anonymous_document_gap_stats || []);

    const sub = data.subscription || {};
    const statusLabel = {
      pilot_active: ["md-badge-success", "試點校開通中"],
      active: ["md-badge-success", "機構年約有效"],
      preview: ["md-badge-secondary", "公開預覽版"],
    }[sub.license_status] || ["md-badge-secondary", sub.license_status || "—"];

    $("#oia-license-card").innerHTML = `
      <div class="md-module-head" style="margin-bottom:8px;">
        <div>
          <h3 class="md-dialog-title">機構年約授權狀態 · ${esc(data.school_name)}</h3>
          <div class="md-cell-sub">方案代碼：${esc(sub.annual_plan_tier || "pilot_partner")} · 年費 ${sub.effective_annual_fee_ntd === 0 ? "試點免收" : formatNtd(sub.effective_annual_fee_ntd)}</div>
        </div>
        <span class="md-badge ${statusLabel[0]}">${esc(statusLabel[1])}</span>
      </div>
      <p style="margin:0 0 10px; font-size:0.85rem; color:var(--md-ink-secondary);">${esc(sub.summary || "")}</p>
      <ul class="md-plan-list">
        ${(sub.included_capabilities || []).map((c) => `<li><i data-lucide="check" aria-hidden="true"></i><span>${esc(c)}</span></li>`).join("")}
      </ul>
    `;
    refreshIcons();
  }

  function initOiaModule() {
    initTablist($("#oia-tabs .md-tablist"));

    $("#oia-school-select")?.addEventListener("change", (e) => {
      loadOiaDashboard(e.target.value);
    });

    $("#open-oia-sheet")?.addEventListener("click", () => openDialog($("#oia-sheet")));

    $("#oia-update-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const form = e.currentTarget;
      if (!form.reportValidity()) return;
      const partner = $("#ou-partner").value.trim();
      const isHome = /全校|簡章/.test(partner);
      try {
        await apiRequest(`/api/services/oia/${encodeURIComponent(state.oiaSchoolId)}/updates`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            entry_key: isHome ? "home_brochure" : partner.slice(0, 60),
            partner_school: partner,
            partner_quota_status: $("#ou-quota-status").value,
            application_deadline: $("#ou-deadline").value || null,
            study_plan_limit: $("#ou-limit").value.trim() || null,
            official_notice_note: $("#ou-note").value.trim() || null,
          }),
        });
        form.reset();
        closeDialog($("#oia-sheet"));
        showToast("已更新並加蓋「校方確認」標章！", "success");
        loadOiaDashboard(state.oiaSchoolId);
      } catch (err) {
        showToast(err.message, "danger");
      }
    });
  }

  /* ==========================================================================
     MODULE 7: 落地生存包 (#survival-pack)
     ========================================================================== */
  const SURVIVAL_CAT_LABELS = {
    visa: ["md-badge-primary", "簽證與居留"],
    insurance: ["md-badge-warning", "保險"],
    esim: ["md-badge-success", "網卡與通訊"],
    banking: ["md-badge-secondary", "開戶與匯款"],
  };

  function updateSurvivalProgress(tasks) {
    const total = tasks.length;
    const done = tasks.filter((t) => Boolean(t.completed)).length;
    const pct = total ? Math.round((done / total) * 100) : 0;
    $("#sp-progress-badge").textContent = `${done} / ${total}`;
    $("#sp-progress-pct").textContent = `${pct}%`;
    $("#sp-progress-fill").style.width = `${pct}%`;
    $("#sp-progressbar").setAttribute("aria-valuenow", String(pct));
  }

  function renderSurvivalPlan(data) {
    state.survivalPlan = data;
    const tasks = Array.isArray(data?.tasks) ? data.tasks : [];
    const offers = Array.isArray(data?.partner_offers) ? data.partner_offers : [];

    $("#sp-empty").hidden = true;
    $("#sp-result").hidden = false;
    $("#sp-progress-title").textContent = `${data.country_name_zh || data.country_name || data.country_slug || ""} 落地待辦（出發日 ${formatDateShort(data.departure_date)}）`;
    updateSurvivalProgress(tasks);

    const listEl = $("#sp-tasks-list");
    listEl.innerHTML = tasks
      .map((task) => {
        const [cCls, cTxt] = SURVIVAL_CAT_LABELS[task.category] || ["md-badge-secondary", task.category_label || task.category || "待辦"];
        const links = Array.isArray(task.official_links)
          ? task.official_links
          : (task.official_url ? [{ title: task.official_source_title || "官方網站", url: task.official_url }] : []);
        const done = Boolean(task.completed);
        const taskDesc = task.detail || task.action_note || task.description || "";
        return `
          <label class="md-task-row" data-done="${done ? "true" : "false"}" data-task-id="${esc(task.task_id)}">
            <input type="checkbox" class="md-task-check" ${done ? "checked" : ""} data-toggle-task="${esc(task.task_id)}" />
            <div class="md-task-body">
              <div class="md-task-top">
                <span class="md-badge md-badge-secondary">${esc(task.milestone || task.window_label || task.offset_label || "")}</span>
                <span class="md-badge ${cCls}">${esc(task.category_label || cTxt)}</span>
                <span class="md-task-title">${esc(task.title)}</span>
                <span class="md-cell-sub" style="margin-inline-start:auto; margin-top:0;">期限 ${esc(formatDateShort(task.due_date))}</span>
              </div>
              ${taskDesc ? `<div class="md-cell-sub">${esc(taskDesc)}</div>` : ""}
              ${
                links.length
                  ? `<div style="display:flex; flex-wrap:wrap; gap:8px; margin-top:3px;">
                      ${links
                        .map((lnk) => {
                          const href = safeHref(lnk.url || lnk.href);
                          return href
                            ? `<a class="md-btn md-btn-text md-primary md-btn-sm" style="min-height:26px; padding:0 6px;" href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(lnk.title || lnk.label || "官方連結")} <i data-lucide="external-link" aria-hidden="true"></i></a>`
                            : "";
                        })
                        .join("")}
                    </div>`
                  : ""
              }
            </div>
          </label>
        `;
      })
      .join("");

    $$("[data-toggle-task]", listEl).forEach((cb) => {
      cb.addEventListener("change", async () => {
        const taskId = cb.dataset.toggleTask;
        const checked = cb.checked;
        const row = cb.closest(".md-task-row");
        if (row) row.dataset.done = checked ? "true" : "false";
        const target = tasks.find((t) => t.task_id === taskId);
        if (target) target.completed = checked;
        updateSurvivalProgress(tasks);

        try {
          await apiRequest(`/api/services/survival-pack/tasks/${encodeURIComponent(taskId)}/toggle`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ completed: checked }),
          });
        } catch (err) {
          // Roll back UI on failure
          cb.checked = !checked;
          if (row) row.dataset.done = !checked ? "true" : "false";
          if (target) target.completed = !checked;
          updateSurvivalProgress(tasks);
          showToast(err.message, "danger");
        }
      });
    });

    const offersGrid = $("#sp-offers-grid");
    offersGrid.innerHTML = offers.length
      ? offers
          .map((offer) => {
            const href = safeHref(offer.offer_url || offer.url);
            const privacyHref = safeHref(offer.privacy_policy_url || "/privacy#partner-offers");
            return `
              <article class="md-box md-box-pad" style="display:flex; flex-direction:column; gap:8px; padding:14px 16px;">
                <div class="md-item-head">
                  <div>
                    <strong>${esc(offer.title || offer.provider_name)}</strong>
                    ${offer.category_label ? `<div class="md-cell-sub">${esc(offer.category_label)}</div>` : ""}
                  </div>
                  <span class="md-badge md-badge-sponsored">${esc(offer.disclosure_badge || "合作優惠｜含分潤")}</span>
                </div>
                <div style="font-size:0.84rem; color:var(--md-ink-secondary);">${esc(offer.summary || offer.offer_summary || "")}</div>
                <div class="md-cell-sub">${esc(offer.disclosure_text || "透過本連結申辦可能產生合作分潤，不影響你的價格；本站不向業者傳送你的個資。")}</div>
                <div class="md-item-foot">
                  <a href="${esc(privacyHref)}" class="md-btn md-btn-text md-secondary md-btn-sm">隱私說明</a>
                  ${href ? `<a href="${esc(href)}" target="_blank" rel="noopener noreferrer sponsored" class="md-btn md-btn-outline md-primary md-btn-sm">查看方案</a>` : ""}
                </div>
              </article>
            `;
          })
          .join("")
      : `<div class="md-empty" style="padding:16px;"><p class="md-empty-meta">此國家暫無合作優惠方案，請參考上方官方連結辦理。</p></div>`;

    refreshIcons();
  }

  function initSurvivalPackModule() {
    const depInput = $("#sp-departure");
    if (depInput && !depInput.value) {
      const target = new Date(Date.now() + 120 * 86400000);
      depInput.value = target.toISOString().slice(0, 10);
    }

    $("#sp-plan-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const form = e.currentTarget;
      if (!form.reportValidity()) return;
      const btn = $("#sp-plan-btn");
      btn.disabled = true;
      try {
        const res = await apiRequest("/api/services/survival-pack/plan", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            country_slug: $("#sp-country").value,
            departure_date: $("#sp-departure").value,
            partner_school: $("#sp-partner").value.trim() || null,
          }),
        });
        renderSurvivalPlan(res);
        showToast("已依出發日排定 T-90 至 D+14 落地時程！", "success");
      } catch (err) {
        showToast(err.message, "danger");
      } finally {
        btn.disabled = false;
      }
    });
  }

  /* ---------- Global Controls & Bootstrap ---------- */
  function initGlobalControls() {
    $("#global-school-select")?.addEventListener("change", (e) => {
      state.selectedSchoolId = e.target.value;
      ["#dr-home-school", "#cb-home-school", "#cc-home-school", "#drc-school", "#mc-home-school"].forEach((s) => {
        const el = $(s);
        if (el) el.value = state.selectedSchoolId;
      });
    });

    $("#season-pass-btn")?.addEventListener("click", openSeasonPassDialog);
    $("#account-pill")?.addEventListener("click", openAccountDialog);

    $("#account-logout-btn")?.addEventListener("click", async () => {
      try {
        await apiRequest("/auth/logout", { method: "POST" });
      } catch (_) {}
      state.user = null;
      renderSessionUI();
      closeDialog($("#account-dialog"));
      showToast("已登出帳號。");
    });
  }

  async function boot() {
    initTheme();
    initDialogs();
    initFormValidation();
    initShellNavigation();
    initGlobalControls();
    initCreditMapModule();
    initDocumentReviewModule();
    initShellMarketModule();
    initComebackPlanModule();
    initMentorsModule();
    initOiaModule();
    initSurvivalPackModule();

    populateSchoolSelects();
    switchModule(resolveInitialModule(), false);

    await Promise.allSettled([loadUniversities(), loadSession(), loadSeasonPass()]);
    refreshIcons();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
