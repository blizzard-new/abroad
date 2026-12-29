(() => {
  "use strict";

  const TERMS_STORAGE_KEY = "uniway-terms-accepted";
  const REMEMBER_EMAIL_KEY = "uniway-login-remember-email";

  // The standalone page follows the theme chosen in the app; the dialog lives inside it and already has it.
  if (document.body?.classList.contains("aerie-login-page")) {
    try {
      const theme = window.localStorage.getItem("exchange-guide-theme");
      if (theme === "dark") document.documentElement.dataset.theme = "dark";
    } catch (_) {
      // Private browsing: stay on the light theme.
    }
  }

  /* ------------------------------------------------------------------------
     1. Shared controls (show/hide password), in both login.html and #auth-dialog.aerie-auth-dialog
     ------------------------------------------------------------------------ */

  let sharedListenersBound = false;

  function resolvePasswordInput(button) {
    const controlsId = button.getAttribute("aria-controls") || button.dataset.pwTarget;
    if (controlsId) {
      const byId = document.getElementById(controlsId);
      if (byId) return byId;
    }
    const wrap = button.closest(".aerie-input-wrap, label, .aerie-field");
    return wrap ? wrap.querySelector('input[type="password"], input[data-aerie-password], input[name="password"]') : null;
  }

  function bindSharedControls() {
    if (sharedListenersBound) return;
    sharedListenersBound = true;

    document.addEventListener("click", (event) => {
      const pwButton = event.target.closest(".aerie-pw-toggle");
      if (pwButton) {
        const input = resolvePasswordInput(pwButton);
        if (!input) return;
        input.dataset.aeriePassword = "true";
        const willShow = input.type === "password";
        const start = input.selectionStart;
        const end = input.selectionEnd;
        input.type = willShow ? "text" : "password";
        pwButton.setAttribute("aria-pressed", String(willShow));
        pwButton.setAttribute("aria-label", willShow ? "隱藏密碼" : "顯示密碼");
        if (document.activeElement === input && start !== null && end !== null) {
          try {
            input.setSelectionRange(start, end);
          } catch (_) {
            // Selection restoration is optional on browsers that disallow it during type swap.
          }
        }
      }
    });
  }

  /* ------------------------------------------------------------------------
     2. Validation that waits for the first blur, with ARIA live sync
        Scoped strictly to .aerie-login-page and #auth-dialog.aerie-auth-dialog
     ------------------------------------------------------------------------ */

  const validationRoots = new WeakSet();

  function getOrCreateAnnouncer() {
    let announcer = document.getElementById("aerie-live-announcer");
    if (!announcer) {
      announcer = document.createElement("div");
      announcer.id = "aerie-live-announcer";
      announcer.setAttribute("aria-live", "polite");
      announcer.className = "visually-hidden";
      document.body.appendChild(announcer);
    }
    return announcer;
  }

  function spokenText(node) {
    const copy = node.cloneNode(true);
    copy.querySelectorAll('[aria-hidden="true"]').forEach((el) => el.remove());
    copy.querySelectorAll('[role="img"][aria-label]').forEach((el) => {
      el.replaceWith(`${el.getAttribute("aria-label")}：`);
    });
    return (copy.textContent || "").replace(/\s+/g, " ").trim();
  }

  function linkErrorDescription(input, shown) {
    const errorId = input.dataset.error;
    if (!errorId) return;
    const ids = (input.getAttribute("aria-describedby") || "")
      .split(/\s+/)
      .filter((id) => id && id !== errorId);
    if (shown) ids.push(errorId);
    if (ids.length) {
      input.setAttribute("aria-describedby", ids.join(" "));
    } else {
      input.removeAttribute("aria-describedby");
    }
  }

  function initAerieValidation(root) {
    if (!root || validationRoots.has(root)) return;
    validationRoots.add(root);

    const supportsUserInvalid = typeof CSS !== "undefined" && CSS.supports && CSS.supports("selector(:user-invalid)");
    const dirtyMap = new WeakMap();
    const flagged = new WeakSet();
    const announced = new WeakSet();
    const announcer = getOrCreateAnnouncer();
    let announceTimer = 0;
    let announcedField = null;

    const announceError = (input) => {
      const errorEl = input.dataset.error ? document.getElementById(input.dataset.error) : null;
      if (!errorEl) return;
      const labelText = input.labels?.[0] ? `${spokenText(input.labels[0])}：` : "";
      window.clearTimeout(announceTimer);
      announcer.textContent = "";
      announcedField = input;
      announceTimer = window.setTimeout(() => {
        announcer.textContent = labelText + spokenText(errorEl);
      }, 500);
    };

    const isFieldInvalid = (input) => {
      if (supportsUserInvalid) {
        try {
          if (input.matches(":user-invalid")) return true;
        } catch (_) {
          // Fall through to tracked interaction check.
        }
      }
      const state = dirtyMap.get(input);
      return Boolean(state && state.hasBlurred && state.hasInteracted && !input.validity.valid);
    };

    const syncField = (input, shouldAnnounce = false) => {
      if (!input || !input.matches?.("input, select, textarea")) return;
      if (input.type === "hidden" || input.type === "checkbox" || input.type === "radio") return;

      const invalid = isFieldInvalid(input);
      const fieldWrapper = input.closest(".aerie-field");
      const state = dirtyMap.get(input);
      const userValid = Boolean(!invalid && input.value.trim() && input.validity.valid && (state?.hasBlurred || supportsUserInvalid));

      input.classList.toggle("aerie-user-invalid", invalid);
      input.classList.toggle("aerie-user-valid", userValid && !supportsUserInvalid);
      if (fieldWrapper) fieldWrapper.classList.toggle("is-invalid", invalid);

      if (invalid) {
        if (shouldAnnounce && !announced.has(input)) {
          announceError(input);
          announced.add(input);
        }
        input.setAttribute("aria-invalid", "true");
        linkErrorDescription(input, true);
        flagged.add(input);
      } else if (flagged.has(input) || input.getAttribute("aria-invalid") !== "true") {
        input.setAttribute("aria-invalid", "false");
        linkErrorDescription(input, false);
        flagged.delete(input);
        announced.delete(input);
        if (announcedField === input) {
          window.clearTimeout(announceTimer);
          announcer.textContent = "";
        }
      }
    };

    root.querySelectorAll("input, select, textarea").forEach((el) => {
      if (el.type !== "hidden" && !el.hasAttribute("aria-invalid")) {
        el.setAttribute("aria-invalid", "false");
      }
    });

    root.addEventListener(
      "blur",
      (event) => {
        const input = event.target;
        if (!input?.matches?.("input, select, textarea")) return;
        const state = dirtyMap.get(input) || { hasInteracted: false, hasBlurred: false };
        state.hasBlurred = true;
        dirtyMap.set(input, state);
        syncField(input, true);
      },
      true
    );

    root.addEventListener("input", (event) => {
      const input = event.target;
      if (!input?.matches?.("input, select, textarea")) return;
      const state = dirtyMap.get(input) || { hasInteracted: false, hasBlurred: false };
      state.hasInteracted = true;
      dirtyMap.set(input, state);
      if (state.hasBlurred || input.getAttribute("aria-invalid") === "true") {
        syncField(input, false);
      }
    });

    root.addEventListener(
      "invalid",
      (event) => {
        const input = event.target;
        if (!input?.matches?.("input, select, textarea")) return;
        dirtyMap.set(input, { hasInteracted: true, hasBlurred: true });
        announced.add(input);
        syncField(input, false);
      },
      true
    );

    root.addEventListener(
      "reset",
      (event) => {
        const form = event.target;
        window.setTimeout(() => {
          Array.from(form.elements || []).forEach((control) => {
            dirtyMap.delete(control);
            flagged.delete(control);
            announced.delete(control);
            control.classList.remove("aerie-user-invalid", "aerie-user-valid");
            const field = control.closest?.(".aerie-field");
            if (field) field.classList.remove("is-invalid");
            if (control.matches?.("input, select, textarea")) {
              control.setAttribute("aria-invalid", "false");
              linkErrorDescription(control, false);
            }
          });
        }, 0);
      },
      true
    );
  }

  /* ------------------------------------------------------------------------
     3. Standalone /login Page Controller (Strictly guarded by #aerie-login-root)
     ------------------------------------------------------------------------ */

  function resolveSafeNextUrl() {
    const params = new URLSearchParams(window.location.search);
    const raw = (params.get("next") || "").trim();
    if (!raw) return "/";
    // Only permit relative same-origin paths (block protocol-relative //, backslashes, control chars, or /login loop)
    if (!raw.startsWith("/") || raw.startsWith("//") || /[\\\r\n\t]/.test(raw)) {
      return "/";
    }
    if (raw === "/login" || raw.startsWith("/login?") || raw.startsWith("/login#")) {
      return "/";
    }
    return raw;
  }

  async function fetchApiJson(url, options = {}) {
    const response = await fetch(url, {
      credentials: "same-origin",
      ...options,
    });
    if (response.status === 204) return null;
    const contentType = response.headers.get("content-type") || "";
    let data = null;
    if (contentType.includes("application/json")) {
      try {
        data = await response.json();
      } catch (_) {
        data = null;
      }
    }
    if (!response.ok) {
      const detail =
        (data && typeof data.detail === "string" && data.detail) ||
        (Array.isArray(data?.detail) && data.detail[0]?.msg) ||
        `請求失敗（HTTP ${response.status}）`;
      const error = new Error(detail);
      error.status = response.status;
      throw error;
    }
    return data;
  }

  function initStandaloneLoginPage() {
    const root = document.getElementById("aerie-login-root");
    if (!root) return;

    const nextUrl = resolveSafeNextUrl();
    const params = new URLSearchParams(window.location.search);

    const switchPrompt = document.getElementById("aerie-switch-prompt");
    const modeToggle = document.getElementById("aerie-mode-toggle");
    const cardHeading = document.getElementById("aerie-card-heading");
    const cardSubtitle = document.getElementById("aerie-card-subtitle");

    const termsConsent = document.getElementById("login-terms-consent");
    const termsHint = document.getElementById("login-terms-hint");
    const oauthList = document.getElementById("login-oauth-list");
    const authDivider = document.getElementById("aerie-auth-divider");

    const loginForm = document.getElementById("aerie-login-form");
    const loginEmail = document.getElementById("aerie-login-email");
    const loginStatus = document.getElementById("aerie-login-status");
    const loginSubmit = document.getElementById("aerie-login-submit");
    const rememberCheck = document.getElementById("aerie-remember-me");

    const registerForm = document.getElementById("aerie-register-form");
    const regName = document.getElementById("aerie-reg-name");
    const regEmail = document.getElementById("aerie-reg-email");
    const regStatus = document.getElementById("aerie-register-status");
    const regSubmit = document.getElementById("aerie-register-submit");
    const sendCodeBtn = document.getElementById("aerie-send-code-btn");
    const otpRow = document.getElementById("aerie-otp-row");
    const otpInput = document.getElementById("aerie-otp-code");
    const confirmCodeBtn = document.getElementById("aerie-confirm-code-btn");
    const verifyTokenInput = document.getElementById("aerie-verification-token");
    const verifyStatus = document.getElementById("aerie-verify-status");

    const sessionBanner = document.getElementById("aerie-session-banner");
    const sessionText = document.getElementById("aerie-session-text");
    const sessionContinue = document.getElementById("aerie-session-continue");
    const sessionLogout = document.getElementById("aerie-session-logout");

    let currentMode = "login";
    let emailEnabled = true;
    let verifiedEmailAddress = "";
    let emailVerificationToken = "";

    function setFormStatus(el, message, tone = "") {
      if (!el) return;
      el.textContent = message || "";
      el.classList.toggle("is-error", tone === "error");
      el.classList.toggle("is-success", tone === "success");
    }

    function setVerifyStatus(message, tone = "") {
      if (!verifyStatus) return;
      verifyStatus.textContent = message || "";
      verifyStatus.classList.toggle("is-error", tone === "error");
      verifyStatus.classList.toggle("is-success", tone === "success");
    }

    function rememberAcceptedTerms(version) {
      if (!version) return;
      try {
        window.localStorage.setItem(TERMS_STORAGE_KEY, version);
      } catch (_) {
        // Private browsing fallback
      }
    }

    function syncTermsFromStorage(remind = false) {
      if (!termsConsent) return;
      const version = termsConsent.dataset.termsVersion || "";
      let saved = null;
      try {
        saved = window.localStorage.getItem(TERMS_STORAGE_KEY);
      } catch (_) {
        saved = null;
      }
      termsConsent.checked = Boolean(saved && version && saved === version);
      if (termsHint) {
        termsHint.hidden = !(remind && !termsConsent.checked);
      }
    }

    function requireTermsChecked() {
      if (!termsConsent) return true;
      if (termsConsent.checked) {
        if (termsHint) termsHint.hidden = true;
        rememberAcceptedTerms(termsConsent.dataset.termsVersion || "");
        return true;
      }
      if (termsHint) termsHint.hidden = false;
      termsConsent.focus();
      return false;
    }

    function resetVerification(clearInput = false) {
      verifiedEmailAddress = "";
      emailVerificationToken = "";
      if (verifyTokenInput) verifyTokenInput.value = "";
      if (otpInput && clearInput) otpInput.value = "";
      if (otpRow) otpRow.hidden = true;
      setVerifyStatus("需先完成 6 位數信箱驗證");
    }

    function setMode(mode, { focusInput = false } = {}) {
      currentMode = mode === "register" ? "register" : "login";
      const isRegister = currentMode === "register";

      if (cardHeading) cardHeading.textContent = isRegister ? "建立帳號" : "登入 UniWay";
      if (cardSubtitle) {
        cardSubtitle.textContent = isRegister
          ? "把收藏、文件與期限存進同一個帳號。"
          : "接著處理你的收藏、文件與期限。";
      }
      if (switchPrompt) switchPrompt.textContent = isRegister ? "已經有帳號？" : "還沒有帳號？";
      if (modeToggle) {
        modeToggle.textContent = isRegister ? "登入" : "建立帳號";
        modeToggle.dataset.aerieTargetMode = isRegister ? "login" : "register";
      }
      document.title = isRegister
        ? "建立帳號｜UniWay 交換學生申請平台"
        : "登入｜UniWay 交換學生申請平台";

      if (loginForm) loginForm.hidden = !emailEnabled || isRegister;
      if (registerForm) registerForm.hidden = !emailEnabled || !isRegister;
      setFormStatus(loginStatus, "");
      setFormStatus(regStatus, "");

      if (focusInput && emailEnabled) {
        const target = isRegister ? regName : loginEmail;
        if (target) target.focus();
      }
    }

    function bindInvalidFocus(form) {
      if (!form) return;
      let focusScheduled = false;
      form.addEventListener(
        "invalid",
        (event) => {
          event.preventDefault();
          if (!focusScheduled) {
            focusScheduled = true;
            const firstInvalid = form.querySelector(":invalid");
            if (firstInvalid && typeof firstInvalid.focus === "function") {
              firstInvalid.focus();
            }
            window.setTimeout(() => {
              focusScheduled = false;
            }, 0);
          }
        },
        true
      );
    }

    bindInvalidFocus(loginForm);
    bindInvalidFocus(registerForm);

    // Restore remembered email if user previously opted in
    try {
      const rememberedEmail = window.localStorage.getItem(REMEMBER_EMAIL_KEY);
      if (rememberedEmail && loginEmail && !loginEmail.value) {
        loginEmail.value = rememberedEmail;
      }
    } catch (_) {
      // Ignore storage access errors
    }

    // Mode toggle pill button
    modeToggle?.addEventListener("click", () => {
      const nextMode = modeToggle.dataset.aerieTargetMode || (currentMode === "login" ? "register" : "login");
      setMode(nextMode, { focusInput: true });
    });

    // Terms consent change clears hint
    termsConsent?.addEventListener("change", () => {
      if (termsConsent.checked) {
        if (termsHint) termsHint.hidden = true;
        rememberAcceptedTerms(termsConsent.dataset.termsVersion || "");
      }
    });

    // OAuth provider clicks
    oauthList?.querySelectorAll("[data-oauth-provider]").forEach((button) => {
      button.addEventListener("click", () => {
        if (button.hidden) return;
        if (button.disabled) {
          setFormStatus(loginStatus, "目前環境尚未設定第三方 OAuth 金鑰，請使用下方電子郵件登入或於正式站使用 Google 登入。", "error");
          return;
        }
        if (!requireTermsChecked()) return;
        const provider = button.dataset.oauthProvider;
        const version = termsConsent?.dataset.termsVersion || "";
        const url = `/auth/oauth/${encodeURIComponent(provider)}/start?terms=${encodeURIComponent(version)}`;
        window.location.href = url;
      });
    });

    // Load enabled auth providers cleanly (keep Google visible so card is never blank)
    async function loadProviders() {
      let providers;
      try {
        providers = await fetchApiJson("/auth/providers");
      } catch (_) {
        // Offline / static preview fallback: keep Google and Email interactive
        return;
      }
      if (!Array.isArray(providers)) return;

      const byName = new Map(providers.map((item) => [item.provider, item]));
      const emailProvider = byName.get("email");
      emailEnabled = emailProvider ? Boolean(emailProvider.enabled) : true;
      let visibleOAuthCount = 0;

      oauthList?.querySelectorAll("[data-oauth-provider]").forEach((button) => {
        const providerKey = button.dataset.oauthProvider;
        const info = byName.get(providerKey);
        const enabled = Boolean(info && info.enabled);
        const keepGoogle = providerKey === "google";
        button.hidden = !enabled && !keepGoogle;
        button.disabled = !enabled;
        if (!enabled && keepGoogle) {
          button.title = "設定平台 Google OAuth 金鑰後啟用";
        } else {
          button.removeAttribute("title");
        }
        if (!button.hidden) visibleOAuthCount += 1;
      });

      if (oauthList) oauthList.hidden = visibleOAuthCount === 0;

      if (authDivider) authDivider.hidden = !emailEnabled || visibleOAuthCount === 0;
      if (modeToggle && switchPrompt) {
        modeToggle.hidden = !emailEnabled;
        switchPrompt.hidden = !emailEnabled;
      }
      setMode(currentMode);
    }

    // Check existing session quietly
    async function checkExistingSession() {
      if (!sessionBanner) return;
      try {
        const profile = await fetchApiJson("/auth/session");
        if (!profile) return;
        if (sessionText) {
          const name = profile.display_name || profile.email || "UniWay 使用者";
          sessionText.textContent = `目前已登入為 ${name}。`;
        }
        if (sessionContinue) sessionContinue.href = nextUrl;
        sessionBanner.hidden = false;
      } catch (_) {
        // Ignore silent session check errors
      }
    }

    sessionLogout?.addEventListener("click", async () => {
      sessionLogout.disabled = true;
      try {
        await fetchApiJson("/auth/logout", { method: "POST" });
      } catch (_) {
        // Proceed with clearing banner even if session was already expired
      } finally {
        sessionLogout.disabled = false;
        if (sessionBanner) sessionBanner.hidden = true;
      }
    });

    // Login form submission -> POST /auth/login
    loginForm?.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (!loginForm.checkValidity()) return;

      const formData = new FormData(loginForm);
      const email = String(formData.get("email") || "").trim();
      const password = String(formData.get("password") || "");

      if (loginSubmit) loginSubmit.disabled = true;
      setFormStatus(loginStatus, "正在驗證登入…");

      try {
        await fetchApiJson("/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email, password }),
        });

        try {
          if (rememberCheck?.checked) {
            window.localStorage.setItem(REMEMBER_EMAIL_KEY, email);
          } else {
            window.localStorage.removeItem(REMEMBER_EMAIL_KEY);
          }
        } catch (_) {
          // Optional local preference
        }

        if (termsConsent?.checked) {
          rememberAcceptedTerms(termsConsent.dataset.termsVersion || "");
        }
        setFormStatus(loginStatus, "登入成功，正在前往 UniWay…", "success");
        window.location.assign(nextUrl);
      } catch (error) {
        setFormStatus(loginStatus, error?.message || "登入失敗，請檢查電子郵件與密碼。", "error");
        if (loginSubmit) loginSubmit.disabled = false;
      }
    });

    // Email change invalidates any earlier verification token
    regEmail?.addEventListener("input", () => {
      const normalized = regEmail.value.trim().toLowerCase();
      if (verifiedEmailAddress && normalized !== verifiedEmailAddress) {
        resetVerification(true);
      }
    });

    // Step 1: Request 6-digit email verification code
    sendCodeBtn?.addEventListener("click", async () => {
      if (!regEmail) return;
      if (!regEmail.checkValidity()) {
        regEmail.dispatchEvent(new Event("invalid", { cancelable: true }));
        regEmail.focus();
        return;
      }

      const email = regEmail.value.trim().toLowerCase();
      resetVerification(false);
      sendCodeBtn.disabled = true;
      sendCodeBtn.setAttribute("aria-busy", "true");
      setVerifyStatus("正在寄送驗證碼…");

      try {
        const result = await fetchApiJson("/auth/email-verification/request", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email }),
        });
        verifiedEmailAddress = email;
        if (otpRow) otpRow.hidden = false;
        const message = result?.development_code
          ? `本機開發驗證碼：${result.development_code}`
          : `驗證碼已寄至 ${result?.email_hint || email}（15 分鐘內有效）`;
        setVerifyStatus(message);
        otpInput?.focus();
      } catch (error) {
        setVerifyStatus(error?.message || "驗證碼寄送失敗，請稍後再試。", "error");
      } finally {
        sendCodeBtn.disabled = false;
        sendCodeBtn.removeAttribute("aria-busy");
      }
    });

    // Step 2: Confirm 6-digit verification code
    confirmCodeBtn?.addEventListener("click", async () => {
      if (!regEmail || !otpInput) return;
      const email = regEmail.value.trim().toLowerCase();
      const code = otpInput.value.trim();

      if (!verifiedEmailAddress || email !== verifiedEmailAddress) {
        resetVerification(false);
        setVerifyStatus("電子郵件已變更，請重新寄送驗證碼。", "error");
        return;
      }
      if (!/^\d{6}$/.test(code)) {
        setVerifyStatus("請輸入 6 位數字驗證碼。", "error");
        otpInput.focus();
        return;
      }

      confirmCodeBtn.disabled = true;
      confirmCodeBtn.setAttribute("aria-busy", "true");
      setVerifyStatus("正在確認驗證碼…");

      try {
        const result = await fetchApiJson("/auth/email-verification/confirm", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email, code }),
        });
        emailVerificationToken = result?.verification_token || "";
        if (verifyTokenInput) verifyTokenInput.value = emailVerificationToken;
        if (otpRow) otpRow.hidden = true;
        setVerifyStatus("✓ 電子郵件已完成驗證", "success");
        setFormStatus(regStatus, "");
      } catch (error) {
        setVerifyStatus(error?.message || "驗證碼不正確或已過期。", "error");
      } finally {
        confirmCodeBtn.disabled = false;
        confirmCodeBtn.removeAttribute("aria-busy");
      }
    });

    // Register form submission -> POST /auth/register
    registerForm?.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (!registerForm.checkValidity()) return;
      if (!requireTermsChecked()) return;

      const email = String(regEmail?.value || "").trim().toLowerCase();
      if (!emailVerificationToken || email !== verifiedEmailAddress) {
        setFormStatus(regStatus, "請先點擊「寄送驗證碼」並完成 6 位數信箱驗證。", "error");
        (otpRow && !otpRow.hidden ? otpInput : sendCodeBtn)?.focus();
        return;
      }

      const formData = new FormData(registerForm);
      const payload = {
        display_name: String(formData.get("display_name") || "").trim(),
        email,
        password: String(formData.get("password") || ""),
        email_verification_token: emailVerificationToken,
        accept_terms: true,
      };

      if (regSubmit) regSubmit.disabled = true;
      setFormStatus(regStatus, "正在建立帳號…");

      try {
        await fetchApiJson("/auth/register", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        rememberAcceptedTerms(termsConsent?.dataset.termsVersion || "");
        setFormStatus(regStatus, "帳號已建立，正在前往 UniWay…", "success");
        window.location.assign(nextUrl);
      } catch (error) {
        setFormStatus(regStatus, error?.message || "無法建立帳號，請檢查填寫資料。", "error");
        if (regSubmit) regSubmit.disabled = false;
      }
    });

    // Initialize state from URL params/hash
    const wantsRegister = params.get("mode") === "register" || window.location.hash === "#register";
    const remindTerms = params.get("terms") === "required" || window.location.hash === "#auth=terms";
    syncTermsFromStorage(remindTerms);
    setMode(wantsRegister ? "register" : "login");
    void loadProviders();
    void checkExistingSession();
  }

  /* ------------------------------------------------------------------------
     4. Bootstrap (Works in BOTH login.html and index.html #auth-dialog)
     ------------------------------------------------------------------------ */

  function mountAuthDialogIfPresent() {
    const authDialog = document.querySelector("#auth-dialog.aerie-auth-dialog");
    if (!authDialog) return false;
    initAerieValidation(authDialog);
    return true;
  }

  function mountAll() {
    bindSharedControls();

    const loginPage = document.body?.classList.contains("aerie-login-page") ? document.body : null;
    if (loginPage) initAerieValidation(loginPage);

    if (!mountAuthDialogIfPresent() && document.body && typeof MutationObserver === "function") {
      const hydrationObserver = new MutationObserver(() => {
        if (mountAuthDialogIfPresent()) {
          hydrationObserver.disconnect();
        }
      });
      hydrationObserver.observe(document.body, { childList: true, subtree: true });
    }

    initStandaloneLoginPage();
  }

  window.UniWayAerieLogin = {
    mountAll,
    initAerieValidation,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", mountAll, { once: true });
  } else {
    mountAll();
  }
})();
