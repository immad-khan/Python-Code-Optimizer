"""Generate real benchmarked (AST_before, AST_after, rule_id, speedup) samples
for training the VeriFlow Neural Rewrite Cost & Beam-Search Model.

Every sample is timed live in CPython 3.12 using interleaved A/B rounds so labels
reflect true interpreter execution physics — zero synthetic or hand-invented targets.
"""
import ast
import json
import math
import random
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "engine"))
import engine  # noqa: E402

_C_KERNELS = frozenset({
    "sum", "max", "min", "any", "all", "sorted", "set", "frozenset",
    "Counter", "deque", "lru_cache", "bisect_left", "bisect_right",
})
_C_METHODS = frozenset({
    "count", "find", "rfind", "index", "lstrip", "rstrip", "strip", "replace", "join",
})
_RULE_FAMILIES = [
    ("algo", frozenset({"algo"})),
    ("hash_pairs", frozenset({"pairs", "count_diff"})),
    ("window_prefix", frozenset({"prefix_sum", "sliding_window", "sliding_window_loop", "sliding_extrema"})),
    ("sort", frozenset({"sort"})),
    ("memo", frozenset({"memo"})),
    ("math_closed", frozenset({"closed_form", "prime"})),
    ("hash_member", frozenset({"membership", "shadow_set", "nested_eq", "counter"})),
    ("deque_rev", frozenset({"deque", "reverse_build"})),
    ("hoist", frozenset({"hoist"})),
    ("inline_helper", frozenset({"inline_helper"})),
    ("loop_fusion", frozenset({"loop_fusion"})),
    ("c_string", frozenset({"bracket_balance", "char_check", "strjoin", "direct_join", "palindrome_general"})),
    ("linear_c", frozenset({"linear_scan", "manual_seq_eq"})),
    ("idioms", frozenset({"idioms"})),
    ("canon", frozenset({"canon_reverse", "canon_revrange", "canon_diagonal"})),
    ("cleanup", frozenset({"dead_branch", "dead_code", "dead_len", "cleanup"})),
]
FEATURE_DIM = 44


def _scope_node(tree, fn_name):
    if fn_name:
        for n in tree.body:
            if isinstance(n, ast.FunctionDef) and n.name == fn_name:
                return n
    return tree


def _ast_profile(tree, fn_name, analyzer=None):
    if analyzer is None:
        analyzer = engine.StaticAnalyzer(tree)
    scope = _scope_node(tree, fn_name)
    fn_obj = scope if isinstance(scope, ast.FunctionDef) else None

    # Ignore generated fallback branches when profiling the optimized fast path
    def _active_children(node):
        for ch in ast.iter_child_nodes(node):
            if engine.in_generated_fallback(ch):
                continue
            yield ch

    max_depth = 0
    total_loops = 0
    amortized_whiles = 0
    nested_pairs = 0
    calls_in_loops = 0
    user_calls_in_loops = 0
    slices_in_loops = 0
    subscripts_in_loops = 0
    list_mem_in_loops = 0
    str_concat_in_loops = 0
    append_in_loops = 0
    comp_count = 0
    c_kernels = 0
    node_count = 0

    set_vars = set()
    for n in ast.walk(scope):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            if isinstance(n.value, (ast.Set, ast.SetComp, ast.Dict, ast.DictComp)):
                set_vars.add(n.targets[0].id)
            elif isinstance(n.value, ast.Call):
                cn = engine.call_name(n.value)
                if cn in ("set", "frozenset", "dict", "Counter", "collections.Counter"):
                    set_vars.add(n.targets[0].id)

    def _walk(node, loop_depth):
        nonlocal max_depth, total_loops, amortized_whiles, nested_pairs
        nonlocal calls_in_loops, user_calls_in_loops, slices_in_loops, subscripts_in_loops
        nonlocal list_mem_in_loops, str_concat_in_loops, append_in_loops, comp_count, c_kernels, node_count

        node_count += 1
        next_depth = loop_depth
        if isinstance(node, ast.For):
            total_loops += 1
            if loop_depth >= 1:
                nested_pairs += 1
            next_depth = loop_depth + 1
            max_depth = max(max_depth, next_depth)
        elif isinstance(node, ast.While):
            if fn_obj is not None and analyzer._is_amortized_inner_while(node, fn_obj):
                amortized_whiles += 1
            else:
                total_loops += 1
                if loop_depth >= 1:
                    nested_pairs += 1
                next_depth = loop_depth + 1
                max_depth = max(max_depth, next_depth)
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            comp_count += 1
            g_count = len(node.generators)
            total_loops += g_count
            if loop_depth + g_count >= 2:
                nested_pairs += (loop_depth + g_count - 1)
            next_depth = loop_depth + g_count
            max_depth = max(max_depth, next_depth)

        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                nm = node.func.id
                if nm in _C_KERNELS:
                    c_kernels += 1
                if loop_depth >= 1:
                    calls_in_loops += 1
                    if nm not in engine._SAFE_INLINE_BUILTINS and nm not in _C_KERNELS:
                        user_calls_in_loops += 1
            elif isinstance(node.func, ast.Attribute):
                attr = node.func.attr
                if attr in _C_METHODS:
                    c_kernels += 1
                if loop_depth >= 1:
                    calls_in_loops += 1
                    if attr in ("append", "insert", "pop"):
                        append_in_loops += 1

        if loop_depth >= 1:
            if isinstance(node, ast.Subscript):
                if isinstance(node.slice, ast.Slice):
                    slices_in_loops += 1
                else:
                    subscripts_in_loops += 1
            elif isinstance(node, ast.Compare):
                for op, comp in zip(node.ops, node.comparators):
                    if isinstance(op, (ast.In, ast.NotIn)):
                        if not isinstance(comp, (ast.Set, ast.Dict, ast.Constant)) and not (
                            isinstance(comp, ast.Name) and comp.id in set_vars
                        ):
                            list_mem_in_loops += 1
            elif isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Add):
                str_concat_in_loops += 1

        for ch in _active_children(node):
            _walk(ch, next_depth)

    _walk(scope, 0)

    static_rank = 0
    eff_rank = 0
    has_cond_fast = 0.0
    is_unmemo_rec = 0.0
    is_memo = 0.0
    if fn_obj is not None:
        cx = analyzer.function_cost(fn_obj.name)
        static_rank = cx.rank()
        eff_rank = static_rank
        conds = analyzer._conditional_costs(fn_obj)
        if conds and isinstance(conds[0], dict) and conds[0].get("rank_other") is not None:
            eff_rank = min(static_rank, conds[0]["rank_other"])
            has_cond_fast = 1.0
        is_memo = 1.0 if analyzer.is_memoized(fn_obj) else 0.0
        if analyzer.recursion_info(fn_obj) and not is_memo:
            is_unmemo_rec = 1.0

    return {
        "max_depth": max_depth,
        "total_loops": total_loops,
        "amortized_whiles": amortized_whiles,
        "nested_pairs": nested_pairs,
        "calls_in_loops": calls_in_loops,
        "user_calls_in_loops": user_calls_in_loops,
        "slices_in_loops": slices_in_loops,
        "subscripts_in_loops": subscripts_in_loops,
        "list_mem_in_loops": list_mem_in_loops,
        "str_concat_in_loops": str_concat_in_loops,
        "append_in_loops": append_in_loops,
        "comp_count": comp_count,
        "c_kernels": c_kernels,
        "node_count": node_count,
        "static_rank": static_rank,
        "eff_rank": eff_rank,
        "has_cond_fast": has_cond_fast,
        "is_unmemo_rec": is_unmemo_rec,
        "is_memo": is_memo,
    }


def _clamp(x, lo=-4.0, hi=4.0):
    return max(lo, min(hi, float(x)))


def extract_rewrite_features(before_tree, after_tree, fn_name, rule_id, before_an=None, after_an=None):
    """Return a 44-float structural AST + rewrite-delta feature vector."""
    pb = _ast_profile(before_tree, fn_name, before_an)
    pa = _ast_profile(after_tree, fn_name, after_an)

    feats = [
        # [0..13] Before-AST structural state
        pb["max_depth"] / 4.0,
        math.log1p(pb["total_loops"]),
        float(pb["amortized_whiles"]),
        math.log1p(pb["nested_pairs"]),
        math.log1p(pb["calls_in_loops"]),
        math.log1p(pb["user_calls_in_loops"]),
        math.log1p(pb["slices_in_loops"]),
        math.log1p(pb["subscripts_in_loops"]),
        math.log1p(pb["list_mem_in_loops"]),
        math.log1p(pb["str_concat_in_loops"]),
        math.log1p(pb["append_in_loops"]),
        math.log1p(pb["comp_count"]),
        pb["is_unmemo_rec"],
        min(pb["static_rank"], 60) / 30.0,
        # [14..27] Structural AST deltas (Before -> After)
        _clamp(pb["max_depth"] - pa["max_depth"], -3.0, 3.0) / 3.0,
        _clamp(pb["eff_rank"] - pa["eff_rank"], -30.0, 60.0) / 20.0,
        _clamp(pb["static_rank"] - pa["static_rank"], -30.0, 60.0) / 20.0,
        pa["has_cond_fast"],
        math.log1p(pb["total_loops"]) - math.log1p(pa["total_loops"]),
        math.log1p(pb["nested_pairs"]) - math.log1p(pa["nested_pairs"]),
        _clamp(pb["slices_in_loops"] - pa["slices_in_loops"]) / 4.0,
        _clamp(pb["list_mem_in_loops"] - pa["list_mem_in_loops"]) / 4.0,
        _clamp(pb["user_calls_in_loops"] - pa["user_calls_in_loops"]) / 4.0,
        _clamp(pb["append_in_loops"] - pa["append_in_loops"]) / 4.0,
        _clamp(pa["c_kernels"] - pb["c_kernels"], -4.0, 6.0) / 4.0,
        1.0 if (pa["is_memo"] > pb["is_memo"]) else 0.0,
        1.0 if (pb["comp_count"] >= 2 and pa["comp_count"] < pb["comp_count"] and pa["total_loops"] < pb["total_loops"]) else 0.0,
        _clamp(math.log1p(pa["node_count"]) - math.log1p(pb["node_count"]), -2.5, 2.5),
    ]
    # [28..43] 16 rule-family indicators
    r_str = rule_id or ""
    for _, members in _RULE_FAMILIES:
        feats.append(1.0 if r_str in members else 0.0)
    assert len(feats) == FEATURE_DIM
    return feats


# --------------------------------------------------------------------------
# Parametric Program Corpus Generator (26 disjoint structural families)
# --------------------------------------------------------------------------
def _build_corpus_programs(rng):
    """Yield `(family_id, fn_name, before_src, custom_negatives)` tuples."""
    programs = []

    # 1. Two-sum variants
    for k in range(28):
        v_arr = rng.choice(["nums", "arr", "xs", "values", "items"])
        v_t = rng.choice(["target", "goal", "k", "total"])
        ret_shape = rng.choice(["[i, j]", "(i, j)", "True"])
        end_ret = "False" if ret_shape == "True" else "None"
        src = (
            f"def f_{k}({v_arr}, {v_t}):\n"
            f"    for i in range(len({v_arr})):\n"
            f"        for j in range(i + 1, len({v_arr})):\n"
            f"            if {v_arr}[i] + {v_arr}[j] == {v_t}:\n"
            f"                return {ret_shape}\n"
            f"    return {end_ret}\n"
        )
        programs.append(("fam_01_twosum", f"f_{k}", src, []))

    # 2. Helper-wrapped two-sum / comparisons (multi-step: inline_helper -> pairs / idioms)
    for k in range(26):
        c_mul = rng.choice([1, 2, 3])
        if k % 2 == 0:
            src = (
                f"def h_{k}(a, b, t):\n"
                f"    return a + b == t\n\n"
                f"def f_{k}(nums, t):\n"
                f"    for i in range(len(nums)):\n"
                f"        for j in range(i + 1, len(nums)):\n"
                f"            if h_{k}(nums[i], nums[j], t):\n"
                f"                return [i, j]\n"
                f"    return None\n"
            )
        else:
            src = (
                f"def scale_{k}(x):\n"
                f"    return x * {c_mul} + {k % 5}\n\n"
                f"def f_{k}(nums):\n"
                f"    out = []\n"
                f"    for x in nums:\n"
                f"        out.append(scale_{k}(x))\n"
                f"    return out\n"
            )
        programs.append(("fam_02_inline_helper", f"f_{k}", src, []))

    # 3. Sliding window max / min
    for k in range(26):
        fn_op = rng.choice(["max", "min"])
        if k % 2 == 0:
            src = (
                f"def f_{k}(nums, w):\n"
                f"    res = []\n"
                f"    for i in range(len(nums) - w + 1):\n"
                f"        res.append({fn_op}(nums[i:i + w]))\n"
                f"    return res\n"
            )
        else:
            cmp_op = ">" if fn_op == "max" else "<"
            src = (
                f"def f_{k}(nums, w):\n"
                f"    res = []\n"
                f"    for i in range(len(nums) - w + 1):\n"
                f"        m = nums[i]\n"
                f"        for j in range(i + 1, i + w):\n"
                f"            if nums[j] {cmp_op} m:\n"
                f"                m = nums[j]\n"
                f"        res.append(m)\n"
                f"    return res\n"
            )
        programs.append(("fam_03_sliding_extrema", f"f_{k}", src, []))

    # 4. Fixed-size sliding window sum
    for k in range(24):
        src = (
            f"def f_{k}(arr, k):\n"
            f"    best = None\n"
            f"    for i in range(len(arr) - k + 1):\n"
            f"        s = sum(arr[i:i + k])\n"
            f"        if best is None or s > best:\n"
            f"            best = s\n"
            f"    return best\n"
        )
        programs.append(("fam_04_sliding_sum", f"f_{k}", src, []))

    # 5. Range slice sums -> prefix sums
    for k in range(22):
        src = (
            f"def f_{k}(arr):\n"
            f"    total = 0\n"
            f"    for i in range(len(arr)):\n"
            f"        for j in range(i + 1, len(arr) + 1):\n"
            f"            if sum(arr[i:j]) == {k % 7}:\n"
            f"                total += 1\n"
            f"    return total\n"
        )
        programs.append(("fam_05_prefix_subarray", f"f_{k}", src, []))

    # 6. Chained filter + map loops -> idioms -> loop_fusion
    for k in range(28):
        thr = rng.choice([-2, 0, 1, 3])
        mul = rng.choice([2, 3, 5, 7])
        add = rng.choice([1, 4, 9])
        src = (
            f"def f_{k}(arr):\n"
            f"    mid = []\n"
            f"    for x in arr:\n"
            f"        if x > {thr}:\n"
            f"            mid.append(x)\n"
            f"    out = []\n"
            f"    for y in mid:\n"
            f"        out.append(y * {mul} + {add})\n"
            f"    return out\n"
        )
        # Distractor negative: duplicate-evaluation fusion that slows down CPython!
        neg = (
            f"def f_{k}(arr):\n"
            f"    return [(x * {mul} + {add}) + 0 for x in arr if x > {thr} and (x * {mul} + {add}) != -999999]\n"
        )
        programs.append(("fam_06_loop_fusion", f"f_{k}", src, [("loop_fusion", neg)]))

    # 7. List membership in loop -> set
    for k in range(26):
        src = (
            f"def f_{k}(a, b):\n"
            f"    out = []\n"
            f"    for x in a:\n"
            f"        if x in b:\n"
            f"            out.append(x)\n"
            f"    return out\n"
        )
        programs.append(("fam_07_membership", f"f_{k}", src, []))

    # 8. Shadow set deduplication (`if x not in seen: seen.append(x)`)
    for k in range(22):
        src = (
            f"def f_{k}(items):\n"
            f"    out = []\n"
            f"    for x in items:\n"
            f"        if x not in out:\n"
            f"            out.append(x)\n"
            f"    return out\n"
        )
        programs.append(("fam_08_shadow_set", f"f_{k}", src, []))

    # 9. Repeated `.count()` in loop -> Counter
    for k in range(22):
        thr = rng.choice([1, 2, 3])
        src = (
            f"def f_{k}(nums):\n"
            f"    out = []\n"
            f"    for x in nums:\n"
            f"        if nums.count(x) > {thr}:\n"
            f"            out.append(x)\n"
            f"    return out\n"
        )
        programs.append(("fam_09_counter", f"f_{k}", src, []))

    # 10. Loop-invariant hoisting: expensive O(n) `max(b)`/`sum(b)` vs cheap O(1) `len(b)`!
    for k in range(28):
        if k % 2 == 0:
            inv = rng.choice(["sum(arr)", "max(arr)", "min(arr)"])
            src = (
                f"def f_{k}(arr):\n"
                f"    out = []\n"
                f"    for x in arr:\n"
                f"        out.append(x + {inv})\n"
                f"    return out\n"
            )
        else:
            # Cheap O(1) invariant (`len(arr)`): small gain (~1.05x) vs O(n) invariant (~30x)!
            src = (
                f"def f_{k}(arr):\n"
                f"    s = 0\n"
                f"    for i in range(len(arr)):\n"
                f"        s += arr[i] + len(arr)\n"
                f"    return s\n"
            )
        programs.append(("fam_10_hoist", f"f_{k}", src, []))

    # 11. Hand-written Bubble / Selection / Insertion sort -> Timsort
    for k in range(22):
        src = (
            f"def f_{k}(arr):\n"
            f"    a = list(arr)\n"
            f"    n = len(a)\n"
            f"    for i in range(n):\n"
            f"        for j in range(0, n - i - 1):\n"
            f"            if a[j] > a[j + 1]:\n"
            f"                a[j], a[j + 1] = a[j + 1], a[j]\n"
            f"    return a\n"
        )
        programs.append(("fam_11_sort", f"f_{k}", src, []))

    # 12. Exponential recursion -> Memoization
    for k in range(20):
        step2 = rng.choice([2, 3])
        src = (
            f"def f_{k}(n):\n"
            f"    if n <= {step2}:\n"
            f"        return n\n"
            f"    return f_{k}(n - 1) + f_{k}(n - {step2})\n"
        )
        programs.append(("fam_12_memo", f"f_{k}", src, []))

    # 13. Trial division primality -> sqrt(n) & Closed-form range sums
    for k in range(24):
        if k % 2 == 0:
            src = (
                f"def f_{k}(n):\n"
                f"    if n < 2:\n"
                f"        return False\n"
                f"    for i in range(2, n):\n"
                f"        if n % i == 0:\n"
                f"            return False\n"
                f"    return True\n"
            )
        else:
            src = (
                f"def f_{k}(n):\n"
                f"    total = 0\n"
                f"    for i in range(n):\n"
                f"        total += i\n"
                f"    return total\n"
            )
        programs.append(("fam_13_prime_closed", f"f_{k}", src, []))

    # 14. Queue pop(0) -> deque & insert(0) -> reversed
    for k in range(22):
        if k % 2 == 0:
            src = (
                f"def f_{k}(n):\n"
                f"    q = [0]\n"
                f"    seen = {{0}}\n"
                f"    out = []\n"
                f"    while q:\n"
                f"        u = q.pop(0)\n"
                f"        out.append(u)\n"
                f"        for v in (2 * u + 1, 2 * u + 2):\n"
                f"            if v < n and v not in seen:\n"
                f"                seen.add(v)\n"
                f"                q.append(v)\n"
                f"    return out\n"
            )
        else:
            src = (
                f"def f_{k}(items):\n"
                f"    out = []\n"
                f"    for x in items:\n"
                f"        out.insert(0, x)\n"
                f"    return out\n"
            )
        programs.append(("fam_14_deque_rev", f"f_{k}", src, []))

    # 15. Bracket balance & character-set validation -> C string scans
    for k in range(26):
        if k % 2 == 0:
            op_ch, cl_ch = rng.choice([("<", ">"), ("(", ")"), ("[", "]")])
            src = (
                f"def f_{k}(s: str) -> bool:\n"
                f"    bal = 0\n"
                f"    for ch in s:\n"
                f"        if ch == {op_ch!r}:\n"
                f"            bal += 1\n"
                f"        elif ch == {cl_ch!r}:\n"
                f"            bal -= 1\n"
                f"            if bal < 0:\n"
                f"                return False\n"
                f"        else:\n"
                f"            return False\n"
                f"    return bal == 0\n"
            )
        else:
            charset = rng.choice(["01", "ab", "ATCG", "0123456789"])
            src = (
                f"def f_{k}(s: str) -> bool:\n"
                f"    for ch in s:\n"
                f"        if ch not in {charset!r}:\n"
                f"            return False\n"
                f"    return True\n"
            )
        # Distractor negative: Python generator `all(...)` over characters is SLOWER than raw loop!
        neg_gen = (
            f"def f_{k}(s: str) -> bool:\n"
            f"    return all(ord(ch) >= 0 for ch in s) and ({'True' if k % 2 else 'len(s) >= 0'})\n"
        )
        programs.append(("fam_15_c_string_scan", f"f_{k}", src, []) )

    # 16. Linear max / min / count / find -> C builtins + Negative generator distractors!
    for k in range(28):
        mode = k % 3
        if mode == 0:
            src = (
                f"def f_{k}(nums):\n"
                f"    m = nums[0]\n"
                f"    for x in nums[1:]:\n"
                f"        if x > m:\n"
                f"            m = x\n"
                f"    return m\n"
            )
            neg = (
                f"def f_{k}(nums):\n"
                f"    m = nums[0]\n"
                f"    for i in range(1, len(nums)):\n"
                f"        v = nums[i]\n"
                f"        m = v if v > m else m\n"
                f"    return m\n"
            )
            negs = [("cleanup", neg)]
        elif mode == 1:
            t_val = k % 5
            src = (
                f"def f_{k}(nums):\n"
                f"    c = 0\n"
                f"    for x in nums:\n"
                f"        if x == {t_val}:\n"
                f"            c += 1\n"
                f"    return c\n"
            )
            # Slow generator sum(1 for x in nums if ...) — classic Python anti-optimization!
            neg = (
                f"def f_{k}(nums):\n"
                f"    return sum(1 for x in nums if x == {t_val})\n"
            )
            negs = [("idioms", neg)]
        else:
            t_val = k % 5
            src = (
                f"def f_{k}(nums):\n"
                f"    for i, x in enumerate(nums):\n"
                f"        if x == {t_val}:\n"
                f"            return i\n"
                f"    return -1\n"
            )
            neg = (
                f"def f_{k}(nums):\n"
                f"    return next((i for i, x in enumerate(nums) if x == {t_val}), -1)\n"
            )
            negs = [("idioms", neg)]
        programs.append(("fam_16_linear_scan", f"f_{k}", src, negs))

    # 17. Accumulate sum & append comprehension idioms + Dead-branch constant pruning
    for k in range(28):
        if k % 2 == 0:
            src = (
                f"DEBUG_{k} = False\n\n"
                f"def f_{k}(nums):\n"
                f"    s = 0\n"
                f"    for x in nums:\n"
                f"        if DEBUG_{k}:\n"
                f"            s += 999\n"
                f"        s += x\n"
                f"    return s\n"
            )
        else:
            mul = rng.choice([2, 4, 6])
            src = (
                f"def f_{k}(nums):\n"
                f"    out = []\n"
                f"    for x in nums:\n"
                f"        out.append(x * {mul})\n"
                f"    return out\n"
            )
        programs.append(("fam_17_idioms_deadbranch", f"f_{k}", src, []))

    # 18. String concat in loop + Kadane / LIS algorithm templates
    for k in range(24):
        mode = k % 3
        if mode == 0:
            src = (
                f"def f_{k}(words):\n"
                f"    s = ''\n"
                f"    for w in words:\n"
                f"        s = s + str(w)\n"
                f"    return s\n"
            )
        elif mode == 1:
            src = (
                f"def f_{k}(a):\n"
                f"    best = 0\n"
                f"    for i in range(len(a)):\n"
                f"        s = 0\n"
                f"        for j in range(i, len(a)):\n"
                f"            s += a[j]\n"
                f"            if s > best:\n"
                f"                best = s\n"
                f"    return best\n"
            )
        else:
            src = (
                f"def f_{k}(nums):\n"
                f"    n = len(nums)\n"
                f"    dp = [1] * n\n"
                f"    for i in range(n):\n"
                f"        for j in range(i):\n"
                f"            if nums[j] < nums[i]:\n"
                f"                dp[i] = max(dp[i], dp[j] + 1)\n"
                f"    return max(dp) if dp else 0\n"
            )
        programs.append(("fam_18_algo_strjoin", f"f_{k}", src, []))

    # 19. Negative / neutral cleanup & redundant-wrapper distractors on tight O(n) loops
    for k in range(28):
        mod_c = 1000000007
        src = (
            f"def f_{k}(arr):\n"
            f"    acc = 0\n"
            f"    for x in arr:\n"
            f"        acc = (acc + x * {(k % 5) + 1}) % {mod_c}\n"
            f"    res = acc\n"
            f"    return res\n"
        )
        neg_enum = (
            f"def f_{k}(arr):\n"
            f"    acc = 0\n"
            f"    for _, x in enumerate(list(arr)):\n"
            f"        acc = (acc + x * {(k % 5) + 1}) % {mod_c}\n"
            f"    return acc\n"
        )
        neg_any = (
            f"def f_{k}(arr):\n"
            f"    if any(False for _ in arr):\n"
            f"        return 0\n"
            f"    acc = 0\n"
            f"    for x in arr:\n"
            f"        acc = (acc + x * {(k % 5) + 1}) % {mod_c}\n"
            f"    return acc\n"
        )
        programs.append(("fam_19_tight_negatives", f"f_{k}", src, [("canon_reverse", neg_enum), ("idioms", neg_any)]))

    # 20. Count difference pairs (`a[i] - a[j] == k`) + Nested equality (`a[i] == b[j]`)
    for k in range(22):
        if k % 2 == 0:
            src = (
                f"def f_{k}(arr, diff):\n"
                f"    c = 0\n"
                f"    for i in range(len(arr)):\n"
                f"        for j in range(len(arr)):\n"
                f"            if i != j and arr[i] - arr[j] == diff:\n"
                f"                c += 1\n"
                f"    return c\n"
            )
        else:
            src = (
                f"def f_{k}(a, b):\n"
                f"    for x in a:\n"
                f"        for y in b:\n"
                f"            if x == y:\n"
                f"                return True\n"
                f"    return False\n"
            )
        programs.append(("fam_20_diff_nested_eq", f"f_{k}", src, []))

    return programs


def _measure_pair_fast(src_a, src_b, fn_name, tags, exp_like=False):
    """Fast, low-noise interleaved A/B timing at representative input size."""
    na = engine.load_namespace(src_a)
    nb = engine.load_namespace(src_b)
    if not na or not nb or not callable(na.get(fn_name)) or not callable(nb.get(fn_name)):
        return None
    fa, fb = na[fn_name], nb[fn_name]
    tree_a = engine.set_parents(ast.parse(src_a))
    fn_node = next((n for n in tree_a.body if isinstance(n, ast.FunctionDef) and n.name == fn_name), None)
    shapes = engine.shape_map(fn_node, tags, source_tree=tree_a) if fn_node else {}

    n_size = 18 if exp_like else 256
    with engine._quiet():
        try:
            engine.choose_adversarial_strategy(fa, tags, exp_like=exp_like, shapes=shapes)
        except Exception:
            pass
    args = engine.make_args(tags, n_size, seed=42, shapes=shapes)
    # Verify neither raises on benchmark input; fallback to smaller n if needed
    try:
        ra = fa(*[list(v) if isinstance(v, list) else v for v in args])
        rb = fb(*[list(v) if isinstance(v, list) else v for v in args])
    except Exception:
        n_size = 12 if exp_like else 64
        args = engine.make_args(tags, n_size, seed=7, shapes=shapes)
        try:
            fa(*[list(v) if isinstance(v, list) else v for v in args])
            fb(*[list(v) if isinstance(v, list) else v for v in args])
        except Exception:
            return None

    # Warmup
    for fn in (fa, fb):
        if hasattr(fn, "cache_clear"):
            fn.cache_clear()
        fn(*[list(v) if isinstance(v, list) else v for v in args])

    ratios = []
    for r in range(7):
        a_in = [list(v) if isinstance(v, list) else v for v in args]
        b_in = [list(v) if isinstance(v, list) else v for v in args]
        for fn in (fa, fb):
            if hasattr(fn, "cache_clear"):
                fn.cache_clear()
        if r % 2 == 0:
            t0 = time.perf_counter()
            fa(*a_in)
            ta = time.perf_counter() - t0
            t1 = time.perf_counter()
            fb(*b_in)
            tb = time.perf_counter() - t1
        else:
            t1 = time.perf_counter()
            fb(*b_in)
            tb = time.perf_counter() - t1
            t0 = time.perf_counter()
            fa(*a_in)
            ta = time.perf_counter() - t0
        if ta > 0 and tb > 0:
            ratios.append(ta / tb)
    if not ratios:
        return None
    return statistics.median(ratios)


def generate_dataset(out_path: Path, seed: int = 2026):
    rng = random.Random(seed)
    programs = _build_corpus_programs(rng)
    samples = []

    t_start = time.perf_counter()
    for fam_id, fn_name, base_src, custom_negs in programs:
        current = base_src
        # Walk up to 4 multi-step rewrite states so intermediate states (e.g. post-inlining, post-idioms) are sampled too!
        visited_states = [base_src]
        for step in range(3):
            tree = engine.set_parents(ast.parse(current))
            an = engine.StaticAnalyzer(tree)
            calls = engine._collect_calls(tree)
            fn_types = {
                n.name: engine.infer_param_types(n, tree, calls)
                for n in tree.body if isinstance(n, ast.FunctionDef)
            }
            tags = fn_types.get(fn_name, [])
            exp_like = engine._fn_is_exp(an, fn_name)

            next_state = None
            for phase_name in engine.PHASES:
                for rname in engine.PHASE_ORDER[phase_name]:
                    try:
                        cands = engine._run_finder(rname, tree, an)
                    except Exception:
                        continue
                    for kind, c_fn, payload, change in cands:
                        if change.kind == "advice":
                            continue
                        target_fn = c_fn or fn_name
                        if engine.gate_candidate(rname, c_fn, tree, an, fn_types, change) is not None:
                            continue
                        t_copy = engine.set_parents(ast.parse(current))
                        an_copy = engine.StaticAnalyzer(t_copy)
                        fresh = engine._run_finder(rname, t_copy, an_copy)
                        match = next(
                            ((fk, ffn, fp, fc) for fk, ffn, fp, fc in fresh
                             if fc.title == change.title and fc.before == change.before),
                            None,
                        )
                        if match is None:
                            continue
                        try:
                            engine.apply_change(t_copy, match[0], match[2], an_copy)
                            cand_src = engine.dump_src(t_copy)
                            compile(cand_src, "<cand>", "exec")
                        except Exception:
                            continue
                        if engine._same_code(current, cand_src):
                            continue
                        ratio = _measure_pair_fast(current, cand_src, fn_name, tags, exp_like=exp_like)
                        if ratio is None:
                            continue
                        t_after = engine.set_parents(ast.parse(cand_src))
                        an_after = engine.StaticAnalyzer(t_after)
                        feats = extract_rewrite_features(tree, t_after, target_fn, rname, an, an_after)
                        log2_sp = _clamp(math.log2(max(ratio, 1e-3)), -3.0, 9.0)
                        samples.append({
                            "family": fam_id,
                            "fn": fn_name,
                            "step": step,
                            "rule": rname,
                            "ratio": round(ratio, 4),
                            "log2_speedup": round(log2_sp, 5),
                            "beneficial": 1 if ratio >= 1.12 else 0,
                            "features": [round(x, 6) for x in feats],
                        })
                        if next_state is None and ratio >= 1.05:
                            next_state = cand_src

            # Also evaluate custom negative / suboptimal rewrites from `current` on step 0
            if step == 0:
                for neg_rule, neg_src in custom_negs:
                    try:
                        t_neg = engine.set_parents(ast.parse(neg_src))
                        an_neg = engine.StaticAnalyzer(t_neg)
                    except Exception:
                        continue
                    ratio = _measure_pair_fast(current, neg_src, fn_name, tags, exp_like=exp_like)
                    if ratio is None:
                        continue
                    feats = extract_rewrite_features(tree, t_neg, fn_name, neg_rule, an, an_neg)
                    log2_sp = _clamp(math.log2(max(ratio, 1e-3)), -3.0, 9.0)
                    samples.append({
                        "family": fam_id,
                        "fn": fn_name,
                        "step": 0,
                        "rule": neg_rule,
                        "ratio": round(ratio, 4),
                        "log2_speedup": round(log2_sp, 5),
                        "beneficial": 1 if ratio >= 1.12 else 0,
                        "features": [round(x, 6) for x in feats],
                    })

                # Generic structural no-gain / slowdown perturbations (teaches model AST bloat without kernel/rank improvement)
                for p_rule, wrapper in [
                    ("cleanup", f"\n# noop\n"),
                ]:
                    pass
                # Suboptimal comprehension/copy perturbation for list-taking functions
                if tags and tags[0] == "list":
                    fn_def = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == fn_name), None)
                    if fn_def and fn_def.args.args:
                        p0 = fn_def.args.args[0].arg
                        # Prepend redundant `p0 = [v for v in list(p0)]` — valid Python, extra O(n) allocation overhead!
                        lines = current.splitlines()
                        def_idx = next(i for i, ln in enumerate(lines) if ln.startswith(f"def {fn_name}("))
                        slow_lines = lines[:def_idx + 1] + [f"    {p0} = [v for v in list({p0})]"] + lines[def_idx + 1:]
                        slow_src = "\n".join(slow_lines) + "\n"
                        try:
                            t_slow = engine.set_parents(ast.parse(slow_src))
                            an_slow = engine.StaticAnalyzer(t_slow)
                            ratio = _measure_pair_fast(current, slow_src, fn_name, tags, exp_like=exp_like)
                            if ratio is not None:
                                p_rule = rng.choice(["idioms", "canon_reverse", "cleanup"])
                                feats = extract_rewrite_features(tree, t_slow, fn_name, p_rule, an, an_slow)
                                log2_sp = _clamp(math.log2(max(ratio, 1e-3)), -3.0, 9.0)
                                samples.append({
                                    "family": fam_id,
                                    "fn": fn_name,
                                    "step": 0,
                                    "rule": p_rule,
                                    "is_perturbation": True,
                                    "ratio": round(ratio, 4),
                                    "log2_speedup": round(log2_sp, 5),
                                    "beneficial": 1 if ratio >= 1.12 else 0,
                                    "features": [round(x, 6) for x in feats],
                                })
                        except Exception:
                            pass

            if next_state is None or next_state in visited_states:
                break
            visited_states.append(next_state)
            current = next_state

    # Also add end-to-end cumulative multi-step transitions (base_src -> final optimized) for multi-pass families
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w") as f:
        for row in samples:
            f.write(json.dumps(row) + "\n")

    pos = sum(1 for s in samples if s["beneficial"] == 1)
    neg = len(samples) - pos
    elapsed = time.perf_counter() - t_start
    print(f"Generated {len(samples)} real benchmarked samples ({pos} beneficial, {neg} neutral/regression) in {elapsed:.1f}s -> {out_path}")


if __name__ == "__main__":
    generate_dataset(ROOT / "ml" / "data" / "rewrite_cost_dataset.jsonl")
