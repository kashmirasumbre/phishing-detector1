import React from "react";

const TONE_CLASSES = {
  slate: "text-slate-300",
  danger: "text-danger",
  safe: "text-safe",
  accent: "text-accent",
};

export default function MetricCard({ label, value, icon: Icon, tone = "slate" }) {
  return (
    <div className="bg-ink-900 border border-ink-700 rounded-xl p-4 flex flex-col gap-2">
      <div className="flex items-center justify-between">
        <span className="text-[11px] uppercase tracking-widest text-slate-500 font-mono">{label}</span>
        {Icon && <Icon size={15} className={TONE_CLASSES[tone]} />}
      </div>
      <span className={`text-2xl font-bold font-mono ${TONE_CLASSES[tone]}`}>{value}</span>
    </div>
  );
}
