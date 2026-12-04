import React from "react";
import { ShieldCheck, Wifi, WifiOff, RefreshCw } from "lucide-react";
import { timeAgo } from "../utils.js";

export default function Header({ status, lastUpdated, onRefresh }) {
  return (
    <div className="flex items-center justify-between">
      <div className="flex items-center gap-2.5">
        <div className="w-8 h-8 rounded-lg bg-accent/15 flex items-center justify-center">
          <ShieldCheck size={17} className="text-accent" />
        </div>
        <div>
          <h1 className="text-sm font-bold tracking-widest uppercase font-mono text-slate-100">Sentry Analytics</h1>
          <p className="text-[11px] text-slate-500 font-mono">phishing detection dashboard</p>
        </div>
      </div>

      <div className="flex items-center gap-3">
        {status === "live" && (
          <span className="flex items-center gap-1.5 text-[11px] font-mono text-safe">
            <Wifi size={13} /> live {"\u00b7"} {lastUpdated ? timeAgo(lastUpdated.toISOString()) : ""}
          </span>
        )}
        {status === "offline" && (
          <span className="flex items-center gap-1.5 text-[11px] font-mono text-danger">
            <WifiOff size={13} /> api unreachable
          </span>
        )}
        {status === "connecting" && (
          <span className="flex items-center gap-1.5 text-[11px] font-mono text-slate-500">
            <RefreshCw size={13} className="animate-spin" /> connecting
          </span>
        )}
        <button
          onClick={onRefresh}
          className="p-1.5 rounded-lg border border-ink-700 hover:border-accent hover:bg-ink-900 transition-colors"
          aria-label="Refresh dashboard data"
        >
          <RefreshCw size={13} className="text-slate-400" />
        </button>
      </div>
    </div>
  );
}
