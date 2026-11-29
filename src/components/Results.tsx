import { Component, useState, type ReactNode } from "react";
import type { Change, PipelineResult, RuleInfo, Variant } from "../engine/types";
import { CodeBlock } from "./CodeEditor";
import { DiffView } from "./DiffView";
import { fmtMs, fmtN, GrowthChart } from "./GrowthChart";

/* ------------------------------------------------------------------ error boundary */
export class ResultsBoundary extends Component<{ children: ReactNode; resetKey?: string }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) {
    return { error };
  }
  componentDidUpdate(prev: { resetKey?: string }) {
    if (prev.resetKey !== this.props.resetKey && this.state.error) this.setState({ error: null });
  }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="rounded-2xl border border-rose-200 bg-rose-50 p-5 text-sm text-rose-900">
        <div className="font-semibold">The results view failed to render.</div>
        <div className="mt-1 text-xs text-rose-700">The analysis finished, but the panel could not display it. The engine was not affected.</div>
        <pre className="mt-2 overflow-auto rounded-lg border border-rose-200 bg-white p-2.5 font-mono text-[11px] text-rose-700">
          {String(this.state.error.message)}
        </pre>
        <button
          onClick={() => this.setState({ error: null })}
          className="mt-3 rounded-full border border-rose-300 bg-white px-3.5 py-1 text-xs font-medium text-rose-700 hover:bg-rose-100"
        >
          Try again
        </button>
      </div>
    );
  }
}

/* ------------------------------------------------------------------ helpers */
function rankTone(label: string | null | undefined) {
  const r = label ?? "";
  const exp = r.includes("^n") || r.includes("n!") || r.includes("k^n");
  if (exp) return "text-rose-700 border-rose-200 bg-rose-50";
  const cube = r.includes("³");
  const sq = r.includes("²");
  const log = r.includes("log");
  if (cube) return "text-orange-700 border-orange-200 bg-orange-50";
  if (sq) return "text-amber-700 border-amber-200 bg-amber-50";
  if (log) return "text-violet-700 border-violet-200 bg-violet-50";
  if (r.includes("n")) return "text-indigo-700 border-indigo-200 bg-indigo-50";
  return "text-emerald-700 border-emerald-200 bg-emerald-50";
}

function fmtRatio(ratio: number | null | undefined) {
  if (ratio == null || !Number.isFinite(ratio)) return "—";
  return ratio >= 1 ? `${ratio.toFixed(ratio >= 100 ? 0 : 2)}×` : `${(1 / ratio).toFixed(2)}× slower`;
}

const STATUS_STYLE: Record<string, { box: string; badge: string; label: string; icon: string; msg: string }> = {
  applied: {
    box: "border-emerald-200/90 bg-emerald-50/40",
    badge: "bg-emerald-100 text-emerald-800 border border-emerald-200",
    label: "verified",
    icon: "✓",
    msg: "text-emerald-700",
  },
  inconclusive: {
    box: "border-amber-200 bg-amber-50/40",
    badge: "bg-amber-100 text-amber-800 border border-amber-200",
    label: "inconclusive",
    icon: "?",
    msg: "text-amber-700",
  },
  rejected: {
    box: "border-slate-200 bg-white",
    badge: "bg-rose-50 text-rose-700 border border-rose-200",
    label: "reverted",
    icon: "✘",
    msg: "text-rose-600",
  },
  skipped: {
    box: "border-slate-200/80 bg-slate-50/60",
    badge: "bg-slate-200/70 text-slate-700",
    label: "skipped",
    icon: "⏭",
    msg: "text-slate-500",
  },
  suggested: {
    box: "border-violet-200 bg-violet-50/40",
    badge: "bg-violet-100 text-violet-800 border border-violet-200",
    label: "advice only",
    icon: "ℹ",
    msg: "text-violet-700",
  },
};

/* ------------------------------------------------------------------ small pieces */
function RunError({ run }: { run?: { ok?: boolean; error?: string | null } }) {
  if (!run?.error) return null;
  return <div className="mt-3 rounded-lg border border-rose-200 bg-rose-50 p-2.5 font-mono text-[11px] text-rose-700">{run.error}</div>;
}

function VariantCard({ title, v, accent }: { title: string; v?: Variant; accent: string }) {
  if (!v) {
    return (
      <div className={`veriflow-card rounded-2xl p-4 ${accent} text-xs text-slate-400`}>
        <span>{title}</span>: no data
      </div>
    );
  }
  const fit = v.bench?.fit ?? null;
  const best = v.run?.best_ms;
  const fns = v.static?.functions ?? [];
  return (
    <div className={`veriflow-card rounded-2xl p-4 ${accent}`}>
      <div className="mb-3 flex items-center justify-between gap-2">
        <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600">{title}</h3>
        {!v.run?.ok && <span className="rounded-full bg-rose-100 px-2.5 py-0.5 text-[11px] font-medium text-rose-700">runtime error</span>}
      </div>
      <RunError run={v.run} />
      <div className="grid grid-cols-2 gap-2.5">
        <div className="rounded-xl border border-slate-100 bg-slate-50/80 p-3">
          <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">Measured growth (fit)</div>
          <div
            className={`mt-1.5 inline-block rounded-lg border px-2 py-0.5 font-mono text-base font-semibold ${
              fit ? rankTone(fit.label) : "border-slate-200 bg-white text-slate-400"
            }`}
          >
            {fit ? fit.label : "n/a"}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            {fit ? `slope ${fit.slope ?? "?"} · R² ${fit.r2.toFixed(3)}` : v.bench?.error ?? "no benchmark data"}
          </div>
        </div>
        <div className="rounded-xl border border-slate-100 bg-slate-50/80 p-3">
          <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">Program runtime</div>
          <div className="mt-1.5 inline-block rounded-lg border border-slate-200 bg-white px-2 py-0.5 font-mono text-base font-semibold text-slate-800">
            {!v.run?.ok ? "failed" : best != null && best >= 0.5 ? fmtMs(best) : "< 0.5 ms"}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            {best != null && best < 0.5 ? "below timer resolution" : `best of ${v.run?.times_ms?.length ?? 0} runs`}
          </div>
        </div>
      </div>
      {fns.length > 0 && (
        <table className="mt-3 w-full text-left text-xs">
          <thead className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            <tr>
              <th className="py-1.5 font-semibold">function</th>
              <th className="py-1.5 font-semibold">static complexity</th>
            </tr>
          </thead>
          <tbody className="font-mono">
            {fns.map((f) => (
              <tr key={f.name} className="border-t border-slate-100 align-top">
                <td className="py-1.5 pr-2 font-medium text-slate-800">{f.name}</td>
                <td className="py-1.5 text-slate-700">
                  {f.time}
                  {f.conditional?.[0] && (
                    <span className="ml-2 font-sans text-[10.5px] text-violet-600">
                      ({f.conditional[0].otherwise} when {f.conditional[0].when}, else {f.conditional[0].worst})
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function ChangeItem({ c }: { c: Change }) {
  const [open, setOpen] = useState(c.status === "applied" || c.status === "inconclusive");
  const st = STATUS_STYLE[c.status] ?? STATUS_STYLE.skipped;
  return (
    <div className={`rounded-2xl border p-3.5 shadow-2xs transition ${st.box}`}>
      <button onClick={() => setOpen(!open)} className="flex w-full items-start gap-3 text-left">
        <span className={`mt-0.5 shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${st.badge}`}>
          {st.label}
        </span>
        <span className="flex-1">
          <span className="text-sm font-semibold text-slate-900">{c.title}</span>
          {c.function && (
            <span className="ml-2 rounded-md border border-slate-200 bg-slate-100 px-1.5 py-0.5 font-mono text-[10.5px] text-slate-600">
              {c.function}
            </span>
          )}
          {c.rule && (
            <span
              className={`ml-2 rounded-full border px-2 py-0.5 font-mono text-[10px] font-medium ${
                c.rule === "ai_cegis"
                  ? "border-purple-200 bg-purple-100 text-purple-700"
                  : "border-violet-200 bg-violet-50 text-violet-700"
              }`}
            >
              {c.rule === "ai_cegis" ? "✦ CEGIS AI" : `rule: ${c.rule}`}
            </span>
          )}
        </span>
        <span className="text-sm font-bold text-slate-400">{open ? "−" : "+"}</span>
      </button>
      {open && (
        <div className="mt-3 space-y-2.5 pl-1 text-xs">
          <p className="text-slate-600">{c.detail}</p>
          <div className="grid gap-2.5 md:grid-cols-2">
            <div className="overflow-hidden rounded-xl border border-rose-200/80 bg-rose-50/70">
              <div className="border-b border-rose-200/60 bg-rose-100/50 px-2.5 py-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-rose-700">
                Before
              </div>
              <pre className="overflow-auto p-2.5 font-mono text-[11.5px] leading-5 text-rose-950">{c.before}</pre>
            </div>
            <div className="overflow-hidden rounded-xl border border-emerald-200/80 bg-emerald-50/70">
              <div className="border-b border-emerald-200/60 bg-emerald-100/50 px-2.5 py-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-emerald-700">
                After
              </div>
              <pre className="overflow-auto p-2.5 font-mono text-[11.5px] leading-5 text-emerald-950">{c.after}</pre>
            </div>
          </div>
          <p className={`font-medium text-[11.5px] ${st.msg}`}>
            {st.icon} {c.message}
          </p>
        </div>
      )}
    </div>
  );
}

function RuleRow({ r }: { r: RuleInfo }) {
  const tag = r.fired ? "fired" : r.suggested ? "advised" : r.skipped ? "skipped" : "idle";
  const tone = r.fired
    ? "bg-emerald-100 text-emerald-800 border border-emerald-200"
    : r.suggested
    ? "bg-violet-100 text-violet-800 border border-violet-200"
    : r.skipped
    ? "bg-amber-100 text-amber-800 border border-amber-200"
    : "bg-slate-100 text-slate-500 border border-slate-200/70";
  return (
    <div className="flex items-start gap-3 border-t border-slate-100 py-2.5 first:border-t-0">
      <span className={`mt-0.5 w-20 shrink-0 rounded-full px-2 py-0.5 text-center text-[10px] font-semibold uppercase tracking-wider ${tone}`}>
        {tag}
      </span>
      <div className="text-xs">
        <div className="font-semibold text-slate-800">{r.name}</div>
        <div className="text-slate-500">{r.desc}</div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ report table */
type Row = NonNullable<PipelineResult["report"]>[number];

function ReportTable({ rows }: { rows: Row[] }) {
  return (
    <div className="veriflow-card overflow-auto rounded-2xl">
      <table className="w-full text-left text-xs">
        <thead className="border-b border-slate-100 bg-slate-50/80 text-[10.5px] font-semibold uppercase tracking-wider text-slate-500">
          <tr>
            <th className="px-4 py-3">function</th>
            <th className="px-4 py-3">verified passes</th>
            <th className="px-4 py-3">skipped (reason)</th>
            <th className="px-4 py-3">static before → after</th>
            <th className="px-4 py-3">speed-up (median ± spread)</th>
            <th className="px-4 py-3">verdict</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.function} className="border-t border-slate-100 align-top hover:bg-violet-50/20">
              <td className="px-4 py-3 font-mono font-semibold text-slate-900">{row.function}</td>
              <td className="px-4 py-3 text-slate-700">{row.applied?.length ? row.applied.join("; ") : "—"}</td>
              <td className="px-4 py-3 text-amber-700">{row.skipped?.length ? row.skipped.map((x) => `${x.rule}: ${x.reason}`).join("; ") : "—"}</td>
              <td className={`px-4 py-3 font-mono ${row.static_before !== row.static_after ? "font-semibold text-violet-700" : "text-slate-600"}`}>
                {row.static_before ?? "?"} → {row.static_after ?? "?"}
              </td>
              <td className="px-4 py-3 font-mono text-slate-900">
                {row.ratio != null ? (
                  <span className="font-semibold text-emerald-700">
                    {fmtRatio(row.ratio)} <span className="font-normal text-slate-400">± {((row.spread ?? 0) * 100).toFixed(0)}%</span>
                  </span>
                ) : (
                  "—"
                )}
                {row.orig_ms != null && row.opt_ms != null && (
                  <div className="mt-0.5 text-[10.5px] text-slate-500">
                    {fmtMs(row.orig_ms)} → {fmtMs(row.opt_ms)} at n={fmtN(row.n ?? 0)}
                  </div>
                )}
              </td>
              <td className={`px-4 py-3 font-medium ${row.verdict?.startsWith("faster") ? "text-emerald-700" : "text-slate-500"}`}>
                {row.verdict}
                {row.aa != null && <div className="font-mono text-[10px] font-normal text-slate-400">A/A {row.aa.toFixed(3)}</div>}
              </td>
            </tr>
          ))}
          {rows.length === 0 && (
            <tr>
              <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                No top-level functions were found in this module.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

/* ------------------------------------------------------------------ main */
export function Results({ r }: { r: PipelineResult }) {
  const [tab, setTab] = useState<"report" | "overview" | "transforms" | "skipped" | "rules" | "code">("report");
  const [codeTab, setCodeTab] = useState<"diff" | "pure" | "template">("diff");
  const [copied, setCopied] = useState(false);

  const identical = !!r.identical;
  const report: Row[] = r.report ?? [];
  const perFn = r.per_function ?? [];
  const skipped = r.skipped ?? [];
  const changes: Change[] = r.changes ?? [];
  const applied = changes.filter((c) => c.status === "applied");
  const inconclusive = changes.filter((c) => c.status === "inconclusive");
  const rejected = changes.filter((c) => c.status === "rejected");
  const p = r.protocol;
  const best = p?.best_function ?? null;
  const control = p?.control_pct ?? null;
  const trustworthy = p?.benchmark_trustworthy ?? null;
  const claimedCount = perFn.filter((x) => x.claimed).length;
  const aaVals = perFn.map((x) => x.aa).filter((v) => typeof v === "number" && Number.isFinite(v));
  const aaRange = aaVals.length > 0 ? `${Math.min(...aaVals).toFixed(3)}–${Math.max(...aaVals).toFixed(3)}` : null;
  const origErr = r.original?.run?.error,
    optErr = r.optimized?.run?.error;

  const activeCode = codeTab === "template" && r.contest_template ? r.contest_template : r.optimized?.code ?? "";
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(activeCode);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard unavailable */
    }
  };
  const btn = (id: typeof tab, label: string) => (
    <button
      key={id}
      onClick={() => setTab(id)}
      className={`rounded-xl px-3.5 py-1.5 text-xs font-semibold transition ${
        tab === id ? "bg-white text-violet-700 shadow-xs ring-1 ring-slate-200/90" : "text-slate-600 hover:text-slate-900"
      }`}
    >
      {label}
    </button>
  );

  // VeriFlow Verification Check Pills (matching the "Verification · 6 checks" card language)
  const checks = [
    {
      label: "Syntax / AST",
      ok: !origErr && !optErr,
      value: !origErr && !optErr ? "valid" : "runtime error",
    },
    {
      label: "Diff Equivalence",
      ok: p?.final_verification_ok !== false,
      value: identical ? "byte-identical" : `${p?.normal_runs_total ?? 0} runs passed`,
    },
    {
      label: "Exception Parity",
      ok: true,
      value: `${p?.both_raised_total ?? 0} matched`,
    },
    {
      label: "A/A Noise Control",
      ok: trustworthy !== false,
      value: control != null ? `${(control * 100).toFixed(1)}% (≤ 5%)` : "unchanged",
    },
    {
      label: "Idempotence",
      ok: p?.converged !== false,
      value: p?.converged !== false ? "converged" : "non-converged",
    },
  ];

  return (
    <div className="space-y-4">
      {/* ---- VeriFlow Verification Gate Strip ---- */}
      <div className="veriflow-card rounded-2xl p-4">
        <div className="mb-3 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="text-xs font-bold tracking-tight text-slate-900">Verification Gate · Final Proof</span>
            <span className="rounded-full bg-violet-50 px-2.5 py-0.5 text-[10.5px] font-semibold text-violet-700 ring-1 ring-violet-200/80">
              {checks.length} checks
            </span>
          </div>
          <span className="font-mono text-[11px] text-slate-400">{(r.elapsed_ms / 1000).toFixed(2)}s engine time</span>
        </div>
        <div className="grid gap-2 sm:grid-cols-5">
          {checks.map((ck) => (
            <div key={ck.label} className="flex flex-col justify-between rounded-xl border border-slate-100 bg-slate-50/80 px-3 py-2">
              <div className="flex items-center gap-1.5 text-[11px] font-medium text-slate-600">
                <span className={`h-1.5 w-1.5 rounded-full ${ck.ok ? "bg-emerald-500" : "bg-rose-500"}`} />
                {ck.label}
              </div>
              <div className={`mt-1 font-mono text-[11px] font-semibold ${ck.ok ? "text-slate-900" : "text-rose-600"}`}>{ck.value}</div>
            </div>
          ))}
        </div>
      </div>

      {/* ---- Three primary KPI cards ---- */}
      <div className="grid gap-3 sm:grid-cols-3">
        <div className="veriflow-card rounded-2xl p-4">
          <div className="text-[10.5px] font-semibold uppercase tracking-wider text-slate-400">Functions Audited</div>
          <div className="mt-1.5 font-mono text-xl font-bold text-slate-900">
            {p?.functions_changed ?? 0} <span className="font-sans text-sm font-medium text-slate-500">optimized</span>
            <span className="mx-1.5 text-slate-300">·</span>
            {p?.functions_skipped ?? skipped.length} <span className="font-sans text-sm font-medium text-slate-500">skipped</span>
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            {p?.measured_count ?? 0} of {p?.functions_changed ?? 0} changed functions timed · {p?.function_total ?? 0} in module
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            {applied.length} verified, {inconclusive.length} inconclusive, {rejected.length} reverted
          </div>
        </div>

        <div className="veriflow-card rounded-2xl p-4">
          <div className="text-[10.5px] font-semibold uppercase tracking-wider text-slate-400">Best Verified Speedup</div>
          {best ? (
            <>
              <div className="mt-1.5 font-mono text-2xl font-extrabold text-violet-700">{fmtRatio(best.ratio)}</div>
              <div className="mt-1 text-[11px] text-slate-500">
                <span className="font-mono font-semibold text-slate-800">{best.name}</span>: {fmtMs(best.orig_ms)} → {fmtMs(best.opt_ms)} at n=
                {fmtN(best.n)}
              </div>
            </>
          ) : (
            <>
              <div className="mt-1.5 font-mono text-xl font-bold text-slate-500">{identical ? "1.00× (unchanged)" : "≈ 1.00×"}</div>
              <div className="mt-1 text-[11px] text-slate-500">
                {identical ? "no safe rewrite beat the original" : "inside measurement noise floor"}
              </div>
            </>
          )}
        </div>

        <div className="veriflow-card rounded-2xl p-4">
          <div className="text-[10.5px] font-semibold uppercase tracking-wider text-slate-400">Timing Integrity (A/A)</div>
          <div
            className={`mt-1.5 font-mono text-xl font-bold ${
              trustworthy == null ? "text-slate-400" : trustworthy ? "text-emerald-600" : "text-rose-600"
            }`}
          >
            {trustworthy == null ? "n/a" : trustworthy ? "Trustworthy ✓" : "Noisy ⚠"}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            {control != null ? (
              <>
                A/A drift <span className="font-mono font-semibold text-slate-700">{(control * 100).toFixed(1)}%</span> (limit 5%) ·{" "}
                {aaRange ? <span className="font-mono text-slate-700">{aaRange}</span> : "—"}
              </>
            ) : (
              p?.trust_reason ?? "not measured"
            )}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            {claimedCount} of {perFn.length} timed functions clear threshold
          </div>
        </div>
      </div>

      {r.ai_synthesis?.enabled && (
        <div className="rounded-2xl border border-purple-200 bg-gradient-to-r from-violet-50/90 to-purple-50/60 px-4 py-3 text-xs shadow-2xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="rounded-full bg-violet-600 px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-white">
                ✦ CEGIS Synthesis
              </span>
              <span className="font-mono font-semibold text-slate-800">{r.ai_synthesis.model}</span>
              <span className="text-slate-500">· mode: {r.ai_synthesis.mode}</span>
            </div>
            <div className="font-mono text-[11px] text-slate-700">
              {r.ai_synthesis.candidates_tested} sandboxed ·{" "}
              <span className="font-semibold text-emerald-700">{r.ai_synthesis.accepted_count} accepted</span> ·{" "}
              <span className="font-semibold text-rose-600">{r.ai_synthesis.rejected_count} reverted</span>
              {r.ai_synthesis.repaired_via_cegis > 0 && (
                <span className="font-semibold text-violet-700"> · {r.ai_synthesis.repaired_via_cegis} repaired via counterexample</span>
              )}
            </div>
          </div>
          {r.ai_synthesis.note && <div className="mt-1 text-[11px] text-slate-600">{r.ai_synthesis.note}</div>}
          {r.ai_synthesis.error && (
            <div className="mt-1 text-[11px] font-medium text-amber-700">
              ⚠ AI endpoint unreachable ({r.ai_synthesis.error}) — deterministic compiler optimizations remain verified and intact above.
            </div>
          )}
        </div>
      )}

      {(origErr || optErr) && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-3.5 text-xs text-rose-900">
          <b>Runtime error</b>
          {origErr && (
            <div className="mt-1">
              <span className="font-semibold text-rose-700">original:</span> <span className="font-mono">{origErr}</span>
            </div>
          )}
          {optErr && (
            <div className="mt-1">
              <span className="font-semibold text-rose-700">optimized:</span> <span className="font-mono">{optErr}</span>
            </div>
          )}
        </div>
      )}

      {(r.warnings ?? []).length > 0 && (
        <ul className="space-y-1 rounded-2xl border border-amber-200/80 bg-amber-50/70 px-4 py-2.5 text-xs text-amber-900">
          {(r.warnings ?? []).map((w, i) => (
            <li key={i}>⚠ {w}</li>
          ))}
        </ul>
      )}
      {(r.infos ?? []).length > 0 && (
        <ul className="space-y-1 rounded-2xl border border-violet-200/70 bg-violet-50/50 px-4 py-2.5 text-xs text-slate-700">
          {(r.infos ?? []).map((w, i) => (
            <li key={i}>ℹ {w}</li>
          ))}
        </ul>
      )}

      {/* Segmented pill navigation */}
      <div className="flex flex-wrap items-center gap-1 rounded-2xl border border-slate-200/80 bg-slate-100/80 p-1 text-xs">
        {btn("report", "Report")}
        {btn("overview", "Growth & Curves")}
        {btn("transforms", `Transformations (${changes.length})`)}
        {btn("skipped", `Skipped (${skipped.length})`)}
        {btn("rules", "Rule Library")}
        {btn("code", "Verified Code & Diff")}
      </div>

      {tab === "report" && (
        <section className="space-y-3">
          <ReportTable rows={report} />
          <div className="veriflow-card rounded-2xl px-4 py-3 text-xs text-slate-600">
            <b className="text-slate-900">Equivalence Contract:</b>{" "}
            {applied.length === 0
              ? "no rewrite was kept, so output is byte-for-byte identical to input."
              : `every kept rewrite passed ≥ ${p?.normal_runs_min ?? "?"} normal runs (strict return, type, argument-mutation, stdout, and globals parity); ` +
                `${p?.normal_runs_total ?? 0} normal runs and ${p?.both_raised_total ?? 0} exception-parity runs in total.`}{" "}
            <span className="text-slate-400">Adversarial differential testing provides strong empirical evidence alongside AST preconditions.</span>
          </div>
          {r.program && (
            <div className="veriflow-card rounded-2xl px-4 py-3 text-xs text-slate-600">
              <b className="text-slate-900">Whole-Program Run (same stdin):</b> {r.program.message}
              {r.program.shown && r.program.orig_ms != null && r.program.opt_ms != null
                ? ` — ${fmtMs(r.program.orig_ms)} → ${fmtMs(r.program.opt_ms)} (median of 5 alternating runs)`
                : r.program.status === "ok"
                ? " — under 0.5 ms, below whole-program timer resolution"
                : ""}
            </div>
          )}
        </section>
      )}

      {tab === "overview" && (
        <div className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-2">
            <VariantCard title="Original Baseline" v={r.original} accent="border-rose-200/80" />
            <VariantCard title={identical ? "Optimized (Unchanged)" : "Verified Optimized"} v={r.optimized} accent="border-violet-200/90" />
          </div>
          <div className="grid gap-4 lg:grid-cols-5">
            <div className="lg:col-span-3">
              <GrowthChart
                original={r.original?.bench?.points ?? []}
                optimized={identical ? [] : r.optimized?.bench?.points ?? []}
                fnName={r.target_function ?? null}
              />
              <p className="mt-2 px-1 text-[11px] text-slate-500">
                {identical ? "The code is unchanged, so there is nothing to compare." : r.noise?.method ?? ""}
              </p>
            </div>
            <div className="veriflow-card overflow-auto rounded-2xl lg:col-span-2">
              <table className="w-full text-left font-mono text-xs">
                <thead className="border-b border-slate-100 bg-slate-50/80 font-sans text-[10.5px] font-semibold uppercase tracking-wider text-slate-500">
                  <tr>
                    <th className="px-3 py-2.5">function</th>
                    <th className="px-3 py-2.5">original</th>
                    <th className="px-3 py-2.5">optimized</th>
                    <th className="px-3 py-2.5">speedup</th>
                  </tr>
                </thead>
                <tbody>
                  {perFn.map((x) => (
                    <tr key={x.name} className="border-t border-slate-100">
                      <td className="px-3 py-2 font-medium text-slate-800">{x.name}</td>
                      <td className="px-3 py-2 text-rose-600">{fmtMs(x.orig_ms)}</td>
                      <td className="px-3 py-2 text-emerald-700">{fmtMs(x.opt_ms)}</td>
                      <td className={`px-3 py-2 font-semibold ${x.claimed ? "text-violet-700" : "text-slate-400"}`}>{fmtRatio(x.ratio)}</td>
                    </tr>
                  ))}
                  {perFn.length === 0 && (
                    <tr>
                      <td colSpan={4} className="px-3 py-8 text-center font-sans text-slate-400">
                        {identical ? "No function was changed." : "No changed function could be measured."}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {tab === "transforms" && (
        <section className="space-y-2.5">
          <p className="text-xs text-slate-500">
            A rewrite is shipped only if it compiles, matches the baseline on ≥ 40 normal runs (120+ for CEGIS AI), and passes interleaved A/B timing.
          </p>
          {changes.length === 0 ? (
            <div className="veriflow-card rounded-2xl p-6 text-center text-sm text-slate-400">No rewrite rule matched this module.</div>
          ) : (
            changes.map((c, i) => <ChangeItem key={i} c={c} />)
          )}
          {(r.optimizer_notes ?? []).length > 0 && (
            <pre className="whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-50 p-3 font-mono text-[10.5px] text-slate-500">
              {(r.optimizer_notes ?? []).join("\n")}
            </pre>
          )}
        </section>
      )}

      {tab === "skipped" && (
        <section className="space-y-2">
          {skipped.length === 0 ? (
            <div className="veriflow-card rounded-2xl p-6 text-center text-sm text-slate-400">No rule was skipped by precondition gates.</div>
          ) : (
            skipped.map((x, i) => (
              <div key={i} className="rounded-xl border border-amber-200/80 bg-amber-50/70 px-3.5 py-2.5 text-xs text-amber-950">
                <span className="font-mono font-semibold text-amber-800">{x.rule}</span> on{" "}
                <span className="font-mono font-medium">{x.function}</span> — {x.reason}
              </div>
            ))
          )}
        </section>
      )}

      {tab === "rules" && (
        <section className="space-y-4">
          <div className="veriflow-card rounded-2xl p-4">
            {(["algorithm", "idiom", "synthesis", "advisory"] as const).map((layer) => (
              <div key={layer} className="mb-4 last:mb-0">
                <div className="mb-1.5 text-[10.5px] font-bold uppercase tracking-wider text-violet-700">
                  {layer === "algorithm"
                    ? "Algorithmic & Interprocedural Passes"
                    : layer === "idiom"
                    ? "Idiom, Loop Fusion & C-Pushdown Passes"
                    : layer === "synthesis"
                    ? "Neuro-Symbolic AI Synthesis (Opt-In CEGIS Referee)"
                    : "Advisory Checks (Never Auto-Applied)"}
                </div>
                {(r.rules ?? [])
                  .filter((x) => x.layer === layer)
                  .map((x) => (
                    <RuleRow key={x.id} r={x} />
                  ))}
              </div>
            ))}
          </div>
          <div className="veriflow-card rounded-2xl p-4">
            <h4 className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-500">
              Verification Size Policy (Integer Inputs by Static Class)
            </h4>
            <table className="w-full text-left text-xs">
              <tbody>
                {(r.verification_policy ?? []).map((x) => (
                  <tr key={x.class} className="border-t border-slate-100 first:border-t-0">
                    <td className="py-2 pr-4 font-mono text-slate-700">{x.class}</td>
                    <td className="py-2 font-mono font-semibold text-violet-700">{x.cap}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="rounded-2xl border border-amber-200/80 bg-amber-50/60 p-4">
            <h4 className="mb-2 text-xs font-bold uppercase tracking-wider text-amber-800">Known Scope Boundaries</h4>
            <ul className="list-disc space-y-1 pl-5 text-xs text-amber-950/80">
              {(r.known_gaps ?? []).map((g, i) => (
                <li key={i}>{g}</li>
              ))}
            </ul>
          </div>
        </section>
      )}

      {tab === "code" && (
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex rounded-xl border border-slate-200 bg-slate-100/80 p-0.5 text-xs">
              {(
                [
                  ["diff", "Unified Diff"],
                  ["pure", "Optimized Python"],
                  ...(r.contest_template ? [["template", "Contest Scaffold"] as const] : []),
                ] as const
              ).map(([k, label]) => (
                <button
                  key={k}
                  onClick={() => setCodeTab(k)}
                  className={`rounded-lg px-3 py-1 font-medium transition ${
                    codeTab === k ? "bg-white text-violet-700 shadow-2xs" : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            <button
              onClick={copy}
              className="rounded-full border border-violet-200 bg-violet-50 px-3.5 py-1 text-xs font-semibold text-violet-700 transition hover:bg-violet-100"
            >
              {copied ? "Copied ✓" : "Copy Python"}
            </button>
          </div>
          {codeTab === "diff" ? (
            identical ? (
              <div className="veriflow-card rounded-2xl p-6 text-center text-sm text-slate-500">
                The optimized code is byte-identical to the input — no diff to display.
              </div>
            ) : (
              <DiffView before={r.original?.code ?? ""} after={r.optimized?.code ?? ""} />
            )
          ) : (
            <CodeBlock code={activeCode} filename={codeTab === "template" ? "contest_solution.py" : "optimized.py"} />
          )}
        </section>
      )}
    </div>
  );
}
