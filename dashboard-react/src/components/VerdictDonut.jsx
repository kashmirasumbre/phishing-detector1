import React from "react";
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from "recharts";

const COLORS = ["#FF5D6C", "#34E6B0"];

export default function VerdictDonut({ phishing, legit }) {
  const data = [
    { name: "Phishing", value: phishing || 0.0001 },
    { name: "Legit", value: legit || 0.0001 },
  ];

  return (
    <div className="md:col-span-2 bg-ink-900 border border-ink-700 rounded-xl p-4">
      <p className="text-[11px] uppercase tracking-widest text-slate-500 font-mono mb-2">Verdict distribution</p>
      <div style={{ height: 190 }}>
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={data} dataKey="value" nameKey="name" innerRadius={50} outerRadius={72} paddingAngle={3}>
              {data.map((entry, i) => (
                <Cell key={entry.name} fill={COLORS[i]} stroke="#0A0E17" strokeWidth={2} />
              ))}
            </Pie>
            <Tooltip
              contentStyle={{ background: "#1A2138", border: "1px solid #262E4A", borderRadius: 8, fontSize: 12 }}
              formatter={(v, n) => [Math.round(v), n]}
            />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <div className="flex justify-center gap-4 mt-1">
        <span className="flex items-center gap-1.5 text-[11px] text-slate-400">
          <span className="w-2 h-2 rounded-sm bg-danger"></span>Phishing {phishing}
        </span>
        <span className="flex items-center gap-1.5 text-[11px] text-slate-400">
          <span className="w-2 h-2 rounded-sm bg-safe"></span>Legit {legit}
        </span>
      </div>
    </div>
  );
}
