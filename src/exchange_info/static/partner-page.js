(function () {
  "use strict";

  function setText(id, text) {
    var el = document.getElementById(id);
    if (el) el.textContent = text || "";
  }

  function escapeHtml(text) {
    return String(text || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderNetworkHeatStateBox(entry) {
    if (!entry || !entry.status || !entry.heat) return "";
    var st = entry.status;
    var ht = entry.heat;
    if (!ht.heat_unlocked) {
      var pillarsHtml = (st.solo_tool_pillars || [])
        .map(function (p) {
          return (
            '<a class="cs-solo-pillar-card" href="' +
            escapeHtml(p.action_url) +
            '">' +
            "<strong>" +
            escapeHtml(p.title) +
            "</strong>" +
            "<span>" +
            escapeHtml(p.subtitle) +
            "</span>" +
            '<em class="cs-pillar-cta">' +
            escapeHtml(p.action_label) +
            " →</em>" +
            "</a>"
          );
        })
        .join("");
      return (
        '<div class="cs-heat-locked-box" id="cs-heat-state-box" data-heat-unlocked="false">' +
        '<div class="cs-heat-locked-header">' +
        '<span class="cs-stage-badge is-solo">' +
        escapeHtml(st.stage_label) +
        "</span>" +
        '<span class="cs-plan-progress-pill" id="cs-plan-progress-pill">' +
        "同校申請計畫：" +
        st.active_plan_count +
        " / " +
        st.unlock_threshold_min +
        " 份（尚需 " +
        st.plans_needed_to_unlock +
        " 份解鎖）" +
        "</span>" +
        "</div>" +
        '<p class="cs-heat-headline" id="cs-heat-headline">' +
        escapeHtml(st.public_status_headline) +
        "</p>" +
        '<p class="cs-heat-desc" id="cs-heat-desc">' +
        escapeHtml(st.public_status_description) +
        "</p>" +
        '<div class="cs-solo-pillars-grid" aria-label="單人備審工具">' +
        pillarsHtml +
        "</div>" +
        "</div>"
      );
    }

    var tags = Array.isArray(ht.anonymous_applicant_tags) ? ht.anonymous_applicant_tags : [];
    var tagsRowHtml = "";
    if (tags.length > 0) {
      var tagsHtml = tags
        .map(function (tag) {
          return '<span class="cs-anon-tag">' + escapeHtml(tag) + "</span>";
        })
        .join("");
      tagsRowHtml =
        '<div class="cs-anon-tags-row" id="cs-anon-tags-row"><strong>匿名申請者背景分布：</strong>' +
        tagsHtml +
        "</div>";
    }
    return (
      '<div class="cs-heat-unlocked-box" id="cs-heat-state-box" data-heat-unlocked="true">' +
      '<div class="cs-heat-unlocked-header">' +
      '<span class="cs-stage-badge is-unlocked">' +
      escapeHtml(st.stage_label) +
      "</span>" +
      '<span class="cs-plan-progress-pill is-unlocked" id="cs-plan-progress-pill">' +
      escapeHtml(st.short_name) +
      " 本季已累積 " +
      st.active_plan_count +
      " 份申請計畫" +
      "</span>" +
      "</div>" +
      '<p class="cs-heat-headline" id="cs-heat-headline">' +
      escapeHtml(ht.competition_status_label) +
      "</p>" +
      '<div class="cs-heat-metrics-grid" id="cs-heat-metrics-grid">' +
      '<div class="cs-heat-metric"><span>同校列入志願總人數</span><strong id="cs-heat-total">' +
      ht.total_interested_count +
      " 人</strong></div>" +
      '<div class="cs-heat-metric"><span>列為「第 1 志願」</span><strong id="cs-heat-first">' +
      ht.first_choice_count +
      " 人</strong></div>" +
      '<div class="cs-heat-metric"><span>列為「第 2–3 志願」</span><strong id="cs-heat-other">' +
      ht.second_or_third_choice_count +
      " 人</strong></div>" +
      '<div class="cs-heat-metric"><span>當期名額對照</span><strong id="cs-heat-quota">' +
      escapeHtml(ht.quota_hint) +
      "</strong></div>" +
      "</div>" +
      tagsRowHtml +
      "</div>"
    );
  }

  function syncCopyViralHeatButton(entry) {
    var actions = document.getElementById("cs-network-effect-actions");
    var existing = document.getElementById("cs-btn-copy-viral-heat");
    if (!entry || !entry.heat || !entry.heat.heat_unlocked) {
      if (existing && existing.parentNode) {
        existing.parentNode.removeChild(existing);
      }
      return;
    }
    if (!existing && actions) {
      existing = document.createElement("button");
      existing.type = "button";
      existing.className = "button secondary";
      existing.id = "cs-btn-copy-viral-heat";
      existing.textContent = "複製同校志願熱度轉發連結";
      actions.appendChild(existing);
    }
    if (existing) {
      existing.setAttribute("data-share-text", entry.heat.viral_share_text || "");
    }
  }

  function renderAdmittedConnections(grid, connections) {
    if (!grid) return;
    if (!Array.isArray(connections) || connections.length === 0) {
      grid.innerHTML =
        '<p class="cs-admitted-empty" id="cs-admitted-empty">' +
        "目前尚無本屆錄取生報到，成為第一位跨校連線同學" +
        "</p>";
      return;
    }
    grid.innerHTML = connections
      .map(function (c) {
        var tHtml = (c.looking_for_tags || [])
          .map(function (t) {
            return '<span class="cs-looking-tag">#' + escapeHtml(t) + "</span>";
          })
          .join("");
        return (
          '<article class="cs-admitted-card" data-connection-id="' +
          escapeHtml(c.connection_id) +
          '">' +
          '<div class="cs-admitted-card-head">' +
          '<span class="cs-admitted-home-badge">' +
          escapeHtml(c.home_short_name) +
          "</span>" +
          "<strong>" +
          escapeHtml(c.display_alias) +
          "</strong>" +
          '<span class="cs-admitted-term">' +
          escapeHtml(c.exchange_term) +
          "</span>" +
          "</div>" +
          '<p class="cs-admitted-major">主修／學院：' +
          escapeHtml(c.major_or_college) +
          "</p>" +
          '<div class="cs-admitted-tags">' +
          tHtml +
          "</div>" +
          '<p class="cs-admitted-intro">' +
          escapeHtml(c.intro_note_zh) +
          "</p>" +
          "</article>"
        );
      })
      .join("");
  }

  function syncAdmittedHeader(hub) {
    if (!hub) return;
    var heading = document.getElementById("admitted-connect-heading");
    var partnerName =
      (heading && heading.getAttribute("data-partner-name")) || hub.partner_name_zh || "";
    var count = Number(hub.admitted_count || 0);
    var schools = Array.isArray(hub.participating_home_schools)
      ? hub.participating_home_schools
      : [];
    if (heading) {
      heading.textContent =
        count > 0 && schools.length > 0
          ? "6. 本屆「" +
            partnerName +
            "」錄取生跨校連線（已報到 " +
            count +
            " 位 · " +
            schools.join("、") +
            "）"
          : "6. 本屆「" + partnerName + "」錄取生跨校連線";
    }
    var actions = document.getElementById("cs-admitted-header-actions");
    var copyBtn = document.getElementById("cs-btn-copy-dcard-admitted-post");
    if (count > 0 && hub.dcard_admission_wave_post_template) {
      if (!copyBtn && actions) {
        copyBtn = document.createElement("button");
        copyBtn.type = "button";
        copyBtn.className = "button secondary";
        copyBtn.id = "cs-btn-copy-dcard-admitted-post";
        copyBtn.textContent = "複製 Dcard 認親貼文模板";
        actions.appendChild(copyBtn);
      }
      if (copyBtn) {
        copyBtn.setAttribute("data-dcard-template", hub.dcard_admission_wave_post_template);
      }
    } else if (copyBtn && copyBtn.parentNode) {
      copyBtn.parentNode.removeChild(copyBtn);
    }
  }

  function applyHomeSelection(selection) {
    var row = selection.agreement;

    var card = document.getElementById("selected-home-rule-card");
    if (card) card.setAttribute("data-selected-home", row.home_id);

    var admittedForm = document.getElementById("cs-admitted-connect-form");
    if (admittedForm) admittedForm.setAttribute("data-selected-home", row.home_id);

    setText("cs-home-badge", row.home_school_name);
    setText("cs-availability-label", row.availability_label);
    setText("cs-quota-summary", row.quota_summary);
    setText("cs-language-summary", row.language_requirement_summary);
    setText("cs-online-deadline", row.internal_online_deadline);
    setText("cs-paper-deadline", row.internal_paper_deadline);
    setText("cs-study-plan-limit", row.study_plan_limit);
    setText("cs-deadline-checked-at", "最後查核日期：" + row.deadline_last_checked_at);
    setText("cs-deadline-checked-inline", row.deadline_last_checked_at);

    var eligEl = document.getElementById("cs-eligibility-summary");
    if (eligEl) {
      var eligText = row.eligibility_summary || "";
      var eligNorm = eligText.replace(/\s+/g, "");
      eligEl.textContent = eligText;
      if (row.degree_levels && !eligNorm.includes(String(row.degree_levels).replace(/\s+/g, ""))) {
        var br1 = document.createElement("br");
        var sm1 = document.createElement("small");
        sm1.textContent = "學制：" + row.degree_levels;
        eligEl.appendChild(br1);
        eligEl.appendChild(sm1);
      }
      if (row.colleges && !eligNorm.includes(String(row.colleges).replace(/\s+/g, ""))) {
        var br2 = document.createElement("br");
        var sm2 = document.createElement("small");
        sm2.textContent = "學院：" + row.colleges;
        eligEl.appendChild(br2);
        eligEl.appendChild(sm2);
      }
    }

    var partnerLink = document.getElementById("cs-partner-source-link");
    if (partnerLink) {
      partnerLink.setAttribute("href", row.partner_source_url || row.deadline_source_url);
    }
    var deadlineLink = document.getElementById("cs-deadline-source-link");
    if (deadlineLink) {
      deadlineLink.setAttribute("href", row.deadline_source_url);
    }
    var icsBtn = document.getElementById("cs-btn-download-ics");
    if (icsBtn) {
      icsBtn.setAttribute("href", "/calendar/school-window.ics?school=" + encodeURIComponent(row.home_id));
    }

    var selectEl = document.getElementById("partner-home-switcher");
    if (selectEl && selectEl.value !== row.home_id) {
      selectEl.value = row.home_id;
    }

    var pills = document.querySelectorAll(".cs-home-pill[data-home-switch]");
    for (var i = 0; i < pills.length; i++) {
      var pill = pills[i];
      var active = pill.value === row.home_id;
      pill.classList.toggle("is-active", active);
      pill.setAttribute("aria-pressed", String(active));
    }

    var compareLink = document.getElementById("cs-btn-save-compare");
    var draftLink = document.getElementById("cs-btn-save-draft");
    if (compareLink) compareLink.setAttribute("href", selection.compare_url);
    if (draftLink) draftLink.setAttribute("href", selection.draft_url);

    if (selection.status && selection.heat) {
      var entry = selection;
      var netWrap = document.getElementById("preference-heat");
      if (netWrap && entry.status && entry.heat) {
        netWrap.setAttribute("data-school-stage", entry.status.stage);
        setText(
          "cs-network-effect-title",
          entry.status.short_name + " × " + entry.heat.partner_name_zh + "：站內志願熱度與單人備審工具"
        );
        syncCopyViralHeatButton(entry);
        var oldBox = document.getElementById("cs-heat-state-box");
        if (oldBox) {
          oldBox.outerHTML = renderNetworkHeatStateBox(entry);
        }
      }
    }
  }

  function recordConversionIntent(actionType, partnerSchool, partnerCountry, homeId) {
    try {
      var payload = {
        action: actionType,
        partner_school: partnerSchool || "",
        partner_country: partnerCountry || "",
        home_id: homeId || "",
        saved_at: new Date().toISOString(),
      };
      window.localStorage.setItem("uniway_pending_partner_intent", JSON.stringify(payload));
    } catch (_err) {
      // Ignore storage quota errors in private browsing
    }
  }

  function showFeedback(elId, message) {
    var el = document.getElementById(elId);
    if (!el) return;
    el.textContent = message;
    el.hidden = false;
  }

  document.addEventListener("DOMContentLoaded", function () {
    var selectEl = document.getElementById("partner-home-switcher");
    var fallbackForm = selectEl && selectEl.form;
    var quickForm = document.getElementById("cs-quick-home-switch");
    var selectionRequest = 0;

    async function selectHome(home) {
      var request = ++selectionRequest;
      var pageUrl = new URL(fallbackForm.action);
      pageUrl.hash = new URLSearchParams({ home: home }).toString();
      var endpoint = new URL(pageUrl.pathname + "/home-selection", pageUrl.origin);
      endpoint.searchParams.set("home", home);
      try {
        var response = await fetch(endpoint, { headers: { Accept: "application/json" } });
        if (!response.ok) throw new Error("School selection unavailable");
        var selection = await response.json();
        if (request !== selectionRequest) return;
        if (selection.agreement.home_id !== home) throw new Error("Unexpected school selection");
        applyHomeSelection(selection);
        window.history.replaceState(window.history.state, "", pageUrl);
      } catch (_err) {
        if (request === selectionRequest) {
          pageUrl.hash = "";
          pageUrl.searchParams.set("home", home);
          window.location.assign(pageUrl);
        }
      }
    }

    if (fallbackForm) {
      selectEl.addEventListener("change", function () {
        selectHome(selectEl.value);
      });
      fallbackForm.addEventListener("submit", function (ev) {
        ev.preventDefault();
        selectHome(selectEl.value);
      });
      if (quickForm) {
        quickForm.addEventListener("submit", function (ev) {
          if (!ev.submitter || !ev.submitter.value) return;
          ev.preventDefault();
          selectHome(ev.submitter.value);
        });
      }
      var sharedHome = new URLSearchParams(window.location.hash.slice(1)).get("home");
      if (sharedHome && sharedHome !== selectEl.value &&
          Array.from(selectEl.options).some(function (option) { return option.value === sharedHome; })) {
        selectHome(sharedHome);
      }
    }

    var compareBtn = document.getElementById("cs-btn-save-compare");
    if (compareBtn) {
      compareBtn.addEventListener("click", function () {
        var card = document.getElementById("selected-home-rule-card");
        var homeId = card ? card.getAttribute("data-selected-home") : "";
        recordConversionIntent(
          "save_compare",
          compareBtn.getAttribute("data-partner-school"),
          compareBtn.getAttribute("data-partner-country"),
          homeId
        );
      });
    }

    var draftBtn = document.getElementById("cs-btn-save-draft");
    if (draftBtn) {
      draftBtn.addEventListener("click", function () {
        var card = document.getElementById("selected-home-rule-card");
        var homeId = card ? card.getAttribute("data-selected-home") : "";
        recordConversionIntent(
          "save_study_plan_draft",
          draftBtn.getAttribute("data-partner-school"),
          "",
          homeId
        );
      });
    }

    var joinHeatBtn = document.getElementById("cs-btn-join-preference-heat");
    if (joinHeatBtn) {
      joinHeatBtn.addEventListener("click", function () {
        var card = document.getElementById("selected-home-rule-card");
        var homeId = (card && card.getAttribute("data-selected-home")) || (selectEl && selectEl.value) || "";
        var partnerTarget =
          joinHeatBtn.getAttribute("data-partner-key") ||
          joinHeatBtn.getAttribute("data-partner-name") ||
          "";
        if (!homeId || !partnerTarget) return;
        fetch("/network-effects/preference-signal", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            home_school: homeId,
            first_choice_partner: partnerTarget,
          }),
        })
          .then(function (r) {
            if (!r.ok) throw new Error("無法送出志願登記");
            return r.json();
          })
          .then(function (updatedStatus) {
            if (updatedStatus && updatedStatus.school_id) {
              showFeedback(
                "cs-preference-heat-feedback",
                "已匿名計入 " +
                  updatedStatus.short_name +
                  " 志願統計（目前同校累積 " +
                  updatedStatus.active_plan_count +
                  " 份申請計畫）。"
              );
              if (fallbackForm) {
                selectHome(updatedStatus.school_id);
              }
            }
          })
          .catch(function () {
            showFeedback("cs-preference-heat-feedback", "目前無法送出志願登記，請稍後再試。");
          });
      });
    }

    document.addEventListener("click", function (ev) {
      var target = ev.target && ev.target.closest ? ev.target.closest("button") : null;
      if (!target) return;
      if (target.id === "cs-btn-copy-viral-heat") {
        var shareText = target.getAttribute("data-share-text") || "";
        if (shareText && navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(shareText);
        }
        showFeedback("cs-preference-heat-feedback", "已複製同校志願熱度轉發連結。");
      } else if (target.id === "cs-btn-copy-dcard-admitted-post") {
        var dcardText = target.getAttribute("data-dcard-template") || "";
        if (dcardText && navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(dcardText);
        }
        showFeedback("cs-admitted-connect-feedback", "已複製 Dcard 跨校認親貼文模板。");
      }
    });

    var admittedForm = document.getElementById("cs-admitted-connect-form");
    if (admittedForm) {
      admittedForm.addEventListener("submit", function (ev) {
        ev.preventDefault();
        var homeId = admittedForm.getAttribute("data-selected-home") || "";
        var country = admittedForm.getAttribute("data-country") || "";
        var institution = admittedForm.getAttribute("data-institution") || "";
        var termEl = document.getElementById("cs-admitted-term");
        var aliasEl = document.getElementById("cs-admitted-alias");
        var majorEl = document.getElementById("cs-admitted-major");
        var tagsEl = document.getElementById("cs-admitted-tags");
        var introEl = document.getElementById("cs-admitted-intro");
        var aliasVal = ((aliasEl && aliasEl.value) || "").trim();
        var majorVal = ((majorEl && majorEl.value) || "").trim();
        var introVal = ((introEl && introEl.value) || "").trim();
        if (!aliasVal || !majorVal || !introVal) {
          showFeedback("cs-admitted-connect-feedback", "請完整填寫匿名稱呼、主修學院與行前自我介紹。");
          return;
        }
        var tagsList = ((tagsEl && tagsEl.value) || "")
          .split(/[,，、]/)
          .map(function (s) {
            return s.trim();
          })
          .filter(Boolean);

        fetch("/network-effects/admitted-connect", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            home_school: homeId,
            country: country,
            institution: institution,
            exchange_term: (termEl && termEl.value) || "115-1（2026 秋季班）",
            display_alias: aliasVal,
            major_or_college: majorVal,
            looking_for_tags: tagsList.length ? tagsList : ["選課討論"],
            intro_note_zh: introVal,
          }),
        })
          .then(function (r) {
            if (!r.ok) {
              return r.json().then(function (err) {
                throw new Error((err && err.detail) || "登記失敗");
              });
            }
            return r.json();
          })
          .then(function (hub) {
            var grid = document.getElementById("cs-admitted-connect-grid");
            renderAdmittedConnections(grid, hub && hub.connections);
            syncAdmittedHeader(hub);
            showFeedback("cs-admitted-connect-feedback", "已成功登記加入本屆跨校錄取生連線。");
            if (introEl) introEl.value = "";
          })
          .catch(function (err) {
            showFeedback("cs-admitted-connect-feedback", err.message || "請確認未包含私人聯絡方式");
          });
      });
    }
  });
})();
