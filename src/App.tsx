import { useEffect, useState } from "react";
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

const EXAMPLES: { name: string; code: string }[] = [
  {
    name: "Recursive Fibonacci",
    code: `def fib(n):
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)

print(fib(22))
`,
  },
  {
    name: "Two-sum (nested loops)",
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
    name: "Sliding window maximum (O(n*k) -> O(n))",
    code: `def max_sliding_window(nums, k):
    out = []
    for i in range(len(nums) - k + 1):
        out.append(max(nums[i:i + k]))
    return out

print(max_sliding_window([1, 3, -1, -3, 5, 3, 6, 7], 3))
`,
  },
  {
    name: "Two-sum via helper (inlining -> hash map)",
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
    name: "Chained filter + map (loop fusion)",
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
    name: "Bracket balance (string scan)",
    code: `def correct_bracketing(brackets: str) -> bool:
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
    name: "Max subarray (brute force -> Kadane)",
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
    name: "Count subarrays with sum = target",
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
    name: "Longest increasing subsequence",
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
    name: "Subarray sum equals K",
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
    name: "Palindrome check (string concats)",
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
`,
  },
  {
    name: "Already optimal (expect 1.00x)",
    code: `def solve_prefix(arr, mod=1000000007):
    total = 0
    for x in arr:
        total = (total + x) % mod
    return total

print(solve_prefix([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]))
`,
  },
];

export default function App() {
  const [code, setCode] = useState("");
  const [hints, setHints] = useState("");
  const [stdin, setStdin] = useState("");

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
              <div className="flex items-center gap-2 text-xs">
                <select
                  className="max-w-[220px] truncate rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 font-medium text-slate-700 outline-none hover:border-violet-300"
                  value=""
                  onChange={(e) => {
                    const ex = EXAMPLES.find((x) => x.name === e.target.value);
                    if (ex) setCode(ex.code);
                  }}
                >
                  <option value="" disabled>
                    Load example…
                  </option>
                  {EXAMPLES.map((ex) => (
                    <option key={ex.name} value={ex.name}>
                      {ex.name}
                    </option>
                  ))}
                </select>
                <button
                  onClick={() => setCode("")}
                  className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 font-medium text-slate-500 hover:border-slate-300 hover:text-slate-800"
                >
                  Clear
                </button>
              </div>
            </div>

            <CodeEditor
              value={code}
              onChange={setCode}
              onRun={() => canRun && analyze(code, hints, stdin, aiConfig)}
              placeholder={"# Paste Python code here.\n# Press Ctrl/Cmd + Enter to optimize."}
              minHeight={360}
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

            {/* Optional AI Fallback */}
            <div
              className={`rounded-xl border p-3 text-xs transition ${
                aiConfig.enabled ? "border-violet-200 bg-violet-50/40" : "border-slate-200/80 bg-slate-50/60"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <label className="flex cursor-pointer items-center gap-2 font-semibold text-slate-800">
                  <input
                    type="checkbox"
                    checked={aiConfig.enabled}
                    onChange={(e) => setAiConfig((prev) => ({ ...prev, enabled: e.target.checked }))}
                    className="h-3.5 w-3.5 accent-[#7C3AED]"
                  />
                  <span>External LLM fallback (optional)</span>
                </label>
                <span className="font-mono text-[10.5px] text-slate-500">
                  {aiConfig.enabled ? `${aiConfig.model}` : "Static rules only"}
                </span>
              </div>

              {aiConfig.enabled && (
                <div className="mt-3 space-y-2.5 border-t border-violet-200/60 pt-2.5 text-[11px] text-slate-600">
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
                        className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1 text-slate-800 outline-none focus:border-violet-400"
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
                        className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1 font-mono text-slate-800 outline-none focus:border-violet-400"
                      />
                    </label>
                    <label className="block font-medium text-slate-700">
                      Scope &amp; Rounds
                      <div className="mt-1 flex gap-1">
                        <select
                          value={aiConfig.mode}
                          onChange={(e) => setAiConfig((prev) => ({ ...prev, mode: e.target.value as AIConfig["mode"] }))}
                          className="w-2/3 rounded-lg border border-slate-200 bg-white px-1.5 py-1 text-slate-800 outline-none"
                        >
                          <option value="smart">Unresolved</option>
                          <option value="always">All functions</option>
                        </select>
                        <select
                          value={aiConfig.maxRounds}
                          onChange={(e) => setAiConfig((prev) => ({ ...prev, maxRounds: Number(e.target.value) }))}
                          className="w-1/3 rounded-lg border border-slate-200 bg-white px-1.5 py-1 font-mono text-slate-800 outline-none"
                        >
                          <option value={1}>1</option>
                          <option value={2}>2</option>
                          <option value={3}>3</option>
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
                        className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1 font-mono text-slate-800 outline-none focus:border-violet-400"
                      />
                    </label>
                    <label className="block font-medium text-slate-700">
                      API Key <span className="font-normal text-slate-400">(session only)</span>
                      <input
                        type="password"
                        value={aiConfig.apiKey}
                        onChange={(e) => setAiConfig((prev) => ({ ...prev, apiKey: e.target.value }))}
                        placeholder={AI_PRESETS[aiConfig.provider].needsKey ? "sk-..." : "Optional"}
                        className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1 font-mono text-slate-800 outline-none focus:border-violet-400"
                      />
                    </label>
                  </div>
                </div>
              )}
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
                  onClick={() => analyze(code, hints, stdin, aiConfig)}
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
              <div className="text-sm font-semibold text-slate-800">Analyzing and benchmarking…</div>
              <div className="max-w-md font-mono text-xs text-slate-500">{log[log.length - 1]?.message}</div>
            </div>
          ) : (
            !error && (
              <div className="veriflow-card flex h-[420px] flex-col items-center justify-center rounded-2xl p-8 text-center">
                <div className="text-sm font-semibold text-slate-700">No analysis run yet</div>
                <p className="mt-1.5 max-w-md text-xs leading-relaxed text-slate-500">
                  Paste Python source or load an example on the left, then click Optimize to view static complexity,
                  measured growth curves, differential verification, and the rewritten code.
                </p>
              </div>
            )
          )}
        </section>
      </main>
    </div>
  );
}
