// popup.js
// Reads the cached result for the active tab (written by background.js) and
// renders it. Also wires up the "report false positive/negative" button,
// which posts to /report -- your human-in-the-loop feedback loop.

const API_BASE_URL = "http://localhost:8000";

function renderResult(result) {
  const content = document.getElementById("content");
  if (!result) {
    content.innerHTML = `<div class="loading">No data for this page yet.</div>`;
    return;
  }
  if (result.verdict === "error") {
    content.innerHTML = `
      <span class="verdict-badge verdict-error">Could not check</span>
      <div class="url-text">${escapeHtml(result.url || "")}</div>
      <div class="confidence">The detection API may be offline.</div>
    `;
    return;
  }

  const isPhishing = result.verdict === "phishing";
  const badgeClass = isPhishing ? "verdict-phishing" : "verdict-legit";
  const badgeText = isPhishing ? "Likely phishing" : "Looks safe";
  const confidencePct = Math.round((result.confidence || 0) * 100);

  const reasonsHtml = (result.top_reasons || [])
    .map((r) => `<li>${escapeHtml(r.feature)} (${r.contribution > 0 ? "+" : ""}${r.contribution})</li>`)
    .join("");

  document.getElementById("content").innerHTML = `
    <span class="verdict-badge ${badgeClass}">${badgeText}</span>
    <div class="url-text">${escapeHtml(result.url)}</div>
    <div class="confidence">Confidence phishing: ${confidencePct}%</div>
    <ul class="reasons">${reasonsHtml}</ul>
    <button class="report-btn" id="reportBtn">
      Report as ${isPhishing ? "false positive" : "false negative"}
    </button>
  `;

  document.getElementById("reportBtn").addEventListener("click", () => {
    submitReport(result.url, isPhishing ? "false_positive" : "false_negative");
  });
}

async function submitReport(url, reportedAs) {
  try {
    await fetch(`${API_BASE_URL}/report`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, reported_as: reportedAs }),
    });
    document.getElementById("content").insertAdjacentHTML(
      "beforeend",
      `<div class="confidence" style="margin-top:8px;">Thanks, report submitted.</div>`
    );
  } catch (err) {
    console.warn("Report failed", err);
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
  renderResult(data[key]);
});
