/* Progressive enhancement for UniWay Public Tools (/tools/...) and Open Data Pages (/data/...).
   Strictly CSP-safe: no eval, no inline handlers; pages remain 100% usable without JS. */
(function () {
  "use strict";

  document.documentElement.classList.add("js-tools");

  function bindImeSafeInput(el, handler, debounceMs) {
    if (!el || typeof handler !== "function") return;
    var composing = false;
    var timer = null;
    var delay = typeof debounceMs === "number" ? debounceMs : 150;
    function run(immediate) {
      if (timer) { clearTimeout(timer); timer = null; }
      if (immediate || delay <= 0) {
        if (!composing) handler();
        return;
      }
      timer = setTimeout(function () {
        timer = null;
        if (!composing) handler();
      }, delay);
    }
    el.addEventListener("compositionstart", function () {
      composing = true;
      if (timer) { clearTimeout(timer); timer = null; }
    });
    el.addEventListener("compositionend", function () {
      composing = false;
      run(true);
    });
    el.addEventListener("input", function (ev) {
      if (composing || (ev && ev.isComposing)) {
        if (timer) { clearTimeout(timer); timer = null; }
        return;
      }
      run(false);
    });
    el.addEventListener("keydown", function (ev) {
      if (ev && ev.key === "Enter" && (composing || ev.isComposing || ev.keyCode === 229)) {
        ev.preventDefault();
      }
    });
  }

  function copyText(text, button) {
    if (!text) return;
    var orig = button.textContent;
    function markDone() {
      button.textContent = "已複製！";
      setTimeout(function () {
        button.textContent = orig;
      }, 1800);
    }
    function fallbackCopy() {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try {
        if (document.execCommand("copy")) markDone();
      } catch (_e) {}
      document.body.removeChild(ta);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(markDone).catch(fallbackCopy);
    } else {
      fallbackCopy();
    }
  }

  function bindCopyButtons() {
    document.querySelectorAll("[data-copy-target]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var targetId = btn.getAttribute("data-copy-target");
        var target = targetId ? document.getElementById(targetId) : null;
        if (target) copyText(target.textContent.trim(), btn);
      });
    });

    document.querySelectorAll("[data-copy-share-url]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var form = document.querySelector("form[data-tool-form], form[data-data-filter]");
        var url = new URL(window.location.href);
        if (form) {
          var fd = new FormData(form);
          url.search = "";
          fd.forEach(function (val, key) {
            if (key.toLowerCase() === "home") return;
            if (String(val).trim() !== "") {
              url.searchParams.set(key, String(val).trim());
            }
          });
          url.searchParams.delete("home");
          window.history.replaceState(null, "", url.toString());
        } else {
          url.searchParams.delete("home");
        }
        copyText(url.toString(), btn);
      });
    });
  }

  function updateShareCitationBox(plainBody, mdBody) {
    var box = document.querySelector("[data-share-citation-box]");
    if (!box) return;
    var plainEl = document.getElementById("uw-share-plain-code");
    var mdEl = document.getElementById("uw-share-md-code");
    var kind = box.getAttribute("data-share-kind") || "tool";
    var title = box.getAttribute("data-share-title") || "";
    var shortTitle = box.getAttribute("data-share-short") || title;
    var cleanUrl = (box.getAttribute("data-share-url") || "").replace(/([?&])home=[^&\s]+(&)?/gi, function (_m, p1, p2) {
      return p2 ? p1 : "";
    }).replace(/\?$/, "");
    var dateStr = box.getAttribute("data-share-date") || "";
    var disclaimer = "實際資格、名額與期限以各校最新官方公告為準。";
    var cleanPlain = String(plainBody || "").trim();
    var cleanMdRaw = String(mdBody || cleanPlain).trim();
    var mdQuote = cleanMdRaw
      .split(/\r?\n/)
      .filter(function (l) { return l.trim().length > 0; })
      .map(function (l) { return "> " + l.trim(); })
      .join("\n");

    if (plainEl && cleanPlain) {
      if (kind === "data") {
        plainEl.textContent =
          "【UniWay 公開交換數據｜" + title + "】\n" +
          cleanPlain + "\n" +
          "官方來源：" + cleanUrl + "（統計更新日：" + dateStr + "；" + disclaimer + "）";
      } else {
        plainEl.textContent =
          "【UniWay 免費試算｜" + title + "】\n" +
          cleanPlain + "\n" +
          "試算工具：" + cleanUrl + "（" + disclaimer + "）";
      }
    }
    if (mdEl && mdQuote) {
      if (kind === "data") {
        mdEl.textContent =
          "> **[" + title + "｜UniWay](" + cleanUrl + ")**\n" +
          mdQuote + "\n" +
          "> 資料來源：[UniWay 公開交換數據](" + cleanUrl + ")（更新日：" + dateStr + "；" + disclaimer + "）";
      } else {
        mdEl.textContent =
          "> **[" + title + "｜UniWay](" + cleanUrl + ")**\n" +
          mdQuote + "\n" +
          "> 免費試算：[UniWay " + shortTitle + "](" + cleanUrl + ")（更新日：" + dateStr + "；" + disclaimer + "）";
      }
    }
  }

  function setText(selector, value) {
    document.querySelectorAll(selector).forEach(function (el) {
      el.textContent = value;
    });
  }

  function fmtNum(n, digits) {
    var d = typeof digits === "number" ? digits : 2;
    return Number(n.toFixed(d)).toString();
  }

  function fmtInt(n) {
    return Math.round(n).toLocaleString("en-US");
  }

  /* 1. ECTS Credit Converter */
  function initEctsTool() {
    var form = document.querySelector('form[data-tool-form="ects"]');
    if (!form) return;
    var sysEl = document.getElementById("ects-system");
    var amtEl = document.getElementById("ects-amount");
    var ratioEl = document.getElementById("ects-ratio");
    var minTwEl = document.getElementById("ects-min-tw");

    function update() {
      var sys = sysEl.value || "ects";
      var amt = Math.max(0, Math.min(240, parseFloat(amtEl.value) || 0));
      var ratio = Math.max(1, Math.min(4, parseFloat(ratioEl.value) || 2));
      var minTw = Math.max(0, Math.min(30, parseFloat(minTwEl.value) || 0));
      var ects = sys === "tw" ? amt * ratio : (sys === "us" || sys === "jp" ? amt * 2 : amt);
      var tw = ects / ratio;
      var us = ects / 2;
      var usQ = us * 1.5;
      var jp = ects / 2;
      var reqEcts = minTw * ratio;

      setText('[data-out="ects"]', fmtNum(ects, 2) + " ECTS");
      setText('[data-out="workload"]', Math.round(ects * 25) + "–" + Math.round(ects * 30) + " 小時");
      setText('[data-out="tw"]', fmtNum(tw, 2) + " 學分");
      setText('[data-out="ratio-note"]', fmtNum(ratio, 2) + " ECTS = 1 學分");
      setText('[data-out="us"]', fmtNum(us, 2) + " 學分");
      setText('[data-out="us-q"]', "學季制 " + fmtNum(usQ, 2) + " 學分");
      setText('[data-out="jp"]', fmtNum(jp, 2) + " 単位");
      setText('[data-out="req-ects"]', fmtNum(reqEcts, 1) + " ECTS");
      setText('[data-out="buf-ects"]', fmtNum(reqEcts + 5, 1) + " ECTS");
      var statusText = ects >= reqEcts
        ? "已達母校最低門檻（至少 " + fmtNum(reqEcts, 1) + " ECTS）"
        : "尚未達母校最低門檻（需至少 " + fmtNum(reqEcts, 1) + " ECTS）";
      setText('[data-out="min-status"]', statusText);

      var ectsCopy = document.getElementById("ects-summary-copy");
      if (ectsCopy) {
        var sysLabel = sysEl.options[sysEl.selectedIndex] ? sysEl.options[sysEl.selectedIndex].textContent : sys;
        var shareUrl = new URL(window.location.href);
        shareUrl.search = "";
        shareUrl.searchParams.set("system", sys);
        shareUrl.searchParams.set("amount", fmtNum(amt, 2));
        shareUrl.searchParams.set("ratio", fmtNum(ratio, 2));
        shareUrl.searchParams.set("min_tw", fmtNum(minTw, 1));
        ectsCopy.textContent =
          "【UniWay 歐洲 ECTS 學分換算】輸入 " + fmtNum(amt, 2) + "（" + sysLabel + "）\n" +
          "・歐洲 ECTS：" + fmtNum(ects, 2) + " ECTS（預估學習量 " + Math.round(ects * 25) + "–" + Math.round(ects * 30) + " 小時）\n" +
          "・台灣學分：" + fmtNum(tw, 2) + " 學分（依 " + fmtNum(ratio, 2) + " ECTS = 1 學分）\n" +
          "・美國學期制：" + fmtNum(us, 2) + " 學分｜日本単位：" + fmtNum(jp, 2) + " 単位\n" +
          "・母校最低門檻：" + statusText + "（建議選修 " + fmtNum(reqEcts + 5, 1) + " ECTS 以上）\n" +
          "・試算工具：" + shareUrl.toString() + "（實際資格、名額與期限以各校最新官方公告為準。）";
        updateShareCitationBox(
          "・輸入 " + fmtNum(amt, 2) + "（" + sysLabel + "）→ " + fmtNum(ects, 2) + " ECTS（預估學習量 " + Math.round(ects * 25) + "–" + Math.round(ects * 30) + " 小時）\n" +
          "・台灣學分 " + fmtNum(tw, 2) + " 學分（" + fmtNum(ratio, 2) + " ECTS = 1 學分）｜美國 " + fmtNum(us, 2) + " 學分｜日本 " + fmtNum(jp, 2) + " 単位\n" +
          "・母校門檻：" + statusText + "（建議選修 " + fmtNum(reqEcts + 5, 1) + " ECTS 以上）"
        );
      }
    }

    [sysEl, amtEl, ratioEl, minTwEl].forEach(function (el) {
      if (el) el.addEventListener("input", update);
      if (el) el.addEventListener("change", update);
    });
  }

  /* 2. GPA & Bavarian Converter */
  function scoreTo43(s) {
    if (s >= 90) return 4.3;
    if (s >= 85) return 4.0;
    if (s >= 80) return 3.7;
    if (s >= 77) return 3.3;
    if (s >= 73) return 3.0;
    if (s >= 70) return 2.7;
    if (s >= 67) return 2.3;
    if (s >= 63) return 2.0;
    if (s >= 60) return 1.7;
    return 0.0;
  }

  function bavarian(val, nmax, nmin) {
    if (nmax <= nmin || val < nmin) return null;
    var c = Math.min(nmax, val);
    var raw = 1 + (3 * (nmax - c)) / (nmax - nmin);
    var trunc = Math.floor((raw + 1e-9) * 10) / 10;
    return Math.max(1.0, Math.min(4.0, trunc)).toFixed(1);
  }

  function initGpaTool() {
    var form = document.querySelector('form[data-tool-form="gpa"]');
    if (!form) return;
    var scaleEl = document.getElementById("gpa-scale");
    var valEl = document.getElementById("gpa-value");
    var maxEl = document.getElementById("gpa-max");
    var minEl = document.getElementById("gpa-min");

    function updateSummary() {
      var sc = scaleEl.value || "percent";
      var val = parseFloat(valEl.value) || 0;
      var nmax = parseFloat(maxEl.value) || 100;
      var nmin = parseFloat(minEl.value) || 60;
      var pct, g43, g40pm, g40std, bav;

      if (sc === "gpa43") {
        g43 = Math.max(0, Math.min(4.3, val));
        pct = g43 >= 4.15 ? 92 : g43 >= 3.85 ? 87 : g43 >= 3.5 ? 82 : g43 >= 3.15 ? 78 : g43 >= 2.85 ? 75 : g43 >= 2.5 ? 71 : g43 >= 2.15 ? 68 : g43 >= 1.85 ? 65 : g43 >= 1.5 ? 61 : 50;
        g40pm = Math.min(4.0, g43);
        g40std = pct >= 80 ? 4.0 : pct >= 70 ? 3.0 : pct >= 60 ? 2.0 : 0.0;
        bav = bavarian(g43, 4.3, 1.7);
      } else if (sc === "gpa40") {
        g40pm = Math.max(0, Math.min(4.0, val));
        pct = g40pm >= 3.85 ? 88 : g40pm >= 3.5 ? 82 : g40pm >= 3.15 ? 78 : g40pm >= 2.85 ? 75 : g40pm >= 2.5 ? 71 : g40pm >= 2.15 ? 68 : g40pm >= 1.85 ? 65 : g40pm >= 1.5 ? 61 : 50;
        g43 = g40pm;
        g40std = g40pm;
        bav = bavarian(g40pm, 4.0, 2.0);
      } else {
        pct = Math.max(0, Math.min(100, val));
        g43 = scoreTo43(pct);
        g40pm = Math.min(4.0, g43);
        g40std = pct >= 80 ? 4.0 : pct >= 70 ? 3.0 : pct >= 60 ? 2.0 : 0.0;
        bav = bavarian(pct, nmax, nmin);
      }

      setText('[data-gpa-out="gpa40pm"]', g40pm.toFixed(2) + " / 4.0");
      setText('[data-gpa-out="gpa40std"]', "四等第 " + g40std.toFixed(2));
      setText('[data-gpa-out="gpa43"]', g43.toFixed(2) + " / 4.3");
      setText('[data-gpa-out="pct"]', "約 " + pct.toFixed(1) + " 分");
      setText('[data-gpa-out="bavarian"]', bav !== null ? bav : "不及格");

      var gpaCopy = document.getElementById("gpa-summary-copy");
      if (gpaCopy) {
        var scLabel = sc === "gpa43" ? "4.3 制 GPA" : sc === "gpa40" ? "4.0 制 GPA" : "百分制";
        var gpaUrl = new URL(window.location.href);
        gpaUrl.search = "";
        gpaUrl.searchParams.set("scale", sc);
        gpaUrl.searchParams.set("value", fmtNum(val, 2));
        gpaUrl.searchParams.set("max_score", fmtNum(nmax, 1));
        gpaUrl.searchParams.set("min_pass", fmtNum(nmin, 1));
        gpaCopy.textContent =
          "【UniWay 台灣大學 GPA 換算】輸入 " + fmtNum(val, 2) + "（" + scLabel + "）\n" +
          "・4.0 制 GPA：" + g40pm.toFixed(2) + " / 4.0（四等第 " + g40std.toFixed(2) + "）\n" +
          "・4.3 制 GPA：" + g43.toFixed(2) + " / 4.3（約 " + pct.toFixed(1) + " 分）\n" +
          "・德國巴伐利亞制：" + (bav !== null ? bav : "不及格") + "（滿分 " + fmtNum(nmax, 1) + "／及格 " + fmtNum(nmin, 1) + "）\n" +
          "・試算工具：" + gpaUrl.toString() + "（實際資格、名額與期限以各校最新官方公告為準。）";
        updateShareCitationBox(
          "・輸入 " + fmtNum(val, 2) + "（" + scLabel + "）\n" +
          "・4.0 制 GPA " + g40pm.toFixed(2) + "（四等第 " + g40std.toFixed(2) + "）｜4.3 制 " + g43.toFixed(2) + "（約 " + pct.toFixed(1) + " 分）\n" +
          "・德國巴伐利亞制：" + (bav !== null ? bav : "不及格") + "（滿分 " + fmtNum(nmax, 1) + "／及格 " + fmtNum(nmin, 1) + "）"
        );
      }
    }

    [scaleEl, valEl, maxEl, minEl].forEach(function (el) {
      if (el) el.addEventListener("input", updateSummary);
      if (el) el.addEventListener("change", updateSummary);
    });

    var tbody = document.getElementById("gpa-course-tbody");
    var addBtn = document.getElementById("gpa-add-row");
    var weightedSummary = document.getElementById("gpa-weighted-summary");

    function strongNode(txt) {
      var s = document.createElement("strong");
      s.textContent = txt;
      return s;
    }

    function recalcCourses() {
      if (!tbody || !weightedSummary) return;
      var totalCr = 0;
      var sumPct = 0;
      var sum43 = 0;
      var sum40 = 0;
      tbody.querySelectorAll("tr").forEach(function (tr) {
        var crInput = tr.querySelector(".gpa-c-credit");
        var scInput = tr.querySelector(".gpa-c-score");
        var cr = Math.max(0, parseFloat(crInput ? crInput.value : "0") || 0);
        var sc = Math.max(0, Math.min(100, parseFloat(scInput ? scInput.value : "0") || 0));
        var p43 = scoreTo43(sc);
        var p40 = Math.min(4.0, p43);
        var c43 = tr.querySelector(".gpa-c-43");
        var c40 = tr.querySelector(".gpa-c-40");
        if (c43) c43.textContent = p43.toFixed(1);
        if (c40) c40.textContent = p40.toFixed(1);
        totalCr += cr;
        sumPct += sc * cr;
        sum43 += p43 * cr;
        sum40 += p40 * cr;
      });
      if (totalCr <= 0) {
        weightedSummary.textContent = "請輸入至少一門學分數大於 0 的課程。";
        return;
      }
      var avgPct = sumPct / totalCr;
      var avg43 = sum43 / totalCr;
      var avg40 = sum40 / totalCr;
      var bav = bavarian(avgPct, 100, 60) || "不及格";
      weightedSummary.innerHTML = "";
      weightedSummary.append(
        "總學分 ",
        strongNode(totalCr.toFixed(1)),
        " ｜ 平均 ",
        strongNode(avgPct.toFixed(2)),
        " ｜ 4.3 制 ",
        strongNode(avg43.toFixed(2)),
        " ｜ 4.0 制 ",
        strongNode(avg40.toFixed(2)),
        " ｜ 德制 ",
        strongNode(bav)
      );
    }

    if (tbody) tbody.addEventListener("input", recalcCourses);
    if (addBtn && tbody) {
      addBtn.addEventListener("click", function () {
        var idx = tbody.querySelectorAll("tr").length + 1;
        var tr = document.createElement("tr");
        tr.innerHTML =
          '<td><input type="text" value="科目 ' + idx + '" aria-label="課程名稱"></td>' +
          '<td><input type="number" class="gpa-c-credit" value="3" min="0.5" max="15" step="0.5" aria-label="學分數"></td>' +
          '<td><input type="number" class="gpa-c-score" value="80" min="0" max="100" step="1" aria-label="百分制成績"></td>' +
          '<td class="gpa-c-43">3.7</td><td class="gpa-c-40">3.7</td>';
        tbody.appendChild(tr);
        recalcCourses();
      });
    }
  }

  /* 3. Language Score Converter + Live Real DB Fetch */
  function initLanguageTool() {
    var form = document.querySelector('form[data-tool-form="language"]');
    if (!form) return;
    var homeEl = document.getElementById("lang-home");
    var testEl = document.getElementById("lang-test");
    var scoreEl = document.getElementById("lang-score");
    var timer = null;

    var defaultScores = { ielts: "6.5", toefl: "85", toeic: "800", cefr: "B2", jlpt: "N2" };

    testEl.addEventListener("change", function () {
      var t = testEl.value;
      if (defaultScores[t]) scoreEl.value = defaultScores[t];
      scheduleFetch();
    });
    homeEl.addEventListener("change", scheduleFetch);
    bindImeSafeInput(scoreEl, scheduleFetch, 180);

    function renderMiniList(containerId, items, emptyText) {
      var container = document.getElementById(containerId);
      if (!container) return;
      container.innerHTML = "";
      if (!items || !items.length) {
        var p = document.createElement("p");
        p.textContent = emptyText;
        container.appendChild(p);
        return;
      }
      var ul = document.createElement("ul");
      ul.className = "uw-partner-mini-grid";
      items.forEach(function (item) {
        var li = document.createElement("li");
        li.className = "uw-partner-mini-card";
        var top = document.createElement("div");
        top.className = "uw-partner-mini-top";
        var a = document.createElement("a");
        a.href = item.partner_url;
        a.rel = "nofollow";
        var st = document.createElement("strong");
        st.textContent = item.school_name;
        a.appendChild(st);
        var cSpan = document.createElement("span");
        cSpan.className = "uw-mini-country";
        cSpan.textContent = item.country;
        top.appendChild(a);
        top.appendChild(cSpan);

        var pRule = document.createElement("p");
        pRule.className = "uw-mini-rule";
        var tag = document.createElement("span");
        tag.className = "uw-tag-ok";
        tag.textContent = item.matched_rule;
        pRule.appendChild(tag);
        pRule.append(" · " + item.availability);

        li.appendChild(top);
        li.appendChild(pRule);
        ul.appendChild(li);
      });
      container.appendChild(ul);
    }

    function scheduleFetch() {
      if (timer) clearTimeout(timer);
      timer = setTimeout(function () {
        var params = new URLSearchParams({
          school: homeEl.value,
          test: testEl.value,
          score: scoreEl.value.trim() || "6.5"
        });
        fetch("/tools/language-score-converter.json?" + params.toString(), { headers: { Accept: "application/json" } })
          .then(function (r) { return r.ok ? r.json() : null; })
          .then(function (data) {
            if (!data) return;
            var conv = data.conversion;
            var m = data.match;
            setText('[data-lang-out="cefr"]', conv.cefr);
            setText('[data-lang-out="input-display"]', conv.input_display);
            setText('[data-lang-out="ielts"]', conv.ielts_range);
            setText('[data-lang-out="toefl"]', conv.toefl_range);
            setText('[data-lang-out="toefl-new"]', "新制 " + conv.toefl_new);
            setText('[data-lang-out="toeic"]', conv.toeic_range);
            setText('[data-lang-out="home-name"]', m.home_name);
            setText('[data-lang-out="total-pages"]', String(m.total_partner_pages));
            setText('[data-lang-out="direct-count"]', m.direct_match_count + " 所");
            setText('[data-lang-out="equiv-stat"]', m.equiv_match_count + " 所");
            setText('[data-lang-out="equiv-count"]', String(m.equiv_match_count));
            setText('[data-lang-out="below-count"]', m.below_threshold_count + " 所");
            setText('[data-lang-out="unconfirmed-count"]', m.unconfirmed_or_other_count + " 所");

            var homeLink = document.getElementById("lang-home-link");
            if (homeLink) {
              homeLink.href = m.home_school_url;
              homeLink.textContent = m.home_short_name + "完整名單";
            }
            var plannerLink = document.getElementById("lang-planner-link");
            if (plannerLink) plannerLink.href = "/tools/eligibility-matcher?school=" + encodeURIComponent(m.home_id);
            var langCopy = document.getElementById("lang-summary-copy");
            if (langCopy) {
              var lUrl = "https://app.uniway-tw.com/tools/language-score-converter?" + params.toString();
              langCopy.textContent =
                "【UniWay 語言檢定對照與選校查詢】" + m.home_name + "｜" + conv.input_display + "（" + conv.cefr + "）\n" +
                "・對照區間：IELTS " + conv.ielts_range + "｜TOEFL iBT " + conv.toefl_range + "｜TOEIC " + conv.toeic_range + "\n" +
                "・母校合作校比對（共 " + m.total_partner_pages + " 所）：明確列載達標 " + m.direct_match_count + " 所、同級其他檢定參考 " + m.equiv_match_count + " 所\n" +
                "・查詢工具：" + lUrl + "（實際資格、名額與期限以各校最新官方公告為準。）";
              updateShareCitationBox(
                "・" + m.home_name + "｜" + conv.input_display + "（" + conv.cefr + "）\n" +
                "・對照區間：IELTS " + conv.ielts_range + "｜TOEFL iBT " + conv.toefl_range + "｜TOEIC " + conv.toeic_range + "\n" +
                "・合作校比對（共 " + m.total_partner_pages + " 所）：明確列載達標 " + m.direct_match_count + " 所、同級其他檢定參考 " + m.equiv_match_count + " 所"
              );
            }

            renderMiniList(
              "lang-direct-list",
              m.direct_samples,
              "目前無單獨列載此檢定且低於此分數的合作校條目，可展開同級參考或查看母校完整名單。"
            );
            var eqBlock = document.getElementById("lang-equiv-block");
            if (eqBlock) {
              eqBlock.hidden = Boolean(conv.is_japanese);
              if (!conv.is_japanese) {
                renderMiniList("lang-equiv-list", m.equiv_samples, "目前無其他同級英語檢定合作校條目。");
              }
            }
          })
          .catch(function () {});
      }, 220);
    }
  }

  /* 4. Exchange Budget Calculator */
  function initBudgetTool() {
    var form = document.querySelector('form[data-tool-form="budget"]');
    var tplNode = document.getElementById("uw-budget-templates");
    if (!form || !tplNode) return;
    var templates = {};
    try {
      templates = JSON.parse(tplNode.textContent);
    } catch (_e) {
      return;
    }

    var countryEl = document.getElementById("b-country");
    var monthsEl = document.getElementById("b-months");
    var rateEl = document.getElementById("b-rate");
    var housingEl = document.getElementById("b-housing");
    var foodEl = document.getElementById("b-food");
    var transportEl = document.getElementById("b-transport");
    var otherEl = document.getElementById("b-other");
    var oneTimeEl = document.getElementById("b-onetime");
    var scholEl = document.getElementById("b-scholarship");
    var tbody = document.getElementById("b-scenario-tbody");
    var previewEl = document.getElementById("budget-summary-copy");

    countryEl.addEventListener("change", function () {
      var tpl = templates[countryEl.value];
      if (!tpl) return;
      monthsEl.value = tpl.months;
      rateEl.value = tpl.bundled_rate;
      housingEl.value = tpl.housing;
      foodEl.value = tpl.food;
      transportEl.value = tpl.transport;
      otherEl.value = tpl.other;
      oneTimeEl.value = tpl.one_time_twd;
      recalc();
    });

    function recalc() {
      var tpl = templates[countryEl.value] || templates.japan;
      var cur = tpl ? tpl.currency : "JPY";
      var m = Math.max(1, Math.min(12, parseInt(monthsEl.value, 10) || 5));
      var r = Math.max(0.0001, parseFloat(rateEl.value) || 1);
      var h = Math.max(0, parseFloat(housingEl.value) || 0);
      var f = Math.max(0, parseFloat(foodEl.value) || 0);
      var t = Math.max(0, parseFloat(transportEl.value) || 0);
      var o = Math.max(0, parseFloat(otherEl.value) || 0);
      var oneTime = Math.max(0, parseFloat(oneTimeEl.value) || 0);
      var schol = Math.max(0, parseFloat(scholEl.value) || 0);

      var mForeign = h + f + t + o;
      var semForeign = mForeign * m;
      var factors = [
        ["匯率 -10%", 0.9],
        ["基準匯率（0%）", 1.0],
        ["匯率 +10%", 1.1]
      ];
      if (tbody) tbody.innerHTML = "";
      var baseMonthly = 0, baseGross = 0, baseNet = 0, highGross = 0;

      factors.forEach(function (pair) {
        var sr = r * pair[1];
        var mTwd = Math.round(mForeign * sr);
        var livTwd = Math.round(semForeign * sr);
        var grossTwd = Math.round(livTwd + oneTime);
        var netTwd = Math.max(0, Math.round(grossTwd - schol));
        if (pair[1] === 1.0) {
          baseMonthly = mTwd;
          baseGross = grossTwd;
          baseNet = netTwd;
        }
        if (pair[1] === 1.1) highGross = grossTwd;

        if (tbody) {
          var tr = document.createElement("tr");
          if (pair[1] === 1.0) tr.className = "uw-row-highlight";
          tr.innerHTML =
            '<th scope="row">' + pair[0] + "</th>" +
            "<td>1 " + cur + " = " + Number(sr.toFixed(4)) + " TWD</td>" +
            "<td>NT$ " + fmtInt(mTwd) + "</td>" +
            "<td>NT$ " + fmtInt(livTwd) + "</td>" +
            "<td>NT$ " + fmtInt(grossTwd) + "</td>" +
            "<td><strong>NT$ " + fmtInt(netTwd) + "</strong></td>";
          tbody.appendChild(tr);
        }
      });

      setText('[data-b-out="cur-code"]', cur);
      setText('[data-b-out="cur-code-2"]', cur);
      setText('[data-b-out="monthly-foreign"]', cur + " " + fmtInt(mForeign));
      setText('[data-b-out="monthly-twd"]', "約 NT$ " + fmtInt(baseMonthly) + "／月");
      setText('[data-b-out="gross-twd"]', "NT$ " + fmtInt(baseGross));
      setText('[data-b-out="months-label"]', m + " 個月＋行前費用");
      setText('[data-b-out="net-twd"]', "NT$ " + fmtInt(baseNet));
      setText('[data-b-out="fx-delta"]', "匯率 +10% 多備 NT$ " + fmtInt(highGross - baseGross));
      setText('[data-b-out="reserve-twd"]', "NT$ " + fmtInt(baseMonthly));

      if (previewEl && tpl) {
        var bParams = new URLSearchParams({
          country: countryEl.value,
          months: String(m),
          rate: String(Number(r.toFixed(4))),
          scholarship: String(Math.round(schol))
        });
        previewEl.textContent =
          "【UniWay 交換預算試算】" + tpl.name + "（" + m + " 個月）\n" +
          "・每月外幣生活費：" + cur + " " + fmtInt(mForeign) + "\n" +
          "・基準匯率（1 " + cur + " = " + Number(r.toFixed(4)) + " TWD）總支出：NT$ " + fmtInt(baseGross) + "（含機票簽證等一次性 NT$ " + fmtInt(oneTime) + "）\n" +
          "・扣除預估補助 NT$ " + fmtInt(schol) + " 後淨自備款：NT$ " + fmtInt(baseNet) + "\n" +
          "・匯率 +10% 安全緩衝需多準備：NT$ " + fmtInt(highGross - baseGross) + "\n" +
          "・試算工具：https://app.uniway-tw.com/tools/exchange-budget-calculator?" + bParams.toString() + "（實際資格、名額與期限以各校最新官方公告為準。）";
        updateShareCitationBox(
          "・" + tpl.name + "（" + m + " 個月）｜月生活費 " + cur + " " + fmtInt(mForeign) + "（約 NT$ " + fmtInt(baseMonthly) + "／月）\n" +
          "・基準總支出 NT$ " + fmtInt(baseGross) + "（含機票簽證 NT$ " + fmtInt(oneTime) + "）｜扣補助後淨自備款 NT$ " + fmtInt(baseNet) + "\n" +
          "・匯率 +10% 安全緩衝需多備 NT$ " + fmtInt(highGross - baseGross)
        );
      }
    }

    [monthsEl, rateEl, housingEl, foodEl, transportEl, otherEl, oneTimeEl, scholEl].forEach(function (el) {
      if (el) el.addEventListener("input", recalc);
    });
  }

  /* 5. Timeline Generator */
  function addDaysIso(isoDate, deltaDays) {
    var parts = isoDate.split("-");
    var d = new Date(Date.UTC(parseInt(parts[0], 10), parseInt(parts[1], 10) - 1, parseInt(parts[2], 10)));
    d.setUTCDate(d.getUTCDate() + deltaDays);
    return d.toISOString().slice(0, 10);
  }

  function initTimelineTool() {
    var form = document.querySelector('form[data-tool-form="timeline"]');
    var dataNode = document.getElementById("uw-timeline-schools");
    if (!form || !dataNode) return;
    var payload = null;
    try {
      payload = JSON.parse(dataNode.textContent);
    } catch (_e) {
      return;
    }

    var schoolEl = document.getElementById("tl-school");
    var termEl = document.getElementById("tl-term");
    var dlEl = document.getElementById("tl-deadline");
    var listEl = document.getElementById("tl-milestone-list");
    var icsLink = document.getElementById("tl-ics-link");
    var offLink = document.getElementById("tl-official-link");
    var pageLink = document.getElementById("tl-school-page-link");

    function syncDefaultAnchor() {
      var s = payload.schools[schoolEl.value];
      var t = payload.terms[termEl.value];
      if (!s || !t) return;
      if (termEl.value === "2027-fall" && s.deadline_iso && s.date_status_code === "verified_exact" && s.deadline_iso >= "2026-08-01") {
        dlEl.value = s.deadline_iso;
      } else {
        dlEl.value = t.default_anchor;
      }
      renderTimeline();
    }

    function renderTimeline() {
      var sid = schoolEl.value;
      var tk = termEl.value;
      var s = payload.schools[sid];
      var t = payload.terms[tk];
      if (!s || !t) return;
      var anchor = dlEl.value || t.default_anchor;

      setText('[data-tl-out="school-name"]', s.school_name);
      setText('[data-tl-out="rec-deadline"]', s.deadline_display);
      setText('[data-tl-out="rec-status"]', s.status_label);

      if (offLink && s.official_url) offLink.href = s.official_url;
      if (pageLink) pageLink.href = "/schools/" + sid;
      if (icsLink) {
        var qp = new URLSearchParams({ school: sid, term: tk, deadline: anchor });
        icsLink.href = "/tools/timeline-generator.ics?" + qp.toString();
      }

      var dep = t.departure_date <= addDaysIso(anchor, 60) ? addDaysIso(anchor, 240) : t.departure_date;
      var steps = [
        ["截止前 180 天", addDaysIso(anchor, -180), "確認語檢門檻並報考檢定"],
        ["截止前 90 天", addDaysIso(anchor, -90), "盤點 " + s.short_name + " 合作校清單與學分規定"],
        ["截止前 45 天", addDaysIso(anchor, -45), "邀約師長推薦信、擬定志願序與讀書計畫大綱"],
        ["截止前 21 天", addDaysIso(anchor, -21), "完成中／外文讀書計畫與履歷初稿"],
        ["截止前 10 天", addDaysIso(anchor, -10), "申請歷年成績單、在學證明與系所核章"],
        ["截止前 3 天", addDaysIso(anchor, -3), "完成線上報名填寫與檔案檢查"],
        ["校內截止基準日", anchor, s.short_name + " 校內交換申請截止基準日"],
        ["出發前 120 天", addDaysIso(dep, -120), "完成姊妹校網報、宿舍登記與簽證申辦"]
      ];

      if (listEl) {
        listEl.innerHTML = "";
        steps.forEach(function (st) {
          var li = document.createElement("li");
          li.className = "uw-timeline-step";
          var dDiv = document.createElement("div");
          dDiv.className = "uw-timeline-date";
          var offSpan = document.createElement("span");
          offSpan.className = "uw-timeline-offset";
          offSpan.textContent = st[0];
          var tNode = document.createElement("time");
          tNode.setAttribute("datetime", st[1]);
          tNode.textContent = st[1];
          dDiv.appendChild(offSpan);
          dDiv.appendChild(tNode);

          var cDiv = document.createElement("div");
          cDiv.className = "uw-timeline-content";
          var h4 = document.createElement("h4");
          h4.textContent = st[2];
          cDiv.appendChild(h4);

          li.appendChild(dDiv);
          li.appendChild(cDiv);
          listEl.appendChild(li);
        });
      }

      var tlCopy = document.getElementById("tl-summary-copy");
      if (tlCopy) {
        var tlLines = ["【UniWay 交換申請倒推時程】" + s.school_name + "｜" + t.label + "（基準日：" + anchor + "）"];
        steps.forEach(function (st) {
          tlLines.push("・" + st[1] + "（" + st[0] + "）：" + st[2]);
        });
        var tqp = new URLSearchParams({ school: sid, term: tk, deadline: anchor });
        tlLines.push("・完整時程與 .ics 下載：https://app.uniway-tw.com/tools/timeline-generator?" + tqp.toString() + "（實際資格、名額與期限以各校最新官方公告為準。）");
        tlCopy.textContent = tlLines.join("\n");
        updateShareCitationBox(
          "・" + s.school_name + "｜" + t.label + "（校內截止基準日：" + anchor + "）\n" +
          "・關鍵節點：語檢應考 " + steps[0][1] + " → 推薦信 " + steps[2][1] + " → 校內送件 " + anchor
        );
      }
    }

    schoolEl.addEventListener("change", syncDefaultAnchor);
    termEl.addEventListener("change", syncDefaultAnchor);
    dlEl.addEventListener("change", renderTimeline);
  }

  /* 6. Instant Client-Side Filter/Sort for /data/taiwan-exchange-overview & /data/deadlines */
  function initDataFilters() {
    var ovForm = document.querySelector('form[data-data-filter="overview"]');
    if (ovForm) {
      var qEl = document.getElementById("ov-q");
      var secEl = document.getElementById("ov-sector");
      var sortEl = document.getElementById("ov-sort");
      var tbody = document.getElementById("overview-tbody");
      var countEl = document.getElementById("overview-visible-count");

      function filterOverview() {
        if (!tbody) return;
        var q = (qEl.value || "").trim().toLowerCase();
        var sec = secEl.value;
        var sortKey = sortEl.value;
        var rows = Array.prototype.slice.call(tbody.querySelectorAll("tr[data-row-name]"));

        rows.sort(function (a, b) {
          if (sortKey === "countries") return Number(b.dataset.countries) - Number(a.dataset.countries);
          if (sortKey === "toeic") return Number(b.dataset.toeic) - Number(a.dataset.toeic);
          if (sortKey === "jlpt") return Number(b.dataset.jlpt) - Number(a.dataset.jlpt);
          if (sortKey === "name") return (a.dataset.rowName || "").localeCompare(b.dataset.rowName || "", "zh-Hant");
          return Number(b.dataset.partners) - Number(a.dataset.partners);
        });

        var visible = 0;
        rows.forEach(function (tr) {
          var matchSec = sec === "all" || (sec === "public" && tr.dataset.rowSector === "公立") || (sec === "private" && tr.dataset.rowSector === "私立");
          var matchQ = !q || (tr.dataset.rowName || "").toLowerCase().indexOf(q) !== -1;
          var show = matchSec && matchQ;
          tr.hidden = !show;
          if (show) {
            visible += 1;
            if (tr.firstElementChild) tr.firstElementChild.textContent = String(visible);
          }
          tbody.appendChild(tr);
        });
        if (countEl) countEl.textContent = visible + " 校";
      }

      bindImeSafeInput(qEl, filterOverview, 150);
      [secEl, sortEl].forEach(function (el) {
        if (el) el.addEventListener("change", filterOverview);
      });
    }

    var dlForm = document.querySelector('form[data-data-filter="deadlines"]');
    if (dlForm) {
      var dlQ = document.getElementById("dl-q");
      var dlMonth = document.getElementById("dl-month");
      var dlStatus = document.getElementById("dl-status");
      var dlTbody = document.getElementById("deadlines-tbody");
      var dlCount = document.getElementById("dl-visible-count");

      function filterDeadlines() {
        if (!dlTbody) return;
        var q = (dlQ.value || "").trim().toLowerCase();
        var m = dlMonth.value;
        var st = dlStatus.value;
        var visible = 0;
        dlTbody.querySelectorAll("tr[data-dl-name]").forEach(function (tr) {
          var mList = (tr.dataset.dlMonths || "").split(",");
          var code = tr.dataset.dlStatus || "";
          var matchM = m === "all" || mList.indexOf(m) !== -1;
          var matchSt =
            st === "all" ||
            (st === "active" && (code === "open" || code === "upcoming" || code === "action_required")) ||
            (st === "pending" && code === "needs_confirmation") ||
            (st === "closed" && (code === "closed" || code === "reference_only"));
          var matchQ = !q || (tr.dataset.dlName || "").toLowerCase().indexOf(q) !== -1;
          var show = matchM && matchSt && matchQ;
          tr.hidden = !show;
          if (show) visible += 1;
        });
        if (dlCount) dlCount.textContent = String(visible);
      }

      bindImeSafeInput(dlQ, filterDeadlines, 150);
      [dlMonth, dlStatus].forEach(function (el) {
        if (el) el.addEventListener("change", filterDeadlines);
      });
    }

    var lsForm = document.querySelector('form[data-data-filter="lang-survey"]');
    if (lsForm) {
      var lsTest = document.getElementById("ls-test");
      var lsHome = document.getElementById("ls-home");
      var lsTbody = document.getElementById("lang-survey-tbody");
      if (lsTest && lsTbody) {
        lsTest.addEventListener("change", function () {
          var t = lsTest.value;
          lsTbody.querySelectorAll("tr[data-lang-tier-test]").forEach(function (tr) {
            tr.hidden = t !== "all" && tr.getAttribute("data-lang-tier-test") !== t;
          });
        });
      }
      if (lsHome) {
        lsHome.addEventListener("change", function () {
          lsForm.submit();
        });
      }
    }

    var tpForm = document.querySelector('form[data-data-filter="top-partners"]');
    if (tpForm) {
      var tpCountry = document.getElementById("tp-country");
      var tpQ = document.getElementById("tp-q");
      var tpTbody = document.getElementById("top-partners-tbody");
      var tpCount = document.getElementById("top-visible-count");
      if (tpCountry) {
        tpCountry.addEventListener("change", function () {
          tpForm.submit();
        });
      }
      if (tpQ && tpTbody) {
        bindImeSafeInput(tpQ, function () {
          var q = (tpQ.value || "").trim().toLowerCase();
          var visible = 0;
          tpTbody.querySelectorAll("tr[data-top-name]").forEach(function (tr) {
            var match = !q || (tr.getAttribute("data-top-name") || "").toLowerCase().indexOf(q) !== -1;
            tr.hidden = !match;
            if (match) visible += 1;
          });
          if (tpCount) tpCount.textContent = String(visible);
        }, 150);
      }
    }
  }

  /* 7. Partner Side-by-Side PK Comparator + PNG Card Export */
  function escHtml(s) {
    return String(s || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function initPartnerCompareTool() {
    var form = document.querySelector('form[data-tool-form="partner-compare"]');
    var initNode = document.getElementById("uw-pk-initial");
    if (!form || !initNode) return;
    var currentData = null;
    try {
      currentData = JSON.parse(initNode.textContent);
    } catch (_e) {
      currentData = { home_name: "", selected: [] };
    }

    var homeEl = document.getElementById("pk-home");
    var p1El = document.getElementById("pk-p1");
    var p2El = document.getElementById("pk-p2");
    var p3El = document.getElementById("pk-p3");
    var thead = document.getElementById("pk-compare-thead");
    var tbody = document.getElementById("pk-compare-tbody");
    var copyPre = document.getElementById("pk-summary-copy");
    var dlBtn = document.getElementById("pk-download-card");

    function rebuildSelect(selectEl, options, selectedPid, allowEmpty) {
      if (!selectEl) return;
      selectEl.innerHTML = "";
      if (allowEmpty) {
        selectEl.add(new Option("不選第 3 所（僅比較 2 校）", ""));
      }
      options.forEach(function (o) {
        var opt = new Option(o.label, o.pid);
        if (o.pid === selectedPid) opt.selected = true;
        selectEl.add(opt);
      });
      if (!selectedPid && allowEmpty) selectEl.value = "";
    }

    function renderComparison(data, refreshOptions) {
      currentData = { home_name: data.home_name, selected: data.selected || [] };
      setText('[data-pk-out="option-count"]', String(data.total_options || 0));
      if (refreshOptions && data.options) {
        rebuildSelect(p1El, data.options, data.p1, false);
        rebuildSelect(p2El, data.options, data.p2, false);
        rebuildSelect(p3El, data.options, data.p3, true);
      }
      var sel = data.selected || [];
      if (thead) {
        thead.innerHTML =
          '<tr><th scope="col">比較維度</th>' +
          sel
            .map(function (c) {
              return (
                '<th scope="col"><a href="' +
                escHtml(c.partner_url) +
                '" rel="nofollow">' +
                escHtml(c.school_name) +
                '</a><span class="uw-inline-badge">' +
                escHtml(c.country) +
                "</span></th>"
              );
            })
            .join("") +
          "</tr>";
      }
      if (tbody) {
        var rowsSpec = [
          ["國家／地區", function (c) { return escHtml(c.country); }],
          ["當期資料狀態", function (c) { return escHtml(c.availability); }],
          ["來源列載名額", function (c) { return escHtml(c.quota); }],
          ["明確語檢門檻", function (c) { return escHtml(c.language_badges); }],
          ["語言條件摘錄", function (c) { return escHtml(c.language_snippet); }],
          ["可申請學制", function (c) { return escHtml(c.degree_levels); }],
          ["研修期間／學期", function (c) { return escHtml(c.study_period); }],
          ["當地月生活費參考", function (c) { return escHtml(c.budget_ref); }],
          ["學費與住宿摘要", function (c) { return escHtml(c.tuition_info + " ／ " + c.housing_info); }],
          [
            "深入核對連結",
            function (c) {
              var srcHtml = c.source_url
                ? '<a href="' + escHtml(c.source_url) + '" rel="noopener noreferrer" data-official-source>官方來源</a>'
                : "<span>官方來源（待確認）</span>";
              var crossRel = c.cross_school_indexable ? "" : ' rel="nofollow"';
              return (
                '<a href="' + escHtml(c.partner_url) + '" rel="nofollow">母校方案頁</a> · ' +
                '<a href="' + escHtml(c.cross_school_url) + '"' + crossRel + '>跨校專頁</a> · ' +
                '<a href="/tools/exchange-budget-calculator?country=' + escHtml(c.country_slug) + '" rel="nofollow">預算細算</a> · ' +
                srcHtml
              );
            }
          ]
        ];
        tbody.innerHTML = rowsSpec
          .map(function (spec) {
            return (
              '<tr><th scope="row">' +
              escHtml(spec[0]) +
              "</th>" +
              sel.map(function (c) { return "<td>" + spec[1](c) + "</td>"; }).join("") +
              "</tr>"
            );
          })
          .join("");
      }
      if (copyPre) {
        var lines = ["【UniWay 海外姊妹校並排比較】母校：" + data.home_name];
        sel.forEach(function (c, idx) {
          lines.push(
            (idx + 1) + ". " + c.school_name + "（" + c.country + "）｜狀態：" + c.availability +
            "｜名額：" + c.quota + "｜語檢：" + c.language_badges + "｜預算參考：" + c.budget_ref
          );
        });
        var u = new URL(window.location.href);
        u.search = "";
        u.searchParams.set("school", data.home_id);
        if (data.p1) u.searchParams.set("p1", data.p1);
        if (data.p2) u.searchParams.set("p2", data.p2);
        if (data.p3) u.searchParams.set("p3", data.p3);
        window.history.replaceState(null, "", u.toString());
        lines.push("並排比較網址：" + u.toString() + "（實際資格、名額與期限以各校最新官方公告為準。）");
        copyPre.textContent = lines.join("\n");
        updateShareCitationBox(
          "・母校：" + data.home_name + "\n" +
          sel.map(function (c, idx) {
            return "・" + (idx + 1) + ". " + c.school_name + "（" + c.country + "）｜語檢 " + c.language_badges + "｜狀態 " + c.availability;
          }).join("\n")
        );
      }
    }

    function fetchCompare(homeChanged) {
      var params = new URLSearchParams({ school: homeEl.value });
      if (!homeChanged) {
        if (p1El && p1El.value) params.set("p1", p1El.value);
        if (p2El && p2El.value) params.set("p2", p2El.value);
        if (p3El && p3El.value) params.set("p3", p3El.value);
      }
      fetch("/tools/partner-compare.json?" + params.toString(), { headers: { Accept: "application/json" } })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) { if (d) renderComparison(d, homeChanged); })
        .catch(function () {});
    }

    if (homeEl) homeEl.addEventListener("change", function () { fetchCompare(true); });
    [p1El, p2El, p3El].forEach(function (el) {
      if (el) el.addEventListener("change", function () { fetchCompare(false); });
    });

    if (dlBtn) {
      dlBtn.addEventListener("click", function () {
        var cols = (currentData && currentData.selected) || [];
        if (!cols.length) return;
        var width = 1200;
        var height = 700;
        var canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;
        var ctx = canvas.getContext("2d");
        if (!ctx) return;

        ctx.fillStyle = "#f4f8fc";
        ctx.fillRect(0, 0, width, height);
        ctx.fillStyle = "#102837";
        ctx.fillRect(0, 0, width, 108);

        ctx.fillStyle = "#ffffff";
        ctx.font = "bold 30px sans-serif";
        ctx.fillText("UniWay 海外姊妹校並排比較卡", 44, 52);
        ctx.fillStyle = "#b8d4ea";
        ctx.font = "600 18px sans-serif";
        ctx.fillText("適用母校：" + (currentData.home_name || "") + "  ｜  app.uniway-tw.com/tools/partner-compare", 44, 84);

        var gap = 24;
        var padX = 44;
        var colW = Math.floor((width - padX * 2 - gap * (cols.length - 1)) / cols.length);

        function drawClipped(text, x, y, maxW) {
          var str = String(text || "—");
          if (str.length > 34) str = str.slice(0, 33) + "…";
          ctx.fillText(str, x, y, maxW);
        }

        cols.forEach(function (c, i) {
          var x = padX + i * (colW + gap);
          var y = 134;
          var cardH = 496;
          ctx.fillStyle = "#ffffff";
          ctx.fillRect(x, y, colW, cardH);
          ctx.strokeStyle = "#d5e2ee";
          ctx.lineWidth = 2;
          ctx.strokeRect(x, y, colW, cardH);

          ctx.fillStyle = "#e6f1fb";
          ctx.fillRect(x, y, colW, 76);
          ctx.fillStyle = "#102837";
          ctx.font = "bold 21px sans-serif";
          drawClipped(c.school_name, x + 20, y + 34, colW - 40);
          ctx.fillStyle = "#1d5b8c";
          ctx.font = "bold 15px sans-serif";
          drawClipped("國家：" + c.country + "  ｜  " + c.availability, x + 20, y + 60, colW - 40);

          var items = [
            ["來源列載名額", c.quota],
            ["明確語檢門檻", c.language_badges],
            ["可申請學制", c.degree_levels],
            ["研修期間", c.study_period],
            ["當地月生活費", c.budget_ref]
          ];
          items.forEach(function (pair, idx) {
            var ry = y + 112 + idx * 74;
            ctx.fillStyle = "#536b7a";
            ctx.font = "bold 14px sans-serif";
            ctx.fillText(pair[0], x + 20, ry);
            ctx.fillStyle = "#102837";
            ctx.font = "600 17px sans-serif";
            drawClipped(pair[1], x + 20, ry + 26, colW - 40);
          });
        });

        ctx.fillStyle = "#4c6270";
        ctx.font = "600 15px sans-serif";
        ctx.fillText("實際資格、名額與期限以各校最新官方公告為準。UniWay 為獨立交換資訊整理平台，非校方單位。", 44, 666);

        var a = document.createElement("a");
        a.href = canvas.toDataURL("image/png");
        a.download = "uniway-partner-compare.png";
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
      });
    }
  }

  /* 8. Military Service Exit Checker */
  function initMilitaryExitTool() {
    var form = document.querySelector('form[data-tool-form="military-exit"]');
    var schoolNode = document.getElementById("uw-mil-schools");
    if (!form || !schoolNode) return;
    var schools = {};
    try {
      schools = JSON.parse(schoolNode.textContent);
    } catch (_e) {
      return;
    }

    var statusEl = document.getElementById("mil-status");
    var depEl = document.getElementById("mil-depart");
    var retEl = document.getElementById("mil-return");
    var schEl = document.getElementById("mil-school");
    var icsLink = document.getElementById("mil-ics-link");
    var schLink = document.getElementById("mil-school-link");
    var listEl = document.getElementById("mil-timeline-list");

    function updateMil() {
      var st = statusEl.value || "draft_male";
      var dep = depEl.value || "2027-08-25";
      var ret = retEl.value || "2028-01-20";
      if (ret <= dep) {
        ret = addDaysIso(dep, 148);
        retEl.value = ret;
      }
      var d1 = new Date(dep + "T00:00:00Z");
      var d2 = new Date(ret + "T00:00:00Z");
      var stayDays = Math.max(1, Math.round((d2 - d1) / 86400000));
      var stayMonths = (stayDays / 30.44).toFixed(1);
      var overCap = stayDays > 120;
      var sInfo = schools[schEl.value] || { short_name: "母校", official_url: "/schools" };

      setText('[data-mil-out="stay-days"]', stayDays + " 天");
      setText('[data-mil-out="stay-months"]', "約 " + stayMonths + " 個月");
      setText('[data-mil-out="short-cap"]', overCap ? "超過 4 個月" : "4 個月內");
      setText('[data-mil-out="submit-by"]', addDaysIso(dep, -45));
      setText('[data-mil-out="short-name"]', sInfo.short_name);

      var badge = "";
      var summary = "";
      if (st === "exempt_or_done") {
        badge = "一般護照與簽證出境（免辦在學役男專案核准）";
        summary = "已完成兵役義務、免役或無役男身分者，無須辦理在學役男出國研修核准；後備軍人或備役役男請依規定確認備查事項。";
      } else if (st === "pre_19") {
        badge = "尚未屆役齡（確認返國日未跨入 19 歲當年 1/1）";
        summary = "男子年滿 19 歲之年 1 月 1 日起具役男身分。若全程均在滿 19 歲之年前則免辦；一旦跨入 19 歲當年 1 月 1 日即受役男出境規範。";
      } else if (st === "turning_19") {
        badge = "跨入役齡年度提醒：須辦理學校推薦出國研修專案核准";
        summary = "自年滿 19 歲當年 1 月 1 日起即具法定役男身分，務必由國內母校辦理推薦出國研究進修專案核准。";
      } else if (overCap) {
        badge = "必辦「學校推薦出國交換／研修專案核准」（不可用短期出境替代）";
        summary = "預估停留 " + stayDays + " 天（約 " + stayMonths + " 個月），超過線上短期出境最長 4 個月上限，須持國外入學許可（LoA）由母校造冊函報縣市政府核准。";
      } else {
        badge = "停留 4 個月內：仍建議優先向母校確認「推薦出國研修專案造冊」";
        summary = "預估停留 " + stayDays + " 天（約 " + stayMonths + " 個月），正式校際交換生多數大學仍規定辦理推薦出國研修公文核准，請洽母校兵役承辦確認。";
      }
      setText('[data-mil-out="route-badge"]', badge);
      setText('[data-mil-out="route-summary"]', summary);
      updateShareCitationBox(
        "・" + (sInfo.school_name || sInfo.short_name) + "｜預計停留 " + stayDays + " 天（約 " + stayMonths + " 個月，" + (overCap ? "超過 4 個月" : "4 個月內") + "）\n" +
        "・建議程序：" + badge + "｜建議最晚校內送件日：" + addDaysIso(dep, -45)
      );

      if (schLink && sInfo.official_url) schLink.href = sInfo.official_url;
      if (icsLink) {
        var qp = new URLSearchParams({ status: st, depart: dep, return_date: ret, school: schEl.value });
        icsLink.href = "/tools/military-service-exit-checker.ics?" + qp.toString();
      }
      if (listEl) {
        var steps = [
          ["出發前 60 天", addDaysIso(dep, -60), "取得海外接待校正式入學許可（LoA）並確認姓名與研修起迄日"],
          ["出發前 45 天", addDaysIso(dep, -45), "向 " + sInfo.short_name + " 國際處與學務處生輔組（兵役承辦）遞交校內申請文件"],
          ["出發前 21 天", addDaysIso(dep, -21), "確認縣市政府核准公文文號與內政部役男出境核准通知單"],
          ["出發前 7 天", addDaysIso(dep, -7), "備妥有效護照（效期逾 6 個月）、簽證、入學許可與役男出境核准單備查"],
          ["預計出境日", dep, "依核准期限出境赴海外姊妹校報到"],
          ["預計返國日", ret, "於核准期限屆滿前返國，並向母校辦理返國報到與學分採認"]
        ];
        listEl.innerHTML = "";
        steps.forEach(function (s) {
          var li = document.createElement("li");
          li.className = "uw-timeline-step";
          li.innerHTML =
            '<div class="uw-timeline-date"><span class="uw-timeline-offset">' + escHtml(s[0]) +
            '</span><time datetime="' + escHtml(s[1]) + '">' + escHtml(s[1]) + '</time></div>' +
            '<div class="uw-timeline-content"><h4>' + escHtml(s[2]) + "</h4></div>";
          listEl.appendChild(li);
        });
      }
    }

    [statusEl, depEl, retEl, schEl].forEach(function (el) {
      if (el) el.addEventListener("change", updateMil);
    });
  }

  /* 9. Scholarship & Grant Finder */
  function initScholarshipTool() {
    var form = document.querySelector('form[data-tool-form="scholarship"]');
    var dataNode = document.getElementById("uw-scholarship-data");
    if (!form || !dataNode) return;
    var payload = null;
    try {
      payload = JSON.parse(dataNode.textContent);
    } catch (_e) {
      return;
    }

    var homeEl = document.getElementById("schol-home");
    var regEl = document.getElementById("schol-region");
    var idEl = document.getElementById("schol-identity");
    var durEl = document.getElementById("schol-duration");
    var matchCountEl = document.getElementById("schol-match-count");
    var matchTbody = document.getElementById("schol-matched-tbody");
    var exDrawer = document.getElementById("schol-excluded-drawer");
    var exCountEl = document.getElementById("schol-excluded-count");
    var exTbody = document.getElementById("schol-excluded-tbody");

    function updateScholarships() {
      var uInfo = payload.schools[homeEl.value] || { school_name: "母校", short_name: "母校", official_url: "https://www.studyabroad.moe.gov.tw/" };
      var reg = regEl.value || "all";
      var ident = idEl.value || "roc_general";
      var dur = durEl.value || "semester";

      var matched = [];
      var excluded = [];

      payload.catalog.forEach(function (raw) {
        var item = Object.assign({}, raw);
        if (item.id === "home-university-grant") {
          item.name = uInfo.short_name + "校內出國交換獎助學金／國際交流補助";
          item.sponsor = uInfo.school_name + "（國際處／校內自籌獎助）";
          item.official_url = uInfo.official_url;
          item.official_label = uInfo.short_name + "國際處官方網站";
        }
        var reasons = [];
        if (reg !== "all" && item.regions.indexOf(reg) === -1) {
          reasons.push("不適用「" + (payload.regions[reg] || reg) + "」地區");
        }
        if (item.identities.indexOf(ident) === -1) {
          reasons.push("不適用「" + (payload.identities[ident] || ident) + "」身分");
        }
        if (item.durations.indexOf(dur) === -1) {
          reasons.push("不適用「" + (payload.durations[dur] || dur) + "」期程");
        }
        if (!reasons.length) matched.push(item);
        else {
          item.exclude_reason = reasons.join("；");
          excluded.push(item);
        }
      });

      if (matchCountEl) matchCountEl.textContent = String(matched.length);
      updateShareCitationBox(
        "・篩選條件：" + uInfo.school_name + "｜" + (payload.regions[reg] || reg) + "｜" + (payload.identities[ident] || ident) + "\n" +
        "・符合可評估獎助共 " + matched.length + " 項：" + matched.slice(0, 4).map(function (it) { return it.name; }).join("、")
      );
      if (matchTbody) {
        matchTbody.innerHTML = matched
          .map(function (it) {
            return (
              "<tr>" +
              '<th scope="row"><strong>' + escHtml(it.name) + '</strong><div class="uw-cell-sub">' + escHtml(it.sponsor) + "</div></th>" +
              "<td>" + escHtml(it.channel) + "</td>" +
              "<td>" + escHtml(it.eligibility_note) + "</td>" +
              "<td>" + escHtml(it.funding_note) + "</td>" +
              '<td><a href="' + escHtml(it.official_url) + '" rel="noopener noreferrer" data-official-source>' + escHtml(it.official_label) + "</a></td>" +
              "</tr>"
            );
          })
          .join("");
      }
      if (exDrawer) exDrawer.hidden = excluded.length === 0;
      if (exCountEl) exCountEl.textContent = String(excluded.length);
      if (exTbody) {
        exTbody.innerHTML = excluded.length
          ? excluded
              .map(function (it) {
                return (
                  "<tr>" +
                  '<th scope="row">' + escHtml(it.name) + "</th>" +
                  '<td><span class="uw-inline-badge">' + escHtml(it.exclude_reason) + "</span></td>" +
                  '<td><a href="' + escHtml(it.official_url) + '" rel="noopener noreferrer" data-official-source>' + escHtml(it.official_label) + "</a></td>" +
                  "</tr>"
                );
              })
              .join("")
          : "<tr><td>無</td><td>目前篩選涵蓋全部收錄計畫</td><td>—</td></tr>";
      }
    }

    [homeEl, regEl, idEl, durEl].forEach(function (el) {
      if (el) el.addEventListener("change", updateScholarships);
    });
  }

  /* 10. Wave 3 Switcher Quick-Jump, Print Helper, 10 Tools & 4 Data Filters */
  function initWave3Suite() {
    document.querySelectorAll("[data-quick-jump-select]").forEach(function (sel) {
      sel.addEventListener("change", function () {
        var dest = sel.value || "";
        if (dest.charAt(0) === "/" && dest !== window.location.pathname) {
          window.location.href = dest;
        }
      });
    });

    document.querySelectorAll("[data-print-page]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        window.print();
      });
    });

    // 10.1 Test Validity Checker
    var tvForm = document.querySelector('form[data-tool-form="test-validity"]');
    if (tvForm) {
      var tvExam = document.getElementById("tv-exam");
      var tvDate = document.getElementById("tv-test-date");
      var tvHome = document.getElementById("tv-home");
      var tvHomeDl = document.getElementById("tv-home-dl");
      var tvPartnerDl = document.getElementById("tv-partner-dl");
      var tvBuf = document.getElementById("tv-buffer");
      var tvDlNode = document.getElementById("uw-tv-school-deadlines");
      var tvDeadlines = {};
      try { if (tvDlNode) tvDeadlines = JSON.parse(tvDlNode.textContent); } catch (_e) {}

      function recalcValidity() {
        var td = tvDate.value || "2025-03-15";
        var hdl = tvHomeDl.value || "2026-12-01";
        var pdl = tvPartnerDl.value || "2027-03-31";
        var buf = Math.max(0, Math.min(60, parseInt(tvBuf.value, 10) || 14));
        var parts = td.split("-");
        var y = parseInt(parts[0], 10) + 2;
        var m = parts[1];
        var d = parts[2];
        if (m === "02" && d === "29") d = "28";
        var expIso = y + "-" + m + "-" + d;
        var orderBy = addDaysIso(hdl, -buf);
        setText('[data-tv-out="order-by"]', orderBy);

        var tMs = new Date(td + "T00:00:00Z").getTime();
        var eMs = new Date(expIso + "T00:00:00Z").getTime();
        var hMs = new Date(hdl + "T00:00:00Z").getTime();
        var pMs = new Date(pdl + "T00:00:00Z").getTime();

        if (tvExam.value === "jlpt") {
          setText('[data-tv-out="expiry"]', "官方證書無固定到期日");
          setText('[data-tv-out="expiry-sub"]', "2 年參考線：" + expIso);
          setText('[data-tv-out="home-status"]', tMs <= hMs ? "符合（須於收件前取得證書）" : "考試日晚於校內截止日");
          setText('[data-tv-out="partner-status"]', tMs <= pMs ? "官方無效期（仍請核對簡章是否限近 2 年）" : "考試日晚於提名截止日");
        } else {
          setText('[data-tv-out="expiry"]', expIso);
          setText('[data-tv-out="expiry-sub"]', "自 " + td + " 起算 2 年");
          var hLeft = Math.round((eMs - hMs) / 86400000);
          var pLeft = Math.round((eMs - pMs) / 86400000);
          setText('[data-tv-out="home-status"]', tMs > hMs ? "來不及（晚於收件日）" : (hLeft >= 0 ? "有效（尚餘 " + hLeft + " 天）" : "已過期（早於截止 " + (-hLeft) + " 天）"));
          setText('[data-tv-out="partner-status"]', tMs > pMs ? "來不及（晚於截止日）" : (pLeft >= 0 ? "有效（尚餘 " + pLeft + " 天）" : "過期風險（早於網報 " + (-pLeft) + " 天失效）"));
        }
      }
      if (tvHome) {
        tvHome.addEventListener("change", function () {
          var iso = tvDeadlines[tvHome.value];
          if (iso && iso >= "2026-08-01") {
            tvHomeDl.value = iso;
            tvPartnerDl.value = addDaysIso(iso, 120);
          }
          recalcValidity();
        });
      }
      [tvExam, tvDate, tvHomeDl, tvPartnerDl, tvBuf].forEach(function (el) {
        if (el) el.addEventListener("change", recalcValidity);
        if (el) el.addEventListener("input", recalcValidity);
      });
    }

    // 10.2 30-Second Eligibility Matcher
    var radForm = document.querySelector('form[data-tool-form="eligibility-radar"]');
    if (radForm) {
      var radTimer = null;
      var radHome = document.getElementById("rad-home");
      var radTest = document.getElementById("rad-test");
      var radScore = document.getElementById("rad-score");
      var radGpa = document.getElementById("rad-gpa");
      var radBudget = document.getElementById("rad-budget");
      var radRegion = document.getElementById("rad-region");
      var radOpen = document.getElementById("rad-open");
      var radList = document.getElementById("rad-direct-list");
      var radRegBody = document.getElementById("rad-region-tbody");
      var radSchoolLink = document.getElementById("radar-school-link");
      var radDefScores = { ielts: "6.5", toefl: "85", toeic: "800", cefr: "B2", jlpt: "N2" };

      function fetchRadar() {
        if (radTimer) clearTimeout(radTimer);
        radTimer = setTimeout(function () {
          var qp = new URLSearchParams({
            school: radHome.value,
            test: radTest.value,
            score: radScore.value.trim() || "6.5",
            gpa: radGpa.value || "3.5",
            budget: radBudget.value || "0",
            region: radRegion.value || "all",
            open_only: radOpen.value || "all"
          });
          fetch("/tools/eligibility-matcher.json?" + qp.toString(), { headers: { Accept: "application/json" } })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (d) {
              if (!d) return;
              setText('[data-rad-out="direct"]', d.direct_count + " 所");
              setText('[data-rad-out="equiv"]', d.equiv_count + " 所");
              setText('[data-rad-out="scoped"]', d.scoped_total + " 所");
              setText('[data-rad-out="cefr"]', "對照等級 " + d.conversion.cefr);
              setText('[data-rad-out="home-name"]', d.home_short_name + "資料庫");
              setText('[data-rad-out="gpa-check"]', d.gpa_check_label);
              if (radSchoolLink) {
                radSchoolLink.href = d.home_school_url;
                radSchoolLink.textContent = d.home_short_name + "完整校頁";
              }
              var radFullLink = document.getElementById("radar-full-list-link");
              if (radFullLink) {
                radFullLink.href = d.home_school_url;
                radFullLink.textContent = "查看" + d.home_short_name + "完整合作校名單";
              }
              if (radList) {
                if (!d.direct_samples || !d.direct_samples.length) {
                  radList.innerHTML = "<p>目前條件下無單獨列載此檢定且達標的條目，請放寬洲別或預算條件。</p>";
                } else {
                  radList.innerHTML = '<ul class="uw-partner-mini-grid">' + d.direct_samples.map(function (it) {
                    return '<li class="uw-partner-mini-card"><div class="uw-partner-mini-top"><a href="' + escHtml(it.partner_url) + '" rel="nofollow"><strong>' + escHtml(it.school_name) + '</strong></a><span class="uw-mini-country">' + escHtml(it.country) + '</span></div><p class="uw-mini-rule"><span class="uw-tag-ok">' + escHtml(it.matched_rule) + '</span> · ' + escHtml(it.budget_tag) + ' · <a href="' + escHtml(it.compare_url) + '" rel="nofollow">加入 PK</a></p></li>';
                  }).join("") + "</ul>";
                }
              }
              if (radRegBody && d.region_stats) {
                var rNames = { asia: "亞洲", europe: "歐洲", americas: "美洲", oceania: "大洋洲", other: "其他地區" };
                radRegBody.innerHTML = ["asia", "europe", "americas", "oceania", "other"].filter(function (k) {
                  return d.region_stats[k] && (d.region_stats[k].total > 0 || k !== "other");
                }).map(function (k) {
                  var st = d.region_stats[k];
                  return "<tr><th scope='row'>" + rNames[k] + "</th><td>" + st.total + "</td><td><strong>" + st.direct + "</strong></td><td>" + st.equiv + "</td><td>" + st.open + "</td></tr>";
                }).join("");
              }
            })
            .catch(function () {});
        }, 200);
      }

      if (radTest) {
        radTest.addEventListener("change", function () {
          if (radDefScores[radTest.value]) radScore.value = radDefScores[radTest.value];
          fetchRadar();
        });
      }
      bindImeSafeInput(radScore, fetchRadar, 200);
      [radHome, radGpa, radBudget, radRegion, radOpen].forEach(function (el) {
        if (el) el.addEventListener("change", fetchRadar);
        if (el) el.addEventListener("input", fetchRadar);
      });
    }

    // 10.3 Reverse Partner Search
    var revForm = document.querySelector('form[data-tool-form="reverse-partner"]');
    if (revForm) {
      var revTimer = null;
      var revQ = document.getElementById("rev-q");
      var revCountry = document.getElementById("rev-country");
      var revTotal = document.getElementById("rev-total");
      var revSummary = document.getElementById("rev-summary-tbody");

      function fetchReverse() {
        if (revTimer) clearTimeout(revTimer);
        revTimer = setTimeout(function () {
          var qp = new URLSearchParams({ q: revQ.value.trim(), country: revCountry.value });
          fetch("/tools/reverse-partner-search.json?" + qp.toString(), { headers: { Accept: "application/json" } })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (d) {
              if (!d || !revSummary) return;
              if (revTotal) revTotal.textContent = String(d.matched_total);
              if (!d.results || !d.results.length) {
                revSummary.innerHTML = "<tr><td colspan='5'>找不到符合此關鍵字的海外大學，請嘗試英文校名或切換國家。</td></tr>";
                return;
              }
              revSummary.innerHTML = d.results.map(function (it) {
                var links = it.agreements.slice(0, 8).map(function (ag) {
                  return '<a href="' + escHtml(ag.partner_url) + '" rel="nofollow">' + escHtml(ag.short_name) + "</a>";
                }).join("、") + (it.agreements.length > 8 ? " 等共 " + it.agreements.length + " 校" : "");
                var canonRel = it.indexable === false ? " rel='nofollow'" : "";
                return "<tr><th scope='row'><a href='" + escHtml(it.canonical_path) + "'" + canonRel + ">" + escHtml(it.display_title) + "</a><span class='uw-inline-badge'>" + escHtml(it.country_zh) + "</span></th><td><strong>" + it.contracted_count + " 校</strong></td><td>" + it.open_home_count + " 校</td><td>" + links + "</td><td><a href='" + escHtml(it.canonical_path) + "'" + canonRel + ">跨校門檻總表</a></td></tr>";
              }).join("");
            })
            .catch(function () {});
        }, 240);
      }
      bindImeSafeInput(revQ, fetchReverse, 0);
      if (revCountry) revCountry.addEventListener("change", fetchReverse);
    }

    // 10.4 Preference Ranker
    var prefForm = document.querySelector('form[data-tool-form="preference-ranker"]');
    var prefOptNode = document.getElementById("uw-pref-options");
    if (prefForm && prefOptNode) {
      var prefMap = {};
      try {
        JSON.parse(prefOptNode.textContent).forEach(function (o) { prefMap[o.pid] = o; });
      } catch (_e) {}
      var prefHome = document.getElementById("pref-home");
      var prefTbody = document.getElementById("pref-tbody");
      var prefAlerts = document.getElementById("pref-alerts");
      var prefMaxNote = document.getElementById("pref-max-note");

      function evalPrefs() {
        var rows = Array.prototype.slice.call(prefTbody.querySelectorAll("tr"));
        var chosen = [];
        var counts = { dream: 0, target: 0, safety: 0 };
        rows.forEach(function (tr) {
          var sSel = tr.querySelector(".pref-school-select");
          var tSel = tr.querySelector(".pref-tier-select");
          var cell = tr.querySelector(".pref-status-cell");
          var pid = sSel ? sSel.value : "";
          var tier = tSel ? tSel.value : "target";
          if (pid && prefMap[pid]) {
            var info = prefMap[pid];
            counts[tier] = (counts[tier] || 0) + 1;
            chosen.push({ info: info, tier: tier, rank: chosen.length + 1 });
            if (cell) cell.innerHTML = escHtml(info.status_label) + '<div class="uw-cell-sub">' + escHtml(info.quota + " ｜ " + info.language) + "</div>";
          } else if (cell) {
            cell.innerHTML = "—<div class='uw-cell-sub'>—</div>";
          }
        });
        setText('[data-pref-out="count"]', chosen.length + " 所");
        setText('[data-pref-out="ratio"]', (counts.dream || 0) + " : " + (counts.target || 0) + " : " + (counts.safety || 0));

        var alerts = [];
        var inactive = { zero_quota: 1, not_open: 1, closed: 1, agreement_only: 1, departmental_reference: 1 };
        var bad = chosen.filter(function (c) { return inactive[c.info.status_code]; });
        if (bad.length) alerts.push({ ok: false, text: "注意非當期開放或零名額志願：" + bad.map(function (b) { return b.info.school_name; }).join("、") });
        if (chosen.length && !counts.safety) alerts.push({ ok: false, text: "目前組合缺少「保底安心」志願，建議末段保留明確開缺合作校。" });
        var w = { dream: 0, target: 1, safety: 2 };
        var inv = false;
        for (var i = 0; i < chosen.length - 1; i++) {
          if (w[chosen[i].tier] > w[chosen[i + 1].tier]) inv = true;
        }
        if (inv) alerts.push({ ok: false, text: "偵測到「志願倒掛」：保底或落點排在夢幻之前，一旦前序錄取將不會往下分發。" });
        if (!alerts.length && chosen.length) alerts.push({ ok: true, text: "志願序層級由夢幻→落點→保底遞進，結構穩健！" });
        if (prefAlerts) {
          prefAlerts.innerHTML = alerts.map(function (a) {
            return '<li class="' + (a.ok ? "uw-tag-ok" : "uw-tag-warn") + '">' + escHtml(a.text) + "</li>";
          }).join("");
        }
        var prefCopy = document.getElementById("pref-summary-copy");
        if (prefCopy) {
          var tierNames = { dream: "夢幻衝刺", target: "務實落點", safety: "保底安心" };
          var homeName = prefHome && prefHome.options[prefHome.selectedIndex] ? prefHome.options[prefHome.selectedIndex].textContent : "";
          var pLines = ["【UniWay 交換志願序配比檢查】母校：" + homeName];
          chosen.forEach(function (c) {
            pLines.push("第 " + c.rank + " 志願（" + (tierNames[c.tier] || c.tier) + "）：" + c.info.school_name + "（" + c.info.country + "）｜" + c.info.status_label);
          });
          pLines.push("・夢幻／落點／保底配比：" + (counts.dream || 0) + " : " + (counts.target || 0) + " : " + (counts.safety || 0));
          pLines.push("・檢查工具：https://app.uniway-tw.com/tools/preference-ranker（實際資格、名額與期限以各校最新官方公告為準。）");
          prefCopy.textContent = pLines.join("\n");
        }
      }

      if (prefTbody) {
        prefTbody.addEventListener("change", evalPrefs);
        prefTbody.addEventListener("click", function (ev) {
          var btn = ev.target.closest("[data-pref-move]");
          if (!btn) return;
          var tr = btn.closest("tr");
          var dir = parseInt(btn.getAttribute("data-pref-move"), 10);
          var all = Array.prototype.slice.call(prefTbody.querySelectorAll("tr"));
          var idx = all.indexOf(tr);
          var targetIdx = idx + dir;
          if (targetIdx < 0 || targetIdx >= all.length) return;
          var sA = all[idx].querySelector(".pref-school-select");
          var tA = all[idx].querySelector(".pref-tier-select");
          var sB = all[targetIdx].querySelector(".pref-school-select");
          var tB = all[targetIdx].querySelector(".pref-tier-select");
          var tmpS = sA.value, tmpT = tA.value;
          sA.value = sB.value; tA.value = tB.value;
          sB.value = tmpS; tB.value = tmpT;
          evalPrefs();
        });
      }
      if (prefHome) {
        prefHome.addEventListener("change", function () {
          fetch("/tools/preference-ranker.json?school=" + encodeURIComponent(prefHome.value), { headers: { Accept: "application/json" } })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (d) {
              if (!d) return;
              prefMap = {};
              d.options.forEach(function (o) { prefMap[o.pid] = o; });
              if (prefMaxNote) prefMaxNote.textContent = d.max_preferences ? d.max_preferences + " 個" : "依當期簡章確認";
              Array.prototype.slice.call(prefTbody.querySelectorAll(".pref-school-select")).forEach(function (sel, idx) {
                sel.innerHTML = '<option value="">（未選填此志願序）</option>';
                d.options.forEach(function (o) {
                  var opt = new Option(o.label, o.pid);
                  if (idx < 4 && d.options[idx] && d.options[idx].pid === o.pid) opt.selected = true;
                  sel.add(opt);
                });
              });
              evalPrefs();
            })
            .catch(function () {});
        });
      }
    }

    // 10.5 FX Multi-Tranche Budget Planner
    var fxForm = document.querySelector('form[data-tool-form="fx-planner"]');
    var fxNode = document.getElementById("uw-fx-presets");
    if (fxForm && fxNode) {
      var fxPresets = {};
      try { fxPresets = JSON.parse(fxNode.textContent); } catch (_e) {}
      var fxCur = document.getElementById("fx-currency");
      var fxTarget = document.getElementById("fx-target");
      var fxSpot = document.getElementById("fx-spot");
      var fxBatchBody = document.getElementById("fx-batch-tbody");
      var fxScenBody = document.getElementById("fx-scenario-tbody");
      var fxAddBtn = document.getElementById("fx-add-batch");

      function recalcFx() {
        var cur = fxCur.value || "JPY";
        var target = Math.max(0, parseFloat(fxTarget.value) || 0);
        var spot = Math.max(0.0001, parseFloat(fxSpot.value) || 1);
        var bought = 0, spent = 0;
        Array.prototype.slice.call(fxBatchBody.querySelectorAll("tr")).forEach(function (tr) {
          var a = Math.max(0, parseFloat(tr.querySelector(".fx-b-amt").value) || 0);
          var r = Math.max(0, parseFloat(tr.querySelector(".fx-b-rate").value) || 0);
          var cost = a > 0 && r > 0 ? Math.round(a * r) : 0;
          if (a > 0 && r > 0) { bought += a; spent += a * r; }
          var cell = tr.querySelector(".fx-b-twd");
          if (cell) cell.textContent = "NT$ " + fmtInt(cost);
        });
        var avg = bought > 0 ? spent / bought : 0;
        var gap = Math.max(0, target - bought);
        var prog = target > 0 ? Math.min(100, (bought / target) * 100) : 100;
        var baseGapTwd = Math.round(gap * spot);
        var baseTotal = Math.round(spent + gap * spot);
        var denom = Math.max(target, bought);
        var baseBlend = denom > 0 ? baseTotal / denom : spot;

        setText('[data-fx-out="avg-rate"]', fmtNum(avg, 4));
        setText('[data-fx-out="bought"]', "已換 " + cur + " " + fmtInt(bought) + "（進度 " + fmtNum(prog, 1) + "%）");
        setText('[data-fx-out="spent-twd"]', "NT$ " + fmtInt(spent));
        setText('[data-fx-out="gap-foreign"]', cur + " " + fmtInt(gap));
        setText('[data-fx-out="gap-twd"]', "現價補齊約需 NT$ " + fmtInt(baseGapTwd));
        setText('[data-fx-out="total-twd"]', "NT$ " + fmtInt(baseTotal));
        setText('[data-fx-out="blended"]', "整體均價 " + fmtNum(baseBlend, 4));
        updateShareCitationBox(
          "・" + cur + " 目標 " + fmtInt(target) + "｜已換 " + fmtInt(bought) + "（均價 " + fmtNum(avg, 4) + "，已投入 NT$ " + fmtInt(spent) + "）\n" +
          "・尚缺 " + cur + " " + fmtInt(gap) + "（現價補齊約 NT$ " + fmtInt(baseGapTwd) + "）｜預估完換總成本 NT$ " + fmtInt(baseTotal) + "（整體均價 " + fmtNum(baseBlend, 4) + "）"
        );

        if (fxScenBody) {
          fxScenBody.innerHTML = [
            ["匯率回落 -5%（分批逢低買進）", 0.95],
            ["目前參考現價（0%）", 1.0],
            ["外幣升值 +5%", 1.05],
            ["外幣急升 +10%（壓力測試）", 1.10]
          ].map(function (p) {
            var sr = spot * p[1];
            var gTwd = Math.round(gap * sr);
            var tTwd = Math.round(spent + gap * sr);
            var bl = denom > 0 ? tTwd / denom : sr;
            var diff = tTwd - baseTotal;
            var diffTxt = diff > 0 ? "+NT$ " + fmtInt(diff) : (diff < 0 ? "-NT$ " + fmtInt(-diff) : "基準");
            var cls = p[1] === 1.0 ? ' class="uw-row-highlight"' : "";
            return "<tr" + cls + "><th scope='row'>" + p[0] + "</th><td>" + fmtNum(sr, 4) + "</td><td>NT$ " + fmtInt(gTwd) + "</td><td><strong>NT$ " + fmtInt(tTwd) + "</strong></td><td>" + fmtNum(bl, 4) + "（" + diffTxt + "）</td></tr>";
          }).join("");
        }
      }

      if (fxCur) {
        fxCur.addEventListener("change", function () {
          var pr = fxPresets[fxCur.value];
          if (pr) {
            fxTarget.value = pr.default_target;
            fxSpot.value = pr.bundled_rate;
            var rows = fxBatchBody.querySelectorAll("tr");
            if (rows[0]) { rows[0].querySelector(".fx-b-amt").value = pr.b1[0]; rows[0].querySelector(".fx-b-rate").value = pr.b1[1]; }
            if (rows[1]) { rows[1].querySelector(".fx-b-amt").value = pr.b2[0]; rows[1].querySelector(".fx-b-rate").value = pr.b2[1]; }
            for (var i = 2; i < rows.length; i++) {
              rows[i].querySelector(".fx-b-amt").value = 0;
              rows[i].querySelector(".fx-b-rate").value = 0;
            }
          }
          recalcFx();
        });
      }
      if (fxAddBtn && fxBatchBody) {
        fxAddBtn.addEventListener("click", function () {
          var n = fxBatchBody.querySelectorAll("tr").length + 1;
          var tr = document.createElement("tr");
          tr.innerHTML = "<th scope='row'>第 " + n + " 批</th><td><input type='number' class='fx-b-amt' value='0' min='0' step='any' aria-label='第 " + n + " 批外幣金額'></td><td><input type='number' class='fx-b-rate' value='" + escHtml(fxSpot.value) + "' min='0' step='any' aria-label='第 " + n + " 批成交匯率'></td><td class='fx-b-twd'>NT$ 0</td>";
          fxBatchBody.appendChild(tr);
        });
      }
      fxForm.addEventListener("input", recalcFx);
    }

    // 10.6 Overseas Deadline Timezone Converter (IANA Intl DST-accurate)
    var tzForm = document.querySelector('form[data-tool-form="deadline-tz"]');
    if (tzForm && typeof Intl !== "undefined" && Intl.DateTimeFormat) {
      var tzSel = document.getElementById("tz-select");
      var tzDate = document.getElementById("tz-date");
      var tzTime = document.getElementById("tz-time");

      function tzOffsetMinutes(tzName, utcDate) {
        var fmt = new Intl.DateTimeFormat("en-US", {
          timeZone: tzName,
          year: "numeric", month: "2-digit", day: "2-digit",
          hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false
        });
        var parts = {};
        fmt.formatToParts(utcDate).forEach(function (p) { parts[p.type] = p.value; });
        var hr = parseInt(parts.hour, 10) % 24;
        var asUtc = Date.UTC(parseInt(parts.year, 10), parseInt(parts.month, 10) - 1, parseInt(parts.day, 10), hr, parseInt(parts.minute, 10), 0);
        return Math.round((asUtc - utcDate.getTime()) / 60000);
      }

      function updateTz() {
        var zone = tzSel.value || "Europe/Berlin";
        var ds = (tzDate.value || "2027-04-15").split("-");
        var ts = (tzTime.value || "23:59").split(":");
        var y = parseInt(ds[0], 10), mo = parseInt(ds[1], 10) - 1, d = parseInt(ds[2], 10);
        var hh = parseInt(ts[0], 10) || 0, mm = parseInt(ts[1], 10) || 0;
        var guessUtc = new Date(Date.UTC(y, mo, d, hh, mm, 0));
        var off1 = tzOffsetMinutes(zone, guessUtc);
        var exactUtc = new Date(guessUtc.getTime() - off1 * 60000);
        var off2 = tzOffsetMinutes(zone, exactUtc);
        exactUtc = new Date(guessUtc.getTime() - off2 * 60000);

        var janOff = tzOffsetMinutes(zone, new Date(Date.UTC(y, 0, 15, 12, 0, 0)));
        var julOff = tzOffsetMinutes(zone, new Date(Date.UTC(y, 6, 15, 12, 0, 0)));
        var isDst = off2 !== Math.min(janOff, julOff);

        var twMs = exactUtc.getTime() + 8 * 3600000;
        var twDate = new Date(twMs);
        var safeDate = new Date(twMs - 24 * 3600000);
        function fmtIsoMin(dt) {
          var pad = function (n) { return (n < 10 ? "0" : "") + n; };
          return dt.getUTCFullYear() + "-" + pad(dt.getUTCMonth() + 1) + "-" + pad(dt.getUTCDate()) + " " + pad(dt.getUTCHours()) + ":" + pad(dt.getUTCMinutes());
        }
        var wk = ["週日", "週一", "週二", "週三", "週四", "週五", "週六"][twDate.getUTCDay()];
        var diffH = off2 / 60 - 8;
        var diffTxt = Math.abs(diffH) < 0.01 ? "與台灣零時差" : (diffH > 0 ? "比台灣快 " + diffH + " 小時（注意提早截止！）" : "比台灣慢 " + (-diffH) + " 小時");
        var utcHrs = off2 / 60;
        setText('[data-tz-out="taipei"]', fmtIsoMin(twDate));
        setText('[data-tz-out="weekday"]', wk + " · " + diffTxt);
        setText('[data-tz-out="dst"]', isDst ? "夏令時間（DST 實施中）" : "標準冬令／常規時間");
        setText('[data-tz-out="local"]', (tzDate.value || "") + " " + (tzTime.value || "") + " (UTC" + (utcHrs >= 0 ? "+" : "") + utcHrs + ")");
        setText('[data-tz-out="safe"]', fmtIsoMin(safeDate));
        updateShareCitationBox(
          "・海外截止 " + (tzDate.value || "") + " " + (tzTime.value || "") + " (UTC" + (utcHrs >= 0 ? "+" : "") + utcHrs + ")（" + (isDst ? "夏令時間（DST 實施中）" : "標準冬令／常規時間") + "）→ 台灣時間 " + fmtIsoMin(twDate) + "（" + wk + "）\n" +
          "・建議提前 24 小時安全送件線：" + fmtIsoMin(safeDate)
        );
      }
      [tzSel, tzDate, tzTime].forEach(function (el) {
        if (el) el.addEventListener("change", updateTz);
        if (el) el.addEventListener("input", updateTz);
      });
    }

    // 10.7 Application Checklist (localStorage persistence)
    var ckTable = document.getElementById("ck-table");
    if (ckTable) {
      var ckKey = "uniway_checklist_v1";
      var saved = {};
      try { saved = JSON.parse(localStorage.getItem(ckKey) || "{}"); } catch (_e) {}
      var ckBoxes = Array.prototype.slice.call(ckTable.querySelectorAll(".uw-ck-box"));
      var ckDoneEl = document.getElementById("ck-done-count");
      var ckReset = document.getElementById("ck-reset-btn");

      function syncChecklist() {
        var done = 0;
        ckBoxes.forEach(function (cb) {
          var tr = cb.closest("tr");
          if (cb.checked) { done++; if (tr) tr.classList.add("is-checked"); }
          else if (tr) tr.classList.remove("is-checked");
        });
        if (ckDoneEl) ckDoneEl.textContent = String(done);
        try { localStorage.setItem(ckKey, JSON.stringify(saved)); } catch (_e) {}
      }
      ckBoxes.forEach(function (cb) {
        if (saved[cb.value]) cb.checked = true;
        cb.addEventListener("change", function () {
          if (cb.checked) saved[cb.value] = 1; else delete saved[cb.value];
          syncChecklist();
        });
      });
      if (ckReset) {
        ckReset.addEventListener("click", function () {
          saved = {};
          ckBoxes.forEach(function (cb) { cb.checked = false; });
          syncChecklist();
        });
      }
      syncChecklist();
    }

    // 10.8 Study Plan Checker
    var spForm = document.querySelector('form[data-tool-form="study-plan"]');
    var spMetaNode = document.getElementById("uw-sp-sample");
    if (spForm && spMetaNode) {
      var spMeta = {};
      try { spMeta = JSON.parse(spMetaNode.textContent); } catch (_e) {}
      var spTa = document.getElementById("sp-textarea");
      var spTarget = document.getElementById("sp-target");
      var spSampleBtn = document.getElementById("sp-load-sample");
      var spTbody = document.getElementById("sp-dim-tbody");

      function checkStudyPlan() {
        var txt = (spTa.value || "").trim() || spMeta.sample || "";
        var target = parseInt(spTarget.value, 10) || 800;
        var words = (txt.match(/[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*/g) || []).length;
        var cjk = (txt.match(/[\u4e00-\u9fff]/g) || []).length;
        var paras = txt.split(/\n\s*\n+/).filter(function (p) { return p.trim(); }).length || 1;
        var sents = txt.split(/[.!?。！？]+/).filter(function (s) { return s.trim(); }).length || 1;
        var avgS = words > 0 ? (words / sents).toFixed(1) : "0.0";
        var eff = Math.max(words, cjk);
        var pct = Math.round((eff / target) * 100);

        setText('[data-sp-out="words"]', words + " words");
        setText('[data-sp-out="cjk"]', "中文字元 " + cjk + " 字");
        setText('[data-sp-out="paras"]', paras + " 段");
        setText('[data-sp-out="sent"]', "平均每句 " + avgS + " words");
        setText(
          '[data-sp-out="len-status"]',
          eff > target
            ? "超出上限（" + eff + " / " + target + "，建議精簡 " + (eff - target) + " 字）"
            : eff >= Math.round(target * 0.65)
            ? "字數落於理想區間（" + eff + " / " + target + "，達 " + pct + "%）"
            : "篇幅偏短（" + eff + " / " + target + "，建議補充具體課程與規劃）"
        );

        var low = txt.toLowerCase();
        var hitDims = 0;
        if (spMeta.dimensions && spTbody) {
          spMeta.dimensions.forEach(function (dim) {
            var hits = dim.keywords.filter(function (k) { return low.indexOf(k) !== -1; });
            var ok = hits.length >= 2;
            if (ok) hitDims++;
            var tr = spTbody.querySelector('tr[data-sp-dim="' + dim.id + '"]');
            if (tr) {
              tr.querySelector(".sp-dim-badge").innerHTML = ok ? '<span class="uw-tag-ok">已涵蓋線索</span>' : '<span class="uw-tag-warn">建議補強</span>';
              tr.querySelector(".sp-dim-kw").textContent = hits.length ? hits.slice(0, 4).join("、") : "尚未偵測到明確段落線索";
            }
          });
        }
        setText('[data-sp-out="dims"]', hitDims + " / 4 項");
        updateShareCitationBox(
          "・英文讀書計畫結構體檢：英文 " + words + " words（目標上限 " + target + "）、" + paras + " 段，四大要素涵蓋 " + hitDims + " / 4 項。\n" +
          "・草稿僅於本機瀏覽器即時運算不留存。"
        );
      }
      if (spSampleBtn && spTa) {
        spSampleBtn.addEventListener("click", function () {
          spTa.value = spMeta.sample || "";
          checkStudyPlan();
        });
      }
      if (spTa) spTa.addEventListener("input", checkStudyPlan);
      if (spTarget) spTarget.addEventListener("change", checkStudyPlan);
    }

    // 10.9 Fact Sheet Worksheet
    var fsTable = document.getElementById("fs-table");
    if (fsTable) {
      var fsA = document.getElementById("fs-school-a");
      var fsB = document.getElementById("fs-school-b");
      var fsThA = document.getElementById("fs-th-a");
      var fsThB = document.getElementById("fs-th-b");
      var fsOut = document.getElementById("fs-md-output");
      var fsClear = document.getElementById("fs-clear-btn");

      function syncFactSheet() {
        var nameA = (fsA && fsA.value) || "目標校 A";
        var nameB = (fsB && fsB.value) || "目標校 B";
        if (fsThA) fsThA.textContent = nameA;
        if (fsThB) fsThB.textContent = nameB;
        var lines = ["| 核對欄位 | " + nameA + " | " + nameB + " |", "| --- | --- | --- |"];
        Array.prototype.slice.call(fsTable.querySelectorAll("tbody tr")).forEach(function (tr) {
          var inA = tr.querySelector(".fs-input-a");
          var inB = tr.querySelector(".fs-input-b");
          var lbl = inA ? inA.getAttribute("data-fs-label") : "";
          lines.push("| " + lbl + " | " + ((inA && inA.value) || "—") + " | " + ((inB && inB.value) || "—") + " |");
        });
        if (fsOut) fsOut.textContent = lines.join("\n");
      }
      [fsA, fsB, fsTable].forEach(function (el) {
        if (el) el.addEventListener("input", syncFactSheet);
      });
      if (fsClear) {
        fsClear.addEventListener("click", function () {
          fsTable.querySelectorAll("input").forEach(function (inp) { inp.value = ""; });
          syncFactSheet();
        });
      }
    }

    // 10.10 Bilingual Email Template Generator
    var emForm = document.querySelector('form[data-tool-form="email-gen"]');
    if (emForm) {
      var emScene = document.getElementById("em-scene");
      var emRec = document.getElementById("em-recipient");
      var emStu = document.getElementById("em-student");
      var emCrs = document.getElementById("em-course");
      var emTgt = document.getElementById("em-target");
      var emDl = document.getElementById("em-deadline");
      var emZh = document.getElementById("em-zh-out");
      var emEn = document.getElementById("em-en-out");

      function buildEmails() {
        var sc = emScene.value || "prof_rec";
        var rec = emRec.value.trim() || "教授";
        var stu = emStu.value.trim() || "王同學";
        var crs = emCrs.value.trim() || "專業課程";
        var tgt = emTgt.value.trim() || "海外交換計畫";
        var dl = emDl.value || "2026-11-30";
        var zh = "", en = "";
        if (sc === "prof_rec") {
          zh = "主旨：【出國交換推薦信懇請】" + stu + " — 擬申請 " + tgt + "（截止日：" + dl + "）\n\n" + rec + " 您好：\n\n我是曾修習您開設「" + crs + "」的學生 " + stu + "。受惠於課堂啟發，目前正準備參加本校交換甄選，申請「" + tgt + "」。\n\n冒昧來信想誠摯請教老師是否方便擔任我的推薦人？本次收件截止日為 " + dl + "。若蒙應允，我將立即附上成績單、履歷與讀書計畫初稿供您參考。\n\n深知老師教學與研究繁忙，非常感謝您撥冗閱讀。\n\n敬祝　教安\n\n學生 " + stu + " 敬上";
          en = "Subject: [Exchange Recommendation Letter Request] " + stu + " – " + tgt + " (Due: " + dl + ")\n\nDear " + rec + ",\n\nI hope this email finds you well. My name is " + stu + ", and I had the privilege of taking your course, " + crs + ". I am currently applying for the " + tgt + ".\n\nI am writing to kindly ask if you would be willing to write a letter of recommendation in support of my application (deadline: " + dl + "). I would be happy to share my transcript, CV, and draft Study Plan right away.\n\nThank you very much for your time and consideration.\n\nSincerely,\n" + stu;
        } else if (sc === "prof_followup") {
          zh = "主旨：【推薦信禮貌提醒】" + stu + " 出國交換申請（截止日：" + dl + "）\n\n" + rec + " 您好：\n\n非常感謝您應允協助撰寫申請「" + tgt + "」的推薦信。因收件截止日（" + dl + "）將近，特此禮貌確認是否需要我補寄參考資料或重發系統連結？\n\n再次感謝老師的提攜與協助！\n\n敬祝　順心教安\n\n學生 " + stu + " 敬上";
          en = "Subject: [Gentle Reminder] Exchange Recommendation Letter for " + stu + " (Due: " + dl + ")\n\nDear " + rec + ",\n\nThank you again for agreeing to write a recommendation letter for my application to " + tgt + ". As the deadline (" + dl + ") is approaching, please let me know if you need me to resend the submission link or provide any additional materials.\n\nWarm regards,\n" + stu;
        } else if (sc === "oia_home") {
          zh = "主旨：【校級交換申請請益】關於 " + tgt + " 申請條件確認（" + stu + "）\n\n國際事務處承辦師長您好：\n\n我是本校 " + stu + "，預計報名本期交換甄選（截止日：" + dl + "），目標包含「" + tgt + "」。已詳閱官網最新簡章，想請教關於「" + crs + "」之採計與文件上傳細節是否有補充規定？\n\n感謝撥冗解答！\n\n學生 " + stu + " 敬上";
          en = "Subject: [Inquiry] Outbound Exchange Application – " + tgt + " (" + stu + ")\n\nDear Office of International Affairs Team,\n\nMy name is " + stu + ", and I am preparing my internal exchange application (deadline: " + dl + ") targeting " + tgt + ". After reviewing the latest guidelines, could you kindly clarify the requirements regarding " + crs + "?\n\nThank you very much for your assistance.\n\nBest regards,\n" + stu;
        } else {
          zh = "主旨：（中文對照稿）準交換生詢問選課與住宿規定 — " + tgt + "\n\n" + rec + " 您好：\n我是來自台灣締約大學的學生 " + stu + "，正準備「" + tgt + "」（截止日：" + dl + "）。已詳閱貴校 Fact Sheet，想請教「" + crs + "」是否開放交換生選修及住宿登記時程。\n\n非常感謝您的協助！";
          en = "Subject: [Incoming/Prospective Exchange Student Inquiry] Course & Housing – " + stu + "\n\nDear " + rec + ",\n\nGreetings from Taiwan. My name is " + stu + " from one of your partner universities, preparing for " + tgt + " (deadline: " + dl + "). Having reviewed your Exchange Fact Sheet, I would be grateful if you could clarify whether " + crs + " is open to incoming exchange students and confirm the housing application timeline.\n\nSincerely,\n" + stu;
        }
        if (emZh) emZh.textContent = zh;
        if (emEn) emEn.textContent = en;
      }
      emForm.addEventListener("input", buildEmails);
      emForm.addEventListener("change", buildEmails);
    }

    // 10.11 Destination Costs & Taiwan Scholarships Client Filters
    var dcForm = document.querySelector('form[data-data-filter="dest-costs"]');
    if (dcForm) {
      var dcReg = document.getElementById("dc-region");
      var dcSort = document.getElementById("dc-sort");
      var dcBody = document.getElementById("dc-tbody");
      var dcCount = document.getElementById("dc-visible-count");
      function updateDestCosts() {
        var rows = Array.prototype.slice.call(dcBody.querySelectorAll("tr[data-dc-region]"));
        rows.sort(function (a, b) {
          if (dcSort.value === "cost_desc") return Number(b.dataset.dcCost) - Number(a.dataset.dcCost);
          if (dcSort.value === "partners_desc") return Number(b.dataset.dcPartners) - Number(a.dataset.dcPartners);
          return Number(a.dataset.dcCost) - Number(b.dataset.dcCost);
        });
        var vis = 0;
        rows.forEach(function (tr) {
          var ok = dcReg.value === "all" || tr.dataset.dcRegion === dcReg.value;
          tr.hidden = !ok;
          if (ok) vis++;
          dcBody.appendChild(tr);
        });
        if (dcCount) dcCount.textContent = String(vis);
      }
      [dcReg, dcSort].forEach(function (el) { if (el) el.addEventListener("change", updateDestCosts); });
    }

    var stForm = document.querySelector('form[data-data-filter="schol-taiwan"]');
    if (stForm) {
      var stCat = document.getElementById("st-cat");
      var stQ = document.getElementById("st-q");
      var stNatBody = document.getElementById("st-nat-tbody");
      var stSchBody = document.getElementById("st-school-tbody");
      var stSchCount = document.getElementById("st-school-count");
      function updateScholTw() {
        if (stNatBody && stCat) {
          Array.prototype.slice.call(stNatBody.querySelectorAll("tr[data-st-cat]")).forEach(function (tr) {
            tr.hidden = !(stCat.value === "all" || tr.dataset.stCat === stCat.value);
          });
        }
        if (stSchBody && stQ) {
          var ql = (stQ.value || "").trim().toLowerCase();
          var vis = 0;
          Array.prototype.slice.call(stSchBody.querySelectorAll("tr[data-st-school]")).forEach(function (tr) {
            var ok = !ql || tr.textContent.toLowerCase().indexOf(ql) !== -1;
            tr.hidden = !ok;
            if (ok) vis++;
          });
          if (stSchCount) stSchCount.textContent = String(vis);
        }
      }
      if (stCat) stCat.addEventListener("change", updateScholTw);
      bindImeSafeInput(stQ, updateScholTw, 150);
    }
  }

  /* 11. Overseas Housing Payment & International Remittance Calculator */
  function initHousingRemittanceTool() {
    var form = document.querySelector('form[data-tool-form="housing-remittance"]');
    var presetNode = document.getElementById("uw-remit-presets");
    if (form && presetNode) {
      var presets = {};
      try { presets = JSON.parse(presetNode.textContent); } catch (_e) { presets = {}; }
      var curEl = document.getElementById("remit-currency");
      var amtEl = document.getElementById("remit-amount");
      var freqEl = document.getElementById("remit-frequency");
      var rateEl = document.getElementById("remit-rate");
      var swiftBankEl = document.getElementById("remit-swift-bank");
      var swiftInterEl = document.getElementById("remit-swift-inter");
      var swiftMarkupEl = document.getElementById("remit-swift-markup");
      var cardFeeEl = document.getElementById("remit-card-fee");
      var cardCbEl = document.getElementById("remit-card-cb");
      var cardSurEl = document.getElementById("remit-card-surcharge");
      var platSpreadEl = document.getElementById("remit-platform-spread");
      var localSpreadEl = document.getElementById("remit-local-spread");
      var localMiscEl = document.getElementById("remit-local-misc");
      var tbody = document.getElementById("remit-compare-tbody");
      var copyPre = document.getElementById("remit-summary-copy");

      function fmtSignedTwd(val) {
        if (val > 0) return "+NT$ " + fmtInt(val);
        if (val < 0) return "-NT$ " + fmtInt(-val);
        return "NT$ 0";
      }

      function recalcRemittance() {
        var cur = (curEl && curEl.value) || "EUR";
        var curInfo = (presets.currencies && presets.currencies[cur]) || { short: cur, default_amount: 2400, bundled_rate: 36.04, sample_note: "" };
        var freqKey = (freqEl && freqEl.value) || "lump_sum";
        var freqInfo = (presets.frequencies && presets.frequencies[freqKey]) || { label: "一次繳清（1 筆匯出）", payments: 1 };
        var payments = freqInfo.payments || 1;

        var amount = Math.max(10, Math.min(50000000, parseFloat(amtEl && amtEl.value) || curInfo.default_amount));
        var rate = Math.max(0.0001, Math.min(1000, parseFloat(rateEl && rateEl.value) || curInfo.bundled_rate));
        var sBank = Math.max(0, Math.min(10000, parseFloat(swiftBankEl && swiftBankEl.value) || 0));
        var sInter = Math.max(0, Math.min(10000, parseFloat(swiftInterEl && swiftInterEl.value) || 0));
        var sMarkup = Math.max(0, Math.min(10, parseFloat(swiftMarkupEl && swiftMarkupEl.value) || 0));
        var cFee = Math.max(0, Math.min(10, parseFloat(cardFeeEl && cardFeeEl.value) || 0));
        var cCb = Math.max(0, Math.min(15, parseFloat(cardCbEl && cardCbEl.value) || 0));
        var cSur = Math.max(0, Math.min(10, parseFloat(cardSurEl && cardSurEl.value) || 0));
        var cScheme = 0.3;
        var pSpread = Math.max(0, Math.min(15, parseFloat(platSpreadEl && platSpreadEl.value) || 0));
        var lSpread = Math.max(0, Math.min(10, parseFloat(localSpreadEl && localSpreadEl.value) || 0));
        var lMisc = Math.max(0, Math.min(10000, parseFloat(localMiscEl && localMiscEl.value) || 0));

        var principal = Math.round(amount * rate);
        var usdRate = presets.usd_rate || 31.9949;
        var usdEquiv = usdRate > 0 ? principal / usdRate : 0;
        var needsCustoms = usdEquiv >= 10000;

        var swiftRate = rate * (1 + sMarkup / 100);
        var swiftPerTx = Math.round(sBank + sInter);
        var swiftFixed = swiftPerTx * payments;
        var swiftTotal = Math.round(amount * swiftRate) + swiftFixed;
        var swiftHidden = swiftTotal - principal;

        var cardRate = rate * (1 + cScheme / 100);
        var cardBilled = amount * cardRate;
        var cardFeeTwd = Math.round(cardBilled * ((cFee + cSur) / 100));
        var cardCbTwd = Math.round(cardBilled * (cCb / 100));
        var cardNetFee = cardFeeTwd - cardCbTwd;
        var cardTotal = Math.round(cardBilled) + cardNetFee;
        var cardHidden = cardTotal - principal;

        var platRate = rate * (1 + pSpread / 100);
        var platTotal = Math.round(amount * platRate);
        var platHidden = platTotal - principal;

        var localRate = rate * (1 + lSpread / 100);
        var localMiscInt = Math.round(lMisc);
        var localTotal = Math.round(amount * localRate) + localMiscInt;
        var localHidden = localTotal - principal;

        function pct(h) { return principal > 0 ? Number(((h / principal) * 100).toFixed(2)) : 0; }

        var cardFeeDesc = "手續費 " + fmtNum(cFee, 2) + "%";
        if (cSur > 0) cardFeeDesc += "＋校方刷卡費 " + fmtNum(cSur, 2) + "%";
        cardFeeDesc += "－回饋 " + fmtNum(cCb, 2) + "%";

        var channels = [
          {
            id: "swift",
            name: "台灣銀行電匯（SWIFT 全額到匯）",
            short_name: "銀行電匯 SWIFT",
            effRate: fmtNum(swiftRate, 4),
            spreadNote: "即期價差約 +" + fmtNum(sMarkup, 2) + "%",
            feeDesc: "NT$ " + fmtInt(swiftPerTx) + "／筆 × " + payments + " 筆 ＝ NT$ " + fmtInt(swiftFixed),
            total: swiftTotal,
            hidden: swiftHidden,
            pct: pct(swiftHidden),
            bestFor: "大額一次繳清校方宿舍帳單；請指定 OUR 全額到匯並加註學號與 Invoice 編號。"
          },
          {
            id: "card",
            name: "海外刷卡（信用卡／簽帳金融卡）",
            short_name: "海外刷卡",
            effRate: fmtNum(cardRate, 4),
            spreadNote: "卡組織價差約 +" + fmtNum(cScheme, 2) + "%",
            feeDesc: cardFeeDesc + "（淨額 " + (cardNetFee >= 0 ? "+" : "-") + "NT$ " + fmtInt(Math.abs(cardNetFee)) + "）",
            total: cardTotal,
            hidden: cardHidden,
            pct: pct(cardHidden),
            bestFor: "學校線上宿舍系統免收刷卡附加費時優先評估；留意每月回饋上限與歐盟／教育類排除條款。"
          },
          {
            id: "platform",
            name: "第三方國際繳費平台（Flywire 類）",
            short_name: "Flywire 類平台",
            effRate: fmtNum(platRate, 4),
            spreadNote: "平台內含匯差約 +" + fmtNum(pSpread, 2) + "%",
            feeDesc: "免中轉行扣費（成本多反映於報價匯率）",
            total: platTotal,
            hidden: platHidden,
            pct: pct(platHidden),
            bestFor: "學校系統直連入口、急需全額入帳證明或無外幣帳戶時使用；大額建議先與電匯比價。"
          },
          {
            id: "local",
            name: "落地開戶／現金攜帶繳費",
            short_name: "落地開戶／現金",
            effRate: fmtNum(localRate, 4),
            spreadNote: "現鈔買賣價差約 +" + fmtNum(lSpread, 2) + "%",
            feeDesc: "落地開戶／當地轉帳雜費估算 NT$ " + fmtInt(localMiscInt),
            total: localTotal,
            hidden: localHidden,
            pct: pct(localHidden),
            bestFor: needsCustoms
              ? "抵達後分月付房租或當地銀行自動扣款；本試算約折合 USD " + fmtInt(usdEquiv) + "，若攜帶等值超過 1 萬美元現鈔須依海關規定申報。"
              : "抵達後可臨櫃繳費或開戶後分月轉帳省跨國電匯費；攜帶現鈔仍須留意隨身安全與申報上限。"
          }
        ];

        var lowest = channels[0];
        var highest = channels[0];
        channels.forEach(function (ch) {
          if (ch.total < lowest.total) lowest = ch;
          if (ch.total > highest.total) highest = ch;
        });
        var spreadTwd = highest.total - lowest.total;
        var freqDelta = payments === 1 ? swiftPerTx * 4 : swiftPerTx * (payments - 1);
        var freqLabel = payments === 1 ? "一次繳清較分 5 期電匯少付" : "分 " + payments + " 期電匯較一次繳清多付";
        var freqNote = payments === 1
          ? "每多匯 1 筆電匯約多付 NT$ " + fmtInt(swiftPerTx)
          : "改為一次繳清或落地開戶可省下 " + (payments - 1) + " 筆電匯費";

        setText('[data-remit-out="lowest-name"]', lowest.short_name);
        setText('[data-remit-out="lowest-total"]', "約 NT$ " + fmtInt(lowest.total) + "（隱形成本 " + fmtSignedTwd(lowest.hidden) + "）");
        setText('[data-remit-out="spread-twd"]', "NT$ " + fmtInt(spreadTwd));
        setText('[data-remit-out="highest-note"]', "最高：" + highest.short_name + " NT$ " + fmtInt(highest.total));
        setText('[data-remit-out="freq-label"]', freqLabel);
        setText('[data-remit-out="freq-delta"]', "NT$ " + fmtInt(freqDelta));
        setText('[data-remit-out="freq-note"]', freqNote);
        setText('[data-remit-out="principal-twd"]', "NT$ " + fmtInt(principal));
        setText('[data-remit-out="principal-note"]', cur + " " + fmtInt(amount) + "（基準日 " + (presets.fx_date || "") + "）");
        setText('[data-remit-out="sample-note"]', curInfo.sample_note || "");

        if (tbody) {
          tbody.innerHTML = channels.map(function (ch) {
            var isLow = ch.id === lowest.id;
            var cls = isLow ? ' class="uw-row-highlight"' : "";
            var badge = isLow ? ' <span class="uw-tag-ok">估算成本較低</span>' : "";
            var pctTxt = (ch.pct > 0 ? "+" : "") + ch.pct + "%";
            return (
              "<tr" + cls + ' data-remit-ch="' + escHtml(ch.id) + '">' +
              '<th scope="row"><strong>' + escHtml(ch.name) + "</strong>" + badge +
              '<div class="uw-cell-sub">' + escHtml(ch.bestFor) + "</div></th>" +
              "<td>" + escHtml(ch.effRate) + '<div class="uw-cell-sub">' + escHtml(ch.spreadNote) + "</div></td>" +
              "<td>" + escHtml(ch.feeDesc) + "</td>" +
              "<td><strong>NT$ " + fmtInt(ch.total) + "</strong></td>" +
              "<td><strong>" + escHtml(fmtSignedTwd(ch.hidden)) + '</strong><div class="uw-cell-sub">' + escHtml(pctTxt) + "</div></td>" +
              "</tr>"
            );
          }).join("");
        }

        if (copyPre) {
          copyPre.textContent =
            "【UniWay 交換住宿費跨國匯款試算】" + cur + " " + fmtInt(amount) + "（" + freqInfo.label + "）\n" +
            channels.map(function (c) {
              return "・" + c.short_name + "：實付 NT$ " + fmtInt(c.total) + "（隱形成本 " + fmtSignedTwd(c.hidden) + "，" + c.feeDesc + "）";
            }).join("\n") + "\n" +
            "・最高與最低管道差額：NT$ " + fmtInt(spreadTwd) + "｜" + freqLabel + "：NT$ " + fmtInt(freqDelta) + "\n" +
            "・試算工具：https://app.uniway-tw.com/tools/housing-remittance-calculator（匯率與手續費為估算參考值，實際以各銀行公告為準；實際資格、名額與期限以各校最新官方公告為準。）";
        }

        var chInline = channels.map(function (c) {
          return c.short_name + " NT$ " + fmtInt(c.total) + "（隱形成本 " + fmtSignedTwd(c.hidden) + "）";
        }).join("｜");
        updateShareCitationBox(
          "・匯款條件：" + cur + " " + fmtInt(amount) + "（" + freqInfo.label + "，基準匯率 " + fmtNum(rate, 4) + "）\n" +
          "・4 管道實付估算：" + chInline + "\n" +
          "・本次估算實付較低：" + lowest.short_name + " NT$ " + fmtInt(lowest.total) + "（與最高管道差額 NT$ " + fmtInt(spreadTwd) + "）\n" +
          "・匯率與手續費均為參考估算，實際以各銀行及學校最新公告為準。",
          "試算 " + cur + " " + fmtInt(amount) + "（" + freqInfo.label + "）：估算較低為 **" + lowest.short_name + " NT$ " + fmtInt(lowest.total) + "**，最高與最低管道差額 **NT$ " + fmtInt(spreadTwd) + "**（" + freqLabel + " NT$ " + fmtInt(freqDelta) + "）。"
        );
      }

      if (curEl) {
        curEl.addEventListener("change", function () {
          var ci = presets.currencies && presets.currencies[curEl.value];
          if (ci) {
            if (amtEl) amtEl.value = ci.default_amount;
            if (rateEl) rateEl.value = ci.bundled_rate;
          }
          recalcRemittance();
        });
      }
      form.addEventListener("input", recalcRemittance);
      form.addEventListener("change", recalcRemittance);
    }

    var fraudTable = document.getElementById("remit-fraud-table");
    if (fraudTable) {
      var fKey = "uniway_remit_fraud_v1";
      var fSaved = {};
      try { fSaved = JSON.parse(localStorage.getItem(fKey) || "{}"); } catch (_e) {}
      var fBoxes = Array.prototype.slice.call(fraudTable.querySelectorAll(".uw-fraud-box"));
      var fCountEl = document.getElementById("remit-fraud-count");
      var fReset = document.getElementById("remit-fraud-reset");

      function syncFraud() {
        var done = 0;
        fBoxes.forEach(function (cb) {
          var tr = cb.closest("tr");
          if (cb.checked) { done++; if (tr) tr.classList.add("is-checked"); }
          else if (tr) tr.classList.remove("is-checked");
        });
        if (fCountEl) fCountEl.textContent = String(done);
        try { localStorage.setItem(fKey, JSON.stringify(fSaved)); } catch (_e) {}
      }
      fBoxes.forEach(function (cb) {
        if (fSaved[cb.value]) cb.checked = true;
        cb.addEventListener("change", function () {
          if (cb.checked) fSaved[cb.value] = 1; else delete fSaved[cb.value];
          syncFraud();
        });
      });
      if (fReset) {
        fReset.addEventListener("click", function () {
          fSaved = {};
          fBoxes.forEach(function (cb) { cb.checked = false; });
          syncFraud();
        });
      }
      syncFraud();
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    var activeNav = document.querySelector('.reading-header nav a[aria-current="page"]');
    if (activeNav && activeNav.parentElement && activeNav.parentElement.scrollWidth > activeNav.parentElement.clientWidth) {
      activeNav.parentElement.scrollLeft = Math.max(0, activeNav.offsetLeft - 24);
    }
    var activeToolTab = document.querySelector('.uw-tool-tabs .uw-tool-tab[aria-current="page"], .uw-tool-tabs .uw-tool-tab.is-cat-active');
    if (activeToolTab && activeToolTab.parentElement && activeToolTab.parentElement.scrollWidth > activeToolTab.parentElement.clientWidth) {
      activeToolTab.parentElement.scrollLeft = Math.max(0, activeToolTab.offsetLeft - 24);
    }
    bindCopyButtons();
    initEctsTool();
    initGpaTool();
    initLanguageTool();
    initBudgetTool();
    initTimelineTool();
    initPartnerCompareTool();
    initMilitaryExitTool();
    initScholarshipTool();
    initDataFilters();
    initWave3Suite();
    initHousingRemittanceTool();
  });
})();
