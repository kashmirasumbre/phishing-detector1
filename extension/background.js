// background.js
// Service worker: on each top-level navigation, extracts the URL, checks a
// local cache first (avoids re-hitting the API for repeat visits), then
// calls the detection API. Sets the toolbar badge and stores the last
// result so popup.js can render it instantly when the user clicks the icon.

const API_BASE_URL = "http://localhost:8000"; // swap to your deployed API Gateway URL
const CACHE_TTL_MS = 30 * 60 * 1000; // 30 minutes

async function getCache() {
  const { urlCache } = await chrome.storage.local.get("urlCache");
  return urlCache || {};
}

async function setCacheEntry(url, result) {
  const cache = await getCache();
  cache[url] = { result, cachedAt: Date.now() };
  // keep cache bounded
  const entries = Object.entries(cache);
  if (entries.length > 500) {
    entries.sort((a, b) => a[1].cachedAt - b[1].cachedAt);
    for (const [oldUrl] of entries.slice(0, entries.length - 500)) {
      delete cache[oldUrl];
    }
  }
  await chrome.storage.local.set({ urlCache: cache });
}

async function getCachedResult(url) {
  const cache = await getCache();
  const entry = cache[url];
  if (entry && Date.now() - entry.cachedAt < CACHE_TTL_MS) {
    return entry.result;
  }
  return null;
}

function setBadge(tabId, verdict) {
  const config = {
    phishing: { text: "!", color: "#E24B4A" },
    legit: { text: "", color: "#639922" },
    error: { text: "?", color: "#888780" },
  };
  const c = config[verdict] || config.error;
  chrome.action.setBadgeText({ tabId, text: c.text });
  chrome.action.setBadgeBackgroundColor({ tabId, color: c.color });
}

async function checkUrl(url) {
  const response = await fetch(`${API_BASE_URL}/check-url`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url }),
  });
  if (!response.ok) {
    throw new Error(`API returned ${response.status}`);
  }
  return response.json();
}

async function handleNavigation(details) {
  // only act on top-level frame navigations (skip iframes, extensions pages)
  if (details.frameId !== 0) return;
  const url = details.url;
  if (!url.startsWith("http://") && !url.startsWith("https://")) return;

  const tabId = details.tabId;

  const cached = await getCachedResult(url);
  if (cached) {
    setBadge(tabId, cached.verdict);
    chrome.storage.local.set({ [`lastResult_${tabId}`]: cached });
    return;
  }

  try {
    const result = await checkUrl(url);
    setBadge(tabId, result.verdict);
    await setCacheEntry(url, result);
    await chrome.storage.local.set({ [`lastResult_${tabId}`]: result });
  } catch (err) {
    console.warn("Phishing detector: check failed", err);
    setBadge(tabId, "error");
    await chrome.storage.local.set({
      [`lastResult_${tabId}`]: { url, verdict: "error", error: String(err) },
    });
  }
}

chrome.webNavigation.onCommitted.addListener(handleNavigation);
