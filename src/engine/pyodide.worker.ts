/// <reference lib="webworker" />
import enginePart1 from "./engine_01_foundation.py?raw";
import enginePart2 from "./engine_02_runtime.py?raw";
import enginePart3 from "./engine_03_rules.py?raw";
import enginePart4 from "./engine_04_optimize.py?raw";
import enginePart5 from "./engine_05_pipeline.py?raw";
import type { AIConfig, Change, PipelineResult, WorkerIn, WorkerOut } from "./types";

const ENGINE_PARTS = [enginePart1, enginePart2, enginePart3, enginePart4, enginePart5];

const PYODIDE_VERSION = "0.26.4";
const PYODIDE_BASE = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;

// eslint-disable-next-line @typescript-eslint/no-explicit-any
let pyodide: any = null;
// eslint-disable-next-line @typescript-eslint/no-explicit-any
let loading: Promise<any> | null = null;

function post(msg: WorkerOut) {
  (self as unknown as Worker).postMessage(msg);
}

interface ChatMessage {
  role: "system" | "user" | "assistant";
  content: string;
}

async function callOpenAICompat(ai: AIConfig, messages: ChatMessage[]): Promise<string> {
  const base = (ai.baseUrl || "http://localhost:11434/v1").trim().replace(/\/+$/, "");
  const url = base.endsWith("/chat/completions") ? base : `${base}/chat/completions`;
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (ai.apiKey && ai.apiKey.trim()) {
    headers["Authorization"] = `Bearer ${ai.apiKey.trim()}`;
  }
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 45_000);
  try {
    const resp = await fetch(url, {
      method: "POST",
      headers,
      body: JSON.stringify({
        model: ai.model.trim() || "qwen2.5-coder:7b",
        messages,
        temperature: 0.2,
        max_tokens: 1600,
      }),
      signal: ctrl.signal,
    });
    if (!resp.ok) {
      const errText = await resp.text().catch(() => "");
      throw new Error(`HTTP ${resp.status}: ${errText.slice(0, 200) || resp.statusText}`);
    }
    const data = (await resp.json()) as { choices?: { message?: { content?: string } }[] };
    return data.choices?.[0]?.message?.content ?? "";
  } finally {
    clearTimeout(timer);
  }
}

async function ensurePyodide() {
  if (pyodide) return pyodide;
  if (!loading) {
    loading = (async () => {
      post({ type: "status", message: "Downloading Python runtime (Pyodide / WebAssembly)…" });
      // Hide the import from the bundler – it must be resolved at runtime from the CDN.
      const dynamicImport = new Function("u", "return import(u)") as (u: string) => Promise<{
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        loadPyodide: (opts: { indexURL: string }) => Promise<any>;
      }>;
      const mod = await dynamicImport(PYODIDE_BASE + "pyodide.mjs");
      post({ type: "status", message: "Instantiating CPython 3.12 in WebAssembly…" });
      const py = await mod.loadPyodide({ indexURL: PYODIDE_BASE });
      post({ type: "status", message: "Loading analysis & optimization engine…" });
      py.globals.set("js_progress", (s: string) => {
        try {
          post({ type: "progress", data: JSON.parse(s) });
        } catch {
          /* ignore */
        }
      });
      for (const part of ENGINE_PARTS) {
        py.runPython(part);
      }
      pyodide = py;
      return py;
    })();
  }
  return loading;
}

self.onmessage = async (e: MessageEvent<WorkerIn>) => {
  const msg = e.data;
  try {
    if (msg.type === "init") {
      await ensurePyodide();
      post({ type: "ready" });
      return;
    }
    if (msg.type === "analyze") {
      const py = await ensurePyodide();
      const stdin = msg.stdin ?? "";
      const hints = msg.hints ?? "";

      const run = py.globals.get("run_pipeline");
      const baseJson: string = run(msg.code, stdin, hints);
      run.destroy?.();
      const parsed: unknown = JSON.parse(baseJson);
      if (!parsed || typeof parsed !== "object" || typeof (parsed as { ok?: unknown }).ok !== "boolean") {
        throw new Error("Engine returned an invalid result payload.");
      }
      let finalResult = parsed as PipelineResult;

      if (msg.ai?.enabled && finalResult.ok) {
        const aiCfg = msg.ai;
        const modelLabel = aiCfg.model.trim() || "AI";
        const maxRounds = Math.min(3, Math.max(1, aiCfg.maxRounds || 2));

        const buildTasks = py.globals.get("build_ai_synthesis_tasks_json");
        const planJson: string = buildTasks(msg.code, baseJson, aiCfg.mode || "smart");
        buildTasks.destroy?.();
        const plan = JSON.parse(planJson) as {
          tasks?: {
            fn_name: string;
            initial_messages: ChatMessage[];
            [k: string]: unknown;
          }[];
          post_deterministic_source?: string;
        };

        const tasks = plan.tasks ?? [];
        if (tasks.length === 0) {
          post({
            type: "progress",
            data: {
              stage: "ai",
              message: "CEGIS skipped — deterministic passes already reduced all eligible functions.",
            },
          });
          finalResult = {
            ...finalResult,
            ai_synthesis: {
              enabled: true,
              model: modelLabel,
              mode: aiCfg.mode,
              tasks_considered: 0,
              rounds_used: 0,
              candidates_tested: 0,
              accepted_count: 0,
              rejected_count: 0,
              repaired_via_cegis: 0,
              note: "Deterministic passes already optimized all eligible functions to O(1)/O(log n).",
            },
          };
        } else {
          let currentSrc = plan.post_deterministic_source ?? finalResult.optimized.code;
          const aiChanges: Change[] = [];
          let roundsUsed = 0;
          let candsTested = 0;
          let acceptedCount = 0;
          let repairedCount = 0;
          let apiError: string | undefined;

          for (const task of tasks) {
            if (apiError) break;
            const history: unknown[] = [];
            for (let rnum = 1; rnum <= maxRounds; rnum++) {
              roundsUsed++;
              let messages: ChatMessage[] = task.initial_messages;
              if (rnum > 1) {
                const buildMsgs = py.globals.get("build_cegis_messages_json");
                const msgsJson: string = buildMsgs(JSON.stringify(task), JSON.stringify(history));
                buildMsgs.destroy?.();
                messages = JSON.parse(msgsJson) as ChatMessage[];
              }
              post({
                type: "progress",
                data: {
                  stage: "ai",
                  message:
                    rnum === 1
                      ? `CEGIS (${modelLabel}) proposing candidates for \`${task.fn_name}\` (round 1/${maxRounds})…`
                      : `CEGIS (${modelLabel}) counterexample-guided repair on \`${task.fn_name}\` (round ${rnum}/${maxRounds})…`,
                },
              });

              let rawReply = "";
              try {
                rawReply = await callOpenAICompat(aiCfg, messages);
              } catch (llmErr) {
                apiError = llmErr instanceof Error ? llmErr.message : String(llmErr);
                post({
                  type: "progress",
                  data: {
                    stage: "error",
                    message: `AI endpoint error (${apiError}) — keeping verified deterministic result.`,
                  },
                });
                break;
              }

              const verifyFn = py.globals.get("verify_ai_round_json");
              const verJson: string = verifyFn(currentSrc, task.fn_name, rawReply, stdin, hints, modelLabel, rnum);
              verifyFn.destroy?.();
              const ver = JSON.parse(verJson) as {
                accepted: boolean;
                new_source: string;
                changes?: Change[];
                candidates_tested?: number;
                feedback?: unknown;
              };
              candsTested += ver.candidates_tested ?? 0;
              if (ver.changes?.length) {
                aiChanges.push(...ver.changes);
              }
              if (ver.accepted) {
                currentSrc = ver.new_source;
                acceptedCount++;
                if (rnum > 1) repairedCount++;
                break;
              }
              if (ver.feedback) {
                history.push(ver.feedback);
              }
            }
          }

          const aiMeta = {
            enabled: true,
            model: modelLabel,
            mode: aiCfg.mode,
            tasks_considered: tasks.length,
            rounds_used: roundsUsed,
            candidates_tested: candsTested,
            accepted_count: acceptedCount,
            rejected_count: aiChanges.filter((c) => c.status === "rejected").length,
            repaired_via_cegis: repairedCount,
            ...(apiError ? { error: apiError } : {}),
          };

          const finalizeFn = py.globals.get("finalize_ai_pipeline_json");
          const finalJson: string = finalizeFn(
            msg.code,
            currentSrc,
            baseJson,
            JSON.stringify(aiChanges),
            JSON.stringify(aiMeta),
            stdin,
            hints
          );
          finalizeFn.destroy?.();
          finalResult = JSON.parse(finalJson) as PipelineResult;
        }
      }

      post({ type: "result", id: msg.id, result: finalResult });
    }
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    post({ type: "error", id: msg.type === "analyze" ? msg.id : undefined, message });
  }
};
