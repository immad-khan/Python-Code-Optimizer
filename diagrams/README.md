# VeriFlow Diagrams & Plain-English Optimization Guide

This folder contains the synchronized **draw.io (`.drawio` XML)** diagrams for the **VeriFlow Python Code Optimizer**, plus a plain-English guide explaining **what happens step-by-step when you enter Python code** and **every single rule (`40` rules across `5` phases)** with the exact safety check that protects your output.

---

## 1. What Happens When Code Is Entered? (In Very Easy English)

When you type or paste Python code and click **Optimize**, VeriFlow runs **7 steps** completely locally (no LLMs, no cloud APIs, zero presets):

1. **Parse & Understand Your Code (`engine_01_foundation.py`)**: VeriFlow checks that your Python syntax is valid, finds all top-level functions and `class Solution:` methods, figures out each parameter's shape (`int`, `list`, `floatlist`, `str`, `matrix`, or small `exp_int <= 5` for `2^n` code), and computes static Big-O time and space complexity.
2. **Pre-Check Safety Before Touching Code (`gate_candidate` in `engine_03_rules.py`)**: Before any rule can touch a function, VeriFlow checks whether the function is pure (or only uses `input()`/`print()` in competitive-programming scripts) so side effects, global mutations, I/O files, or randomness are never broken.
3. **Scan 5 Phases of 40 AST Rules (`engine_02_runtime.py` & `engine_03_rules.py`)**: VeriFlow runs **40 deterministic AST rewrite rules** in 5 ordered phases: **Algorithmic → Canonicalization → Idiom & C-Pushdown → Dead-Code → Cleanup**.
4. **Rank Rewrites with the Neural Cost Model + Beam Search (`engine_04_optimize.py`)**: A built-in **6,434-parameter Residual MLP** (`COST_MODEL`) scores candidate rewrites using 44 AST features and explores the top `K = 2` branches at each phase so enabling rewrites (like helper inlining or canonicalization) unlock deeper algorithmic speedups.
5. **Prove Identical Output on Edge & Adversarial Inputs (`differential_test` & `_auto_verify_zero_arg_stdin`)**: Every candidate is executed inside a `with_deadline` watchdog (`ITIMER_REAL` + `sys.settrace`) against normal, edge (`[]`, `0`, `-1`, duplicates, `1.1` floats), and adversarial inputs (or synthesized `stdin` lines for `0`-arg `input()` scripts) using `strict_equal` (`True` is not `1`, `-0.0` is not `0.0`, float bits and exceptions must match). Any mismatch is **immediately rejected**.
6. **Verify Real Speedup with Paired A/B Timing (`ab_guard` & `bench_changed`)**: Original and candidate functions are timed back-to-back in interleaved `ABBA` order; if the candidate is not genuinely faster than noise (`A/A` control), the final gate reverts smoothly to your original unchanged code.
7. **Show Verified Code & Visual Graphs (`TransformationGraph.tsx` & `Results.tsx`)**: The UI displays the verified optimized code, side-by-side diff, speedup bar charts, and a graphical pipeline showing the exact AST passes applied and rejected.

---

## 2. All 40 Rules Used on Your Code — One-Line Plain-English Reference

Every rule below states **what transformation is applied to your code** and **why it is safe (`because we check ...`)**:

### Phase 1 — Algorithmic Rewrites (`27` rules)
1. **`inline_helper`**: Inlines a small helper function call directly inside a loop to eliminate Python call overhead and expose inner operations, **because we check** the helper is pure, non-recursive, has a single `return`, and causes no variable-name clashes.
2. **`algo`**: Replaces brute-force maximum-subarray, subarray-sum-equals-`k`, or `O(n²)` Longest Increasing Subsequence loops with `O(n)` Kadane, a prefix-sum `Counter`, or `O(n log n)` `bisect`, **because we check** the accumulator initialization, loop bounds, and strict vs. non-strict (`<` vs `<=`) comparisons match the exact recurrence.
3. **`count_diff`**: Replaces nested `a[j] - a[i] == k` pair-counting loops with a single-pass hash `Counter`, **because we check** all elements and `k` are exact integers (`isinstance(..., int)`) and keep the original loop as a fallback for floats.
4. **`reverse_build`**: Replaces `O(n²)` `res.insert(0, x)` front-insertion loops with `res.append(x)` plus a single `.reverse()` at the end, **because we check** `res` starts empty and is never read mid-loop before the loop finishes.
5. **`pairs`**: Replaces `O(n²)` / `O(n³)` nested pair and triplet loops (Two-Sum, 3-SUM, 1D closest-elements check, duplicate detection, and `enumerate` pair sums) with hash sets, sorted adjacent checks, or two-pointer sweeps, **because we check** distinct-index constraints (`j > i`), tie-order preservation, and float `NaN` safety.
6. **`memo`**: Adds `@functools.lru_cache(maxsize=None)` to exponential recursive functions (such as Fibonacci or grid paths), **because we check** the function has no side effects, never mutates globals or arguments, and only accepts hashable inputs.
7. **`dp_rolling`**: Compresses 1D dynamic-programming tables into `O(log n)` fast-doubling / matrix recurrence math or `O(1)`-space rolling scalars, **because we check** `dp[i]` only reads fixed prior offsets (`dp[i-1]`, `dp[i-2]`) and the full `dp` list is never returned or indexed later.
8. **`prime`**: Shrinks primality trial-division loops from `range(2, n)` to `range(2, math.isqrt(n) + 1)`, **because we check** the loop tests `n % d == 0` with an immediate `False` exit and iterates up to full `n` (never `n // 2`, which differs at `n = 4`).
9. **`divisor`**: Rewrites `1..n` divisor-count, divisor-sum, proper-divisor-sum, and divisor-list loops to run only up to `math.isqrt(n)` by pairing `d` and `n // d`, **because we check** `n >= 1`, avoid double-counting when `d * d == n`, and preserve sorted divisor order.
10. **`gcd`**: Replaces linear common-divisor scan loops and subtractive Euclidean `while` loops with C-level `math.gcd(a, b)`, **because we check** `a` and `b` are positive integers so zero/negative inputs keep their exact original behavior.
11. **`sort`**: Replaces hand-written Bubble, Insertion, and Selection sort loops with Python's C `Timsort` (`.sort()`), **because we check** swap indices, loop boundaries, sort direction (`<` vs `>`), and key projections match standard stable sorting.
12. **`order_dedup`**: Replaces `if x not in res: res.append(x)` deduplication and list-intersection loops with `O(n)` `list(dict.fromkeys(...))`, **because we check** `res` starts empty, first-seen order is preserved, and unhashable items safely fall back to the original loop.
13. **`membership`**: Hoists a sequence repeatedly tested with `x in seq` inside a loop into a prebuilt `set(seq)` for `O(1)` hash lookups, **because we check** `seq` is never mutated during the loop and guard that its elements are hashable.
14. **`shadow_set`**: Adds a shadow `seen = set()` beside a growing list `res` when a loop checks `x not in res` before `res.append(x)`, **because we check** `res` only grows via `.append()` and never removes or overwrites earlier elements.
15. **`counter`**: Replaces repeated `arr.count(x)` calls inside a loop with one `collections.Counter(arr)` built before the loop, **because we check** `arr` is never mutated inside the loop and elements are hashable.
16. **`nested_eq`**: Replaces nested `for x in a: for y in b: if x == y` equality scans (counting matches, appending matches, or `set.add` intersections) with `O(n)` `set` / `Counter` lookups, **because we check** neither collection is mutated in the loop and no float `NaN` or unhashable items alter equality semantics.
17. **`deque`**: Converts a `list` used as a FIFO queue (`pop(0)` / `insert(0, x)`) into `collections.deque` (`popleft()` / `appendleft()`), **because we check** the variable is never sliced like a list and is converted back with `list(...)` if returned.
18. **`closed_form`**: Replaces arithmetic series loops, sum-of-squares loops, constant-step addition loops, and integer power loops (`res *= x`) with `O(1)` closed-form math, **because we check** operands are strict `int` (`type(x) is int`, never `float` where sequential `1.1 * 1.1...` differs in the last bit from `1.1 ** 50`) and `n >= 0`.
19. **`direct_join`**: Replaces `s = s + piece` string-concatenation loops with `"".join(parts)`, **because we check** `s` starts as a string, every piece is a string, and `s` is not read mid-loop in a way that depends on intermediate prefixes.
20. **`strjoin`**: Replaces `s += piece` augmented string-concatenation loops with `"".join(parts)`, **because we check** `s` is initialized as a `str` and only appended to with strings across the loop body.
21. **`sliding_window_loop`**: Replaces an inner `for j in range(i, i + k): s += a[j]` window-sum loop with an `O(1)` rolling window update, **because we check** elements are exact integers (preventing float rounding drift) and guard edge bounds `k <= 0` and `k > len(a)`.
22. **`sliding_window`**: Replaces repeated `sum(a[i:i+k])` slice sums inside a loop with an `O(1)` rolling window sum, **because we check** `a` is an unmutated integer list/tuple and `1 <= k <= len(a)`.
23. **`sliding_extrema`**: Replaces `O(n·k)` sliding `max(a[i:i+k])` / `min(a[i:i+k])` window scans with an `O(n)` monotonic `collections.deque`, **because we check** `a` is an unchanged sequence, `k >= 1`, and window index bounds match exact slice behavior.
24. **`prefix_sum`**: Replaces repeated `sum(a[lo:hi])` range-sum queries inside loops with `O(1)` lookups into a prefix-sum array, **because we check** `a` is unmutated, elements are exact `int`, and `0 <= lo <= hi <= len(a)` holds statically or via runtime guard.
25. **`hoist`**: Moves loop-invariant calls like `len(a)`, `max(a)`, `min(a)`, `sum(a)`, or `sorted(a)` above the loop so they compute once, **because we check** no variable inside the call is written anywhere in the loop and hoisting cannot introduce an exception on an empty loop.
26. **`linear_scan`**: Replaces manual `max`/`min` loops, element-count loops, and first-index search loops with C built-ins (`max`, `min`, `.count`, `.find`, `.index`), **because we check** empty-collection behavior, initial sentinel values, and tie-breaking match Python's built-ins.
27. **`idioms`**: Rewrites simple `append` loops to list comprehensions, integer `+=` loops to `sum()`, and flag search loops to `any()` / `all()`, **because we check** loop bodies are side-effect-free and avoid `sum()` on floats where Python's Neumaier summation differs from sequential `+=`.

### Phase 2 — Canonicalization (`3` rules)
28. **`canon_reverse`**: Rewrites manual element-copy loops and backward-index loops into clean `list(x)` or `x[::-1]` / `list(reversed(x))`, **because we check** `x` is a genuine sequence (`list`/`tuple`/`str`) and is not mutated during iteration.
29. **`canon_revrange`**: Replaces `idx = list(range(n)); idx.sort(reverse=True)` with zero-memory `range(n - 1, -1, -1)`, **because we check** `idx` is only iterated over and never mutated as a list afterward.
30. **`canon_diagonal`**: Collapses a nested `for i in range(n): for j in range(n): if i == j:` matrix scan into one `O(n)` single loop, **because we check** both loops share identical bounds and `j` is never used outside `i == j`.

### Phase 3 — Idiom & C-Pushdown (`6` rules)
31. **`loop_fusion`**: Fuses two consecutive list comprehensions (`tmp = [f(x) for x in a]; [g(y) for y in tmp]`) into a single comprehension, **because we check** `tmp` is dead afterward and `f(x)` is pure and evaluated at most once per element.
32. **`manual_seq_eq`**: Replaces index-by-index `if a[i] != b[i]: return False` comparison loops with C-speed `a == b`, **because we check** both operands have compatible sequence types and equal lengths are already guaranteed.
33. **`palindrome_general`**: Simplifies two-variable forward-vs-reverse sequence comparisons into `root == root[::-1]`, **because we check** data-flow provenance proves both variables derive from the exact same unmutated sequence in opposite order.
34. **`bracket_balance`**: Replaces Python-loop bracket validators (`()`, `[]`, `{}`, `<>`) with `O(1)` parity/endpoint checks plus C string `.count()` / `.replace()` scans, **because we check** the input is a `str` and follows standard balanced-bracket nesting rules.
35. **`char_check`**: Replaces per-character allowed-set loops (`for ch in s: if ch not in "01": return False`) with C-speed `s.lstrip("01") == ""`, **because we check** `s` is a `str` and the allowed character set is a constant string literal.
36. **`dead_len`**: Eliminates redundant `if len(a) != len(b):` guards when `b` was derived directly from `a` with preserved length, **because we check** provenance proves `len(a) == len(b)` and neither sequence was resized.

### Phase 4 — Dead-Code Elimination (`2` rules)
37. **`dead_branch`**: Removes unreachable `if` / `elif` branches (or unwraps always-true branches), **because we check** linear integer facts from loop bounds, prior `return`/`raise` guards, and unmutated constants prove the test is always `True` or `False`.
38. **`dead_code`**: Deletes unused variable assignments whose values are never read later in the function, **because we check** the assigned expression is completely pure (cannot raise exceptions, perform I/O, or mutate objects).

### Phase 5 — Cleanup & Advisory (`2` rules)
39. **`cleanup`**: Simplifies `if cond: return True / else: return False` to `bool(cond)`, folds `res = expr; return res` into `return expr`, and rewrites `len([elt for ...])` to `sum(1 for ...)`, **because we check** boolean return types, single-use local lifetimes, and that `elt` cannot raise an exception (`_comp_elt_cannot_raise`).
40. **`fast_io`**: Emits a non-destructive tip recommending `sys.stdin.readline` when `input()` appears inside a hot loop without modifying your code, **because we check** `readline()` keeps trailing `\n` and returns `""` instead of `EOFError` at EOF so auto-rewriting would risk changing program behavior.

---

## 3. Included Diagram Files (`diagrams/*.drawio`)

| File | Diagram Type | Latest Reflected Components |
| :--- | :--- | :--- |
| **`architecture_diagram.drawio`** | **Software Architecture Diagram** (`Figure 3.1`) | 4-tier architecture (`Presentation`, `Runtime & Bridge`, `Optimization & Verification`, `Model Weights & Dataset`) including `TransformationGraph.tsx`, `class Solution:` binding, `exp_int`/`floatlist` input shapes, 40 AST passes, and `Args + Stdin + IEEE-754` differential verification. |
| **`sequence_diagram.drawio`** | **Sequence Diagram (SD) & System Sequence Diagram (SSD)** (`Figure 2.8` / `SSD 01`) | **Tab 1 (`SD`)**: 7-lifeline interaction showing `infer_param_types(_effective_fn_args)`, `_resolve_fn_callable()`, `gate_candidate()`, `COST_MODEL.score_trees()`, `_verify_candidate()` (`differential_test` + `_auto_verify_zero_arg_stdin` + `ab_guard`), `_callable_defs_by_name()`, and `TransformationGraph (resolveChangeMeta)`.<br>**Tab 2 (`SSD`)**: Black-box interaction between `Developer` and `VeriFlow`. |
| **`class_diagram.drawio`** | **UML Class Diagram** (`Figure 3.2`) | Real repository classes, modules, attributes (`+` / `-`), methods, and relationships across all 5 engine modules (`engine_01_foundation`, `engine_02_runtime`, `engine_03_rules`, `engine_04_optimize`, `engine_05_pipeline`), `StaticAnalyzer`, `_NeuralCostEvaluator`, `Cx`, `Change`, `ExecResult`, `_Phases`, `_NameSubst`, `NeuralCostMLP`, `ResultsBoundary`, `TransformationGraph`, and TypeScript result interfaces. |
| **`working_flow_diagram.drawio`** | **Working Flow / Activity Diagram** (`Figure 3.3`) | Side-by-side UML Activity flows for **Online Code Optimization (`run_pipeline`)** (`gate_candidate`, `with_deadline` `ITIMER_REAL`, synthesized `stdin` + IEEE-754 parity, `ab_guard`, `TransformationGraph`) and **Offline Neural Cost Model Training (`ml/`)**. |

---

## 4. Source-to-Diagram Class Traceability (`class_diagram.drawio`)

- **`src/components/Results.tsx` & `src/components/TransformationGraph.tsx`**: `ResultsBoundary` (`state`, `props`, `getDerivedStateFromError`, `componentDidUpdate`, `render`) and `TransformationGraph` (`RULE_ALGO_LABEL`, `PHASE_THEME`, `resolveChangeMeta`, `buildLanes`)
- **`src/engine/types.ts`**: `PipelineResult`, `Variant`, `PerFunction`, `NeuralModelSummary`, `ChangeStatus`
- **`src/engine/engine_05_pipeline.py`**: `engine_05_pipeline` (`run_pipeline`, `consistency_check`, `contest_template`, `bench_changed`, `_callable_defs_by_name`, `_cx_from_rank`)
- **`src/engine/engine_04_optimize.py`**: `engine_04_optimize` (`COST_MODEL`, `PHASE_ORDER`, `_FINDERS`, `_BEAM_WIDTH_NN`, `optimize`, `extract_rewrite_features`, `_verify_candidate`, `_auto_verify_zero_arg_stdin`, `_ab_guard_stdin`, `_resolve_callable_owner`) and `_NeuralCostEvaluator` (`mean`, `std`, `W1_T`, `b1`, `W2_T`, `b2`, `Ws_T`, `W3_T`, `b3`, `predict_features`, `score_trees`, `_gelu`)
- **`src/engine/engine_03_rules.py`**: `engine_03_rules` (`RULES`, `PHASES`, `PHASE_ORDER`, `_FINDERS`, `gate_candidate`, `_only_stdio_impurity`, `ab_guard`, `t_closed_form`, `t_cleanup`), `_Phases` (`marks`, `rows`, `done`), and `_NameSubst(ast.NodeTransformer)` (`mapping`, `_shadow`, `visit_Name`, `visit_Lambda`, `visit_ListComp`, `_is_shadowed`)
- **`src/engine/engine_02_runtime.py`**: `engine_02_runtime` (`_ALGO_TEMPLATES`, `_SAFE_CALLS`, `run_program_stdin`, `compare_programs`, `t_sort_detection`, `t_pair_patterns`, `t_prime_sqrt`, `t_memoize`) and `Change` (`title`, `detail`, `fn`, `before`, `after`, `kind`, `status`, `message`, `rule`, `verification`, `ab`, `neural`, `portable`, `to_json`)
- **`src/engine/engine_01_foundation.py`**: `engine_01_foundation` (`SANDBOX_RECURSION_LIMIT`, `SECONDARY_STRATEGIES`, `_Deadline`, `infer_param_types`, `_effective_fn_args`, `_resolve_fn_callable`, `with_deadline`, `differential_test`, `bench_pair`), `StaticAnalyzer` (`tree`, `functions`, `fn_cost`, `fn_space`, `fn_notes`, `set_like`, `_stack`, `_elem`, `analyze`, `function_cost`, `stmts_cost`, `expr_cost`, `call_cost`, `iter_count`, `recursion_info`, `is_memoized`, `_is_amortized_inner_while`), `Cx` (`p`, `l`, `e`, `fact`, `key`, `rank`, `is_const`, `__mul__`, `__or__`, `__str__`), and `ExecResult` (`ok`, `error`, `stdout`, `times`, `namespace`)
- **`ml/train_cost_model.py`**: `NeuralCostMLP` (`params`, `m`, `v`, `step_t`, `forward`, `loss_and_grads`, `step_adamw`)

---

## 5. How to Open & Export High-Resolution PNG / PDF / SVG

1. **Web ([app.diagrams.net](https://app.diagrams.net))**: **File → Open from → Device...** → select any `.drawio` file in `diagrams/`, then **File → Export as → PNG / SVG / PDF** (`300%` zoom / `300 DPI`).
2. **VS Code / Cursor**: Install the `hediet.vscode-drawio` (**Draw.io Integration**) extension and click any `.drawio` file directly in the explorer.
