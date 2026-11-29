import { useState } from "react";
import { CodeEditor } from "./components/CodeEditor";
import { ProgressLog } from "./components/ProgressLog";
import { Results, ResultsBoundary } from "./components/Results";
import { useOptimizer } from "./engine/useOptimizer";

export default function App() {
  const [code, setCode] = useState("");
  const [hints, setHints] = useState("");
  const [stdin, setStdin] = useState("");

  const { status, statusMessage, log, result, error, elapsed, analyze, cancel } = useOptimizer();
  const running = status === "running";
  const canRun = status === "ready" && code.trim().length > 0;

  return (
    <div className="veriflow-shell min-h-screen text-slate-900 selection:bg-violet-500/20">
      {/* Top Bar */}
      <header className="sticky top-0 z-20 border-b border-slate-200/80 bg-white/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1440px] items-center justify-between px-6 py-3">
          <div className="flex items-center gap-3">
            <div className="veriflow-btn flex h-8 w-8 items-center justify-center rounded-xl text-white">
              <svg viewBox="0 0 20 20" fill="none" className="h-4 w-4" aria-hidden>
                <path
                  d="M5 10.5L8.5 14L15.5 6.5"
                  stroke="currentColor"
                  strokeWidth="2.4"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </div>
            <div className="flex items-center gap-2.5">
              <span className="font-display text-lg font-extrabold tracking-tight text-slate-900">
                Veri<span className="text-[#7C3AED]">Flow</span>
              </span>
              <span className="rounded-full border border-violet-200 bg-violet-50 px-2.5 py-0.5 text-[11px] font-semibold text-violet-700">
                Optimizer
              </span>
            </div>
          </div>

          <div
            className={`flex items-center gap-2 rounded-full border px-3.5 py-1 text-xs font-medium ${
              status === "ready"
                ? "border-emerald-200 bg-emerald-50/90 text-emerald-700"
                : status === "error"
                ? "border-rose-200 bg-rose-50 text-rose-700"
                : "border-amber-200 bg-amber-50 text-amber-700"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                status === "ready"
                  ? "bg-emerald-500"
                  : status === "error"
                  ? "bg-rose-500"
                  : "animate-pulse bg-amber-500"
              }`}
            />
            <span>
              {running
                ? `Running… ${(elapsed / 1000).toFixed(1)}s`
                : status === "ready"
                ? "Python 3.12 (Wasm)"
                : statusMessage}
            </span>
          </div>
        </div>
      </header>

      {/* Main Two-Column Workspace */}
      <main className="mx-auto grid max-w-[1440px] gap-6 px-6 py-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        {/* Left: Input & Controls */}
        <section className="space-y-4 lg:self-start">
          <div className="veriflow-card space-y-4 rounded-2xl p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-display text-sm font-bold text-slate-900">Python Source</h2>
              <button
                onClick={() => setCode("")}
                disabled={code.length === 0}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-500 hover:border-slate-300 hover:text-slate-800 disabled:cursor-not-allowed disabled:opacity-40"
              >
                Clear
              </button>
            </div>

            <CodeEditor
              value={code}
              onChange={setCode}
              onRun={() => canRun && analyze(code, hints, stdin)}
              placeholder={"# Paste Python code here.\n# Press Ctrl/Cmd + Enter to optimize."}
              minHeight={380}
            />

            <div className="grid gap-3 sm:grid-cols-2">
              <label className="text-xs font-semibold text-slate-700">
                Test Hints <span className="font-normal text-slate-400">(optional seed calls)</span>
                <textarea
                  value={hints}
                  onChange={(e) => setHints(e.target.value)}
                  placeholder={"solve([1, 2, 3], 5)\ncount_pairs([3, 1], -2)"}
                  spellCheck={false}
                  className="mt-1.5 h-16 w-full resize-y rounded-xl border border-slate-200 bg-slate-50/70 p-2.5 font-mono text-[12px] text-slate-800 placeholder:text-slate-400 outline-none focus:border-violet-400 focus:bg-white"
                />
              </label>
              <label className="text-xs font-semibold text-slate-700">
                Program Stdin <span className="font-normal text-slate-400">(optional)</span>
                <textarea
                  value={stdin}
                  onChange={(e) => setStdin(e.target.value)}
                  placeholder={"5 6\n1 5 3 3 3"}
                  spellCheck={false}
                  className="mt-1.5 h-16 w-full resize-y rounded-xl border border-slate-200 bg-slate-50/70 p-2.5 font-mono text-[12px] text-slate-800 placeholder:text-slate-400 outline-none focus:border-violet-400 focus:bg-white"
                />
              </label>
            </div>

            {result?.stdin_hint && (
              <div className="rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2 text-xs font-medium text-amber-800">
                Note: {result.stdin_hint}
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              {running ? (
                <button
                  onClick={cancel}
                  className="rounded-full border border-rose-300 bg-rose-50 px-6 py-2 text-sm font-semibold text-rose-700 transition hover:bg-rose-100"
                >
                  Cancel
                </button>
              ) : (
                <button
                  onClick={() => analyze(code, hints, stdin)}
                  disabled={!canRun}
                  className="veriflow-btn rounded-full px-6 py-2 text-sm font-semibold text-white transition disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {status === "booting" ? "Loading runtime…" : "Optimize"}
                </button>
              )}
              <span className="text-[11px] text-slate-400">Ctrl/Cmd + Enter</span>
            </div>
          </div>

          <ProgressLog log={log} running={running} />
        </section>

        {/* Right: Results */}
        <section className="min-w-0">
          {error && (
            <div className="mb-4 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-900">
              <div className="font-semibold">Error</div>
              <pre className="mt-1.5 whitespace-pre-wrap font-mono text-xs text-rose-700">{error}</pre>
            </div>
          )}
          {result && result.ok ? (
            <ResultsBoundary resetKey={code}>
              <Results r={result} />
            </ResultsBoundary>
          ) : running ? (
            <div className="veriflow-card flex h-[420px] flex-col items-center justify-center gap-3 rounded-2xl p-8 text-center">
              <div className="h-8 w-8 animate-spin rounded-full border-2 border-violet-100 border-t-[#7C3AED]" />
              <div className="text-sm font-semibold text-slate-800">Analyzing and timing…</div>
              <div className="max-w-md font-mono text-xs text-slate-500">{log[log.length - 1]?.message}</div>
            </div>
          ) : (
            !error && (
              <div className="veriflow-card flex h-[420px] flex-col items-center justify-center rounded-2xl p-8 text-center">
                <div className="text-sm font-semibold text-slate-700">No analysis run yet</div>
                <p className="mt-1.5 max-w-md text-xs leading-relaxed text-slate-500">
                  Paste Python source on the left, then click Optimize to run neural-guided pass scheduling,
                  differential verification, and runtime timing.
                </p>
              </div>
            )
          )}
        </section>
      </main>
    </div>
  );
}
