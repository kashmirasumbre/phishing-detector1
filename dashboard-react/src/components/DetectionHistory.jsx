import React from "react";
import { timeAgo } from "../utils.js";

export default function DetectionHistory({ recent, status }) {
  return (
    <div className="bg-ink-900 border border-ink-700 rounded-xl p-4">
      <p className="text-[11px] uppercase tracking-widest text-slate-500 font-mono mb-3">Recently checked URLs</p>
      {recent.length === 0 ? (
        <p className="text-[12px] text-slate-500 py-6 text-center">
          {status === "offline" ? "Could not reach the API." : "No detections logged yet \u2014 checks will appear here live."}
        </p>
      ) : (
        <div className="flex flex-col">
          {recent.slice(0, 10).map((r, i) => (
            <div key={i} className="flex items-center gap-3 py-2 px-1 border-b border-ink-800 last:border-0">
              <span
                className={`text-[10px] font-mono font-bold uppercase px-2 py-0.5 rounded-full ${
                  r.verdict === "phishing" ? "bg-danger/10 text-danger" : "bg-safe/10 text-safe"
                }`}
              >
                {r.verdict}
              </span>
              <span className="text-[12px] text-slate-300 font-mono truncate flex-1">{r.url}</span>
              <span className="text-[11px] text-slate-500 font-mono">{Math.round((r.confidence || 0) * 100)}%</span>
              <span className="text-[10px] text-slate-600 font-mono w-14 text-right">{timeAgo(r.timestamp)}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
