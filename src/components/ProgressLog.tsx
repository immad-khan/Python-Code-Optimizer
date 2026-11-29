import { useEffect, useRef } from "react";
import type { LogEntry } from "../engine/types";

const STAGE_STYLE: Record<string, { dot: string; pill: string; label: string }> = {
  start: { dot: "bg-slate-400", pill: "bg-slate-100 text-slate-600", label: "INIT" },
  parse: { dot: "bg-indigo-500", pill: "bg-indigo-50 text-indigo-700", label: "PARSE" },
  static: { dot: "bg-violet-500", pill: "bg-violet-50 text-violet-700", label: "STATIC" },
  run: { dot: "bg-amber-500", pill: "bg-amber-50 text-amber-700", label: "RUN" },
  bench: { dot: "bg-sky-500", pill: "bg-sky-50 text-sky-700", label: "BENCH" },
  optimize: { dot: "bg-emerald-500", pill: "bg-emerald-50 text-emerald-700", label: "REWRITE" },
  ai: { dot: "bg-purple-600", pill: "bg-purple-100 text-purple-700", label: "CEGIS" },
  done: { dot: "bg-emerald-500", pill: "bg-emerald-100 text-emerald-800", label: "VERIFIED" },
  error: { dot: "bg-rose-500", pill: "bg-rose-50 text-rose-700", label: "ERR" },
};

export function ProgressLog({ log, running }: { log: LogEntry[]; running: boolean }) {
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "nearest" });
  }, [log.length]);

  return (
    <div className="veriflow-card flex h-52 flex-col overflow-hidden rounded-2xl">
      <div className="flex items-center justify-between border-b border-slate-100 bg-slate-50/70 px-4 py-2.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
        <span className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-violet-500" />
          Live Verification &amp; Rewrite Trace
        </span>
        <span className="flex items-center gap-2 rounded-full bg-violet-50 px-2.5 py-0.5 font-mono text-[10.5px] font-medium text-violet-700">
          {running && <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-violet-600" />}
          {log.length} events
        </span>
      </div>
      <div className="flex-1 overflow-auto p-2.5 font-mono text-[12px] leading-5">
        {log.length === 0 && (
          <div className="px-3 py-8 text-center font-sans text-xs text-slate-400">
            Pipeline diagnostics stream here live as VeriFlow parses, benchmarks, rewrites, and verifies your Python module.
          </div>
        )}
        {log.map((e) => {
          const s = STAGE_STYLE[e.stage] ?? STAGE_STYLE.start;
          return (
            <div key={e.id} className="flex items-start gap-2.5 rounded-lg px-2 py-1 hover:bg-slate-50">
              <span className="w-12 shrink-0 text-right text-[11px] text-slate-400">{(e.at / 1000).toFixed(2)}s</span>
              <span className={`mt-2 h-1.5 w-1.5 shrink-0 rounded-full ${s.dot}`} />
              <span className={`mt-0.5 w-16 shrink-0 rounded px-1.5 py-0.2 text-center text-[9.5px] font-semibold tracking-wider ${s.pill}`}>
                {s.label}
              </span>
              <span className={`flex-1 ${e.stage === "error" ? "text-rose-600" : "text-slate-700"}`}>{e.message}</span>
            </div>
          );
        })}
        <div ref={endRef} />
      </div>
    </div>
  );
}
