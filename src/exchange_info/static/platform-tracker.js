/* My applications (#overview): a flat task board over the student's real data.
   Rows are the preparation tasks of the saved preferences (UniWayMultiPlan.workRows), plus personal calendar
   entries; the stat strip, preferences and deadlines read the same state the rest of the app uses. */
window.UniWayTracker = (() => {
  "use strict";
  const VIEW_KEY = "uniway-tracker-view-v1";
  const GROUPS = [
    { status: "preparing", title: "進行中" },
    { status: "todo", title: "待辦" },
    { status: "ready", title: "已完成" },
  ];
  const VIEWS = [["list", "list-checks", "列表"], ["board", "layers", "看板"], ["timeline", "calendar-range", "時程"]];
  let view = "list", schoolFilter = "", scheduled = 0;
  try { view = VIEWS.some(([id]) => id === localStorage.getItem(VIEW_KEY)) ? localStorage.getItem(VIEW_KEY) : "list"; } catch (_) { view = "list"; }

  const root = () => document.querySelector("#my-applications");
  const pad = (value) => String(value).padStart(2, "0");
  // Catalogue names pair the Chinese name with the English one; the chip keeps the part a student recognises.
  const shortName = (name) => truncate(String(name || "").replace(/\s+[A-Za-z].*$/, ""), 12);
  const shortDate = (key) => { const date = parseLocalDate(key); return date ? `${date.getMonth() + 1}/${pad(date.getDate())}` : ""; };

  function taskRows() {
    const rows = [];
    let plan = [];
    try { plan = window.UniWayMultiPlan?.workRows?.() || []; } catch (_) { plan = []; }
    let path = [];
    try { path = window.UniWayApplicationPath?.workbenchRows?.() || []; } catch (_) { path = []; }
    path.forEach((row) => rows.push(row));
    // The open plan already lists what its school asks for, so the generic list for that school would repeat it.
    // A task the student has dated, started or finished stays: it is their own record.
    const covered = path[0] ? shortName(path[0].school) : "";
    plan.filter((task) => task.date || task.status !== "todo" || !covered || shortName(task.schoolName) !== covered).forEach((task) => rows.push({ key: task.id, title: task.title, status: ["todo", "preparing", "ready"].includes(task.status) ? task.status : "todo", school: task.schoolName || "", date: task.date || "", plan: true }));
    (state.calendarEvents || []).filter((event) => event.origin !== "official" && event.title && parseLocalDate(event.date)).forEach((event) => {
      rows.push({
        key: `event-${event.id || `${event.title}-${event.date}`}`,
        title: event.title,
        status: ["todo", "preparing", "ready"].includes(event.status) ? event.status : "todo",
        school: event.schoolName || "",
        date: event.date,
        plan: false,
        calendarEventId: event.id ? String(event.id) : "",
      });
    });
    rows.sort((a, b) => (a.date || "9999").localeCompare(b.date || "9999") || ((a.order ?? 1e9) - (b.order ?? 1e9)) || a.title.localeCompare(b.title, "zh-Hant"));
    rows.forEach((row, index) => { row.number = `UW-${pad(index + 1)}`; });
    return rows;
  }

  function priority(row) {
    if (row.status === "ready" || !row.date) return { icon: "layers", tone: "normal", label: "一般" };
    const days = calendarDaysUntil(row.date);
    if (days !== null && days <= 7) return { icon: "clock-alert", tone: "urgent", label: "緊急" };
    if (days !== null && days <= 21) return { icon: "flag", tone: "high", label: "優先" };
    return { icon: "layers", tone: "normal", label: "一般" };
  }

  function dueHtml(row) {
    if (!row.date) return "";
    const days = calendarDaysUntil(row.date);
    return `<small class="due${row.status !== "ready" && days !== null && days <= 7 ? " soon" : ""}">${shortDate(row.date)}</small>`;
  }

  function rowHtml(row) {
    const level = priority(row);
    const label = `${escapeHtml(row.title)}：${row.status === "ready" ? "已完成，點擊改回待辦" : "標記為已完成"}`;
    const ring = row.workspaceTaskId
      ? `<button type="button" class="pr-ring ${row.status}" role="checkbox" aria-checked="${row.status === "ready"}" aria-label="${label}" data-tracker-ws-toggle="${escapeHtml(row.workspaceTaskId)}"></button>`
      : row.calendarEventId
      ? `<button type="button" class="pr-ring ${row.status}" role="checkbox" aria-checked="${row.status === "ready"}" aria-label="${label}" data-tracker-cal-toggle="${escapeHtml(row.calendarEventId)}" data-tracker-status="${escapeHtml(row.status)}"></button>`
      : row.plan
      ? `<button type="button" class="pr-ring ${row.status}" role="checkbox" aria-checked="${row.status === "ready"}" aria-label="${label}" data-tracker-toggle="${escapeHtml(row.key)}"></button>`
      : `<span class="pr-ring ${row.status}" aria-hidden="true"></span>`;
    return `<li class="pr-task ${row.status}" data-tracker-row>
      <span class="pr-prio ${level.tone}" title="${level.label}"><i data-lucide="${level.icon}" aria-hidden="true"></i><span class="visually-hidden">${level.label}</span></span>
      <code>${row.number}</code>${ring}
      ${row.href ? `<a class="pr-task-title" href="${escapeHtml(row.href)}">${escapeHtml(row.title)}</a>` : `<span class="pr-task-title">${escapeHtml(row.title)}</span>`}
      ${row.school ? `<span class="pr-task-chip">${escapeHtml(shortName(row.school))}</span>` : ""}${dueHtml(row)}</li>`;
  }

  function listHtml(rows) {
    return GROUPS.map((group) => {
      const items = rows.filter((row) => row.status === group.status);
      return `<section class="pr-group ${group.status}" aria-label="${group.title}"><header><i data-lucide="chevron-down" aria-hidden="true"></i><span class="pr-ring ${group.status}" aria-hidden="true"></span><strong>${group.title}</strong><small>${items.length}</small></header>${items.length ? `<ul>${items.map(rowHtml).join("")}</ul>` : '<p class="pr-group-empty">沒有任務</p>'}</section>`;
    }).join("");
  }

  function boardHtml(rows) {
    return `<div class="pr-kanban">${GROUPS.map((group) => {
      const items = rows.filter((row) => row.status === group.status);
      return `<section class="pr-column ${group.status}" aria-label="${group.title}"><header><span class="pr-ring ${group.status}" aria-hidden="true"></span><strong>${group.title}</strong><small>${items.length}</small></header><ul>${items.map((row) => `<li class="pr-card"><code>${row.number}</code><span>${escapeHtml(row.title)}</span><footer>${row.school ? `<span class="pr-task-chip">${escapeHtml(shortName(row.school))}</span>` : ""}${dueHtml(row)}</footer></li>`).join("") || '<li class="pr-group-empty">沒有任務</li>'}</ul></section>`;
    }).join("")}</div>`;
  }

  function timelineHtml(rows) {
    const dated = rows.filter((row) => row.date);
    if (!dated.length) return '<p class="pr-group-empty pr-pad">還沒有排上日期的任務。</p>';
    const byMonth = new Map();
    dated.forEach((row) => { const month = row.date.slice(0, 7); byMonth.set(month, [...(byMonth.get(month) || []), row]); });
    return [...byMonth].map(([month, items]) => `<section class="pr-group"><header><strong>${month.replace("-", " / ")}</strong><small>${items.length}</small></header><ul>${items.map(rowHtml).join("")}</ul></section>`).join("");
  }

  function emptyHtml() {
    if (!state.account) return `<div class="pr-empty"><i data-lucide="log-in" aria-hidden="true"></i><div><strong>登入後，這裡會列出你的準備任務</strong></div><button type="button" class="pr-navy-button" data-tracker-login>登入</button></div>`;
    if (window.UniWayPlanIndex?.current()?.items?.length) return `<div class="pr-empty"><div><strong>繼續上方的申請計畫</strong></div><button type="button" data-tracker-add>新增待辦</button></div>`;
    if (!state.applications.size) return `<div class="pr-empty"><i data-lucide="bookmark" aria-hidden="true"></i><div><strong>還沒有志願</strong><p>加入志願後開始準備。</p></div><a class="pr-navy-button" href="#partners">找交換學校</a></div>`;
    return `<div class="pr-empty"><i data-lucide="loader-circle" aria-hidden="true"></i><div><strong>正在整理你的準備任務</strong></div></div>`;
  }

  function verifiedHomeEvents() {
    const today = localDateKey();
    return (state.dashboard?.application_periods || [])
      .filter((p) => p.scope === "home_application" && p.date_status === "verified_exact" && p.deadline_at && p.status !== "closed")
      .map((p) => {
        const parsed = new Date(p.deadline_at);
        if (Number.isNaN(parsed.getTime())) return null;
        const dateKey = parsed.toLocaleDateString("sv-SE", { timeZone: "Asia/Taipei" });
        const date = dateKey >= today ? parseLocalDate(dateKey) : null;
        if (!date) return null;
        const timeStr = parsed.toLocaleTimeString("en-GB", { timeZone: "Asia/Taipei", hour: "2-digit", minute: "2-digit", hour12: false });
        const timeSuffix = timeStr && timeStr !== "00:00" ? ` ${timeStr}` : "";
        return {
          date,
          timeStr: timeSuffix.trim(),
          title: activeHomeSchool() === "長庚大學" ? `長庚 116-1 校內截止${timeSuffix}` : `${p.title}${timeSuffix}`,
          scope: "校內截止",
        };
      })
      .filter(Boolean);
  }

  function combinedUpcomingDeadlines(limit = 3) {
    let list = [];
    try { list = upcomingDeadlines(limit); } catch (_) { list = []; }
    const homeEvents = verifiedHomeEvents();
    const seenDates = new Set(list.map((item) => localDateKey(item.date)));
    homeEvents.forEach((item) => {
      if (!seenDates.has(localDateKey(item.date))) list.unshift(item);
    });
    return list.sort((a, b) => a.date - b.date).slice(0, limit);
  }

  function statsHtml(rows) {
    // Tasks of the open plan are capped in the list, so their counts come from the plan itself.
    const own = rows.filter((row) => !row.href);
    const planTotals = window.UniWayApplicationPath?.workbenchTotals?.() || { done: 0, total: 0 };
    const done = own.filter((row) => row.status === "ready").length + planTotals.done;
    const totalTasks = own.length + planTotals.total;
    const next = combinedUpcomingDeadlines(1)[0] || null;
    const days = next ? calendarDaysUntil(localDateKey(next.date)) : null;
    const docs = state.dashboard ? documentChecklistItems() : [];
    const missing = docs.filter((item) => readinessStatus(item.id) !== "ready").length;
    const picks = state.applications.size;
    const maxPrefs = state.dashboard?.maximum_preferences || 5;
    const nextLabel = next ? `${shortDate(localDateKey(next.date))}${next.timeStr ? ` ${next.timeStr}` : ""} ${truncate(next.scope || next.title, 8)}` : "—";
    const cells = [
      { label: "已完成任務", value: totalTasks ? `${done} / ${totalTasks}` : "—", pct: totalTasks ? done / totalTasks : 0, tone: "navy" },
      { label: "下一個截止", value: nextLabel, pct: days === null ? 0 : Math.max(0.08, 1 - Math.min(days, 60) / 60), tone: "coral" },
      { label: "我的志願", value: picks ? `${picks} 間` : "—", pct: Math.min(1, picks / maxPrefs), tone: "blue" },
      { label: "待補文件", value: docs.length ? `${missing} 份` : "—", pct: docs.length ? missing / docs.length : 0, tone: "amber" },
    ];
    return cells.map((cell) => `<div class="pr-stat ${cell.tone}"><small>${cell.label}</small><strong>${escapeHtml(cell.value)}</strong><span class="bar"><span style="width:${Math.round(cell.pct * 100)}%"></span></span></div>`).join("");
  }

  function picksHtml() {
    const names = [...state.applications];
    const rows = names.map((name, index) => {
      const item = partnerByName(name);
      if (!item) return "";
      const match = partnerMatch(item);
      const ok = match.tone === "strong";
      const chip = state.eligibilityProfile ? `<span class="pr-pick-state ${ok ? "ok" : "warn"}">${ok ? "符合資格" : escapeHtml(truncate(match.label, 8))}</span>` : "";
      return `<li><span class="pr-rank">${index + 1}</span><span class="pr-pick-name"><strong>${escapeHtml(item.school_name)}</strong><small>${escapeHtml([item.country, item.location?.city].filter(Boolean).join("・"))}</small></span>${chip}</li>`;
    }).join("");
    const activeHashParams = new URLSearchParams((location.hash.split("?")[1] || ""));
    const planId = activeHashParams.get("plan") || window.UniWayPlanIndex?.current?.()?.items?.find((p) => !p.archived)?.id || "";
    const isCgu = Boolean(window.cguDemoStorageIsolated) || activeHomeSchool() === "長庚大學";
    const adjustHref = planId ? `#my-application?${new URLSearchParams({ plan: planId, view: "level", level: isCgu ? "cgu-shortlist" : "target", from: "schedule" }).toString()}` : "#favorites";
    return `<section class="pr-side-card"><header><strong>我的志願</strong><a href="${escapeHtml(adjustHref)}">調整順序</a></header>${rows ? `<ol>${rows}</ol>` : '<p class="pr-group-empty pr-pad">還沒有志願。</p>'}</section>`;
  }

  function deadlinesHtml() {
    const list = combinedUpcomingDeadlines(3);
    const items = list.map((event, index) => {
      const key = localDateKey(event.date), days = calendarDaysUntil(key);
      return `<li><span class="pr-date ${index === 0 ? "hot" : ""}"><small>${event.date.getMonth() + 1}月</small><strong>${pad(event.date.getDate())}</strong></span><span class="pr-deadline-copy"><strong>${escapeHtml(truncate(event.title, 28))}</strong><small>${days === 0 ? "就是今天" : `還有 ${days} 天`}</small></span></li>`;
    }).join("");
    return `<section class="pr-side-card pr-pad"><strong>接下來的期限</strong>${items ? `<ol class="pr-deadlines">${items}</ol>` : '<p class="pr-group-empty">目前沒有已確認的官方期限。</p>'}</section>`;
  }

  function render() {
    scheduled = 0;
    const host = root();
    if (!host || !state.dashboard) return;
    window.UniWayPlanIndex?.refresh();
    const all = taskRows();
    host.dataset.empty = String(all.length === 0);
    host.dataset.signedOut = String(!state.account);
    const rows = schoolFilter ? all.filter((row) => row.school === schoolFilter) : all;
    const term = state.eligibilityProfile?.targetTerm ? targetTermLabel(state.eligibilityProfile.targetTerm) : "";
    host.querySelector("#tracker-pill").textContent = [term, activeHomeSchool()].filter(Boolean).join(" · ");
    host.querySelectorAll("[data-tracker-view]").forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.trackerView === view)));
    const filter = host.querySelector("#tracker-filter");
    const schools = [...new Set(all.map((row) => row.school).filter(Boolean))];
    if (filter.dataset.options !== schools.join("|")) {
      filter.dataset.options = schools.join("|");
      filter.innerHTML = `<option value="">全部學校</option>${schools.map((name) => `<option>${escapeHtml(name)}</option>`).join("")}`;
    }
    filter.value = schools.includes(schoolFilter) ? schoolFilter : "";
    host.querySelector("#tracker-stats").innerHTML = statsHtml(all);
    const main = host.querySelector("#tracker-main");
    const body = !all.length ? emptyHtml() : view === "board" ? boardHtml(rows) : view === "timeline" ? timelineHtml(rows) : listHtml(rows);
    main.querySelector("#tracker-body").innerHTML = body;
    host.querySelector("#tracker-side").innerHTML = picksHtml() + deadlinesHtml();
    initIcons();
  }

  function schedule() { if (!scheduled) scheduled = window.requestAnimationFrame(render); }

  function addTask() {
    const form = root()?.querySelector("[data-tracker-quick]");
    if (!form) return;
    form.hidden = false;
    form.elements.date.value = form.elements.date.value || localDateKey();
    form.elements.title.focus();
  }

  document.addEventListener("submit", (event) => {
    const form = event.target.closest?.("[data-tracker-quick]");
    if (!form) return;
    event.preventDefault();
    if (window.UniWayApplicationPath?.hasActivePlan?.()) {
      const fd = new FormData(form);
      const title = String(fd.get("title") || "").trim();
      const dueDate = String(fd.get("date") || "");
      if (!title) return;
      window.UniWayApplicationPath.addPersonalTodo({ title, dueDate })
        .then((ok) => {
          if (ok) {
            form.reset();
            form.hidden = true;
            render();
            announce("已加入待辦。", "info");
          }
        })
        .catch((err) => announce(err.message || "加入待辦失敗。", "info"));
      return;
    }
    if (addCalendarEvent(form)) {
      form.reset();
      form.hidden = true;
      render();
      announce("已加入待辦。", "info");
    }
  });


  document.addEventListener("click", (event) => {
    const host = root();
    if (!host || !host.contains(event.target)) return;
    const viewButton = event.target.closest("[data-tracker-view]");
    if (viewButton) {
      view = viewButton.dataset.trackerView;
      try { localStorage.setItem(VIEW_KEY, view); } catch (_) { /* the view still switches for this visit */ }
      render();
      return;
    }
    if (event.target.closest("#tracker-add, [data-tracker-add]")) { addTask(); return; }
    if (event.target.closest("[data-tracker-login]")) { openAuthDialog("login"); return; }
    const wsToggle = event.target.closest("[data-tracker-ws-toggle]");
    if (wsToggle) {
      window.UniWayApplicationPath?.togglePersonalTodo?.(wsToggle.dataset.trackerWsToggle)
        ?.catch((err) => announce(err.message || "更新待辦失敗。", "info"));
      return;
    }
    const calToggle = event.target.closest("[data-tracker-cal-toggle]");
    if (calToggle) {
      const nextStatus = calToggle.dataset.trackerStatus === "ready" ? "todo" : "ready";
      if (typeof updateCalendarTaskStatus === "function") updateCalendarTaskStatus(calToggle.dataset.trackerCalToggle, nextStatus);
      render();
      return;
    }
    const toggle = event.target.closest("[data-tracker-toggle]");
    if (toggle) {
      const checkbox = document.querySelector(`[data-multi-task="${CSS.escape(toggle.dataset.trackerToggle)}"]`);
      if (checkbox) checkbox.click();
      else announce("這項任務要在下方「我的志願與共用準備」更新。", "info");
      window.setTimeout(render, 60);
    }
  });
  document.addEventListener("change", (event) => {
    if (event.target.id !== "tracker-filter") return;
    schoolFilter = event.target.value;
    render();
  });
  document.addEventListener("keydown", (event) => {
    const host = root();
    if (!host || host.closest("[hidden]") || event.metaKey || event.ctrlKey || event.altKey) return;
    if (event.target.closest?.("input, textarea, select, [contenteditable]") || document.querySelector('[aria-modal="true"]:not([hidden]), dialog[open]')) return;
    if (event.key.toLowerCase() === "c") { event.preventDefault(); addTask(); }
    else if (event.key.toLowerCase() === "f") { event.preventDefault(); host.querySelector("#tracker-filter")?.focus(); }
  });

  return { render: schedule };
})();
