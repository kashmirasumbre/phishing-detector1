import React, { useState } from "react";
import { Search, ShieldAlert, ShieldCheck, Loader2 } from "lucide-react";

export default function ExplainUrl({ apiBase }) {
  const [url, setUrl] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  async function handleCheck(e) {
    e.preventDefault();
    if (!url.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${apiBase}/check-url`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: url.trim() }),
      });
      if (!res.ok) throw new Error(`API returned ${res.status}`);
      const data = await res.json();
      setResult(data);
    } catch (err) {
      setError("Could not reach the detection API.");
      setResult(null);
    } finally {
      setLoading(false);
    }
  }

  const isPhishing = result?.verdict === "phishing";
  const maxAbs = result ? Math.max(...result.top_reasons.map((r) => Math.abs(r.contribution)), 0.0001) : 1;

  return (
    <div className="bg-ink-900 border border-ink-700 rounded-xl p-4">
      <p className="text-[11px] uppercase tracking-widest text-slate-500 font-mono mb-3">Live explanation {"\u2014"} check any URL</p>

      <form onSubmit={handleCheck} className="flex gap-2 mb-4">
        <input
          type="text"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="https://bit.ly/x7Ka2"
          className="flex-1 bg-ink-950 border border-ink-700 rounded-lg px-3 py-2 text-[13px] font-mono text-slate-200 placeholder-slate-600 focus:outline-none focus:border-accent"
        />
        <button
          type="submit"
          disabled={loading}
          className="flex items-center gap-1.5 bg-accent/15 text-accent border border-accent/30 rounded-lg px-3 py-2 text-[12px] font-semibold hover:bg-accent/25 transition-colors disabled:opacity-50"
        >
          {loading ? <Loader2 size={14} className="animate-spin" /> : <Search size={14} />}
          Check
        </button>
      </form>

      {error && <p className="text-[12px] text-danger mb-2">{error}</p>}

      {result && !error && (
        <div className="flex flex-col gap-3">
          <div className="flex items-center gap-2">
            {isPhishing ? <ShieldAlert size={16} className="text-danger" /> : <ShieldCheck size={16} className="text-safe" />}
            <span className={`text-[12px] font-mono font-bold uppercase ${isPhishing ? "text-danger" : "text-safe"}`}>
              {result.verdict}
            </span>
            <span className="text-[12px] text-slate-500 font-mono">
              {Math.round(result.confidence * 100)}% confidence
            </span>
          </div>

          <div className="flex flex-col gap-2">
            {result.top_reasons.map((r) => {
              const pct = (Math.abs(r.contribution) / maxAbs) * 100;
              const pushesPhishing = r.contribution > 0;
              return (
                <div key={r.feature}>
                  <div className="flex justify-between text-[11px] mb-1">
                    <span className="text-slate-300">{r.feature.replace(/_/g, " ")}</span>
                    <span className={`font-mono ${pushesPhishing ? "text-danger" : "text-safe"}`}>
                      {pushesPhishing ? "+" : ""}{r.contribution}
                    </span>
                  </div>
                  <div className="h-1.5 bg-ink-800 rounded-full overflow-hidden">
                    <div
                      className={`h-full rounded-full ${pushesPhishing ? "bg-danger" : "bg-safe"}`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
          <p className="text-[10px] text-slate-600 font-mono">
            live local explanation, computed by the API for this exact URL
          </p>
        </div>
      )}

      {!result && !error && (
        <p className="text-[12px] text-slate-500 text-center py-4">
          Enter a URL to see the model's real, per-request reasoning.
        </p>
      )}
    </div>
  );
}
