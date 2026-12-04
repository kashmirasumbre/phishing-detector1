import { useState, useEffect, useCallback } from "react";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "https://4vlf3std78.execute-api.us-east-2.amazonaws.com/Prod";
const POLL_INTERVAL_MS = 8000;

export function useDetectionApi() {
  const [stats, setStats] = useState(null);
  const [recent, setRecent] = useState([]);
  const [status, setStatus] = useState("connecting"); // connecting | live | offline
  const [lastUpdated, setLastUpdated] = useState(null);

  const fetchData = useCallback(async () => {
    try {
      const [statsRes, recentRes] = await Promise.all([
        fetch(`${API_BASE}/stats`).then((r) => {
          if (!r.ok) throw new Error(`stats ${r.status}`);
          return r.json();
        }),
        fetch(`${API_BASE}/recent`).then((r) => {
          if (!r.ok) throw new Error(`recent ${r.status}`);
          return r.json();
        }),
      ]);
      setStats(statsRes);
      setRecent(Array.isArray(recentRes) ? recentRes : []);
      setStatus("live");
      setLastUpdated(new Date());
    } catch (err) {
      console.warn("Dashboard: API fetch failed", err);
      setStatus("offline");
    }
  }, []);

  useEffect(() => {
    fetchData();
    const id = setInterval(fetchData, POLL_INTERVAL_MS);
    return () => clearInterval(id);
  }, [fetchData]);

  return { stats, recent, status, lastUpdated, refresh: fetchData, apiBase: API_BASE };
}
