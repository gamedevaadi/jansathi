(() => {
  "use strict";

  const loginForm = document.getElementById("login-form");
  const signupForm = document.getElementById("signup-form");
  const alertBox = document.getElementById("auth-alert");
  const authEyebrow = document.getElementById("auth-eyebrow");
  const authTitle = document.getElementById("auth-title");
  const authSubtitle = document.getElementById("auth-subtitle");
  const tabs = [...document.querySelectorAll('[role="tab"][data-auth-mode]')];
  const tablist = document.querySelector(".auth-tabs");

  const loginEmail = document.getElementById("login-email");
  const loginPassword = document.getElementById("login-password");
  const signupName = document.getElementById("signup-name");
  const signupEmail = document.getElementById("signup-email");
  const signupPassword = document.getElementById("signup-password");
  const signupConfirm = document.getElementById("signup-confirm");

  let mode = "login";

  function safeNextUrl() {
    const raw = new URLSearchParams(window.location.search).get("next");
    if (!raw || !raw.startsWith("/") || raw.startsWith("//") || raw.includes("\\")) {
      return "/";
    }
    if (/^\/(login|signup)(?:[/?#]|$)/.test(raw)) {
      return "/";
    }
    return raw;
  }

  const nextUrl = safeNextUrl();

  function hideAlert() {
    alertBox.hidden = true;
    alertBox.textContent = "";
    alertBox.classList.remove("is-success");
  }

  function showAlert(message, kind = "error") {
    alertBox.textContent = message;
    alertBox.classList.toggle("is-success", kind === "success");
    alertBox.hidden = false;
  }

  function describeError(data, fallback) {
    const detail = data && data.detail;
    if (typeof detail === "string" && detail.trim()) {
      return detail.trim();
    }
    if (Array.isArray(detail)) {
      const messages = detail
        .map((item) => {
          if (!item) return "";
          let msg = typeof item.msg === "string" ? item.msg : "Please check this field.";
          msg = msg.replace(/^Value error,\s*/i, "");
          if (Array.isArray(item.loc) && item.loc.includes("email") && /valid email/i.test(msg)) {
            return "Please enter a valid email address.";
          }
          if (/at least 8 characters/i.test(msg)) {
            return "Password must be at least 8 characters.";
          }
          return msg;
        })
        .filter(Boolean);
      if (messages.length) return messages[0];
    }
    return fallback;
  }

  async function requestJson(url, options) {
    let resp;
    try {
      resp = await fetch(url, { credentials: "same-origin", ...options });
    } catch {
      return { ok: false, status: 0, data: null, networkError: true };
    }
    let data = null;
    try {
      data = await resp.json();
    } catch {
      data = null;
    }
    return { ok: resp.ok, status: resp.status, data, networkError: false };
  }

  function setBusy(form, busy, busyLabel) {
    const submit = form.querySelector('button[type="submit"]');
    const label = submit.querySelector(".auth-submit-label");
    if (busy) {
      if (!submit.dataset.idleLabel) {
        submit.dataset.idleLabel = label.textContent;
      }
      label.textContent = busyLabel;
      submit.disabled = true;
    } else {
      label.textContent = submit.dataset.idleLabel || label.textContent;
      submit.disabled = false;
    }
  }

  function syncUrl() {
    const url = new URL(window.location.href);
    url.pathname = mode === "signup" ? "/signup" : "/login";
    url.searchParams.delete("mode");
    window.history.replaceState(null, "", url.pathname + url.search + url.hash);
  }

  function setMode(nextMode, options = {}) {
    mode = nextMode === "signup" ? "signup" : "login";
    const isSignup = mode === "signup";

    loginForm.hidden = isSignup;
    signupForm.hidden = !isSignup;

    tabs.forEach((tab) => {
      const active = tab.dataset.authMode === mode;
      tab.classList.toggle("is-active", active);
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
    });

    if (isSignup) {
      authEyebrow.textContent = "Join janSaathi";
      authTitle.textContent = "Create your account";
      authSubtitle.textContent = "It takes less than a minute — just your name, email and a password.";
      document.title = "Create account — janSaathi AI";
    } else {
      authEyebrow.textContent = "Account access";
      authTitle.textContent = "Welcome back";
      authSubtitle.textContent = "Log in to continue with your janSaathi account.";
      document.title = "Log in — janSaathi AI";
    }

    hideAlert();
    if (options.updateUrl !== false) {
      syncUrl();
    }
    if (options.focus) {
      const target = isSignup ? signupName : loginEmail;
      window.requestAnimationFrame(() => target.focus());
    }
  }

  document.querySelectorAll("[data-auth-mode]").forEach((btn) => {
    btn.addEventListener("click", () => {
      setMode(btn.dataset.authMode, { focus: btn.getAttribute("role") !== "tab" });
      if (btn.getAttribute("role") === "tab") {
        const target = mode === "signup" ? signupName : loginEmail;
        window.requestAnimationFrame(() => target.focus());
      }
    });
  });

  if (tablist) {
    tablist.addEventListener("keydown", (event) => {
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      event.preventDefault();
      const nextMode = mode === "login" ? "signup" : "login";
      setMode(nextMode);
      const tab = document.getElementById(nextMode === "signup" ? "signup-tab" : "login-tab");
      if (tab) tab.focus();
    });
  }

  // Show / hide password controls
  document.querySelectorAll("[data-toggle-password]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const input = document.getElementById(btn.dataset.togglePassword);
      if (!input) return;
      const showing = input.type === "text";
      input.type = showing ? "password" : "text";
      btn.textContent = showing ? "Show" : "Hide";
      btn.setAttribute("aria-label", showing ? "Show password" : "Hide password");
      btn.setAttribute("aria-pressed", String(!showing));
    });
  });

  function validateConfirmPassword() {
    if (!signupConfirm.value) {
      signupConfirm.setCustomValidity("");
      return true;
    }
    const mismatch = signupConfirm.value !== signupPassword.value;
    signupConfirm.setCustomValidity(mismatch ? "Passwords do not match." : "");
    return !mismatch;
  }

  signupPassword.addEventListener("input", () => {
    renderPasswordStrength();
    if (signupConfirm.value) validateConfirmPassword();
  });
  signupConfirm.addEventListener("input", validateConfirmPassword);

  // Live password strength meter (signup only)
  const strengthBox = document.querySelector(".auth-strength");
  const strengthLabel = document.getElementById("signup-strength-label");
  const STRENGTH_TEXT = ["", "Weak password", "Fair password", "Good password", "Strong password"];

  function scorePassword(value) {
    if (!value) return 0;
    let score = 0;
    if (value.length >= 8) score += 1;
    if (value.length >= 12) score += 1;
    if (/[a-z]/.test(value) && /[A-Z]/.test(value)) score += 1;
    if (/\d/.test(value)) score += 1;
    if (/[^A-Za-z0-9]/.test(value)) score += 1;
    if (value.length < 8) return 1;
    return Math.min(4, Math.max(1, score - 1));
  }

  function renderPasswordStrength() {
    const score = scorePassword(signupPassword.value);
    if (strengthBox) strengthBox.dataset.score = String(score);
    if (strengthLabel) {
      strengthLabel.dataset.score = String(score);
      strengthLabel.textContent = STRENGTH_TEXT[score] || "";
    }
  }

  renderPasswordStrength();

  [loginForm, signupForm].forEach((form) => {
    form.addEventListener("input", () => {
      if (!alertBox.hidden) hideAlert();
    });
  });

  loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    hideAlert();

    setBusy(loginForm, true, "Logging in…");
    const result = await requestJson("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: loginEmail.value.trim(),
        password: loginPassword.value,
      }),
    });

    if (result.ok) {
      setBusy(loginForm, true, "Welcome back! Redirecting…");
      window.location.replace(nextUrl);
      return;
    }

    setBusy(loginForm, false);
    if (result.networkError) {
      showAlert("Network error. Please check your connection and try again.");
    } else if (result.status === 401) {
      showAlert(describeError(result.data, "Invalid email or password."));
      loginPassword.focus();
    } else if (result.status === 422) {
      showAlert(describeError(result.data, "Please check your email and password."));
    } else if (result.status === 503) {
      showAlert(describeError(result.data, "Account service is temporarily unavailable. Please try again shortly."));
    } else {
      showAlert(describeError(result.data, "Could not log in right now. Please try again."));
    }
  });

  signupForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    hideAlert();

    if (!validateConfirmPassword()) {
      signupForm.reportValidity();
      signupConfirm.focus();
      return;
    }

    const email = signupEmail.value.trim();
    setBusy(signupForm, true, "Creating account…");
    const result = await requestJson("/api/auth/signup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: signupName.value.trim(),
        email,
        password: signupPassword.value,
      }),
    });

    if (result.ok) {
      setBusy(signupForm, true, "Account created! Redirecting…");
      window.location.replace(nextUrl);
      return;
    }

    setBusy(signupForm, false);
    if (result.networkError) {
      showAlert("Network error. Please check your connection and try again.");
    } else if (result.status === 409) {
      const message = describeError(result.data, "An account with this email already exists.");
      setMode("login");
      loginEmail.value = email;
      loginPassword.value = "";
      showAlert(message);
      loginPassword.focus();
    } else if (result.status === 422) {
      showAlert(describeError(result.data, "Please check your details and try again."));
    } else if (result.status === 503) {
      showAlert(describeError(result.data, "Account service is temporarily unavailable. Please try again shortly."));
    } else {
      showAlert(describeError(result.data, "Could not create your account right now. Please try again."));
    }
  });

  // Initial mode from the URL (/signup or ?mode=signup)
  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  const params = new URLSearchParams(window.location.search);
  const initialMode = path === "/signup" || params.get("mode") === "signup" ? "signup" : "login";
  setMode(initialMode, { updateUrl: false });
  if (params.get("mode")) syncUrl();

  // Already signed in? Go straight to the app.
  requestJson("/api/auth/me", { method: "GET" }).then((result) => {
    if (result.ok && result.data && result.data.user) {
      window.location.replace(nextUrl);
    }
  });
})();
