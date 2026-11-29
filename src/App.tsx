import { useEffect, useMemo, useState } from "react";
import { CodeEditor } from "./components/CodeEditor";
import { ProgressLog } from "./components/ProgressLog";
import { Results, ResultsBoundary } from "./components/Results";
import type { AIConfig } from "./engine/types";
import { useOptimizer } from "./engine/useOptimizer";

const AI_PRESETS: Record<
  AIConfig["provider"],
  { label: string; baseUrl: string; defaultModel: string; needsKey: boolean }
> = {
  ollama: {
    label: "Local Ollama (no key)",
    baseUrl: "http://localhost:11434/v1",
    defaultModel: "qwen2.5-coder:7b",
    needsKey: false,
  },
  openrouter: {
    label: "OpenRouter",
    baseUrl: "https://openrouter.ai/api/v1",
    defaultModel: "qwen/qwen-2.5-coder-32b-instruct",
    needsKey: true,
  },
  groq: {
    label: "Groq",
    baseUrl: "https://api.groq.com/openai/v1",
    defaultModel: "llama-3.3-70b-versatile",
    needsKey: true,
  },
  openai: {
    label: "OpenAI",
    baseUrl: "https://api.openai.com/v1",
    defaultModel: "gpt-4o-mini",
    needsKey: true,
  },
  custom: {
    label: "Custom OpenAI-Compatible",
    baseUrl: "http://localhost:8000/v1",
    defaultModel: "default",
    needsKey: false,
  },
};

interface BenchmarkExample {
  name: string;
  category: "Algorithmic" | "Compiler Passes" | "C-Pushdown" | "Control";
  badge: string;
  code: string;
}

const EXAMPLES: BenchmarkExample[] = [
  {
    name: "Recursive Fibonacci",
    category: "Algorithmic",
    badge: "O(2^n) → O(n)",
    code: `def fib(n):
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)

print(fib(22))
`,
  },
  {
    name: "Two-sum (nested loops)",
    category: "Algorithmic",
    badge: "O(n²) → O(n)",
    code: `def two_sum(nums, target):
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            if nums[i] + nums[j] == target:
                return [i, j]
    return None

print(two_sum([2, 7, 11, 15, 1, 8], 9))
`,
  },
  {
    name: "Sliding window maximum (monotonic deque)",
    category: "Compiler Passes",
    badge: "O(n·k) → O(n)",
    code: `def max_sliding_window(nums, k):
    out = []
    for i in range(len(nums) - k + 1):
        out.append(max(nums[i:i + k]))
    return out

print(max_sliding_window([1, 3, -1, -3, 5, 3, 6, 7], 3))
`,
  },
  {
    name: "Two-sum via helper (AST inlining → hash map)",
    category: "Compiler Passes",
    badge: "Inline → O(n)",
    code: `def is_target_pair(x, y, target):
    return x + y == target

def two_sum_modular(nums, target):
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            if is_target_pair(nums[i], nums[j], target):
                return [i, j]
    return None

print(two_sum_modular([2, 7, 11, 15, 1, 8], 9))
`,
  },
  {
    name: "Chained filter + map (single-pass loop fusion)",
    category: "Compiler Passes",
    badge: "2 Loops → 1 Pass",
    code: `def filter_and_transform(nums):
    positives = []
    for x in nums:
        if x > 0:
            positives.append(x)
    scaled = []
    for y in positives:
        scaled.append(y * 3 + 1)
    return scaled

print(filter_and_transform([-4, 2, 0, 5, -1, 8]))
`,
  },
  {
    name: "Bracket balance (C-level string scan)",
    category: "C-Pushdown",
    badge: "O(n) → C Scan",
    code: `def correct_bracketing(brackets: str) -> bool:
    """Return True if every opening bracket has a corresponding closing bracket.

    brackets is a string of "<" and ">".
    """
    balance = 0

    for ch in brackets:
        if ch == "<":
            balance += 1
        elif ch == ">":
            balance -= 1
            if balance < 0:
                return False
        else:
            return False

    return balance == 0

print(correct_bracketing("<<><>>"), correct_bracketing("><<>"))
`,
  },
  {
    name: "Bubble sort",
    category: "Algorithmic",
    badge: "O(n²) → O(n log n)",
    code: `def bubble_sort(arr):
    n = len(arr)
    for i in range(n):
        for j in range(0, n - i - 1):
            if arr[j] > arr[j + 1]:
                arr[j], arr[j + 1] = arr[j + 1], arr[j]
    return arr

print(bubble_sort([5, 2, 9, 1, 5, 6]))
`,
  },
  {
    name: "Common elements",
    category: "Algorithmic",
    badge: "O(n·m) → O(n+m)",
    code: `def common_elements(a, b):
    result = []
    for x in a:
        if x in b:
            result.append(x)
    return result

print(common_elements([1, 2, 3, 4, 5], [4, 5, 6, 7]))
`,
  },
  {
    name: "Primality test",
    category: "Algorithmic",
    badge: "O(n) → O(√n)",
    code: `def is_prime(n):
    if n < 2:
        return False
    for i in range(2, n):
        if n % i == 0:
            return False
    return True

print([x for x in range(30) if is_prime(x)])
`,
  },
  {
    name: "BFS with list queue",
    category: "Algorithmic",
    badge: "pop(0) → deque",
    code: `def bfs_order(n):
    queue = [0]
    visited = {0}
    order = []
    while queue:
        node = queue.pop(0)
        order.append(node)
        for nxt in (2 * node + 1, 2 * node + 2):
            if nxt < n and nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)
    return order

print(bfs_order(15))
`,
  },
  {
    name: "Max subarray (cubic brute force → Kadane)",
    category: "Algorithmic",
    badge: "O(n³) → O(n)",
    code: `def max_subarray(a):
    best = 0
    for i in range(len(a)):
        for j in range(i, len(a)):
            s = 0
            for k in range(i, j + 1):
                s = s + a[k]
            if s > best:
                best = s
    return best

print(max_subarray([1, -2, 3, 4, -1, 2, -5, 4]))
`,
  },
  {
    name: "Count subarrays with sum = target (slices)",
    category: "Algorithmic",
    badge: "O(n³) → O(n)",
    code: `def count_subarrays(a, target):
    c = 0
    for i in range(len(a)):
        for j in range(i + 1, len(a) + 1):
            if sum(a[i:j]) == target:
                c += 1
    return c

print(count_subarrays([1, 2, 3, -1, 2, 1, 1], 3))
`,
  },
  {
    name: "Best window of size k (sliding sum)",
    category: "Algorithmic",
    badge: "O(n·k) → O(n)",
    code: `def best_window(a, k):
    best = None
    for i in range(len(a) - k + 1):
        w = sum(a[i:i + k])
        if best is None or w > best:
            best = w
    return best

print(best_window([4, -1, 2, 9, -3, 5, 1], 3))
`,
  },
  {
    name: "Longest increasing subsequence (DP → bisect)",
    category: "Algorithmic",
    badge: "O(n²) → O(n log n)",
    code: `def lis(nums):
    n = len(nums)
    dp = [1] * n
    for i in range(n):
        for j in range(i):
            if nums[j] < nums[i]:
                dp[i] = max(dp[i], dp[j] + 1)
    return max(dp) if dp else 0

print(lis([10, 9, 2, 5, 3, 7, 101, 18]))
`,
  },
  {
    name: "Subarray sum equals K (nested loops)",
    category: "Algorithmic",
    badge: "O(n²) → O(n)",
    code: `def subarray_sum_k(a, k):
    count = 0
    for i in range(len(a)):
        for j in range(i, len(a)):
            s = sum(a[i:j + 1])
            if s == k:
                count += 1
    return count

print(subarray_sum_k([1, 2, 3, -1, 2, 1, 1], 3))
`,
  },
  {
    name: "max_sum_k — k validated (sliding window)",
    category: "Algorithmic",
    badge: "O(n·k) → O(n)",
    code: `def max_sum_k(a, k):
    if k <= 0 or k > len(a):
        return None
    best = None
    for i in range(len(a) - k + 1):
        w = sum(a[i:i + k])
        if best is None or w > best:
            best = w
    return best

print(max_sum_k([4, -1, 2, 9, -3, 5, 1], 3))
`,
  },
  {
    name: "Palindrome check (nested concats & loops)",
    category: "C-Pushdown",
    badge: "O(n²) → O(n)",
    code: `def is_palindrome(s):
    chars = [c for c in s.lower() if c.isalnum()]
    original = ""
    for c in chars:
        original = original + c
    reversed_str = ""
    for c in reversed(chars):
        reversed_str = reversed_str + c
    if len(original) != len(reversed_str):
        return False
    for i in range(len(original)):
        if original[i] != reversed_str[i]:
            return False
    return True

print(is_palindrome("A man, a plan, a canal: Panama"))
print(is_palindrome("race a car"))
`,
  },
  {
    name: "Palindrome — obfuscated diagonal loops",
    category: "Compiler Passes",
    badge: "O(n²) → O(n)",
    code: `def is_palindrome_terrible(s):
    l1 = []
    for ch in s:
        l1.append(ch)
    l2 = list(l1)
    n = len(l2)
    indices = [i for i in range(n)]
    indices.sort(reverse=True)
    rev = [l2[i] for i in indices]
    for i in range(len(l2)):
        for j in range(len(rev)):
            if i == j:
                if l2[i] != rev[j]:
                    return False
    return True

print(is_palindrome_terrible("racecar"), is_palindrome_terrible("abc"))
`,
  },
  {
    name: "Case-insensitive palindrome (string join)",
    category: "C-Pushdown",
    badge: "Concat → ''.join",
    code: `def is_pal_case_insensitive(s):
    cleaned = ""
    for c in s:
        if c.isalnum():
            cleaned = cleaned + c.lower()
    return cleaned == cleaned[::-1]

print(is_pal_case_insensitive("A man, a plan, a canal: Panama"))
`,
  },
  {
    name: "Already tight (honest 1.00× control)",
    category: "Control",
    badge: "Expect 1.00×",
    code: `def solve_prefix(arr, mod=1000000007):
    total = 0
    for x in arr:
        total = (total + x) % mod
    return total

print(solve_prefix([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]))
`,
  },
];

const PIPELINE_STEPS = [
  { id: "source", title: "Source", subtitle: "Module & contracts", icon: "✎" },
  { id: "analyze", title: "Analyze", subtitle: "AST Big-O & shapes", icon: "◈" },
  { id: "bench", title: "Benchmark", subtitle: "Adversarial growth", icon: "◷" },
  { id: "rewrite", title: "Rewrite", subtitle: "Compiler passes", icon: "</>" },
  { id: "cegis", title: "CEGIS", subtitle: "AI synthesis & repair", icon: "✦" },
  { id: "verify", title: "Verify", subtitle: "Diff & A/A proof", icon: "✓" },
] as const;

export default function App() {
  const [code, setCode] = useState("");
  const [hints, setHints] = useState("");
  const [stdin, setStdin] = useState("");
  const [viewMode, setViewMode] = useState<"studio" | "picker">("studio");
  const [pickerFilter, setPickerFilter] = useState<"All" | BenchmarkExample["category"]>("All");
  const [showArchModal, setShowArchModal] = useState(false);

  const [aiConfig, setAiConfig] = useState<AIConfig>(() => {
    try {
      const saved = sessionStorage.getItem("pyoptimize_ai_cfg");
      if (saved) return JSON.parse(saved) as AIConfig;
    } catch {
      /* ignore */
    }
    return {
      enabled: false,
      provider: "ollama",
      baseUrl: AI_PRESETS.ollama.baseUrl,
      model: AI_PRESETS.ollama.defaultModel,
      apiKey: "",
      mode: "smart",
      maxRounds: 2,
    };
  });

  useEffect(() => {
    try {
      sessionStorage.setItem("pyoptimize_ai_cfg", JSON.stringify(aiConfig));
    } catch {
      /* ignore */
    }
  }, [aiConfig]);

  const { status, statusMessage, log, result, error, elapsed, analyze, cancel } = useOptimizer();
  const running = status === "running";
  const canRun = status === "ready" && code.trim().length > 0;

  // Compute active stage index for the VeriFlow 6-step horizontal stepper
  const activeStageIdx = useMemo(() => {
    if (result?.ok) return 5;
    if (!running) return 0;
    const stages = new Set(log.map((l) => l.stage));
    if (stages.has("ai")) return 4;
    if (stages.has("optimize")) return 3;
    if (stages.has("bench")) return 2;
    if (stages.has("static") || stages.has("parse")) return 1;
    return 0;
  }, [log, result, running]);

  const filteredExamples = useMemo(
    () => (pickerFilter === "All" ? EXAMPLES : EXAMPLES.filter((e) => e.category === pickerFilter)),
    [pickerFilter]
  );

  return (
    <div className="veriflow-shell min-h-screen text-slate-900 selection:bg-violet-500/20">
      {/* ---- Floating Left VeriFlow Dock Rail ---- */}
      <aside className="fixed left-3.5 top-1/2 z-30 hidden -translate-y-1/2 flex-col items-center gap-2 rounded-2xl border border-slate-200/90 bg-white/90 p-2 shadow-[0_12px_32px_-8px_rgba(15,23,42,0.10)] backdrop-blur xl:flex">
        <button
          onClick={() => setViewMode("studio")}
          title="Code Studio"
          className={`flex h-10 w-10 items-center justify-center rounded-xl text-sm font-semibold transition ${
            viewMode === "studio"
              ? "veriflow-btn text-white"
              : "text-slate-500 hover:bg-violet-50 hover:text-violet-700"
          }`}
        >
          ⌂
        </button>
        <span className="h-1 w-1 rounded-full bg-slate-200" />
        <button
          onClick={() => setViewMode(viewMode === "picker" ? "studio" : "picker")}
          title="Benchmark Problem Picker"
          className={`flex h-10 w-10 items-center justify-center rounded-xl text-sm font-semibold transition ${
            viewMode === "picker"
              ? "veriflow-btn text-white"
              : "text-slate-500 hover:bg-violet-50 hover:text-violet-700"
          }`}
        >
          ▤
        </button>
        <span className="h-1 w-1 rounded-full bg-slate-200" />
        <button
          onClick={() => {
            setViewMode("studio");
            setAiConfig((prev) => ({ ...prev, enabled: !prev.enabled }));
          }}
          title="Toggle Neuro-Symbolic CEGIS AI"
          className={`flex h-10 w-10 items-center justify-center rounded-xl text-sm font-semibold transition ${
            aiConfig.enabled
              ? "bg-purple-100 text-purple-700 ring-1 ring-purple-300"
              : "text-slate-500 hover:bg-violet-50 hover:text-violet-700"
          }`}
        >
          ✦
        </button>
        <span className="h-1 w-1 rounded-full bg-slate-200" />
        <button
          onClick={() => setShowArchModal((v) => !v)}
          title="Pipeline Architecture & Verification Protocol"
          className={`flex h-10 w-10 items-center justify-center rounded-xl text-sm font-semibold transition ${
            showArchModal
              ? "bg-violet-100 text-violet-700 ring-1 ring-violet-300"
              : "text-slate-500 hover:bg-violet-50 hover:text-violet-700"
          }`}
        >
          ⓘ
        </button>
      </aside>

      {/* ---- Top VeriFlow Navigation Bar ---- */}
      <header className="sticky top-0 z-20 border-b border-slate-200/80 bg-white/85 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1440px] items-center justify-between px-6 py-3">
          {/* Brand Wordmark */}
          <div className="flex items-center gap-3">
            <div className="veriflow-btn flex h-9 w-9 items-center justify-center rounded-xl text-white">
              <svg viewBox="0 0 20 20" fill="none" className="h-5 w-5" aria-hidden>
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
              <span className="rounded-full border border-violet-200 bg-violet-50 px-2.5 py-0.5 text-[11px] font-semibold tracking-wide text-violet-700">
                Optimize
              </span>
            </div>
          </div>

          {/* Right Status Pills (matching VeriFlow's top-right connected pills) */}
          <div className="flex items-center gap-2.5 text-xs">
            <div
              className={`flex items-center gap-2 rounded-full border px-3.5 py-1.5 font-medium ${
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
                  ? `Verifying… ${(elapsed / 1000).toFixed(1)}s`
                  : status === "ready"
                  ? "Wasm Python 3.12 connected"
                  : statusMessage}
              </span>
            </div>

            <button
              onClick={() => setAiConfig((prev) => ({ ...prev, enabled: !prev.enabled }))}
              className={`hidden items-center gap-1.5 rounded-full border px-3 py-1.5 font-medium transition sm:flex ${
                aiConfig.enabled
                  ? "border-purple-200 bg-purple-50 text-purple-700"
                  : "border-slate-200 bg-slate-50 text-slate-500 hover:border-violet-200 hover:text-violet-700"
              }`}
            >
              <span>✦</span>
              <span>{aiConfig.enabled ? `CEGIS · ${aiConfig.model}` : "CEGIS AI · Off"}</span>
            </button>

            <div className="hidden items-center gap-2 rounded-full border border-violet-200/80 bg-violet-50/60 py-1 pr-3 pl-1.5 md:flex">
              <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[#7C3AED] text-[11px] font-bold text-white">
                O
              </span>
              <span className="text-[11px] font-semibold tracking-wide text-slate-700">PERF MODULE</span>
            </div>
          </div>
        </div>

        {/* ---- 6-Stage VeriFlow Horizontal Pipeline Stepper ---- */}
        <div className="border-t border-slate-100 bg-white/70">
          <div className="mx-auto flex max-w-[1440px] items-center justify-start gap-2 overflow-x-auto px-6 py-2.5 lg:justify-center">
            {PIPELINE_STEPS.map((st, idx) => {
              const isSkippedCegis = st.id === "cegis" && !aiConfig.enabled;
              const done = !isSkippedCegis && (result?.ok ? true : running && idx < activeStageIdx);
              const current = !isSkippedCegis && !result?.ok && idx === activeStageIdx;

              return (
                <div key={st.id} className="flex shrink-0 items-center gap-2">
                  <div
                    className={`flex items-center gap-2.5 rounded-2xl px-3 py-1.5 transition ${
                      current
                        ? "border border-violet-200 bg-white shadow-[0_4px_16px_-4px_rgba(124,58,237,0.18)]"
                        : done
                        ? "border border-emerald-200/80 bg-emerald-50/40"
                        : "border border-transparent opacity-65"
                    }`}
                  >
                    <div
                      className={`flex h-8 w-8 items-center justify-center rounded-xl font-mono text-xs font-bold ${
                        current
                          ? "veriflow-btn text-white"
                          : done
                          ? "bg-emerald-500 text-white"
                          : "bg-slate-100 text-slate-400"
                      }`}
                    >
                      {done && !current ? "✓" : st.icon}
                    </div>
                    <div className="leading-tight">
                      <div
                        className={`text-xs font-semibold ${
                          current ? "text-slate-900" : done ? "text-emerald-900" : "text-slate-500"
                        }`}
                      >
                        {st.title}
                      </div>
                      <div className="text-[10.5px] text-slate-400">
                        {isSkippedCegis ? "Opt-in" : st.subtitle}
                      </div>
                    </div>
                  </div>
                  {idx < PIPELINE_STEPS.length - 1 && (
                    <div className={`h-px w-6 ${idx < activeStageIdx ? "bg-violet-300" : "bg-slate-200"}`} />
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </header>

      {/* ---- VeriFlow Hero Banner & Segmented Mode Switcher ---- */}
      <section className="mx-auto max-w-[1440px] px-6 pt-8 pb-4 text-center xl:pl-16">
        <div className="inline-flex items-center gap-2 rounded-full border border-slate-200/90 bg-white px-4 py-1 text-[11.5px] font-medium text-slate-600 shadow-2xs">
          <span className="h-1.5 w-1.5 rounded-full bg-[#7C3AED]" />
          <span>Source → Contracts → Growth Fit → Compiler Rewrite → CEGIS → A/A Proof</span>
        </div>

        <h1 className="font-display mx-auto mt-4 max-w-2xl text-3xl font-extrabold tracking-tight text-slate-950 sm:text-[40px] sm:leading-[1.12]">
          Optimize Python code you can <span className="text-[#8B5CF6]">actually trust.</span>
        </h1>
        <p className="mx-auto mt-2.5 max-w-2xl text-sm leading-relaxed text-slate-500">
          Submit any Python module once. VeriFlow infers input contracts, proves behavioral equivalence across adversarial
          runs, and ships rewrites only when A/A-controlled benchmarks confirm a real speedup.
        </p>

        {/* Segmented Switcher (matching VeriFlow's Freeform Prompt | Benchmark Problem Picker) */}
        <div className="mt-6 inline-flex flex-wrap items-center justify-center gap-1.5 rounded-full border border-slate-200/90 bg-white p-1.5 shadow-xs">
          <button
            onClick={() => setViewMode("studio")}
            className={`flex items-center gap-2 rounded-full px-5 py-2 text-xs font-semibold transition ${
              viewMode === "studio"
                ? "veriflow-btn text-white"
                : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
            }`}
          >
            <span>✎</span>
            <span>Freeform Python / Optimizer</span>
          </button>
          <button
            onClick={() => setViewMode("picker")}
            className={`flex items-center gap-2 rounded-full px-5 py-2 text-xs font-semibold transition ${
              viewMode === "picker"
                ? "veriflow-btn text-white"
                : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
            }`}
          >
            <span>▤</span>
            <span>Benchmark Problem Picker ({EXAMPLES.length} problems)</span>
          </button>
        </div>
      </section>

      {/* ---- Optional Architecture Drawer ---- */}
      {showArchModal && (
        <div className="mx-auto mb-4 max-w-[1440px] px-6 xl:pl-16">
          <div className="veriflow-card rounded-2xl p-5 text-xs text-slate-600">
            <div className="mb-2 flex items-center justify-between">
              <span className="font-display text-sm font-bold text-slate-900">
                VeriFlow · Optimize — 6-Stage Verification &amp; Superoptimization Architecture
              </span>
              <button
                onClick={() => setShowArchModal(false)}
                className="rounded-full border border-slate-200 px-2.5 py-0.5 text-[11px] text-slate-500 hover:bg-slate-50"
              >
                Close ✕
              </button>
            </div>
            <ol className="grid gap-3 sm:grid-cols-3">
              <li className="rounded-xl border border-slate-100 bg-slate-50/70 p-3">
                <b className="text-slate-900">1. Static Big-O &amp; Contract Inference</b> — AST loop nesting, amortized
                monotonic-deque analysis, recursion branching, and literal/domain extraction synthesize worst-case inputs.
              </li>
              <li className="rounded-xl border border-slate-100 bg-slate-50/70 p-3">
                <b className="text-slate-900">2. Deterministic Compiler Passes</b> — Interprocedural helper inlining,
                module-constant pruning, single-pass loop fusion, algorithmic templates, and C-pushdown string/sequence idioms.
              </li>
              <li className="rounded-xl border border-slate-100 bg-slate-50/70 p-3">
                <b className="text-slate-900">3. CEGIS AI + A/A Referee</b> — Optional OpenAI/Ollama synthesis inside an AST
                sandbox with counterexample repair; rewrites ship only if 100+ diff runs match and interleaved A/B clears noise.
              </li>
            </ol>
          </div>
        </div>
      )}

      {/* ---- Main Content: Either Benchmark Problem Picker OR Two-Column Studio ---- */}
      {viewMode === "picker" ? (
        <main className="mx-auto max-w-[1440px] px-6 py-4 pb-16 xl:pl-16">
          <div className="veriflow-card rounded-3xl p-6">
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="font-display text-base font-bold text-slate-900">Benchmark Problem Corpus</h2>
                <p className="text-xs text-slate-500">
                  Select a canonical Python bottleneck to load into VeriFlow · Optimize and verify end-to-end.
                </p>
              </div>
              <div className="flex flex-wrap gap-1.5 text-xs">
                {(["All", "Algorithmic", "Compiler Passes", "C-Pushdown", "Control"] as const).map((cat) => (
                  <button
                    key={cat}
                    onClick={() => setPickerFilter(cat)}
                    className={`rounded-full px-3.5 py-1 font-semibold transition ${
                      pickerFilter === cat
                        ? "bg-violet-600 text-white"
                        : "border border-slate-200 bg-slate-50 text-slate-600 hover:border-violet-200 hover:text-violet-700"
                    }`}
                  >
                    {cat}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {filteredExamples.map((ex) => (
                <button
                  key={ex.name}
                  onClick={() => {
                    setCode(ex.code);
                    setViewMode("studio");
                  }}
                  className="group flex flex-col justify-between rounded-2xl border border-slate-200/90 bg-slate-50/50 p-4 text-left transition hover:border-violet-300 hover:bg-white hover:shadow-md"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="rounded-full bg-violet-100 px-2.5 py-0.5 text-[10px] font-semibold text-violet-700">
                        {ex.category}
                      </span>
                      <span className="font-mono text-[11px] font-semibold text-emerald-700">{ex.badge}</span>
                    </div>
                    <div className="mt-2.5 text-sm font-bold text-slate-900 group-hover:text-violet-700">{ex.name}</div>
                    <pre className="mt-2 line-clamp-3 overflow-hidden rounded-lg bg-[#131127] p-2.5 font-mono text-[11px] text-slate-200">
                      {ex.code.trim()}
                    </pre>
                  </div>
                  <div className="mt-3 text-xs font-semibold text-violet-600 group-hover:translate-x-0.5 transition">
                    Load into Studio →
                  </div>
                </button>
              ))}
            </div>
          </div>
        </main>
      ) : (
        <main className="mx-auto grid max-w-[1440px] gap-6 px-6 py-4 pb-16 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] xl:pl-16">
          {/* ---- Left Column: VeriFlow Source Card & Controls ---- */}
          <section className="space-y-4 lg:self-start">
            <div className="veriflow-card rounded-3xl p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="font-display text-sm font-bold text-slate-900">Python Source Module</h2>
                  <p className="text-[11.5px] text-slate-400">
                    Define functions and optional top-level calls · Press Ctrl/⌘ + Enter to verify &amp; optimize
                  </p>
                </div>
                <div className="flex items-center gap-2 text-xs">
                  <select
                    className="max-w-[190px] truncate rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5 font-medium text-slate-700 outline-none hover:border-violet-300"
                    value=""
                    onChange={(e) => {
                      const ex = EXAMPLES.find((x) => x.name === e.target.value);
                      if (ex) setCode(ex.code);
                    }}
                  >
                    <option value="" disabled>
                      Quick template…
                    </option>
                    {EXAMPLES.map((ex) => (
                      <option key={ex.name} value={ex.name}>
                        {ex.name}
                      </option>
                    ))}
                  </select>
                  <button
                    onClick={() => setCode("")}
                    className="rounded-full border border-slate-200 bg-white px-3 py-1.5 font-medium text-slate-500 hover:border-slate-300 hover:text-slate-800"
                  >
                    Clear
                  </button>
                </div>
              </div>

              <CodeEditor
                value={code}
                onChange={setCode}
                onRun={() => canRun && analyze(code, hints, stdin, aiConfig)}
                placeholder={
                  "# e.g. Paste any slow Python function or competitive solution...\n# VeriFlow extracts parameter shapes, proves equivalence, and benchmarks speedups.\n\ndef two_sum(nums, target):\n    ..."
                }
                minHeight={340}
              />

              {/* Contract Seed Hints & Stdin */}
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="text-xs font-semibold text-slate-700">
                  Contract Seed Calls <span className="font-normal text-slate-400">(optional)</span>
                  <textarea
                    value={hints}
                    onChange={(e) => setHints(e.target.value)}
                    placeholder={"solve([1, 2, 3], 5)\ncount_pairs([3, 1], -2)"}
                    spellCheck={false}
                    className="mt-1.5 h-18 w-full resize-y rounded-xl border border-slate-200 bg-slate-50/70 p-2.5 font-mono text-[12px] text-slate-800 placeholder:text-slate-400 focus:border-violet-400 focus:bg-white outline-none"
                  />
                </label>
                <label className="text-xs font-semibold text-slate-700">
                  Program Stdin <span className="font-normal text-slate-400">(paired I/O check)</span>
                  <textarea
                    value={stdin}
                    onChange={(e) => setStdin(e.target.value)}
                    placeholder={"5 6\n1 5 3 3 3"}
                    spellCheck={false}
                    className="mt-1.5 h-18 w-full resize-y rounded-xl border border-slate-200 bg-slate-50/70 p-2.5 font-mono text-[12px] text-slate-800 placeholder:text-slate-400 focus:border-violet-400 focus:bg-white outline-none"
                  />
                </label>
              </div>

              {/* Neuro-Symbolic CEGIS AI Synthesis Panel */}
              <div
                className={`rounded-2xl border p-3.5 text-xs transition ${
                  aiConfig.enabled
                    ? "border-violet-200 bg-violet-50/50"
                    : "border-slate-200/80 bg-slate-50/60"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <label className="flex cursor-pointer items-center gap-2 font-semibold text-slate-800">
                    <input
                      type="checkbox"
                      checked={aiConfig.enabled}
                      onChange={(e) => setAiConfig((prev) => ({ ...prev, enabled: e.target.checked }))}
                      className="h-4 w-4 accent-[#7C3AED]"
                    />
                    <span>✦ Neuro-Symbolic AI Repair &amp; Synthesis (CEGIS)</span>
                  </label>
                  <span className="rounded-full bg-white px-2.5 py-0.5 font-mono text-[10.5px] font-medium text-violet-700 ring-1 ring-slate-200/80">
                    {aiConfig.enabled ? `${aiConfig.model} · ≤${aiConfig.maxRounds}R` : "Deterministic only"}
                  </span>
                </div>

                {aiConfig.enabled && (
                  <div className="mt-3 space-y-2.5 border-t border-violet-200/60 pt-3 text-[11px] text-slate-600">
                    <p>
                      Deterministic compiler passes run first. Remaining bottlenecks enter bounded CEGIS repair rounds:
                      every LLM candidate is AST-sandboxed, tested on 120+ inputs, and accepted <b>only</b> if ≥ 1.15× faster.
                    </p>
                    <div className="grid gap-2 sm:grid-cols-3">
                      <label className="block font-medium text-slate-700">
                        Provider
                        <select
                          value={aiConfig.provider}
                          onChange={(e) => {
                            const p = e.target.value as AIConfig["provider"];
                            const preset = AI_PRESETS[p];
                            setAiConfig((prev) => ({
                              ...prev,
                              provider: p,
                              baseUrl: preset.baseUrl,
                              model: preset.defaultModel,
                            }));
                          }}
                          className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-slate-800 outline-none focus:border-violet-400"
                        >
                          {(Object.keys(AI_PRESETS) as AIConfig["provider"][]).map((k) => (
                            <option key={k} value={k}>
                              {AI_PRESETS[k].label}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label className="block font-medium text-slate-700">
                        Model
                        <input
                          type="text"
                          value={aiConfig.model}
                          onChange={(e) => setAiConfig((prev) => ({ ...prev, model: e.target.value }))}
                          placeholder="qwen2.5-coder:7b"
                          className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 font-mono text-slate-800 outline-none focus:border-violet-400"
                        />
                      </label>
                      <label className="block font-medium text-slate-700">
                        Scope &amp; Rounds
                        <div className="mt-1 flex gap-1">
                          <select
                            value={aiConfig.mode}
                            onChange={(e) => setAiConfig((prev) => ({ ...prev, mode: e.target.value as AIConfig["mode"] }))}
                            className="w-2/3 rounded-lg border border-slate-200 bg-white px-1.5 py-1.5 text-slate-800 outline-none"
                          >
                            <option value="smart">Smart</option>
                            <option value="always">Always</option>
                          </select>
                          <select
                            value={aiConfig.maxRounds}
                            onChange={(e) => setAiConfig((prev) => ({ ...prev, maxRounds: Number(e.target.value) }))}
                            className="w-1/3 rounded-lg border border-slate-200 bg-white px-1.5 py-1.5 font-mono text-slate-800 outline-none"
                          >
                            <option value={1}>1R</option>
                            <option value={2}>2R</option>
                            <option value={3}>3R</option>
                          </select>
                        </div>
                      </label>
                    </div>
                    <div className="grid gap-2 sm:grid-cols-2">
                      <label className="block font-medium text-slate-700">
                        Base URL
                        <input
                          type="text"
                          value={aiConfig.baseUrl}
                          onChange={(e) => setAiConfig((prev) => ({ ...prev, baseUrl: e.target.value }))}
                          placeholder="http://localhost:11434/v1"
                          className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 font-mono text-slate-800 outline-none focus:border-violet-400"
                        />
                      </label>
                      <label className="block font-medium text-slate-700">
                        API Key <span className="font-normal text-slate-400">(session only)</span>
                        <input
                          type="password"
                          value={aiConfig.apiKey}
                          onChange={(e) => setAiConfig((prev) => ({ ...prev, apiKey: e.target.value }))}
                          placeholder={AI_PRESETS[aiConfig.provider].needsKey ? "sk-..." : "Not needed for local Ollama"}
                          className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 font-mono text-slate-800 outline-none focus:border-violet-400"
                        />
                      </label>
                    </div>
                  </div>
                )}
              </div>

              {result?.stdin_hint && (
                <div className="rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2 text-xs font-medium text-amber-800">
                  ⚠ {result.stdin_hint}
                </div>
              )}

              {/* Primary CTA Row */}
              <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                {running ? (
                  <button
                    onClick={cancel}
                    className="rounded-full border border-rose-300 bg-rose-50 px-6 py-2.5 text-sm font-semibold text-rose-700 transition hover:bg-rose-100"
                  >
                    Cancel Run
                  </button>
                ) : (
                  <button
                    onClick={() => analyze(code, hints, stdin, aiConfig)}
                    disabled={!canRun}
                    className="veriflow-btn rounded-full px-6 py-2.5 text-sm font-semibold text-white transition disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    {status === "booting"
                      ? "Booting Wasm CPython…"
                      : aiConfig.enabled
                      ? "Verify, Optimize & Synthesize →"
                      : "Verify & Optimize →"}
                  </button>
                )}
                <span className="text-[11px] text-slate-400">
                  Isolated WebAssembly CPython 3.12 sandbox
                </span>
              </div>
            </div>

            <ProgressLog log={log} running={running} />
          </section>

          {/* ---- Right Column: VeriFlow Verification & Performance Proof ---- */}
          <section className="min-w-0">
            {error && (
              <div className="mb-4 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-900 shadow-2xs">
                <div className="font-semibold">Verification Pipeline Error</div>
                <pre className="mt-1.5 whitespace-pre-wrap font-mono text-xs text-rose-700">{error}</pre>
              </div>
            )}
            {result && result.ok ? (
              <ResultsBoundary resetKey={code}>
                <Results r={result} />
              </ResultsBoundary>
            ) : running ? (
              <div className="veriflow-card flex h-[460px] flex-col items-center justify-center gap-3.5 rounded-3xl p-8 text-center">
                <div className="h-10 w-10 animate-spin rounded-full border-3 border-violet-100 border-t-[#7C3AED]" />
                <div className="font-display text-base font-bold text-slate-900">Running VeriFlow Optimization Loop…</div>
                <div className="max-w-md font-mono text-xs text-violet-700">{log[log.length - 1]?.message}</div>
              </div>
            ) : (
              !error && (
                <div className="veriflow-card flex h-[460px] flex-col items-center justify-center rounded-3xl p-8 text-center">
                  <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-violet-50 text-2xl text-violet-600 ring-1 ring-violet-200/70">
                    ⚡
                  </div>
                  <h3 className="font-display mt-4 text-lg font-bold text-slate-900">
                    Ready to verify &amp; accelerate your Python code
                  </h3>
                  <p className="mt-1.5 max-w-md text-xs leading-relaxed text-slate-500">
                    Paste a function on the left or pick a problem from the{" "}
                    <button
                      onClick={() => setViewMode("picker")}
                      className="font-semibold text-violet-700 underline decoration-violet-300 underline-offset-2 hover:text-violet-900"
                    >
                      Benchmark Corpus Picker
                    </button>
                    . Every speedup claim is backed by 100+ differential equivalence checks and interleaved A/A noise controls.
                  </p>
                  <div className="mt-6 flex flex-wrap justify-center gap-6 border-t border-slate-100 pt-5 text-left">
                    <div>
                      <div className="font-display text-xl font-extrabold text-slate-900">28</div>
                      <div className="text-[11px] text-slate-400">verified compiler passes</div>
                    </div>
                    <div>
                      <div className="font-display text-xl font-extrabold text-slate-900">100+</div>
                      <div className="text-[11px] text-slate-400">adversarial diff runs</div>
                    </div>
                    <div>
                      <div className="font-display text-xl font-extrabold text-slate-900">≤ 5%</div>
                      <div className="text-[11px] text-slate-400">A/A noise tolerance</div>
                    </div>
                  </div>
                </div>
              )
            )}
          </section>
        </main>
      )}
    </div>
  );
}
