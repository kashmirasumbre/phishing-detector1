// popup.js
// Reads the cached result for the active tab (written by background.js),
// renders the dark-UI verdict card with an animated risk gauge and
// human-readable explanations, and wires up the false-positive/negative
// report button.

const API_BASE_URL = "https://4vlf3std78.execute-api.us-east-2.amazonaws.com/Prod";

// Maps raw model feature names to a plain-language sentence. `dir` says
// whether that feature typically pushes toward phishing (up) or legit
// (down) -- used to color the reason card and pick the icon glyph.
const FEATURE_COPY = {
  num_suspicious_keywords: { text: "Uses phishing-style wording, like \u201clogin\u201d, \u201cverify\u201d, or \u201csecure\u201d", dir: "up" },
  is_shortened:            { text: "Hides its real destination behind a URL shortener", dir: "up" },
  num_hyphens:              { text: "Domain packs in multiple hyphens \u2014 a common brand-impersonation trick", dir: "up" },
  digit_letter_ratio:       { text: "Unusually high mix of digits in the domain", dir: "up" },
  domain_length:            { text: "Domain length is outside the normal range", dir: "up" },
  path_length:              { text: "Page path is long or deliberately obfuscated", dir: "up" },
  num_slashes:              { text: "Path has an unusual number of segments", dir: "up" },
  num_dots:                 { text: "Domain uses an unusual number of subdomains", dir: "up" },
  url_length:               { text: "Overall link length is unusually long", dir: "up" },
};

function humanizeReason(reason) {
  const copy = FEATURE_COPY[reason.feature];
  const dir = reason.contribution > 0 ? "up" : "down";
  if (copy) {
    return { text: copy.text, dir };
  }
  const label = reason.feature.replace(/_/g, " ");
  return { text: `Signal: ${label}`, dir };
}

function renderGauge(confidencePct, isPhishing) {
  const r = 54;
  const c = 2 * Math.PI * r;
  const offset = c - (confidencePct / 100) * c;
  const tone = isPhishing ? "danger" : "safe";
  return `
    <div class="gauge-wrap" id="gaugeWrap" data-offset="${offset}">
      <svg width="132" height="132" viewBox="0 0 132 132">
        <circle class="gauge-track" cx="66" cy="66" r="${r}"></circle>
        <circle class="gauge-fill ${tone}" cx="66" cy="66" r="${r}"
          stroke-dasharray="${c}" stroke-dashoffset="${c}" id="gaugeCircle"></circle>
      </svg>
      <div class="gauge-center">
        <div class="gauge-pct ${tone}">${confidencePct}%</div>
        <div class="gauge-label">${isPhishing ? "risk score" : "confidence"}</div>
      </div>
    </div>
  `;
}

function renderResult(result) {
  const content = document.getElementById("content");
  const dot = document.getElementById("statusDot");
  const state = document.getElementById("scanState");

  if (!result) {
    dot.className = "brand-dot";
    state.textContent = "idle";
    content.innerHTML = `<div class="empty-state">No scan yet for this page.<br>Navigate to a site to check it.</div>`;
    return;
  }

  if (result.verdict === "error") {
    dot.className = "brand-dot";
    state.textContent = "offline";
    content.innerHTML = `
      <div class="verdict-row"><span class="verdict-badge error">Could not check</span></div>
      <div class="url-text">${escapeHtml(result.url || "")}</div>
      <div class="empty-state" style="padding-top:4px;">The detection API may be offline. Try reloading the page.</div>
    `;
    return;
  }

  const isPhishing = result.verdict === "phishing";
  const confidencePct = Math.round((result.confidence || 0) * 100);
  const tone = isPhishing ? "danger" : "safe";

  dot.className = `brand-dot live-${tone}`;
  state.textContent = isPhishing ? "threat found" : "site clear";

  const reasons = (result.top_reasons || []).slice(0, 3).map(humanizeReason);
  const reasonsHtml = reasons.map(r => `
    <li class="reason-card">
      <span class="reason-icon ${r.dir}">${r.dir === "up" ? "\u25B2" : "\u25BC"}</span>
      <span class="reason-text">${escapeHtml(r.text)}</span>
    </li>
  `).join("");

  content.innerHTML = `
    ${renderGauge(confidencePct, isPhishing)}
    <div class="verdict-row">
      <span class="verdict-badge ${tone}">${isPhishing ? "Likely phishing" : "Looks safe"}</span>
    </div>
    <div class="url-text">${escapeHtml(result.url)}</div>
    ${reasons.length ? `
      <div class="section-label">Why</div>
      <ul class="reasons">${reasonsHtml}</ul>
    ` : ""}
    <button class="report-btn" id="reportBtn">
      Report as ${isPhishing ? "false positive" : "false negative"}
    </button>
    <div id="reportNote"></div>
  `;

  // animate the gauge stroke on next frame
  requestAnimationFrame(() => {
    const circle = document.getElementById("gaugeCircle");
    const wrapper = document.getElementById("gaugeWrap");
    if (circle && wrapper) {
      const offset = wrapper.getAttribute("data-offset");
      requestAnimationFrame(() => { circle.style.strokeDashoffset = offset; });
    }
  });

  document.getElementById("reportBtn").addEventListener("click", (e) => {
    submitReport(result.url, isPhishing ? "false_positive" : "false_negative", e.target);
  });
}

async function submitReport(url, reportedAs, btn) {
  btn.disabled = true;
  btn.textContent = "Sending\u2026";
  try {
    await fetch(`${API_BASE_URL}/report`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, reported_as: reportedAs }),
    });
    document.getElementById("reportNote").innerHTML =
      `<div class="confirm-note">\u2713 Report submitted \u2014 thanks</div>`;
    btn.style.display = "none";
  } catch (err) {
    console.warn("Report failed", err);
    btn.disabled = false;
    btn.textContent = "Retry report";
  }
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str;
  return div.innerHTML;
}

chrome.tabs.query({ active: true, currentWindow: true }, async (tabs) => {
  const tab = tabs[0];
  if (!tab) return;
  const key = `lastResult_${tab.id}`;
  const data = await chrome.storage.local.get(key);
  // brief delay so the loading skeleton is visible instead of a hard flash
  setTimeout(() => renderResult(data[key]), 180);
});
