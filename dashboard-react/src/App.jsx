import React from "react";
import { Activity, ShieldAlert, ShieldCheck, Gauge } from "lucide-react";
import { useDetectionApi } from "./useDetectionApi.js";
import Header from "./components/Header.jsx";
import MetricCard from "./components/MetricCard.jsx";
import VerdictDonut from "./components/VerdictDonut.jsx";
import FeatureImportance from "./components/FeatureImportance.jsx";
import ExplainUrl from "./components/ExplainUrl.jsx";
import DetectionHistory from "./components/DetectionHistory.jsx";

export default function App() {
  const { stats, recent, status, lastUpdated, refresh, apiBase } = useDetectionApi();

  const phishing = stats?.phishing_caught ?? 0;
  const legit = stats?.legit_passed ?? 0;
  const total = (stats?.total_checked ?? 0).toLocaleString();
  const avgConf = stats ? `${Math.round((stats.avg_confidence || 0) * 100)}%` : "\u2014";

  return (
    <div className="min-h-screen bg-ink-950 text-slate-100 p-6">
      <div className="max-w-5xl mx-auto flex flex-col gap-5">
        <Header status={status} lastUpdated={lastUpdated} onRefresh={refresh} />

        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <MetricCard label="Total checked" value={total} icon={Activity} tone="slate" />
          <MetricCard label="Phishing caught" value={phishing.toLocaleString()} icon={ShieldAlert} tone="danger" />
          <MetricCard label="Legit passed" value={legit.toLocaleString()} icon={ShieldCheck} tone="safe" />
          <MetricCard label="Avg. confidence" value={avgConf} icon={Gauge} tone="accent" />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
          <VerdictDonut phishing={phishing} legit={legit} />
          <FeatureImportance />
        </div>

        <ExplainUrl apiBase={apiBase} />

        <DetectionHistory recent={recent} status={status} />
      </div>
    </div>
  );
}
