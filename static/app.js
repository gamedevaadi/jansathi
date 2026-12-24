const state = {
  languages: [],
  schemes: [],
  lifeEvents: [],
  history: [],
  isSending: false,
  mode: "schemes",
  autoSpeak: false,
  quizStep: 1,
  user: null,
  savedDocs: JSON.parse(localStorage.getItem("jansahayak_docs") || "[]"),
  extractedFields: JSON.parse(localStorage.getItem("jansahayak_fields") || "{}"),
  trackedApps: JSON.parse(localStorage.getItem("jansathi_tracker") || "[]"),
};

const els = {
  statusPill: document.getElementById("ai-status-pill"),
  statusText: document.getElementById("ai-status-text"),
  languageSelect: document.getElementById("language-select"),
  autoSpeakBtn: document.getElementById("auto-speak-btn"),
  lifeEventsStrip: document.getElementById("life-events-strip"),
  chatMessages: document.getElementById("chat-messages"),
  followupBar: document.getElementById("followup-bar"),
  chatForm: document.getElementById("chat-form"),
  chatInput: document.getElementById("chat-input"),
  sendBtn: document.getElementById("send-btn"),
  voiceBtn: document.getElementById("voice-btn"),
  modeHint: document.getElementById("mode-hint"),
  openCatalogBtn: document.getElementById("open-catalog-btn"),
  catalogDialog: document.getElementById("catalog-dialog"),
  catalogTitle: document.getElementById("catalog-title"),
  catalogSearch: document.getElementById("catalog-search"),
  catalogCategory: document.getElementById("catalog-category"),
  catalogLifeEvent: document.getElementById("catalog-life-event"),
  semanticToggle: document.getElementById("semantic-toggle"),
  catalogSearchBtn: document.getElementById("catalog-search-btn"),
  catalogSearchMeta: document.getElementById("catalog-search-meta"),
  catalogList: document.getElementById("catalog-list"),
  openQuizBtn: document.getElementById("open-quiz-btn"),
  quizDialog: document.getElementById("quiz-dialog"),
  quizForm: document.getElementById("quiz-form"),
  quizPrevBtn: document.getElementById("quiz-prev-btn"),
  quizNextBtn: document.getElementById("quiz-next-btn"),
  quizSubmitBtn: document.getElementById("quiz-submit-btn"),
  quizResults: document.getElementById("quiz-results"),
  openOcrBtn: document.getElementById("open-ocr-btn"),
  sidebarOcrBtn: document.getElementById("sidebar-ocr-btn"),
  ocrDialog: document.getElementById("ocr-dialog"),
  ocrForm: document.getElementById("ocr-form"),
  ocrFile: document.getElementById("ocr-file"),
  ocrText: document.getElementById("ocr-text"),
  ocrSubmitBtn: document.getElementById("ocr-submit-btn"),
  ocrResult: document.getElementById("ocr-result"),
  formAssistScheme: document.getElementById("form-assist-scheme"),
  formAssistBtn: document.getElementById("form-assist-btn"),
  formAssistResult: document.getElementById("form-assist-result"),
  savedDocsList: document.getElementById("saved-docs-list"),
  docCountBadge: document.getElementById("doc-count-badge"),
  openTrackerBtn: document.getElementById("open-tracker-btn"),
  trackerCountBadge: document.getElementById("tracker-count-badge"),
  trackerDialog: document.getElementById("tracker-dialog"),
  trackerAddForm: document.getElementById("tracker-add-form"),
  trackerSchemeSelect: document.getElementById("tracker-scheme-select"),
  trackerStatusSelect: document.getElementById("tracker-status-select"),
  trackerRefInput: document.getElementById("tracker-ref-input"),
  trackerDeadlineInput: document.getElementById("tracker-deadline-input"),
  trackerNoteInput: document.getElementById("tracker-note-input"),
  trackerList: document.getElementById("tracker-list"),
  schemeDialog: document.getElementById("scheme-dialog"),
  detailCategory: document.getElementById("detail-category"),
  detailTitle: document.getElementById("detail-title"),
  detailMinistry: document.getElementById("detail-ministry"),
  detailBody: document.getElementById("detail-body"),
  clearProfileBtn: document.getElementById("clear-profile-btn"),
  authLoginLink: document.getElementById("auth-login-link"),
  authSignupLink: document.getElementById("auth-signup-link"),
  userChip: document.getElementById("user-chip"),
  userAvatar: document.getElementById("user-avatar"),
  userName: document.getElementById("user-name"),
  logoutBtn: document.getElementById("logout-btn"),
  appToast: document.getElementById("app-toast"),
};

let toastTimer = null;

function showToast(message) {
  if (!els.appToast) return;
  els.appToast.textContent = message;
  els.appToast.hidden = false;
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => {
    els.appToast.hidden = true;
  }, 3400);
}

function renderAuthUI(user) {
  state.user = user || null;
  const loggedIn = Boolean(state.user);

  els.authLoginLink.hidden = loggedIn;
  els.authSignupLink.hidden = loggedIn;
  els.userChip.hidden = !loggedIn;
  els.logoutBtn.hidden = !loggedIn;

  if (loggedIn) {
    const name = String(state.user.name || "Citizen").trim() || "Citizen";
    els.userAvatar.textContent = name.charAt(0).toUpperCase() || "U";
    els.userName.textContent = name;
    els.userChip.title = `Signed in as ${name}`;
    els.userChip.setAttribute("aria-label", `Signed in as ${name}`);
    els.logoutBtn.setAttribute("aria-label", `Sign out of ${name}'s account`);
  }
}

async function loadAuthState() {
  try {
    const resp = await fetch("/api/auth/me");
    if (!resp.ok) {
      renderAuthUI(null);
      return;
    }
    const data = await resp.json();
    renderAuthUI(data.user || null);
  } catch {
    renderAuthUI(null);
  }
}

function getProfile() {
  const ageVal = document.getElementById("profile-age").value.trim();
  const occVal = document.getElementById("profile-occupation").value.trim();
  const incVal = document.getElementById("profile-income").value.trim();
  const genVal = document.getElementById("profile-gender").value.trim();
  const locVal = document.getElementById("profile-location").value.trim();

  const profile = {};
  if (ageVal) profile.age = Number(ageVal);
  if (occVal) profile.occupation = occVal;
  if (incVal) profile.annual_income_inr = Number(incVal);
  if (genVal) profile.gender = genVal;
  if (locVal) profile.location_type = locVal;
  return Object.keys(profile).length ? profile : null;
}

function applyExtractedFieldsToProfile(fields) {
  if (!fields) return;
  if (fields.age && !document.getElementById("profile-age").value) {
    document.getElementById("profile-age").value = fields.age;
  }
  if (fields.annual_income_inr && !document.getElementById("profile-income").value) {
    document.getElementById("profile-income").value = fields.annual_income_inr;
  }
  if (fields.gender && !document.getElementById("profile-gender").value) {
    document.getElementById("profile-gender").value = fields.gender.toLowerCase();
  }
  if (fields.location_type && !document.getElementById("profile-location").value) {
    document.getElementById("profile-location").value = fields.location_type.toLowerCase();
  }
  if (fields.occupation && !document.getElementById("profile-occupation").value) {
    const occSelect = document.getElementById("profile-occupation");
    const match = [...occSelect.options].find((o) =>
      fields.occupation.toLowerCase().includes(o.value) && o.value
    );
    if (match) occSelect.value = match.value;
  }
}

function escapeHtml(str) {
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function categoryKey(category) {
  const c = String(category || "").toLowerCase();
  if (c.includes("agri")) return "agriculture";
  if (c.includes("health")) return "health";
  if (c.includes("hous")) return "housing";
  if (c.includes("women") || c.includes("child")) return "women";
  if (c.includes("msme") || c.includes("business")) return "business";
  if (c.includes("skill") || c.includes("employ")) return "skills";
  if (c.includes("educat") || c.includes("scholar")) return "education";
  if (c.includes("pension") || c.includes("social")) return "pension";
  return "general";
}

function renderSimpleMarkdown(text) {
  const escaped = escapeHtml(text);
  const lines = escaped.split(/\r?\n/);
  let html = "";
  let listType = null;
  let paragraph = [];

  const flushParagraph = () => {
    if (paragraph.length) {
      html += `<p>${paragraph.map(formatInline).join("<br>")}</p>`;
      paragraph = [];
    }
  };
  const closeList = () => {
    if (listType) {
      html += `</${listType}>`;
      listType = null;
    }
  };
  const openList = (type) => {
    if (listType !== type) {
      closeList();
      html += `<${type}>`;
      listType = type;
    }
  };

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) {
      flushParagraph();
      closeList();
      continue;
    }

    const headingMatch = line.match(/^(#{1,6})\s+(.*)$/);
    if (headingMatch) {
      flushParagraph();
      closeList();
      const level = headingMatch[1].length <= 2 ? 3 : 4;
      html += `<h${level}>${formatInline(headingMatch[2])}</h${level}>`;
      continue;
    }

    if (/^(-{3,}|\*{3,}|_{3,})$/.test(line)) {
      flushParagraph();
      closeList();
      html += "<hr>";
      continue;
    }

    const bulletMatch = line.match(/^[-*•]\s+(.*)$/);
    if (bulletMatch) {
      flushParagraph();
      openList("ul");
      html += `<li>${formatInline(bulletMatch[1])}</li>`;
      continue;
    }

    const numberedMatch = line.match(/^\d+[.)]\s+(.*)$/);
    if (numberedMatch) {
      flushParagraph();
      openList("ol");
      html += `<li>${formatInline(numberedMatch[1])}</li>`;
      continue;
    }

    closeList();
    paragraph.push(line);
  }

  flushParagraph();
  closeList();
  return html || `<p>${escaped}</p>`;
}

function formatInline(text) {
  return text
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/\*([^*\n]+)\*/g, "<em>$1</em>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
    .replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener noreferrer">$2</a>');
}

function speakText(text, langCode) {
  if (!("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const clean = text.replace(/[*_`#\[\]]/g, " ").replace(/https?:\/\/\S+/g, "");
  const utter = new SpeechSynthesisUtterance(clean);
  const langObj = state.languages.find((l) => l.code === langCode) ||
    state.languages.find((l) => l.code === els.languageSelect.value);
  utter.lang = langObj?.speech_code || "en-IN";
  window.speechSynthesis.speak(utter);
}

function appendMessage(role, content, options = {}) {
  const wrapper = document.createElement("div");
  wrapper.className = `msg ${role}${options.isError ? " error" : ""}${options.isLoading ? " loading" : ""}`;

  const bubble = document.createElement("div");
  bubble.className = "msg-bubble";
  bubble.innerHTML = role === "user" ? `<p>${escapeHtml(content)}</p>` : renderSimpleMarkdown(content);
  wrapper.appendChild(bubble);

  if (role === "assistant" && !options.isError && !options.isLoading && "speechSynthesis" in window) {
    const tools = document.createElement("div");
    tools.className = "msg-tools";
    const speakBtn = document.createElement("button");
    speakBtn.type = "button";
    speakBtn.className = "btn btn-ghost btn-sm";
    speakBtn.textContent = "🔊 Listen";
    speakBtn.addEventListener("click", () => speakText(content, options.language));
    tools.appendChild(speakBtn);
    wrapper.appendChild(tools);
  }

  if (options.schemes && options.schemes.length > 0) {
    const grid = document.createElement("div");
    grid.className = "scheme-cards";
    for (const scheme of options.schemes) {
      const card = document.createElement("article");
      card.className = "scheme-card";
      const cat = categoryKey(scheme.category);
      card.dataset.cat = cat;
      card.innerHTML = `
        <span class="badge" data-cat="${cat}">${escapeHtml(scheme.category)}</span>
        <h3>${escapeHtml(scheme.short_name || scheme.name)}</h3>
        <p>${escapeHtml(scheme.summary)}</p>
        <div class="scheme-card-actions">
          <button type="button" class="btn btn-primary btn-sm open-companion-btn">Open Companion</button>
          <button type="button" class="btn btn-secondary btn-sm track-quick-btn">+ Track</button>
        </div>
      `;
      card.querySelector(".open-companion-btn").addEventListener("click", () => openSchemeDetail(scheme));
      card.querySelector(".track-quick-btn").addEventListener("click", () => trackSchemeQuick(scheme));
      grid.appendChild(card);
    }
    wrapper.appendChild(grid);
  }

  els.chatMessages.appendChild(wrapper);
  els.chatMessages.scrollTop = els.chatMessages.scrollHeight;
  return wrapper;
}

function renderFollowUps(questions) {
  els.followupBar.innerHTML = "";
  if (!questions || !questions.length) {
    els.followupBar.hidden = true;
    return;
  }
  for (const q of questions) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "followup-btn";
    btn.textContent = q;
    btn.addEventListener("click", () => {
      els.chatInput.value = q;
      sendChat();
    });
    els.followupBar.appendChild(btn);
  }
  els.followupBar.hidden = false;
}

async function sendChat() {
  const message = els.chatInput.value.trim();
  if (!message || state.isSending) return;

  state.isSending = true;
  els.sendBtn.disabled = true;
  els.chatInput.value = "";
  renderFollowUps([]);

  appendMessage("user", message);
  const loadingEl = appendMessage("assistant", "Thinking…", { isLoading: true });

  try {
    const resp = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message,
        language: els.languageSelect.value,
        mode: state.mode,
        history: state.history,
        profile: getProfile(),
      }),
    });

    const data = await resp.json();
    loadingEl.remove();

    if (!resp.ok) {
      appendMessage("assistant", data.detail || "Unable to reach AI service.", { isError: true });
      return;
    }

    state.history.push({ role: "user", content: message });
    state.history.push({ role: "assistant", content: data.reply });

    appendMessage("assistant", data.reply, {
      schemes: data.recommended_schemes,
      language: data.language,
    });
    renderFollowUps(data.follow_up_questions);

    if (state.autoSpeak) {
      speakText(data.reply, data.language);
    }
  } catch {
    loadingEl.remove();
    appendMessage("assistant", "Network error while contacting the server.", { isError: true });
  } finally {
    state.isSending = false;
    els.sendBtn.disabled = false;
    els.chatInput.focus();
  }
}

function docIsReady(docName) {
  const lower = docName.toLowerCase();
  return state.savedDocs.some((d) => lower.includes(d.toLowerCase()) || d.toLowerCase().includes(lower));
}

async function openSchemeDetail(scheme, initialTab = "overview") {
  els.detailCategory.textContent = scheme.category;
  els.detailCategory.dataset.cat = categoryKey(scheme.category);
  els.detailTitle.textContent = scheme.name;
  els.detailMinistry.textContent = scheme.ministry;

  const docsHtml = scheme.documents_required
    .map((d) => `<li>${docIsReady(d) ? "✅" : "⬜"} ${escapeHtml(d)}</li>`)
    .join("");
  const formFieldsHtml = (scheme.form_fields_needed || [])
    .map((f) => `<li>${escapeHtml(f)}</li>`)
    .join("");
  const statusSteps = (scheme.status_check?.steps || [])
    .map((s) => `<li>${escapeHtml(s)}</li>`)
    .join("");

  els.detailBody.innerHTML = `
    <div class="tab-bar" role="tablist">
      <button type="button" class="tab-btn active" data-tab="overview">Overview &amp; Benefits</button>
      <button type="button" class="tab-btn" data-tab="eligibility">Eligibility Explainer</button>
      <button type="button" class="tab-btn" data-tab="companion">Application Companion</button>
    </div>

    <div class="tab-panel" data-panel="overview">
      <div class="detail-section">
        <h3>Overview</h3>
        <p>${escapeHtml(scheme.summary)}</p>
      </div>
      <div class="detail-section">
        <h3>Key Benefits</h3>
        <ul>${scheme.benefits.map((b) => `<li>${escapeHtml(b)}</li>`).join("")}</ul>
      </div>
      <div class="detail-section" style="display:flex; gap:0.65rem; flex-wrap:wrap; margin-top:0.75rem;">
        <button type="button" id="detail-track-btn" class="btn btn-primary btn-sm">+ Track in Benefit Tracker</button>
        <a href="${escapeHtml(scheme.official_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-sm">Official Portal ↗</a>
      </div>
    </div>

    <div class="tab-panel" data-panel="eligibility" hidden>
      <div class="detail-section">
        <h3>Published Eligibility Rules</h3>
        <p>${escapeHtml(scheme.eligibility.criteria_text)}</p>
      </div>
      <button type="button" id="check-elig-btn" class="btn btn-primary btn-sm" style="margin-top:0.5rem;">
        Run Condition-by-Condition Explainer
      </button>
      <div id="elig-result" style="margin-top:0.75rem;"></div>
    </div>

    <div class="tab-panel" data-panel="companion" hidden>
      <div class="detail-section">
        <h3>1. Document Readiness (${state.savedDocs.length} scanned in vault)</h3>
        <ul>${docsHtml}</ul>
      </div>
      <div class="detail-section">
        <h3>2. Information You Must Enter on Portal</h3>
        <ul>${formFieldsHtml || "<li>Aadhaar &amp; bank details</li>"}</ul>
      </div>
      <div class="detail-section">
        <h3>3. Application Deadline</h3>
        <p>${escapeHtml(scheme.deadlines || "Open year-round")}</p>
      </div>
      <div class="detail-section">
        <h3>4. Step-by-Step Application</h3>
        <ol>${scheme.application_process.map((step) => `<li>${escapeHtml(step)}</li>`).join("")}</ol>
      </div>
      <div class="detail-section">
        <h3>5. How to Check Application Status</h3>
        <ol>${statusSteps}</ol>
        ${scheme.status_check?.url ? `<p style="margin-top:0.35rem;"><a href="${escapeHtml(scheme.status_check.url)}" target="_blank" rel="noopener noreferrer">Open Status Check Portal ↗</a></p>` : ""}
      </div>
      <div class="detail-section">
        <h3>6. What If Application Is Rejected?</h3>
        <div class="elig-box warn">${escapeHtml(scheme.if_rejected || "Check portal grievance section.")}</div>
      </div>
      <div class="detail-section" style="display:flex; gap:0.65rem; flex-wrap:wrap; margin-top:0.6rem;">
        <button type="button" id="detail-form-assist-btn" class="btn btn-primary btn-sm">AI Form Guide &amp; Scanner</button>
        <button type="button" id="companion-track-btn" class="btn btn-secondary btn-sm">+ Track Application</button>
      </div>
    </div>
  `;

  const switchTab = (tabName) => {
    els.detailBody.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabName));
    els.detailBody.querySelectorAll(".tab-panel").forEach((p) => {
      p.hidden = p.dataset.panel !== tabName;
    });
  };
  els.detailBody.querySelectorAll(".tab-btn").forEach((b) => {
    b.addEventListener("click", () => switchTab(b.dataset.tab));
  });
  switchTab(initialTab);

  const runEligCheck = async () => {
    const resultBox = els.detailBody.querySelector("#elig-result");
    resultBox.innerHTML = `<div class="elig-box">Analyzing each condition against your profile…</div>`;
    try {
      const resp = await fetch("/api/eligibility", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scheme_id: scheme.id,
          profile: getProfile() || {},
          language: els.languageSelect.value,
        }),
      });
      const data = await resp.json();
      const cls = data.likely_eligible ? "ok" : "warn";
      const heading = data.likely_eligible ? "Likely Eligible (Subject to Verification)" : "Criteria Not Met";
      const iconFor = (st) => (st === "met" ? "✅" : st === "not_met" ? "❌" : "🔍");
      const condHtml = (data.conditions || [])
        .map(
          (c) => `<div class="condition-row"><span>${iconFor(c.status)}</span><div><strong>${escapeHtml(c.condition)}</strong><div>${escapeHtml(c.detail)}</div></div></div>`
        )
        .join("");

      resultBox.innerHTML = `
        <div class="elig-box ${cls}">
          <strong>${heading}</strong>
          <div class="condition-list">${condHtml}</div>
          ${data.ai_explanation ? `<div style="margin-top:0.65rem;">${renderSimpleMarkdown(data.ai_explanation)}</div>` : ""}
        </div>
      `;
    } catch {
      resultBox.innerHTML = `<div class="elig-box warn">Could not complete eligibility check.</div>`;
    }
  };

  els.detailBody.querySelector("#check-elig-btn").addEventListener("click", runEligCheck);
  els.detailBody.querySelector("#detail-track-btn").addEventListener("click", () => trackSchemeQuick(scheme));
  els.detailBody.querySelector("#companion-track-btn").addEventListener("click", () => trackSchemeQuick(scheme));
  els.detailBody.querySelector("#detail-form-assist-btn").addEventListener("click", () => {
    els.schemeDialog.close();
    els.formAssistScheme.value = scheme.id;
    els.ocrDialog.showModal();
    runFormAssist(scheme.id);
  });

  els.schemeDialog.showModal();
}

async function runCatalogSearch() {
  const q = els.catalogSearch.value.trim();
  const cat = els.catalogCategory.value;
  const ev = els.catalogLifeEvent.value;
  const semantic = els.semanticToggle.checked;

  const params = new URLSearchParams();
  if (cat && cat !== "all") params.set("category", cat);
  if (ev) params.set("life_event", ev);
  if (q) params.set("q", q);
  if (semantic && q) params.set("semantic", "true");

  els.catalogSearchMeta.textContent = "Searching…";
  const resp = await fetch(`/api/schemes?${params.toString()}`);
  const data = await resp.json();

  els.catalogSearchMeta.textContent = `Showing ${data.total} scheme(s) · Mode: ${data.search_mode}`;
  renderCatalogList(data.schemes);
}

function renderCatalogList(schemes) {
  els.catalogList.innerHTML = "";
  if (!schemes.length) {
    els.catalogList.innerHTML = `<p class="panel-hint">No matching schemes found. Try describing your goal in simple words.</p>`;
    return;
  }

  for (const scheme of schemes) {
    const card = document.createElement("article");
    card.className = "scheme-card";
    const cat = categoryKey(scheme.category);
    card.dataset.cat = cat;
    card.innerHTML = `
      <div style="display:flex; justify-content:space-between; gap:0.5rem; align-items:center;">
        <span class="badge" data-cat="${cat}">${escapeHtml(scheme.category)}</span>
        <span class="panel-hint" style="margin:0;">${escapeHtml(scheme.ministry)}</span>
      </div>
      <h3>${escapeHtml(scheme.name)}</h3>
      <p>${escapeHtml(scheme.summary)}</p>
      <div class="scheme-card-actions">
        <button type="button" class="btn btn-primary btn-sm open-detail-btn">Open Companion</button>
        <button type="button" class="btn btn-secondary btn-sm track-btn">+ Track</button>
      </div>
    `;
    card.querySelector(".open-detail-btn").addEventListener("click", () => {
      els.catalogDialog.close();
      openSchemeDetail(scheme);
    });
    card.querySelector(".track-btn").addEventListener("click", () => trackSchemeQuick(scheme));
    els.catalogList.appendChild(card);
  }
}

function renderLifeEvents() {
  els.lifeEventsStrip.innerHTML = "";
  for (const ev of state.lifeEvents) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "life-event-card";
    card.dataset.event = ev.id;
    card.innerHTML = `
      <span class="le-icon">${ev.icon}</span>
      <span class="le-title">${escapeHtml(ev.title)}</span>
      <span class="le-count">${ev.scheme_count} scheme(s)</span>
    `;
    card.title = ev.description;
    card.addEventListener("click", () => {
      els.catalogLifeEvent.value = ev.id;
      els.catalogCategory.value = "all";
      els.catalogSearch.value = "";
      els.catalogDialog.showModal();
      runCatalogSearch();
    });
    els.lifeEventsStrip.appendChild(card);
  }
}

function saveTracker() {
  localStorage.setItem("jansathi_tracker", JSON.stringify(state.trackedApps));
  renderTracker();
}

function trackSchemeQuick(scheme) {
  const existing = state.trackedApps.find((t) => t.scheme_id === scheme.id);
  if (!existing) {
    state.trackedApps.unshift({
      id: `${scheme.id}-${Date.now()}`,
      scheme_id: scheme.id,
      scheme_name: scheme.short_name || scheme.name,
      status: "Planning",
      ref_id: "",
      deadline: "",
      note: scheme.deadlines || "Review required documents and apply on official portal.",
    });
    saveTracker();
  }
  els.trackerSchemeSelect.value = scheme.id;
  els.trackerDialog.showModal();
}

function renderTracker() {
  els.trackerCountBadge.textContent = String(state.trackedApps.length);
  els.trackerList.innerHTML = "";
  if (!state.trackedApps.length) {
    els.trackerList.innerHTML = `<p class="panel-hint">No applications tracked yet. Add a scheme above or click "+ Track" on any scheme card.</p>`;
    return;
  }

  const statuses = ["Planning", "Documents Ready", "Submitted", "Under Review", "Approved", "Rejected / Appeal"];
  state.trackedApps.forEach((item, idx) => {
    const card = document.createElement("article");
    card.className = "scheme-card";
    const trackedScheme = state.schemes.find((sc) => sc.id === item.scheme_id);
    card.dataset.cat = trackedScheme ? categoryKey(trackedScheme.category) : "general";
    card.innerHTML = `
      <div style="display:flex; justify-content:space-between; align-items:center; gap:0.5rem;">
        <strong>${escapeHtml(item.scheme_name)}</strong>
        <button type="button" class="btn btn-ghost btn-sm remove-track-btn" aria-label="Remove">✕</button>
      </div>
      <div class="form-row" style="align-items:center;">
        <select class="track-status-edit">
          ${statuses.map((st) => `<option value="${st}" ${st === item.status ? "selected" : ""}>${st}</option>`).join("")}
        </select>
        <span class="panel-hint" style="margin:0;">
          ${item.deadline ? `Deadline: ${escapeHtml(item.deadline)}` : "No deadline set"}
          ${item.ref_id ? ` · Ref: ${escapeHtml(item.ref_id)}` : ""}
        </span>
      </div>
      ${item.note ? `<p>Follow-up: ${escapeHtml(item.note)}</p>` : ""}
      <div class="scheme-card-actions">
        <button type="button" class="btn btn-secondary btn-sm view-companion-btn">Open Application Companion</button>
      </div>
    `;
    card.querySelector(".track-status-edit").addEventListener("change", (e) => {
      state.trackedApps[idx].status = e.target.value;
      saveTracker();
    });
    card.querySelector(".remove-track-btn").addEventListener("click", () => {
      state.trackedApps.splice(idx, 1);
      saveTracker();
    });
    card.querySelector(".view-companion-btn").addEventListener("click", () => {
      const s = state.schemes.find((sc) => sc.id === item.scheme_id);
      if (s) {
        els.trackerDialog.close();
        openSchemeDetail(s, "companion");
      }
    });
    els.trackerList.appendChild(card);
  });
}

function setQuizStep(step) {
  state.quizStep = step;
  els.quizForm.querySelectorAll(".quiz-step").forEach((el) => {
    el.hidden = Number(el.dataset.step) !== step;
  });
  els.quizPrevBtn.hidden = step === 1;
  els.quizNextBtn.hidden = step === 3;
  els.quizSubmitBtn.hidden = step !== 3;
}

function renderSavedDocs() {
  els.docCountBadge.textContent = String(state.savedDocs.length);
  if (!state.savedDocs.length) {
    els.savedDocsList.innerHTML = `<span class="panel-hint">No documents scanned yet.</span>`;
    return;
  }
  els.savedDocsList.innerHTML = "";
  state.savedDocs.forEach((docName, idx) => {
    const pill = document.createElement("span");
    pill.className = "doc-pill";
    pill.innerHTML = `${escapeHtml(docName)} <button type="button" aria-label="Remove">×</button>`;
    pill.querySelector("button").addEventListener("click", () => {
      state.savedDocs.splice(idx, 1);
      localStorage.setItem("jansahayak_docs", JSON.stringify(state.savedDocs));
      renderSavedDocs();
    });
    els.savedDocsList.appendChild(pill);
  });
}

async function runFormAssist(schemeId) {
  els.formAssistResult.innerHTML = `<div class="elig-box">Preparing document checklist &amp; form guide…</div>`;
  try {
    const resp = await fetch("/api/form-assist", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        scheme_id: schemeId,
        profile: getProfile(),
        extracted_fields: state.extractedFields,
        available_documents: state.savedDocs,
        language: els.languageSelect.value,
      }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      els.formAssistResult.innerHTML = `<div class="elig-box warn">${escapeHtml(data.detail || "Error")}</div>`;
      return;
    }
    const checklistHtml = data.document_checklist
      .map((item) => `<li>${item.ready ? "✅" : "⬜"} ${escapeHtml(item.document)}</li>`)
      .join("");
    const prefilledEntries = Object.entries(data.prefilled_summary || {});
    const prefilledHtml = prefilledEntries.length
      ? `<p><strong>Prefilled Info:</strong> ${prefilledEntries.map(([k, v]) => `${escapeHtml(k)}: ${escapeHtml(v)}`).join(" · ")}</p>`
      : "";

    els.formAssistResult.innerHTML = `
      <div class="elig-box ok">
        <strong>Document Readiness for ${escapeHtml(data.scheme_name)}</strong>
        <ul>${checklistHtml}</ul>
        ${prefilledHtml}
        ${data.form_guide ? `<div>${renderSimpleMarkdown(data.form_guide)}</div>` : ""}
      </div>
    `;
  } catch {
    els.formAssistResult.innerHTML = `<div class="elig-box warn">Network error generating form guide.</div>`;
  }
}

function setupVoiceInput() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) return;

  els.voiceBtn.hidden = false;
  let recognition = null;

  els.voiceBtn.addEventListener("click", () => {
    if (recognition) {
      recognition.stop();
      return;
    }
    recognition = new SpeechRecognition();
    const selected = state.languages.find((l) => l.code === els.languageSelect.value);
    recognition.lang = selected?.speech_code || "en-IN";
    recognition.interimResults = false;

    els.voiceBtn.textContent = "Listening…";
    recognition.onresult = (event) => {
      const transcript = event.results[0][0].transcript;
      els.chatInput.value = els.chatInput.value ? `${els.chatInput.value} ${transcript}` : transcript;
    };
    recognition.onend = () => {
      els.voiceBtn.textContent = "🎤 Speak";
      recognition = null;
    };
    recognition.onerror = () => {
      els.voiceBtn.textContent = "🎤 Speak";
      recognition = null;
    };
    recognition.start();
  });
}

async function init() {
  const [healthResp, langResp, schemesResp, lifeResp] = await Promise.all([
    fetch("/api/health"),
    fetch("/api/languages"),
    fetch("/api/schemes"),
    fetch("/api/life-events"),
  ]);

  const health = await healthResp.json();
  if (health.ai_configured) {
    els.statusPill.classList.add("ready");
    els.statusText.textContent = `AI Ready (${health.active_provider})`;
  } else {
    els.statusPill.classList.add("missing");
    els.statusText.textContent = "Add API key in ai/.env";
  }

  const langData = await langResp.json();
  state.languages = langData.languages;
  els.languageSelect.innerHTML = state.languages
    .map((l) => `<option value="${l.code}">${l.native_name}${l.code !== "auto" && l.native_name !== l.name ? ` (${l.name})` : ""}</option>`)
    .join("");

  const schemeData = await schemesResp.json();
  state.schemes = schemeData.schemes;
  for (const cat of schemeData.categories) {
    const opt = document.createElement("option");
    opt.value = cat;
    opt.textContent = cat;
    els.catalogCategory.appendChild(opt);
  }

  const lifeData = await lifeResp.json();
  state.lifeEvents = lifeData.life_events || [];
  for (const ev of state.lifeEvents) {
    const opt = document.createElement("option");
    opt.value = ev.id;
    opt.textContent = `${ev.icon} ${ev.title}`;
    els.catalogLifeEvent.appendChild(opt);
  }
  renderLifeEvents();

  const schemeOptions = state.schemes
    .map((s) => `<option value="${s.id}">${escapeHtml(s.short_name)} — ${escapeHtml(s.category)}</option>`)
    .join("");
  els.formAssistScheme.innerHTML = schemeOptions;
  els.trackerSchemeSelect.innerHTML = schemeOptions;

  renderCatalogList(state.schemes);
  renderSavedDocs();
  renderTracker();
  setupVoiceInput();
}

// Mode toggle (Schemes vs Universal Gemini AI)
document.querySelectorAll(".mode-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".mode-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.mode = btn.dataset.mode;
    els.modeHint.textContent =
      state.mode === "universal"
        ? "Universal Gemini AI: ask anything, translate notices, or draft letters"
        : "Discovery, eligibility breakdown, documents & application steps";
  });
});

els.autoSpeakBtn.addEventListener("click", () => {
  state.autoSpeak = !state.autoSpeak;
  els.autoSpeakBtn.setAttribute("aria-pressed", String(state.autoSpeak));
  els.autoSpeakBtn.textContent = state.autoSpeak ? "🔊 Voice On" : "🔇 Voice Off";
  if (!state.autoSpeak && "speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
});

els.chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  sendChat();
});

els.chatInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendChat();
  }
});

document.querySelectorAll(".prompt-chip").forEach((btn) => {
  btn.addEventListener("click", () => {
    els.languageSelect.value = btn.dataset.lang || "auto";
    if (btn.dataset.mode) {
      const targetBtn = document.querySelector(`.mode-btn[data-mode="${btn.dataset.mode}"]`);
      targetBtn?.click();
    }
    els.chatInput.value = btn.dataset.prompt;
    sendChat();
  });
});

// Semantic Search Dialog
els.openCatalogBtn.addEventListener("click", () => {
  els.catalogDialog.showModal();
});
els.catalogSearchBtn.addEventListener("click", runCatalogSearch);
els.catalogCategory.addEventListener("change", runCatalogSearch);
els.catalogLifeEvent.addEventListener("change", runCatalogSearch);
els.catalogSearch.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    runCatalogSearch();
  }
});

// Eligibility Quiz Dialog
els.openQuizBtn.addEventListener("click", () => {
  setQuizStep(1);
  els.quizForm.hidden = false;
  els.quizResults.hidden = true;
  els.quizDialog.showModal();
});
els.quizNextBtn.addEventListener("click", () => setQuizStep(Math.min(3, state.quizStep + 1)));
els.quizPrevBtn.addEventListener("click", () => setQuizStep(Math.max(1, state.quizStep - 1)));

els.quizForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const profile = {
    age: document.getElementById("quiz-age").value ? Number(document.getElementById("quiz-age").value) : null,
    gender: document.getElementById("quiz-gender").value || null,
    location_type: document.getElementById("quiz-location").value || null,
    occupation: document.getElementById("quiz-occupation").value || null,
    annual_income_inr: document.getElementById("quiz-income").value ? Number(document.getElementById("quiz-income").value) : null,
    special_categories: [...els.quizForm.querySelectorAll('input[name="quiz-special"]:checked')].map((c) => c.value),
  };
  const goals = [...els.quizForm.querySelectorAll('input[name="quiz-goal"]:checked')].map((c) => c.value);

  if (profile.age !== null) document.getElementById("profile-age").value = profile.age;
  if (profile.gender) document.getElementById("profile-gender").value = profile.gender;
  if (profile.location_type) document.getElementById("profile-location").value = profile.location_type;
  if (profile.occupation) document.getElementById("profile-occupation").value = profile.occupation;
  if (profile.annual_income_inr !== null) document.getElementById("profile-income").value = profile.annual_income_inr;

  els.quizSubmitBtn.disabled = true;
  try {
    const resp = await fetch("/api/quiz", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ profile, goals, language: els.languageSelect.value }),
    });
    const data = await resp.json();
    els.quizForm.hidden = true;
    els.quizResults.hidden = false;

    const matchesHtml = data.matches.length
      ? data.matches
          .map(
            (m) => `
          <article class="scheme-card" data-cat="${categoryKey(m.scheme.category)}">
            <div style="display:flex; justify-content:space-between; align-items:center;">
              <span class="badge" data-cat="${categoryKey(m.scheme.category)}">${escapeHtml(m.scheme.category)}</span>
              <strong>${m.match_score}% Match</strong>
            </div>
            <div class="score-bar"><div class="score-fill" style="width:${m.match_score}%"></div></div>
            <h3>${escapeHtml(m.scheme.name)}</h3>
            <p>${escapeHtml(m.scheme.summary)}</p>
            <ul>${m.reasons.map((r) => `<li>${escapeHtml(r)}</li>`).join("")}</ul>
            <div class="scheme-card-actions">
              <button type="button" class="btn btn-primary btn-sm quiz-detail-btn" data-id="${escapeHtml(m.scheme.id)}">Open Companion</button>
            </div>
          </article>`
          )
          .join("")
      : `<p class="panel-hint">No exact matches found. Try adjusting your criteria.</p>`;

    els.quizResults.innerHTML = `
      ${data.ai_summary ? `<div class="elig-box ok">${renderSimpleMarkdown(data.ai_summary)}</div>` : ""}
      <div class="catalog-list" style="padding:0;">${matchesHtml}</div>
      <button type="button" id="quiz-retake-btn" class="btn btn-secondary">Retake Quiz</button>
    `;

    els.quizResults.querySelectorAll(".quiz-detail-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const s = state.schemes.find((item) => item.id === btn.dataset.id);
        if (s) {
          els.quizDialog.close();
          openSchemeDetail(s, "companion");
        }
      });
    });
    els.quizResults.querySelector("#quiz-retake-btn").addEventListener("click", () => {
      setQuizStep(1);
      els.quizForm.hidden = false;
      els.quizResults.hidden = true;
    });
  } finally {
    els.quizSubmitBtn.disabled = false;
  }
});

// OCR & Form Assist Dialog
[els.openOcrBtn, els.sidebarOcrBtn].forEach((btn) => {
  btn.addEventListener("click", () => els.ocrDialog.showModal());
});

els.ocrForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData();
  fd.append("language", els.languageSelect.value);
  fd.append("raw_text", els.ocrText.value);
  if (els.ocrFile.files[0]) {
    fd.append("file", els.ocrFile.files[0]);
  }

  els.ocrSubmitBtn.disabled = true;
  els.ocrResult.hidden = false;
  els.ocrResult.innerHTML = `<div class="elig-box">Scanning document with AI OCR…</div>`;

  try {
    const resp = await fetch("/api/documents/analyze", { method: "POST", body: fd });
    const data = await resp.json();
    if (!resp.ok) {
      els.ocrResult.innerHTML = `<div class="elig-box warn">${escapeHtml(data.detail || "OCR failed.")}</div>`;
      return;
    }

    const fieldsHtml = Object.entries(data.extracted_fields || {})
      .map(([k, v]) => `<li><strong>${escapeHtml(k)}:</strong> ${escapeHtml(v)}</li>`)
      .join("");
    const tipsHtml = (data.verification_tips || []).map((t) => `<li>${escapeHtml(t)}</li>`).join("");

    els.ocrResult.innerHTML = `
      <div class="elig-box ok">
        <strong>Detected: ${escapeHtml(data.document_type)}</strong>
        <div>${renderSimpleMarkdown(data.summary)}</div>
        ${fieldsHtml ? `<ul>${fieldsHtml}</ul>` : ""}
        ${tipsHtml ? `<p><strong>Tips:</strong></p><ul>${tipsHtml}</ul>` : ""}
        <button type="button" id="save-doc-btn" class="btn btn-primary btn-sm" style="margin-top:0.5rem;">
          Save to Document Readiness &amp; Autofill Profile
        </button>
      </div>
    `;

    els.ocrResult.querySelector("#save-doc-btn").addEventListener("click", () => {
      if (!state.savedDocs.includes(data.document_type)) {
        state.savedDocs.push(data.document_type);
        localStorage.setItem("jansahayak_docs", JSON.stringify(state.savedDocs));
        renderSavedDocs();
      }
      state.extractedFields = { ...state.extractedFields, ...(data.extracted_fields || {}) };
      localStorage.setItem("jansahayak_fields", JSON.stringify(state.extractedFields));
      applyExtractedFieldsToProfile(data.extracted_fields);
      els.ocrResult.querySelector("#save-doc-btn").textContent = "✓ Saved & Autofilled";
    });
  } catch {
    els.ocrResult.innerHTML = `<div class="elig-box warn">Network error analyzing document.</div>`;
  } finally {
    els.ocrSubmitBtn.disabled = false;
  }
});

els.formAssistBtn.addEventListener("click", () => {
  runFormAssist(els.formAssistScheme.value);
});

// Benefit Tracker Dialog
els.openTrackerBtn.addEventListener("click", () => {
  renderTracker();
  els.trackerDialog.showModal();
});

els.trackerAddForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const schemeId = els.trackerSchemeSelect.value;
  const s = state.schemes.find((item) => item.id === schemeId);
  if (!s) return;

  state.trackedApps.unshift({
    id: `${schemeId}-${Date.now()}`,
    scheme_id: schemeId,
    scheme_name: s.short_name || s.name,
    status: els.trackerStatusSelect.value,
    ref_id: els.trackerRefInput.value.trim(),
    deadline: els.trackerDeadlineInput.value,
    note: els.trackerNoteInput.value.trim() || s.deadlines || "",
  });
  els.trackerRefInput.value = "";
  els.trackerDeadlineInput.value = "";
  els.trackerNoteInput.value = "";
  saveTracker();
});

document.querySelectorAll("[data-close-dialog]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.getElementById(btn.dataset.closeDialog).close();
  });
});

els.clearProfileBtn.addEventListener("click", () => {
  document.getElementById("profile-form").reset();
});

els.logoutBtn.addEventListener("click", async () => {
  els.logoutBtn.disabled = true;
  try {
    const resp = await fetch("/api/auth/logout", { method: "POST" });
    if (!resp.ok) throw new Error("Logout failed");
    renderAuthUI(null);
    showToast("You have been signed out.");
  } catch {
    showToast("Could not sign out right now. Please try again.");
  } finally {
    els.logoutBtn.disabled = false;
  }
});

loadAuthState();
init();
