import { useMemo } from "react";
import { highlightPython } from "./highlight";

type Op = { type: "same" | "add" | "del"; text: string; a?: number; b?: number };

function diffLines(a: string[], b: string[]): Op[] {
  const n = a.length,
    m = b.length;
  const dp: Uint32Array[] = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
  }
  const ops: Op[] = [];
  let i = 0,
    j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) {
      ops.push({ type: "same", text: a[i], a: i + 1, b: j + 1 });
      i++;
      j++;
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      ops.push({ type: "del", text: a[i], a: i + 1 });
      i++;
    } else {
      ops.push({ type: "add", text: b[j], b: j + 1 });
      j++;
    }
  }
  while (i < n) ops.push({ type: "del", text: a[i], a: ++i });
  while (j < m) ops.push({ type: "add", text: b[j], b: ++j });
  return ops;
}

export function DiffView({ before, after }: { before: string; after: string }) {
  const ops = useMemo(() => diffLines(before.split("\n"), after.split("\n")), [before, after]);
  const added = ops.filter((o) => o.type === "add").length;
  const removed = ops.filter((o) => o.type === "del").length;
  return (
    <div className="overflow-hidden rounded-2xl border border-slate-800/80 bg-[#131127] font-mono text-[12.5px] leading-6 shadow-md">
      <div className="flex items-center justify-between border-b border-white/8 bg-[#191633] px-4 py-2 text-xs">
        <div className="flex items-center gap-2">
          <span className="h-2.5 w-2.5 rounded-full bg-[#FF5F56]" />
          <span className="h-2.5 w-2.5 rounded-full bg-[#FFBD2E]" />
          <span className="h-2.5 w-2.5 rounded-full bg-[#27C93F]" />
          <span className="ml-2 font-mono text-[11px] text-slate-300">verified_patch.diff</span>
        </div>
        <div className="flex items-center gap-2 font-mono text-[11px]">
          <span className="text-emerald-400">+{added}</span>
          <span className="text-rose-400">−{removed}</span>
        </div>
      </div>
      <div className="overflow-auto py-1">
        {ops.map((op, idx) => {
          const bg = op.type === "add" ? "bg-emerald-500/15" : op.type === "del" ? "bg-rose-500/15" : "";
          const sign = op.type === "add" ? "+" : op.type === "del" ? "−" : " ";
          const signColor =
            op.type === "add" ? "text-emerald-400" : op.type === "del" ? "text-rose-400" : "text-slate-600";
          return (
            <div key={idx} className={`flex ${bg}`}>
              <span className="w-10 shrink-0 select-none border-r border-white/6 bg-[#0f0d21]/60 pr-2 text-right text-slate-500">
                {op.a ?? ""}
              </span>
              <span className="w-10 shrink-0 select-none border-r border-white/6 bg-[#0f0d21]/60 pr-2 text-right text-slate-500">
                {op.b ?? ""}
              </span>
              <span className={`w-6 shrink-0 select-none text-center ${signColor}`}>{sign}</span>
              <pre
                className={`m-0 flex-1 whitespace-pre pr-4 ${
                  op.type === "del" ? "text-slate-400 line-through decoration-rose-400/40" : "text-slate-100"
                }`}
              >
                {highlightPython(op.text || " ")}
              </pre>
            </div>
          );
        })}
      </div>
    </div>
  );
}
