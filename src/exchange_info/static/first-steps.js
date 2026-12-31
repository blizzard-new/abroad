/**
 * The head of 我的申請: the student's conditions. Without a plan the schools that fit them follow; with one (`context.plan`,
 * the plan's own facts) the plan follows, and the conditions are one line above it once they are filled in.
 * The conditions are the account's one copy (state.eligibilityProfile), the same the other pages read.
 * Which fields a home school uses, and their choices, come from the full form (#advisor-form), so a rule changes in one place.
 */
window.UniWayFirstSteps = (() => {
  "use strict";
  const $ = (selector, scope = document) => scope.querySelector(selector);
  const STEPS = [
    { title: "你念哪個系所？" },
    { title: "想去哪裡、什麼時候出發？", hint: "還沒決定也可以，之後隨時能改。" },
    { title: "成績和語言考試", hint: "還沒考、還不知道就留空，之後再補。" },
  ];
  const JOURNEY = ["我的條件", "選學校", "準備申請", "放榜之後"];
  // the saved name of each field, and how its value is stored
  const NUMBERS = { academicScore: "academic-score", academicGpa: "academic-gpa", classRankPercent: "class-rank", languageScore: "language-score" };
  const CHOICES = { gpaScale: "gpa-scale", languageTest: "language-test", jlptLevel: "jlpt-level" };
  const SHOWN = 5;
  let step = 0, editing = false, draft = null, draftOwner = "", drawn = "", host = null;

  const owner = () => JSON.stringify([state.account?.id || "", activeHomeSchool()]);
  const field = (id) => $(`#setup-${id}`, host);
  const saved = () => state.eligibilityProfile || {};
  /** The two facts every comparison starts from. */
  const complete = (profile = saved()) => Boolean(profile.degree && (homeCollegeValue(profile.college) || !homeCollegeOptions().length));
  /** The student chose to see the plan first: kept on this device, so nobody is asked at every visit. The line above the plan stays. */
  const LATER_KEY = "uniway-conditions-later";
  const passedOver = () => { try { return localStorage.getItem(LATER_KEY) === owner(); } catch { return false; } };
  function later() {
    try { localStorage.setItem(LATER_KEY, owner()); } catch { /* storage is blocked: the questions come again after a reload */ }
    editing = false; draft = null; step = 0;
  }
  // Whoever comes back from a step of the plan is at work on it (`context.atWork`): the line above the plan is enough there.
  const asking = (context) => editing || !(complete() || (context.plan && (context.atWork || passedOver())));
  /** What a plan already says about the student, for an account that made its plan before the conditions were asked. */
  function fromPlan(plan) {
    const term = `${plan.departure_year}-${plan.semester === "full_year" ? "fall" : plan.semester}`;
    return { college: plan.college || "", department: plan.department || "", degree: plan.degree_level || "",
      targetTerm: choices("target-term").some(([value]) => value === term) ? term : "" };
  }
  function begin(context) {
    const known = Object.fromEntries(Object.entries(saved()).filter(([, value]) => value !== "" && value != null));
    return { ...(context.plan && !complete() ? fromPlan(context.plan) : {}), ...known };
  }
  /** The account's copy has not arrived: asking now could ask again for what is already saved. */
  function waiting() {
    const home = activeHomeSchool();
    return !state.dashboard || (state.accountWorkspaceLoadedSchool !== home && !state.accountWorkspaceSyncErrors[accountWorkspaceKey(home)]);
  }

  // ---------- Schools that fit ----------
  /** Schools open this term that the conditions allow. Many home schools publish their places late: with none open yet,
   * the conditions alone decide and `unconfirmed` says so, because an empty page would stop a student who is early. */
  function fitting(profile) {
    const partners = state.dashboard?.partner_universities || [];
    const abroad = profile.preferredCountry ? partners.filter((item) => item.country === profile.preferredCountry) : partners;
    const pick = (rules) => abroad.map((item) => ({ item, match: partnerMatch(item, profile, rules) }))
      .filter(({ match }) => match.tone !== "blocked")
      .sort((left, right) => right.match.score - left.match.score || left.item.school_name.localeCompare(right.item.school_name, "zh-Hant"));
    const open = pick({});
    return open.length ? { list: open, unconfirmed: false } : { list: pick({ anyTerm: true }), unconfirmed: true };
  }

  // ---------- Fields ----------
  /** The same field as in the full form; nothing when this home school does not use it. */
  function copied(id) {
    const source = $(`#advisor-${id}`), label = source?.closest("label");
    if (!label || label.hidden || source.disabled) return "";
    const title = `<span>${escapeHtml(label.querySelector("span").textContent)}</span>`;
    if (source.tagName === "SELECT") return `<label>${title}<select id="setup-${id}">${options(source)}</select></label>`;
    const rules = ["min", "max", "step", "inputmode", "placeholder"].filter((name) => source.hasAttribute(name))
      .map((name) => ` ${name}="${escapeHtml(source.getAttribute(name))}"`).join("");
    return `<label>${title}<input id="setup-${id}" type="${source.type}"${rules} /></label>`;
  }
  const options = (select) => [...select.options].map((item) => `<option value="${escapeHtml(item.value)}">${escapeHtml(item.textContent)}</option>`).join("");
  function pills(name, title, list, value) {
    return `<fieldset class="setup-pills"><legend>${title}</legend><div>${list.map(([key, label]) =>
      `<label><input type="radio" name="setup-${name}" value="${escapeHtml(key)}"${key === value ? " checked" : ""} /><span>${escapeHtml(label)}</span></label>`).join("")}</div></fieldset>`;
  }
  const choices = (id) => [...$(`#advisor-${id}`).options].map((item) => [item.value, item.textContent]);

  function fields() {
    if (step === 0) {
      // 研究所 without 碩士 or 博士 is an old saved value; it is offered only to who has it.
      const degrees = choices("degree").filter(([value]) => value && (value !== "研究所" || draft.degree === value));
      const colleges = homeCollegeOptions();
      return `<div class="setup-grid">
          ${colleges.length ? '<label><span>學院</span><select id="setup-college"></select></label>' : '<input id="setup-college" type="hidden" />'}
          <label><span>系所</span><select id="setup-department" aria-describedby="setup-department-note"></select><input id="setup-department-text" type="text" maxlength="120" placeholder="請填學籍上的系所或學位學程" aria-describedby="setup-department-note" hidden disabled /></label>
        </div>
        <p id="setup-department-note" class="visually-hidden"></p>
        ${pills("degree", "學制", degrees, draft.degree || "")}`;
    }
    if (step === 1) {
      return `<div class="setup-grid"><label><span>想去的國家／地區</span><select id="setup-country">${options($("#advisor-country"))}</select></label></div>
        ${pills("term", "預計出國學期", choices("target-term"), draft.targetTerm || "")}`;
    }
    return `<div class="setup-grid">${["academic-score", "academic-gpa", "gpa-scale", "class-rank", "language-test", "language-score", "jlpt-level"].map(copied).join("")}</div>`;
  }

  /** Put the draft into the fields that were just drawn. */
  function fill() {
    if (step === 0) {
      if (homeCollegeOptions().length) fillSelect("#setup-college", homeCollegeOptions(), "請選擇", homeCollegeValue(draft.college));
      renderDepartmentOptions("setup", draft.department || "", { allowCustom: true });
    } else if (step === 1) {
      field("country").value = draft.preferredCountry || "";
    } else {
      for (const [name, id] of Object.entries({ ...NUMBERS, ...CHOICES })) if (field(id)) field(id).value = draft[name] ?? "";
      if (field("gpa-scale")) scale();
    }
  }
  function scale() {
    if (!["4", "4.3"].includes(field("gpa-scale").value)) field("gpa-scale").value = "4.3";
    field("academic-gpa").max = field("gpa-scale").value;
  }

  function read() {
    const picked = (name) => host.querySelector(`input[name="setup-${name}"]:checked`)?.value || "";
    if (step === 0) {
      const unit = departmentField("setup").value.trim();
      Object.assign(draft, { college: field("college").value, department: unit === "__custom__" ? "" : unit, degree: picked("degree") });
    } else if (step === 1) {
      Object.assign(draft, { preferredCountry: field("country").value, targetTerm: picked("term") });
    } else {
      for (const [name, id] of Object.entries(NUMBERS)) if (field(id)) draft[name] = optionalNumber(field(id).value);
      for (const [name, id] of Object.entries(CHOICES)) if (field(id)) draft[name] = field(id).value;
    }
  }

  /** What is missing or out of range on this step, said next to the field. */
  function problem() {
    if (step === 0) {
      if (homeCollegeOptions().length && !draft.college) return ["請選擇你的學院。", field("college")];
      if (!draft.degree) return ["請選擇你的學制。", host.querySelector('input[name="setup-degree"]')];
    }
    const wrong = host.querySelector("input:invalid");
    if (!wrong) return null;
    const label = wrong.closest("label").querySelector("span").textContent;
    return [`${label}需要${wrong.max ? `介於 ${wrong.min || 0} 到 ${wrong.max} 之間` : "是正確的數字"}。`, wrong];
  }

  // ---------- Drawing ----------
  const journey = (at) => `<ol class="first-steps-journey" aria-label="申請順序">${JOURNEY.map((name, index) =>
    `<li${index === at ? ' aria-current="step"' : index < at ? ' class="is-done"' : ""}><i aria-hidden="true">${index < at ? '<svg viewBox="0 0 24 24"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>' : index + 1}</i>${name}</li>`).join("")}</ol>`;
  const elsewhere = (extra) => `<p class="first-steps-other"><a href="#partners">先逛全部學校</a><button type="button" id="empty-create" data-path-new>我已有目標</button>${extra}</p>`;

  /** The number of schools left, read out when it changes, and the first three of them. */
  function preview() {
    const { list, unconfirmed } = fitting(draft), all = state.dashboard.partner_universities.length, asked = complete(draft);
    const count = asked ? list.length : all;
    const label = !asked ? `所${activeHomeSchool()}的合作學校` : !list.length ? "所學校符合" : unconfirmed ? "所學校可以先準備" : "所學校可以考慮";
    const note = !asked ? "邊填邊篩，這裡會留下你可以考慮的學校。"
      : !list.length ? "沒有合作學校符合這些條件，換個國家再看。"
        : unconfirmed ? "本期名額待確認或已截止，先依你的條件篩選。" : `合作學校共 ${all} 所，依你的條件篩選。`;
    const line = `<strong>${count}</strong>${escapeHtml(label)}`, live = $(".setup-count", host);
    if (live.innerHTML !== line) live.innerHTML = line;
    $(".setup-rest", host).innerHTML = `<p>${escapeHtml(note)}</p>${asked && list.length ? `<ul>${list.slice(0, 3).map(({ item }) =>
      `<li><strong>${escapeHtml(item.school_name)}</strong><small>${escapeHtml(item.country || "")}</small></li>`).join("")}</ul>` : ""}`;
  }

  function drawSetup(context) {
    const { title, hint } = STEPS[step];
    const last = context.plan ? "儲存我的條件" : "看適合我的學校";
    host.innerHTML = `${context.plan ? "" : journey(0)}
      <div class="setup-card">
        <form class="setup-form" novalidate>
          <div class="setup-progress" role="img" aria-label="第 ${step + 1} 題，共 ${STEPS.length} 題">${STEPS.map((_, index) => `<i${index <= step ? ' class="is-on"' : ""}></i>`).join("")}</div>
          <h2 tabindex="-1">${title}</h2>${hint ? `<p class="setup-hint">${hint}</p>` : ""}
          ${fields()}
          <p class="setup-error" role="alert" hidden></p>
          <div class="setup-actions">
            <button type="submit" class="primary-button next-action">${step === STEPS.length - 1 ? last : "下一步"}</button>
            ${step ? '<button type="button" class="outline-button" data-setup-back>上一步</button>' : ""}
          </div>
        </form>
        <aside class="setup-preview" aria-label="目前可以考慮的學校"><p class="setup-count" aria-live="polite"></p><div class="setup-rest"></div></aside>
      </div>
      ${context.plan ? `<p class="first-steps-other"><button type="button" data-setup-later>${complete() ? "先不改，回到計畫" : "之後再填，先看計畫"}</button></p>` : `${context.shortlist}${elsewhere(context.links)}`}`;
    fill();
    preview();
  }

  function summary(profile) {
    const term = choices("target-term").find(([value]) => value && value === profile.targetTerm)?.[1];
    const test = profile.languageTest && choices("language-test").find(([value]) => value === profile.languageTest)?.[1];
    const score = profile.academicScore ?? profile.academicGpa;
    return [profile.department || profile.college, profile.degree, profile.preferredCountry || "國家不限", term || "學期未定",
      score != null && `${profile.academicScore != null ? "平均" : "GPA"} ${score}`,
      test ? `${test.replace(/（.*/, "")} ${profile.languageScore ?? "待補"}` : profile.jlptLevel ? `JLPT ${profile.jlptLevel}` : "語言待補"].filter(Boolean);
  }
  const summaryHtml = (action) => `<div class="condition-line"><span class="condition-line-title">我的條件</span><ul>${summary(saved()).map((text) => `<li>${escapeHtml(text)}</li>`).join("")}</ul><button type="button" class="secondary-button" ${action}>修改</button></div>`;

  const missingHtml = `<div class="condition-line is-missing"><span class="condition-line-title">我的條件</span><p>還沒填。填好後，推薦學校和申請資格會自動帶入。</p><button type="button" class="secondary-button" data-setup-edit>填寫</button></div>`;

  function drawSchools(context) {
    const { list, unconfirmed } = fitting(saved());
    const row = ({ item, match }) => {
      const name = escapeHtml(item.school_name);
      return `<li><div class="fit-school"><button type="button" class="school-detail-trigger" data-school-name="${name}">${name}</button><small><span>${escapeHtml(item.country || "")}</span>${unconfirmed ? `<span>${escapeHtml(partnerAvailabilityMeta(item).matchLabel)}</span>` : ""}${escapeHtml(partnerLanguageRequirement(item, 70) || match.risks[0] || "")}</small></div>
        ${renderFavoriteButton(item, true, { heart: true })}<button type="button" class="outline-button" data-path-target="${name}">開始準備</button></li>`;
    };
    host.innerHTML = `${journey(1)}${summaryHtml("data-setup-edit")}
      <section class="fit-card"><h2 tabindex="-1">${list.length ? `${list.length} 所學校可以${unconfirmed ? "先準備" : "考慮"}` : "沒有符合這些條件的學校"}</h2>
        <p class="setup-hint">${!list.length ? "按「修改」換個國家再看一次。" : `${unconfirmed ? "本期名額待確認或已截止，先看條件符合的幾所。" : "先看最接近你條件的幾所。"}選一所開始準備，文件和期限就會排好；正式資格以校方審查為準。`}</p>
        ${list.length ? `<ol class="fit-list">${list.slice(0, SHOWN).map(row).join("")}</ol>` : ""}</section>
      ${context.shortlist}${elsewhere(context.links)}`;
  }

  /** Draw into `node`. The page asks again whenever the account changes; what is being typed is never redrawn. */
  function render(node, context) {
    host = node;
    if (draftOwner !== owner()) { draftOwner = owner(); draft = null; editing = false; step = 0; drawn = ""; }
    const open = asking(context);
    if (open && !draft) draft = begin(context);
    // What is on the page, not the raw record: the account's own copy comes back with its fields in another order.
    const key = JSON.stringify([draftOwner, open ? step : [summary(saved()), fitting(saved()).list.map(({ item, match }) => [item.school_name, match.label]), [...activeSchoolSelections()]], context, state.dashboard.partner_universities.length]);
    if (key === drawn && host.childElementCount) return;
    drawn = key;
    if (open) drawSetup(context);
    else if (context.plan) host.innerHTML = complete() ? summaryHtml("data-setup-edit") : missingHtml;
    else drawSchools(context);
    initIcons();
  }
  function redraw(context = lastContext) {
    drawn = "";
    render(host, context);
    if (context.plan) window.UniWayApplicationPath.refreshEmpty(); // the plan steps aside for the questions, and comes back
    ($("h2", host) || $("[data-setup-edit]", host)).focus({ preventScroll: true });
    host.scrollIntoView({ block: "nearest" });
  }
  let lastContext = { shortlist: "", links: "" };

  function keep() {
    const threshold = selectionLanguageLabel(draft.languageTest, draft.languageScore);
    applyStudentConditions({ ...saved(), ...draft, languageLabel: threshold, gpaScale: draft.gpaScale || "4.3" });
  }

  function bind() {
    document.addEventListener("submit", (event) => {
      if (!event.target.matches(".setup-form")) return;
      event.preventDefault();
      read();
      const wrong = problem(), box = $(".setup-error", host);
      box.hidden = !wrong;
      if (wrong) {
        box.textContent = wrong[0];
        (wrong[1].uniwayGlide?.trigger || wrong[1]).focus();
        return;
      }
      const last = step === STEPS.length - 1;
      editing = !last;
      keep(); // every step is saved, so closing the page loses nothing
      if (last) { step = 0; draft = null; } else step += 1;
      redraw();
    });
    document.addEventListener("click", (event) => {
      const button = event.target.closest("[data-setup-back], [data-setup-edit], [data-setup-later]");
      if (!button) return;
      if (button.matches("[data-setup-back]")) { read(); step -= 1; }
      else if (button.matches("[data-setup-later]")) later();
      else { editing = true; step = 0; draft = begin(lastContext); }
      redraw();
    });
    for (const type of ["input", "change"]) document.addEventListener(type, (event) => {
      if (!event.target.closest?.(".setup-form")) return;
      editing = true;
      if (type === "change" && event.target.id === "setup-college") renderDepartmentOptions("setup", "", { allowCustom: true });
      if (type === "change" && event.target.id === "setup-department") {
        const custom = event.target.value === "__custom__", text = field("department-text");
        text.hidden = text.disabled = !custom;
        if (custom) requestAnimationFrame(() => text.focus());
      }
      if (event.target.id === "setup-gpa-scale") scale();
      read();
      $(".setup-error", host).hidden = true;
      preview();
    });
  }
  bind();

  return {
    waiting, complete, summaryHtml, later,
    /** Draws, and says whether the questions are open. */
    render(node, context) { lastContext = context; render(node, context); return asking(context); },
  };
})();
