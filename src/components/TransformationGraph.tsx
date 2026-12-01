import { useState } from "react";
import type { Change, PerFunction, PipelineResult, ReportRow } from "../engine/types";

const RULE_ALGO_LABEL: Record<string, { algo: string; phase: string }> = {
  inline_helper: { algo: "AST Helper Inlining", phase: "Algorithmic" },
  algo: { algo: "Template DP / Kadane / LIS", phase: "Algorithmic" },
  count_diff: { algo: "Frequency Map Pair Count", phase: "Algorithmic" },
  reverse_build: { algo: "Append + In-Place Reverse", phase: "Algorithmic" },
  pairs: { algo: "Hash-Map Pair Lookup", phase: "Algorithmic" },
  memo: { algo: "Frame Dict Memoization", phase: "Algorithmic" },
  dp_rolling: { algo: "O(log n) Fast Doubling / Rolling DP", phase: "Algorithmic" },
  prime: { algo: "Sieve / Isqrt Primality", phase: "Algorithmic" },
  divisor: { algo: "O(√n) Paired Divisor Scan", phase: "Algorithmic" },
  gcd: { algo: "C math.gcd() O(log n)", phase: "Algorithmic" },
  sort: { algo: "Timsort O(n log n)", phase: "Algorithmic" },
  order_dedup: { algo: "C dict.fromkeys() + Set Dedupe", phase: "Algorithmic" },
  membership: { algo: "Precomputed Set Lookup", phase: "Algorithmic" },
  shadow_set: { algo: "O(1) Shadow Set Dedupe", phase: "Algorithmic" },
  counter: { algo: "C Counter Kernel", phase: "Algorithmic" },
  nested_eq: { algo: "Hash-Set Intersection Scan", phase: "Algorithmic" },
  deque: { algo: "collections.deque O(1) Queue", phase: "Algorithmic" },
  closed_form: { algo: "Closed-Form Math Identity", phase: "Algorithmic" },
  direct_join: { algo: "C Buffer ''.join()", phase: "Algorithmic" },
  strjoin: { algo: "Generator ''.join()", phase: "Algorithmic" },
  sliding_window_loop: { algo: "Rolling Window State", phase: "Algorithmic" },
  sliding_window: { algo: "Incremental Sliding Sum", phase: "Algorithmic" },
  sliding_extrema: { algo: "Monotonic Deque Extrema", phase: "Algorithmic" },
  prefix_sum: { algo: "Prefix-Sum Array O(1) Query", phase: "Algorithmic" },
  hoist: { algo: "Loop-Invariant Hoisting", phase: "Algorithmic" },
  linear_scan: { algo: "C-Level Linear Scan", phase: "Algorithmic" },
  idioms: { algo: "Comprehension / C Builtin", phase: "Algorithmic" },
  canon_reverse: { algo: "Canonicalize Copy / Reverse", phase: "Canonicalize" },
  canon_revrange: { algo: "Reverse Range Normalization", phase: "Canonicalize" },
  canon_diagonal: { algo: "Diagonal Loop Collapse", phase: "Canonicalize" },
  loop_fusion: { algo: "Single-Pass Loop Fusion", phase: "Idiom" },
  manual_seq_eq: { algo: "Direct Sequence Equality", phase: "Idiom" },
  palindrome_general: { algo: "Slice Palindrome Check", phase: "Idiom" },
  bracket_balance: { algo: "C String Bracket Scan", phase: "Idiom" },
  char_check: { algo: "C String Alphabet Scan", phase: "Idiom" },
  dead_len: { algo: "Redundant Length Guard Removal", phase: "Idiom" },
  dead_branch: { algo: "Constant Branch Elimination", phase: "Dead-Code" },
  dead_code: { algo: "Dead Assignment Removal", phase: "Dead-Code" },
  cleanup: { algo: "AST Control-Flow Cleanup", phase: "Cleanup" },
  fast_io: { algo: "sys.stdin.readline Advice", phase: "Advisory" },
};

function resolveChangeMeta(c: Change | undefined): { algo: string; phase: string } {
  if (!c) return { algo: "", phase: "Pass" };
  const rule = c.rule ?? "";
  const title = c.title ?? "";
  if (rule === "pairs") {
    if (title.includes("3-SUM")) return { algo: "Sorted Two-Pointer 3-SUM", phase: "Algorithmic" };
    if (title.includes("Pairwise distance")) return { algo: "Sorted Adjacent Scan", phase: "Algorithmic" };
    if (title.includes("Duplicate detection")) return { algo: "Hash-Set Duplicate Check", phase: "Algorithmic" };
  }
  if (rule === "idioms") {
    if (title.includes("zip(*")) return { algo: "C zip(*m) Matrix Transpose", phase: "Algorithmic" };
    if (title.includes("accumulate")) return { algo: "C itertools.accumulate Scan", phase: "Algorithmic" };
    if (title.includes("math.prod")) return { algo: "C math.prod() Reduction", phase: "Algorithmic" };
  }
  if (rule === "closed_form") {
    if (title.includes("digit sum")) return { algo: "C ASCII Bytes Digit Sum", phase: "Algorithmic" };
    if (title.includes("pow(")) return { algo: "C Modular pow() O(log n)", phase: "Algorithmic" };
    if (title.includes("bit_count")) return { algo: "C int.bit_count() Popcount", phase: "Algorithmic" };
  }
  if (rule === "linear_scan") {
    if (title.includes("Dual linear")) return { algo: "Dual C min()/max() Scan", phase: "Algorithmic" };
    if (title.includes("key=len")) return { algo: "Single-Pass C key=len Scan", phase: "Algorithmic" };
    if (title.includes(".find(")) return { algo: "C fastsearch Substring Scan", phase: "Algorithmic" };
  }
  if (rule === "cleanup" && title.includes("Count list comprehension")) {
    return { algo: "C Generator Count sum(1 for ...)", phase: "Cleanup" };
  }
  return RULE_ALGO_LABEL[rule] ?? { algo: title || rule, phase: "Pass" };
}

function shortComplex(s: string | null | undefined): string {
  if (!s) return "—";
  const idx = s.indexOf(" when ");
  return idx > 0 ? `${s.slice(0, idx)}*` : s;
}

function fmtMs(ms: number | null | undefined): string {
  if (ms == null || !Number.isFinite(ms)) return "—";
  if (ms < 0.001) return `${(ms * 1e6).toFixed(0)} ns`;
  if (ms < 1) return `${(ms * 1000).toFixed(1)} us`;
  if (ms < 1000) return `${ms.toFixed(2)} ms`;
  return `${(ms / 1000).toFixed(2)} s`;
}

function ArrowConnector({ active }: { active: boolean }) {
  return (
    <svg
      viewBox="0 0 28 16"
      fill="none"
      className={`h-4 w-7 shrink-0 ${active ? "text-violet-500" : "text-slate-300"}`}
      aria-hidden
    >
      <line x1="0" y1="8" x2="21" y2="8" stroke="currentColor" strokeWidth="1.75" />
      <path
        d="M18 4L23.5 8L18 12"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

interface FnLaneData {
  fnName: string;
  staticBefore: string;
  staticAfter: string;
  fullStaticAfter: string;
  applied: Change[];
  nonApplied: Change[];
  perf: PerFunction | null;
  verdict: string;
}

function buildLanes(r: PipelineResult): FnLaneData[] {
  const origFns = r.original?.static?.functions ?? [];
  const optFns = r.optimized?.static?.functions ?? [];
  const reportMap = new Map<string, ReportRow>();
  for (const row of r.report ?? []) {
    reportMap.set(row.function, row);
  }
  const perfMap = new Map<string, PerFunction>();
  for (const pf of r.per_function ?? []) {
    perfMap.set(pf.name, pf);
  }

  const fnNames = Array.from(
    new Set([
      ...origFns.map((f) => f.name),
      ...(r.report ?? []).map((row) => row.function),
    ])
  );

  return fnNames.map((fnName) => {
    const origF = origFns.find((f) => f.name === fnName);
    const optF = optFns.find((f) => f.name === fnName);
    const rep = reportMap.get(fnName);
    const fnChanges = (r.changes ?? []).filter((c) => (c.function || "<module>") === fnName);
    const applied = fnChanges.filter((c) => c.status === "applied");
    const nonApplied = fnChanges.filter((c) => c.status !== "applied");
    const fullAfter = rep?.static_after ?? optF?.time ?? origF?.time ?? "—";
    return {
      fnName,
      staticBefore: rep?.static_before ?? origF?.time ?? "—",
      staticAfter: shortComplex(fullAfter),
      fullStaticAfter: fullAfter,
      applied,
      nonApplied,
      perf: perfMap.get(fnName) ?? null,
      verdict: rep?.verdict ?? (applied.length > 0 ? "verified" : "unchanged"),
    };
  });
}

function SpeedupBarChart({ lanes }: { lanes: FnLaneData[] }) {
  const measured = lanes.filter((l) => l.perf && l.perf.ratio > 0);
  if (measured.length === 0) return null;

  const maxLog = Math.max(
    1.0,
    ...measured.map((l) => Math.abs(Math.log10(Math.max(l.perf!.ratio, 0.1))))
  );
  const scaleMaxLog = Math.ceil(maxLog); // 1 -> 10x, 2 -> 100x, 3 -> 1000x
  const ticks: number[] = [1];
  for (let p = 1; p <= scaleMaxLog; p++) {
    ticks.push(Math.pow(10, p));
  }

  return (
    <div className="veriflow-card rounded-2xl p-4">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h3 className="font-display text-sm font-bold text-slate-900">
            Measured Speedup &amp; Per-Call Latency Graph
          </h3>
          <p className="text-[11px] text-slate-500">
            Logarithmic speedup scale across changed functions (interleaved A/B median runtime)
          </p>
        </div>
        <div className="flex items-center gap-3 font-mono text-[10.5px] text-slate-500">
          <span className="flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-2.5 rounded-sm bg-[#7C3AED]" />
            Verified speedup (&ge; threshold)
          </span>
          <span className="flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-2.5 rounded-sm bg-slate-300" />
            Below noise floor
          </span>
        </div>
      </div>

      {/* Log-scale axis header */}
      <div className="mb-1.5 grid grid-cols-[minmax(120px,170px)_1fr_145px] items-center gap-3 px-1 font-mono text-[10px] text-slate-400">
        <span>Function</span>
        <div className="relative h-4">
          {ticks.map((t) => {
            const pct = (Math.log10(t) / scaleMaxLog) * 100;
            return (
              <span
                key={t}
                style={{ left: `${Math.min(pct, 98)}%` }}
                className="absolute -translate-x-1/2"
              >
                {t}x
              </span>
            );
          })}
        </div>
        <span className="text-right">Before &rarr; After</span>
      </div>

      <div className="space-y-2">
        {measured.map((lane) => {
          const pf = lane.perf!;
          const ratio = pf.ratio;
          const logVal = Math.max(0, Math.log10(Math.max(ratio, 1)));
          const widthPct = Math.max(2.5, Math.min(100, (logVal / scaleMaxLog) * 100));
          const algoLabel = resolveChangeMeta(lane.applied[0]).algo;

          return (
            <div
              key={lane.fnName}
              className="grid grid-cols-[minmax(120px,170px)_1fr_145px] items-center gap-3 rounded-xl border border-slate-100 bg-slate-50/70 px-2.5 py-2"
            >
              <div className="min-w-0">
                <div className="truncate font-mono text-xs font-semibold text-slate-900">
                  {lane.fnName}
                </div>
                {algoLabel && (
                  <div className="truncate text-[10.5px] text-slate-500">{algoLabel}</div>
                )}
              </div>

              {/* SVG Bar Track */}
              <div className="relative flex items-center gap-2">
                <div className="relative h-6 flex-1 overflow-hidden rounded-lg border border-slate-200/80 bg-white">
                  {ticks.slice(1).map((t) => {
                    const pct = (Math.log10(t) / scaleMaxLog) * 100;
                    return (
                      <div
                        key={t}
                        style={{ left: `${pct}%` }}
                        className="absolute inset-y-0 border-l border-dashed border-slate-200"
                      />
                    );
                  })}
                  <div
                    style={{ width: `${widthPct}%` }}
                    className={`h-full rounded-r-md transition-all ${
                      pf.claimed
                        ? "bg-gradient-to-r from-[#7C3AED] to-[#9333EA]"
                        : "bg-slate-300"
                    }`}
                  />
                  <span
                    className={`absolute inset-y-0 left-2.5 flex items-center font-mono text-[11px] font-bold ${
                      widthPct > 24 && pf.claimed ? "text-white" : "text-slate-800"
                    }`}
                  >
                    {ratio.toFixed(2)}x
                  </span>
                </div>
              </div>

              <div className="text-right font-mono text-[10.5px] text-slate-600">
                <span className="text-rose-600">{fmtMs(pf.orig_ms)}</span>
                <span className="mx-1 text-slate-400">&rarr;</span>
                <span className="font-semibold text-emerald-700">{fmtMs(pf.opt_ms)}</span>
                <div className="text-[9.5px] text-slate-400">n={pf.n}</div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function TransformationGraph({ r }: { r: PipelineResult }) {
  const lanes = buildLanes(r);
  const [selectedKey, setSelectedKey] = useState<string | null>(null);

  if (lanes.length === 0) return null;

  let selectedChange: Change | null = null;
  if (selectedKey) {
    const [fnName, idxStr] = selectedKey.split("::");
    const lane = lanes.find((l) => l.fnName === fnName);
    const idx = Number(idxStr);
    if (lane && Number.isFinite(idx) && lane.applied[idx]) {
      selectedChange = lane.applied[idx];
    }
  }

  return (
    <div className="space-y-3">
      {/* Transformation Pipeline DAG */}
      <div className="veriflow-card rounded-2xl p-4">
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <h3 className="font-display text-sm font-bold text-slate-900">
              AST Transformation Graph
            </h3>
            <p className="text-[11px] text-slate-500">
              Visual pass pipeline per function — click any applied pass node to inspect its AST rewrite
            </p>
          </div>
          <span className="font-mono text-[10.5px] text-slate-500">
            {lanes.filter((l) => l.applied.length > 0).length}/{lanes.length} functions rewritten
          </span>
        </div>

        <div className="space-y-2.5">
          {lanes.map((lane) => {
            const changed = lane.applied.length > 0;
            const cxImproved =
              changed && lane.staticBefore !== lane.staticAfter && lane.staticAfter !== "—";

            return (
              <div
                key={lane.fnName}
                className={`rounded-xl border px-3 py-2.5 transition ${
                  changed
                    ? "border-violet-200/70 bg-violet-50/25"
                    : "border-slate-200/80 bg-slate-50/60"
                }`}
              >
                <div className="flex flex-wrap items-center gap-1.5">
                  {/* Source Function Node */}
                  <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 shadow-2xs">
                    <span className="font-mono text-xs font-bold text-slate-900">
                      {lane.fnName}()
                    </span>
                    <span className="rounded bg-rose-50 px-1.5 py-0.5 font-mono text-[10.5px] font-semibold text-rose-700 border border-rose-200/70">
                      {lane.staticBefore}
                    </span>
                  </div>

                  {/* Applied Pass Chain */}
                  {changed ? (
                    lane.applied.map((c, idx) => {
                      const key = `${lane.fnName}::${idx}`;
                      const isSel = selectedKey === key;
                      const meta = resolveChangeMeta(c);
                      return (
                        <div key={key} className="flex items-center gap-1.5">
                          <ArrowConnector active />
                          <button
                            type="button"
                            onClick={() => setSelectedKey(isSel ? null : key)}
                            className={`group rounded-lg border px-2.5 py-1.5 text-left transition ${
                              isSel
                                ? "border-[#7C3AED] bg-[#7C3AED] text-white shadow-sm"
                                : "border-violet-300/90 bg-white text-slate-900 hover:border-[#7C3AED] hover:bg-violet-50/60"
                            }`}
                          >
                            <div className="flex items-center gap-1.5">
                              <span
                                className={`rounded px-1.5 py-0.2 font-mono text-[9.5px] font-semibold uppercase ${
                                  isSel
                                    ? "bg-white/20 text-white"
                                    : "bg-violet-100 text-violet-800"
                                }`}
                              >
                                {c.rule ?? "pass"}
                              </span>
                              <span className="text-[11.5px] font-semibold">{meta.algo}</span>
                            </div>
                            <div
                              className={`mt-0.5 font-mono text-[10px] ${
                                isSel ? "text-violet-100" : "text-slate-500"
                              }`}
                            >
                              {c.neural ? `est. ${c.neural.pred_ratio.toFixed(1)}x` : meta.phase}
                              {c.ab?.ratio ? ` · A/B ${c.ab.ratio.toFixed(1)}x` : ""}
                            </div>
                          </button>
                        </div>
                      );
                    })
                  ) : (
                    <div className="flex items-center gap-1.5">
                      <ArrowConnector active={false} />
                      <div className="rounded-lg border border-dashed border-slate-300 bg-white/70 px-2.5 py-1.5 text-[11px] text-slate-500">
                        No pass applied ({lane.verdict.replace(/^unchanged\s*-\s*/, "")})
                      </div>
                    </div>
                  )}

                  {/* Terminal Output Node */}
                  <ArrowConnector active={changed} />
                  <div
                    title={lane.fullStaticAfter}
                    className={`flex items-center gap-2 rounded-lg border px-2.5 py-1.5 ${
                      changed
                        ? "border-emerald-300/90 bg-emerald-50/80 text-emerald-950"
                        : "border-slate-200 bg-white text-slate-500"
                    }`}
                  >
                    <span
                      className={`rounded px-1.5 py-0.5 font-mono text-[10.5px] font-bold ${
                        cxImproved
                          ? "bg-emerald-600 text-white"
                          : changed
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      {lane.staticAfter}
                    </span>
                    {lane.perf && lane.perf.ratio > 0 ? (
                      <span className="font-mono text-xs font-bold text-emerald-800">
                        {lane.perf.ratio.toFixed(2)}x
                      </span>
                    ) : (
                      <span className="font-mono text-[11px] font-medium">
                        {changed ? "verified" : "1.00x"}
                      </span>
                    )}
                  </div>
                </div>

                {/* Guarded / Rejected Branch Footnote */}
                {lane.nonApplied.length > 0 && (
                  <div className="mt-2 flex flex-wrap items-center gap-1.5 border-t border-slate-200/60 pt-1.5 text-[10.5px] text-slate-500">
                    <span className="font-mono uppercase tracking-wider text-slate-400">
                      Pruned branches:
                    </span>
                    {lane.nonApplied.map((nc, i) => (
                      <span
                        key={i}
                        title={nc.message}
                        className="rounded-md border border-dashed border-rose-200 bg-rose-50/50 px-2 py-0.5 font-mono text-[10px] text-rose-700"
                      >
                        {nc.rule ?? nc.title} ({nc.status})
                      </span>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {/* Interactive Node Inspector Drawer */}
        {selectedChange && (
          <div className="mt-3 rounded-xl border border-violet-200 bg-violet-50/40 p-3.5 text-xs">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <div>
                <span className="font-semibold text-slate-900">{selectedChange.title}</span>
                {selectedChange.function && (
                  <span className="ml-2 font-mono text-[11px] text-violet-700">
                    in {selectedChange.function}()
                  </span>
                )}
              </div>
              <button
                type="button"
                onClick={() => setSelectedKey(null)}
                className="rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-600 hover:text-slate-900"
              >
                Close
              </button>
            </div>
            <p className="mb-2.5 text-[11.5px] text-slate-600">{selectedChange.detail}</p>
            <div className="grid gap-2.5 md:grid-cols-2">
              <div className="overflow-hidden rounded-lg border border-rose-200/80 bg-white">
                <div className="border-b border-rose-100 bg-rose-50/70 px-2.5 py-1 font-mono text-[10px] font-semibold uppercase text-rose-700">
                  AST Before
                </div>
                <pre className="max-h-44 overflow-auto p-2.5 font-mono text-[11px] leading-5 text-slate-800">
                  {selectedChange.before}
                </pre>
              </div>
              <div className="overflow-hidden rounded-lg border border-emerald-200/80 bg-white">
                <div className="border-b border-emerald-100 bg-emerald-50/70 px-2.5 py-1 font-mono text-[10px] font-semibold uppercase text-emerald-700">
                  AST After
                </div>
                <pre className="max-h-44 overflow-auto p-2.5 font-mono text-[11px] leading-5 text-slate-800">
                  {selectedChange.after}
                </pre>
              </div>
            </div>
            <div className="mt-2 font-mono text-[11px] text-emerald-800">
              {selectedChange.message}
            </div>
          </div>
        )}
      </div>

      {/* Logarithmic Speedup & Latency Graph */}
      <SpeedupBarChart lanes={lanes} />
    </div>
  );
}
