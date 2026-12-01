def _verify_stdin_program(orig_src, cand_src, stdin, orig_stdout):
    """Verify a candidate rewrite on the supplied `stdin` plus synthesized perturbations when `stdin` follows numeric CP format."""
    r0 = run_program(cand_src, stdin=stdin, repeats=1)
    if not r0.ok or r0.stdout != orig_stdout:
        return False, 1, 0, ("program output differs" if r0.ok else (r0.error or "runtime error"))
    valid, exc = 1, 0
    lines = [ln.strip() for ln in (stdin or "").strip().splitlines() if ln.strip()]
    variants = []
    if len(lines) == 2:
        try:
            n0 = int(lines[0])
            xs = [int(t) for t in lines[1].split()]
            if len(xs) == n0:
                for arr in ([0], [0, 0], [1, -1, 1, -1], [2, 2, 2], [-5, 0, 5, -5, 5],
                            [1, 2, 3, 4, 5], [5, 4, 3, 2, 1], [0, 1, -1, 2, -2, 0, 3, -3]):
                    variants.append(f"{len(arr)}\n{' '.join(str(v) for v in arr)}\n")
        except ValueError:
            pass
    elif len(lines) == 1:
        try:
            v0 = int(lines[0])
            for k in (0, 1, 2, 5, 10, max(0, v0 + 1)):
                variants.append(f"{k}\n")
        except ValueError:
            pass
    for st_in in variants:
        ra = run_program(orig_src, stdin=st_in, repeats=1)
        rb = run_program(cand_src, stdin=st_in, repeats=1)
        if ra.ok != rb.ok:
            return False, valid + exc + 1, exc, f"stdin perturbation mismatch on {st_in.strip()!r}"
        if not ra.ok:
            ea = (ra.error or "").split(":")[0]
            eb = (rb.error or "").split(":")[0]
            if ea != eb:
                return False, valid + exc + 1, exc, f"exception mismatch ({ea} vs {eb})"
            exc += 1
        else:
            if ra.stdout != rb.stdout:
                return False, valid + exc + 1, exc, f"stdout differs on {st_in.strip()!r}"
            valid += 1
    return True, valid, exc, f"program output identical across {valid} stdin run(s)"


# --------------------------------------------------------------------------
# Trained Neural Rewrite Cost & Beam-Search Model (44 -> 64 -> 32 -> 2)
# Trained on 1365 live-benchmarked CPython AST pairs (0 LLMs)
# Held-out test R² = 0.9724, Spearman rho = 0.9635, Ranking acc = 0.9492
# --------------------------------------------------------------------------
import base64 as _b64
import struct as _struct
import zlib as _zlib

_NEURAL_META = {
    "architecture": 'Residual-GELU-MLP (44 -> 64 -> 32 -> 2)',
    "parameters": 6434,
    "feature_dim": 44,
    "held_out_r2": 0.9724,
    "held_out_spearman": 0.9635,
    "held_out_ranking_acc": 0.9492,
    "held_out_auroc": 0.9951,
}

_NEURAL_WEIGHTS_B64 = (
    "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"
    "2sM="
)

_C_KERNELS_NN = frozenset({
    "sum", "max", "min", "any", "all", "sorted", "set", "frozenset",
    "Counter", "deque", "lru_cache", "bisect_left", "bisect_right", "map",
})
_C_METHODS_NN = frozenset({
    "count", "find", "rfind", "index", "lstrip", "rstrip", "strip", "replace", "join",
    "factorial", "perm", "gcd", "isqrt", "fromkeys", "from_iterable", "sort", "most_common",
})
_RULE_FAMILIES_NN = (
    frozenset({"algo"}),
    frozenset({"pairs", "count_diff"}),
    frozenset({"prefix_sum", "sliding_window", "sliding_window_loop", "sliding_extrema"}),
    frozenset({"sort"}),
    frozenset({"memo", "dp_rolling"}),
    frozenset({"closed_form", "prime", "gcd", "divisor"}),
    frozenset({"membership", "shadow_set", "nested_eq", "counter", "order_dedup"}),
    frozenset({"deque", "reverse_build"}),
    frozenset({"hoist"}),
    frozenset({"inline_helper"}),
    frozenset({"loop_fusion"}),
    frozenset({"bracket_balance", "char_check", "strjoin", "direct_join", "palindrome_general"}),
    frozenset({"linear_scan", "manual_seq_eq"}),
    frozenset({"idioms"}),
    frozenset({"canon_reverse", "canon_revrange", "canon_diagonal"}),
    frozenset({"dead_branch", "dead_code", "dead_len", "cleanup"}),
)


def _resolve_callable_owner(tree, fn_name):
    """Map nested `FunctionDef` names (e.g. `is_prime` inside `is_multiply_prime`) to their outermost callable `FunctionDef`."""
    if not fn_name or tree is None:
        return fn_name
    for top in tree.body:
        if isinstance(top, ast.FunctionDef):
            if top.name == fn_name:
                return fn_name
            for sub in ast.walk(top):
                if isinstance(sub, ast.FunctionDef) and sub.name == fn_name:
                    return top.name
        elif isinstance(top, ast.ClassDef):
            for m in top.body:
                if isinstance(m, ast.FunctionDef):
                    if m.name == fn_name:
                        return fn_name
                    for sub in ast.walk(m):
                        if isinstance(sub, ast.FunctionDef) and sub.name == fn_name:
                            return m.name
    return fn_name


def _extract_stdin_hints_from_src(src):
    """Inspect AST of a 0-arg `input()` solver to prioritize matching stdin shapes & alphabets."""
    hints = {"tuple_lens": set(), "chars": []}
    try:
        tree = ast.parse(src)
    except Exception:
        return hints
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], (ast.Tuple, ast.List)):
            if "input" in ast.unparse(n.value):
                hints["tuple_lens"].add(len(n.targets[0].elts))
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and 1 <= len(n.value) <= 6:
            s = n.value.strip()
            if s and s not in ("YES", "NO", "Yes", "No", "Impossible", "Possible", "-1"):
                for ch in s:
                    if ch not in hints["chars"] and len(hints["chars"]) < 10:
                        hints["chars"].append(ch)
    return hints


def _synthesize_stdin_streams(src=""):
    """Deterministic multi-shape competitive-programming stdin corpus for 0-arg `input()` solvers.
    Every major input family provides >= 20 distinct streams so `min_valid=18` is satisfied cleanly."""
    rng = random.Random(20261128)
    hints = _extract_stdin_hints_from_src(src) if src else {"tuple_lens": set(), "chars": []}
    alpha_custom = "".join(hints["chars"]) if len(hints["chars"]) >= 2 else "abc01"
    streams = []

    # 0. AST-guided k-int tuple lines (`a, b, c = map(int, input().split())`)
    for k_len in sorted(hints["tuple_lens"]):
        if 2 <= k_len <= 6:
            for trial in range(22):
                vals = [rng.randint(1, 30 + trial * 3) for _ in range(k_len)]
                streams.append(" ".join(map(str, vals)) + "\n")

    # 1. Single integer `n` (24 streams: small, composite, prime, powers of 2, medium)
    for n in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15, 16, 18, 20, 24, 30, 36, 48, 60, 72, 100, 144):
        streams.append(f"{n}\n")

    # 2. Pair and triple of space-separated ints on 1 line (`a b` and `a b c` — 20 each)
    for a, b in ((1, 1), (1, 2), (2, 3), (3, 5), (4, 6), (6, 9), (8, 12), (10, 15), (12, 18), (14, 21),
                 (5, 10), (7, 14), (9, 12), (15, 25), (16, 24), (20, 30), (24, 36), (35, 49), (42, 56), (48, 64)):
        streams.append(f"{a} {b}\n")
    for trial in range(20):
        a, b, c = rng.randint(1, 20), rng.randint(1, 20), rng.randint(1, 20)
        streams.append(f"{a} {b} {c}\n")

    # 3. `n` followed by `n` space-separated ints (positive, signed, duplicates — 24 streams)
    for n in (1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 20, 28):
        arr = [rng.randint(1, max(3, n)) for _ in range(n)]
        streams.append(f"{n}\n" + " ".join(map(str, arr)) + "\n")
        arr_s = [rng.randint(-5, 8) for _ in range(n)]
        streams.append(f"{n}\n" + " ".join(map(str, arr_s)) + "\n")

    # 4. `n k` followed by `n` space-separated ints (30 streams)
    for n in (1, 3, 5, 8, 12, 18):
        for k in (0, 1, 2, max(1, n // 2), n):
            arr = [rng.randint(1, 9) for _ in range(n)]
            streams.append(f"{n} {k}\n" + " ".join(map(str, arr)) + "\n")

    # 5. `n` followed by 1 string of length `n`, 2 strings of length `n`, or raw strings (22+ each)
    str_samples = [
        "a", "b", "ab", "ba", "aa", "aba", "aab", "abc", "cba", "abba", "abcd", "aabb",
        "abcba", "aabbc", "abacaba", "racecar", "aabbbcc", "xyzxyz", "010101", "110011",
        "()()()", "(())()",
    ]
    for trial in range(6):
        ln_c = 4 + trial * 2
        str_samples.append("".join(rng.choice(alpha_custom) for _ in range(ln_c)))
    for s in str_samples:
        streams.append(f"{s}\n")
        streams.append(f"{len(s)}\n{s}\n")
    for trial in range(22):
        ln_pair = 1 + (trial % 10)
        s1 = "".join(rng.choice(alpha_custom) for _ in range(ln_pair))
        s2 = "".join(rng.choice(alpha_custom) for _ in range(ln_pair))
        streams.append(f"{ln_pair}\n{s1}\n{s2}\n")
        streams.append(f"{s1}\n{s2}\n")

    # 6. `n` followed by `n` lines of single ints or pairs (20 streams each)
    for n in (1, 2, 3, 4, 5, 6, 8, 10, 12, 15):
        for rep in range(2):
            lines1 = "\n".join(str(rng.randint(1, 20)) for _ in range(n))
            streams.append(f"{n}\n{lines1}\n")
            lines2 = "\n".join(f"{rng.randint(1, 12)} {rng.randint(1, 12)}" for _ in range(n))
            streams.append(f"{n}\n{lines2}\n")

    # 7. `n m` followed by two arrays or `n x m` grid (20 streams each)
    for n, m in ((1, 1), (1, 3), (2, 2), (2, 3), (3, 2), (3, 3), (3, 4), (4, 3), (4, 4), (5, 5)):
        for rep in range(2):
            a1 = " ".join(str(rng.randint(1, 9)) for _ in range(n))
            a2 = " ".join(str(rng.randint(1, 9)) for _ in range(m))
            streams.append(f"{n} {m}\n{a1}\n{a2}\n")
            grid = "\n".join(" ".join(str(rng.randint(0, 5)) for _ in range(m)) for _ in range(n))
            streams.append(f"{n} {m}\n{grid}\n")

    # 8. `T` testcases of: (a) `n` + `n` ints, (b) `n k` + `n` ints, (c) `n` + string, (d) single int, (e) string, (f) `a b` (20 streams each!)
    for trial in range(20):
        t = 1 + (trial % 3)
        tc_arr, tc_nk, tc_nstr, tc_int, tc_str, tc_ab = [f"{t}"], [f"{t}"], [f"{t}"], [f"{t}"], [f"{t}"], [f"{t}"]
        for _ in range(t):
            nn = rng.randint(2, 10)
            kk = rng.randint(1, nn)
            vals = " ".join(str(rng.randint(1, 12)) for _ in range(nn))
            s_val = "".join(rng.choice(alpha_custom) for _ in range(nn))
            tc_arr.extend([str(nn), vals])
            tc_nk.extend([f"{nn} {kk}", vals])
            tc_nstr.extend([str(nn), s_val])
            tc_int.append(str(rng.randint(1, 40)))
            tc_str.append(s_val)
            tc_ab.append(f"{rng.randint(1, 25)} {rng.randint(1, 25)}")
        for tc in (tc_arr, tc_nk, tc_nstr, tc_int, tc_str, tc_ab):
            streams.append("\n".join(tc) + "\n")

    # 9. Space-separated int list on 1 line without header (20 streams)
    for k in range(20):
        vals = " ".join(str(rng.randint(-5, 15)) for _ in range(2 + (k % 12)))
        streams.append(f"{vals}\n")
    return streams


def _auto_verify_zero_arg_stdin(orig_src, cand_src, fn_name, min_valid=18, budget=0.85):
    """Differential test a 0-arg `input()` solver over synthesized `stdin` streams (checking return + stdout + exceptions)."""
    st = {"ok": False, "run": 0, "valid": 0, "exc": 0, "msg": "", "inconclusive": False, "best_stdin": None}
    na = load_namespace(orig_src, "__zstdin_a__")
    nb = load_namespace(cand_src, "__zstdin_b__")
    if na is None or nb is None:
        st["msg"] = "failed to load module"
        st["inconclusive"] = True
        return st
    fa, fb = _resolve_fn_callable(na, fn_name), _resolve_fn_callable(nb, fn_name)
    if not callable(fa) or not callable(fb):
        st["msg"] = "function missing"
        st["inconclusive"] = True
        return st

    def _call_stdio(f, payload):
        old_in, old_out = sys.stdin, sys.stdout
        buf_out = io.StringIO()
        in_io = io.StringIO(payload)
        sys.stdin, sys.stdout = in_io, buf_out
        tp0 = time.perf_counter()
        try:
            rv = f()
            return ("ok", rv), buf_out.getvalue(), in_io.tell(), time.perf_counter() - tp0
        except _Deadline:
            raise
        except BaseException as e:  # noqa
            return ("exc", type(e).__name__), buf_out.getvalue(), in_io.tell(), time.perf_counter() - tp0
        finally:
            sys.stdin, sys.stdout = old_in, old_out

    t0 = time.perf_counter()
    best_score = -1.0
    for payload in _synthesize_stdin_streams(orig_src):
        if st["valid"] >= 36 or time.perf_counter() - t0 > budget:
            break
        try:
            (ka, ra), outa, read_a, dt_a = with_deadline(_call_stdio, 0.025)(fa, payload)
        except _Deadline:
            continue
        try:
            (kb, rb), outb, _, _ = with_deadline(_call_stdio, 0.05)(fb, payload)
        except _Deadline:
            st["msg"] = f"optimized version timed out on stdin {payload[:40]!r}"
            return st
        st["run"] += 1
        if ka == "exc" or kb == "exc":
            if ka != kb or ra != rb:
                st["msg"] = f"exception mismatch on stdin {payload[:40]!r}: {ka}:{ra} vs {kb}:{rb}"
                return st
            if outa != outb:
                st["msg"] = f"stdout differs before exception on stdin {payload[:40]!r}"
                return st
            st["exc"] += 1
            continue
        if not _strict_returns(ra, rb):
            st["msg"] = f"return mismatch on stdin {payload[:40]!r}: {_short(ra)} vs {_short(rb)}"
            return st
        if outa != outb:
            st["msg"] = f"stdout mismatch on stdin {payload[:40]!r}: {_short(outa)} vs {_short(outb)}"
            return st
        st["valid"] += 1
        # Prefer streams that were fully consumed (`read_a`) and exercised `fa` the most (`dt_a`)
        consumed = payload[:read_a] if read_a > 0 else payload
        if not consumed.endswith("\n"):
            consumed += "\n"
        score = dt_a + 1e-6 * len(consumed)
        if score > best_score:
            best_score = score
            st["best_stdin"] = consumed

    if st["valid"] < min_valid:
        st["inconclusive"] = True
        st["msg"] = f"inconclusive: only {st['valid']} valid stdin streams (need {min_valid})"
        return st
    st["ok"] = True
    st["msg"] = f"verified on {st['valid']} synthesized stdin streams (+{st['exc']} exception-parity streams)"
    return st


def _ab_guard_stdin(cur_src, new_src, fn_name, seed_stdin):
    """Paired A/B regression guard for 0-arg `input()` solvers using scaled `seed_stdin`."""
    try:
        na, nb = load_namespace(cur_src, "__sguard_a__"), load_namespace(new_src, "__sguard_b__")
        if na is None or nb is None:
            return None
        fa, fb = _resolve_fn_callable(na, fn_name), _resolve_fn_callable(nb, fn_name)
        if not callable(fa) or not callable(fb):
            return None
        w_fa, w_fb = _wrap_stdin_callable(fa), _wrap_stdin_callable(fb)
        s_in, eff_n = _scale_stdin_for_bench(seed_stdin, 128)
        try:
            with_deadline(w_fa, 0.12)(s_in)
        except (Exception, _Deadline):
            s_in, eff_n = seed_stdin, 16
            with_deadline(w_fa, 0.12)(s_in)
        argsets = [[s_in] for _ in range(4)]
        row = bench_pair(w_fa, w_fb, argsets, rounds=5, warm=1, min_sample=0.003,
                         ns_a=na, ns_b=nb, budget=0.3)
        ratio = row.get("ratio")
        if not ratio:
            return None
        return {"ratio": ratio, "noise": float(row.get("spread") or 0.0),
                "n": eff_n, "a": row.get("a"), "b": row.get("b")}
    except (Exception, _Deadline):
        return None


def _nn_ast_profile(tree, fn_name, analyzer=None):
    if analyzer is None:
        analyzer = StaticAnalyzer(tree)
    scope = tree
    if fn_name:
        for n in tree.body:
            if isinstance(n, ast.FunctionDef) and n.name == fn_name:
                scope = n
                break
    fn_obj = scope if isinstance(scope, ast.FunctionDef) else None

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
            elif isinstance(n.value, ast.Call) and call_name(n.value) in ("set", "frozenset", "dict", "Counter", "collections.Counter"):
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
            if next_depth > max_depth:
                max_depth = next_depth
        elif isinstance(node, ast.While):
            if fn_obj is not None and analyzer._is_amortized_inner_while(node, fn_obj):
                amortized_whiles += 1
            else:
                total_loops += 1
                if loop_depth >= 1:
                    nested_pairs += 1
                next_depth = loop_depth + 1
                if next_depth > max_depth:
                    max_depth = next_depth
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            comp_count += 1
            g_count = len(node.generators)
            total_loops += g_count
            if loop_depth + g_count >= 2:
                nested_pairs += (loop_depth + g_count - 1)
            next_depth = loop_depth + g_count
            if next_depth > max_depth:
                max_depth = next_depth

        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                nm = node.func.id
                if nm in _C_KERNELS_NN:
                    c_kernels += 1
                if loop_depth >= 1:
                    calls_in_loops += 1
                    if nm not in _SAFE_INLINE_BUILTINS and nm not in _C_KERNELS_NN:
                        user_calls_in_loops += 1
            elif isinstance(node.func, ast.Attribute):
                attr = node.func.attr
                if attr in _C_METHODS_NN:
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

        if isinstance(node, ast.If) and node.orelse and _is_guard_test(node.test):
            for ch in node.body:
                _walk(ch, next_depth)
            return
        if isinstance(node, ast.IfExp) and _is_guard_test(node.test):
            _walk(node.body, next_depth)
            return

        for ch in ast.iter_child_nodes(node):
            if in_generated_fallback(ch):
                continue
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

    return (
        max_depth, total_loops, amortized_whiles, nested_pairs,
        calls_in_loops, user_calls_in_loops, slices_in_loops, subscripts_in_loops,
        list_mem_in_loops, str_concat_in_loops, append_in_loops, comp_count,
        c_kernels, node_count, static_rank, eff_rank, has_cond_fast, is_unmemo_rec, is_memo,
    )


def _nn_clamp(x, lo=-4.0, hi=4.0):
    return lo if x < lo else (hi if x > hi else float(x))


def extract_rewrite_features(before_tree, after_tree, fn_name, rule_id, before_an=None, after_an=None):
    pb = _nn_ast_profile(before_tree, fn_name, before_an)
    pa = _nn_ast_profile(after_tree, fn_name, after_an)
    (b_md, b_tl, b_aw, b_np, b_cl, b_ucl, b_sl, b_sub, b_lm, b_sc, b_ap, b_cc, b_ck, b_nc, b_sr, b_er, _, b_ur, b_mm) = pb
    (a_md, a_tl, a_aw, a_np, a_cl, a_ucl, a_sl, a_sub, a_lm, a_sc, a_ap, a_cc, a_ck, a_nc, a_sr, a_er, a_cf, _, a_mm) = pa

    feats = [
        b_md / 4.0,
        math.log1p(b_tl),
        float(b_aw),
        math.log1p(b_np),
        math.log1p(b_cl),
        math.log1p(b_ucl),
        math.log1p(b_sl),
        math.log1p(b_sub),
        math.log1p(b_lm),
        math.log1p(b_sc),
        math.log1p(b_ap),
        math.log1p(b_cc),
        b_ur,
        min(b_sr, 60) / 30.0,
        _nn_clamp(b_md - a_md, -3.0, 3.0) / 3.0,
        _nn_clamp(b_er - a_er, -30.0, 60.0) / 20.0,
        _nn_clamp(b_sr - a_sr, -30.0, 60.0) / 20.0,
        a_cf,
        math.log1p(b_tl) - math.log1p(a_tl),
        math.log1p(b_np) - math.log1p(a_np),
        _nn_clamp(b_sl - a_sl) / 4.0,
        _nn_clamp(b_lm - a_lm) / 4.0,
        _nn_clamp(b_ucl - a_ucl) / 4.0,
        _nn_clamp(b_ap - a_ap) / 4.0,
        _nn_clamp(a_ck - b_ck, -4.0, 6.0) / 4.0,
        1.0 if a_mm > b_mm else 0.0,
        1.0 if (b_cc >= 2 and a_cc < b_cc and a_tl < b_tl) else 0.0,
        _nn_clamp(math.log1p(a_nc) - math.log1p(b_nc), -2.5, 2.5),
    ]
    r_str = rule_id or ""
    for fam in _RULE_FAMILIES_NN:
        feats.append(1.0 if r_str in fam else 0.0)
    return feats


class _NeuralCostEvaluator:
    def __init__(self, b64_blob):
        raw = _zlib.decompress(_b64.b64decode(b64_blob))
        vals = _struct.unpack("<6522f", raw)
        idx = 0
        def _take_1d(n):
            nonlocal idx
            out = vals[idx:idx + n]
            idx += n
            return out
        def _take_2d_T(in_d, out_d):
            nonlocal idx
            rows = []
            for _ in range(out_d):
                rows.append(vals[idx:idx + in_d])
                idx += in_d
            return rows
        self.mean = _take_1d(44)
        self.std = _take_1d(44)
        self.W1_T = _take_2d_T(44, 64)
        self.b1 = _take_1d(64)
        self.W2_T = _take_2d_T(64, 32)
        self.b2 = _take_1d(32)
        self.Ws_T = _take_2d_T(44, 32)
        self.W3_T = _take_2d_T(32, 2)
        self.b3 = _take_1d(2)

    @staticmethod
    def _gelu(x):
        return 0.5 * x * (1.0 + math.tanh(0.7978845608028654 * (x + 0.044715 * x * x * x)))

    def predict_features(self, feats):
        mean, std = self.mean, self.std
        z = [(feats[i] - mean[i]) / std[i] for i in range(44)]
        gelu = self._gelu
        h1 = [gelu(b + sum(zi * wi for zi, wi in zip(z, w_row))) for b, w_row in zip(self.b1, self.W1_T)]
        h2 = [
            gelu(b + sum(hi * wi for hi, wi in zip(h1, w2_row)) + sum(zi * wsi for zi, wsi in zip(z, ws_row)))
            for b, w2_row, ws_row in zip(self.b2, self.W2_T, self.Ws_T)
        ]
        log2_sp = self.b3[0] + sum(hi * wi for hi, wi in zip(h2, self.W3_T[0]))
        logit = self.b3[1] + sum(hi * wi for hi, wi in zip(h2, self.W3_T[1]))
        clamped = -30.0 if logit < -30.0 else (30.0 if logit > 30.0 else logit)
        win_prob = 1.0 / (1.0 + math.exp(-clamped))
        pred_ratio = 2.0 ** _nn_clamp(log2_sp, -3.0, 9.0)
        beam_score = log2_sp + 0.6 * math.log(win_prob + 1e-6)
        return {
            "log2_speedup": log2_sp,
            "pred_ratio": pred_ratio,
            "win_prob": win_prob,
            "beam_score": beam_score,
        }

    def score_trees(self, before_tree, after_tree, fn_name, rule_id, before_an=None, after_an=None):
        feats = extract_rewrite_features(before_tree, after_tree, fn_name, rule_id, before_an, after_an)
        return self.predict_features(feats)


COST_MODEL = _NeuralCostEvaluator(_NEURAL_WEIGHTS_B64)
_LAST_NEURAL = {}


_ENABLING_PASSES_NN = frozenset({
    "inline_helper", "canon_reverse", "canon_revrange", "canon_diagonal", "dead_branch",
})
_BEAM_WIDTH_NN = 2


def _ast_canon_sig(src):
    try:
        return ast.dump(ast.parse(src), include_attributes=False)
    except Exception:
        return src


def optimize(source, fn_types, program_stdout, program_fast, hints=None, stdin=""):
    """Return (optimized_source, [Change], notes, prescan).
    Candidate rewrites are scored by the embedded Neural Cost Model (44 -> 64 -> 32 -> 2 Residual-GELU MLP)
    and explored via partial-order-reduced Beam Search (width=2 on competing same-function passes).
    Every candidate is gated by formal differential testing and interleaved A/B timing."""
    global _CURRENT_FN_TYPES
    _CURRENT_FN_TYPES = fn_types
    _STDIN_CONTEXT["stdin"] = stdin or ""
    _ph = _Phases()
    neural_stats = {
        "candidates_scored": 0,
        "states_explored": 1,
        "branch_splits": 0,
        "beam_width": _BEAM_WIDTH_NN,
    }
    prescan = []
    try:
        _ptree = set_parents(ast.parse(source))
        _pan = StaticAnalyzer(_ptree)
        for _fn in [n for n in ast.walk(_ptree) if isinstance(n, ast.FunctionDef)]:
            _nd = static_nondeterminism(_fn)
            if _nd and not (len(_effective_fn_args(_fn)) == 0 and _nd == "input()" and (bool((stdin or "").strip()) or _only_stdio_impurity(_fn))):
                prescan.append({"function": _fn.name, "rule": "all rules", "reason": f"non-deterministic ({_nd})"})
            if _pan.recursion_info(_fn):
                _pp = purity_problem(_fn, memo=True, tags=fn_types.get(_fn.name))
                if _pp:
                    prescan.append({"function": _fn.name, "rule": "memo", "reason": _pp})
    except Exception:
        pass

    current = source
    changes_out = []
    notes = []
    skipped = []
    rejected_keys = set()
    skipped_keys = set()
    applied_keys = set()
    fn_strat_cache = {}
    cal_ns_cache = {}

    def _verify_candidate(base_src, new_src, tname, kind, fn_name, change, orig_cap, orig_exp):
        local_notes = []
        ok, msg, cap, ab = True, "", orig_cap, None
        res_inconclusive = False
        auto_seed_stdin = None
        ver = {"method": "none", "inputs": 0, "valid": 0, "exception_parity": 0}
        _base_tree_v = set_parents(ast.parse(base_src))
        verify_fn = _resolve_callable_owner(_base_tree_v, fn_name)
        if verify_fn and verify_fn in fn_types:
            if verify_fn != fn_name:
                _base_an_v = StaticAnalyzer(_base_tree_v)
                cap = _fn_int_cap(_base_an_v, verify_fn)
                orig_exp = _fn_is_exp(_base_an_v, verify_fn)
            res = differential_test(
                base_src, new_src, verify_fn, fn_types[verify_fn], int_cap=cap,
                slow=(0.001 if orig_exp else 0.01), hints=hints,
                source_tree=_base_tree_v,
            )
            res_inconclusive = bool(res.get("inconclusive"))
            ok, msg = res["ok"], res["msg"]
            ver = {
                "method": "differential testing",
                "inputs": res["run"],
                "valid": res["valid"],
                "exception_parity": res["exc"],
                "capped": res.get("capped", False),
                "budget_hit": res.get("budget_hit", False),
            }
            if res["valid"] == 0 and (ok or (res_inconclusive and fn_types[verify_fn] == [] and (stdin or "").strip())):
                if program_fast and program_stdout.strip():
                    ok_s, v_s, exc_s, msg_s = _verify_stdin_program(base_src, new_src, stdin, program_stdout)
                    ok = ok_s
                    res_inconclusive = False
                    ver = {"method": "program output (stdin verification)", "inputs": v_s + exc_s, "valid": v_s, "exception_parity": exc_s}
                    msg = msg_s
                elif ok:
                    ok = False
                    msg = "no valid inputs could be generated for this signature, so equivalence cannot be checked — not applied"
            elif res["valid"] == 0 and res_inconclusive and fn_types[verify_fn] == [] and not (stdin or "").strip():
                with _quiet():
                    zres = _auto_verify_zero_arg_stdin(base_src, new_src, verify_fn)
                ok = zres["ok"]
                res_inconclusive = bool(zres.get("inconclusive"))
                msg = zres["msg"]
                auto_seed_stdin = zres.get("best_stdin")
                ver = {
                    "method": "differential testing (synthesized stdin)",
                    "inputs": zres["run"],
                    "valid": zres["valid"],
                    "exception_parity": zres["exc"],
                }
        elif program_fast and program_stdout.strip():
            ok_s, v_s, exc_s, msg_s = _verify_stdin_program(base_src, new_src, stdin, program_stdout)
            ok = ok_s
            ver = {"method": "program output", "inputs": v_s + exc_s, "valid": v_s, "exception_parity": exc_s}
            msg = msg_s
        else:
            ok = False
            msg = "top-level rewrite cannot be verified (program is slow or prints nothing) — not applied"

        if ok and verify_fn and verify_fn in fn_types:
            if auto_seed_stdin is not None:
                with _quiet():
                    ab = _ab_guard_stdin(base_src, new_src, verify_fn, auto_seed_stdin)
                if ab_guard_regression(ab) and tname not in PORTABLE_RULES:
                    ok = False
                    msg = (
                        f"measured {1 / ab['ratio']:.2f}× SLOWER at n={ab['n']} (spread ±{ab['noise'] * 100:.1f}%) "
                        "on synthesized stdin — rejected by the regression guard"
                    )
                return ok, res_inconclusive, msg, ver, ab, local_notes

            saved_outer_strat = dict(STRATEGY)
            if len(fn_types) > 1:
                if verify_fn not in fn_strat_cache:
                    try:
                        if "ns" not in cal_ns_cache:
                            cal_ns_cache["ns"] = load_namespace(source, "__strat_cal__")
                            cal_ns_cache["tree"] = set_parents(ast.parse(source))
                        _fa_cal = _resolve_fn_callable(cal_ns_cache["ns"], verify_fn)
                        _t_cal = cal_ns_cache["tree"]
                        _fn_cal = next(x for x in ast.walk(_t_cal) if isinstance(x, ast.FunctionDef) and x.name == verify_fn)
                        _tags_cal = probe_signature_prioritized(_fa_cal, fn_types[verify_fn]) if callable(_fa_cal) else fn_types[verify_fn]
                        _sh_cal = shape_map(_fn_cal, _tags_cal, source_tree=_t_cal)
                        with _quiet():
                            fn_strat_cache[verify_fn] = dict(choose_adversarial_strategy(_fa_cal, _tags_cal, exp_like=orig_exp, shapes=_sh_cal))
                    except Exception:
                        fn_strat_cache[verify_fn] = dict(STRATEGY)
                STRATEGY.update(fn_strat_cache[verify_fn])
            try:
                with _quiet():
                    ab = ab_guard(base_src, new_src, verify_fn, fn_types[verify_fn], exp_like=orig_exp)
                if ab_guard_regression(ab) and tname not in PORTABLE_RULES:
                    saved = dict(STRATEGY)
                    set_strategy(list="unique", secondary="half", primary="n")
                    with _quiet():
                        ab2 = ab_guard(base_src, new_src, verify_fn, fn_types[verify_fn], exp_like=orig_exp)
                    STRATEGY.update(saved)
                    if ab2 and ab2.get("ratio") and not ab_guard_regression(ab2):
                        local_notes.append(
                            f"{change.title}: slower on the worst-case input shape ({1 / ab['ratio']:.2f}× slower) "
                            f"but {ab2['ratio']:.2f}× faster on the default shape — kept"
                        )
                        ab = ab2
                    else:
                        ok = False
                        msg = (
                            f"measured {1 / ab['ratio']:.2f}× SLOWER at n={ab['n']} (spread ±{ab['noise'] * 100:.1f}%) "
                            "on both the worst-case and default input shapes — rejected by the regression guard"
                        )
            finally:
                STRATEGY.update(saved_outer_strat)
        return ok, res_inconclusive, msg, ver, ab, local_notes

    for outer in range(3):
        before_outer = current
        for phase_name in PHASES:
            # Neural Cost-Guided Beam Search across all rules in `phase_name`
            beam = [{
                "src": current,
                "sig": _ast_canon_sig(current),
                "cum_score": 0.0,
                "changes": [],
                "notes": [],
                "applied_keys": set(applied_keys),
            }]
            phase_non_applied = []

            max_steps = max(20, 3 * max(1, len(fn_types)))
            for _step in range(max_steps):
                next_beam = []
                expanded_any = False

                for st in beam:
                    base_tree = set_parents(ast.parse(st["src"]))
                    base_an = StaticAnalyzer(base_tree)
                    scored_cands = []

                    for p_idx, tname in enumerate(PHASE_ORDER[phase_name]):
                        try:
                            raw_cands = _run_finder(tname, base_tree, base_an)
                        except Exception as e:
                            err_msg = f"{tname}: finder error {type(e).__name__}: {e}"
                            if err_msg not in notes:
                                notes.append(err_msg)
                            continue
                        for kind, fn_name, payload, change in raw_cands:
                            if (change.title, change.before) in rejected_keys:
                                continue
                            if (tname, fn_name, change.before) in st["applied_keys"]:
                                continue
                            if kind in WHOLE_FUNCTION_KINDS and (tname, fn_name) in st["applied_keys"]:
                                continue
                            change.rule = tname
                            gate = gate_candidate(tname, fn_name, base_tree, base_an, fn_types, change)
                            if gate:
                                sk_key = (tname, fn_name or "<module>", gate, change.before)
                                if sk_key not in skipped_keys:
                                    skipped_keys.add(sk_key)
                                    change.status = "skipped"
                                    change.message = gate
                                    skipped.append({"function": fn_name or "<module>", "rule": tname, "reason": gate})
                                    phase_non_applied.append(change)
                                    notes.append(f"skipped {tname} on {fn_name or '<module>'}: {gate}")
                                continue
                            if change.kind == "advice":
                                adv_key = (tname, fn_name, change.before)
                                if adv_key not in st["applied_keys"] and adv_key not in applied_keys:
                                    change.status = "suggested"
                                    change.message = (
                                        "Advice only — never applied automatically: it changes semantics "
                                        "(trailing newline is kept, EOF returns '' instead of raising EOFError) and cannot be verified without stdin."
                                    )
                                    st["applied_keys"].add(adv_key)
                                    applied_keys.add(adv_key)
                                    phase_non_applied.append(change)
                                continue

                            # Materialize candidate AST on a clean scratch parse to score with Neural Cost Model
                            cand_tree = set_parents(ast.parse(st["src"]))
                            cand_an = StaticAnalyzer(cand_tree)
                            fresh = _run_finder(tname, cand_tree, cand_an)
                            match = None
                            for fk, ffn, fpayload, fchange in fresh:
                                if fchange.title == change.title and fchange.before == change.before and fchange.after == change.after:
                                    match = (fk, ffn, fpayload, fchange)
                                    break
                            if match is None:
                                continue
                            mkind, mfn, mpayload, mchange = match
                            mchange.rule = tname
                            try:
                                apply_change(cand_tree, mkind, mpayload, cand_an)
                                new_src = dump_src(cand_tree)
                                compile(new_src, "<opt>", "exec")
                            except Exception as e:
                                rej_key = (mchange.title, mchange.before)
                                if rej_key not in rejected_keys:
                                    rejected_keys.add(rej_key)
                                    mchange.status = "rejected"
                                    mchange.message = f"could not apply: {type(e).__name__}: {e}"
                                    phase_non_applied.append(mchange)
                                continue
                            if _same_code(st["src"], new_src):
                                continue

                            cand_tree_scored = set_parents(ast.parse(new_src))
                            cand_an_scored = StaticAnalyzer(cand_tree_scored)
                            pred = COST_MODEL.score_trees(
                                base_tree, cand_tree_scored, mfn, tname, base_an, cand_an_scored
                            )
                            neural_stats["candidates_scored"] += 1
                            mchange.neural = {
                                "pred_ratio": round(pred["pred_ratio"], 2),
                                "win_prob": round(pred["win_prob"], 3),
                                "beam_score": round(pred["beam_score"], 3),
                            }
                            lookahead_bonus = 0.35 if (tname in _ENABLING_PASSES_NN and pred["win_prob"] >= 0.35) else 0.0
                            rank_score = pred["beam_score"] + lookahead_bonus - 1e-4 * p_idx
                            scored_cands.append((
                                rank_score, pred, tname, mkind, mfn, mchange, new_src,
                                _fn_int_cap(base_an, mfn) if mfn else None,
                                _fn_is_exp(base_an, mfn) if mfn else False,
                            ))

                    if not scored_cands:
                        next_beam.append(st)
                        continue

                    scored_cands.sort(key=lambda item: item[0], reverse=True)

                    state_succs = []
                    primary_fn = None
                    primary_rule = None

                    for rank_score, pred, tname, mkind, mfn, mchange, new_src, orig_cap, orig_exp in scored_cands:
                        if (mchange.title, mchange.before) in rejected_keys:
                            continue
                        # Partial-order beam reduction: once 1 verified successor exists, only spawn a 2nd
                        # parallel beam branch if a DIFFERENT rule competes on the SAME function.
                        if state_succs:
                            if len(state_succs) >= _BEAM_WIDTH_NN:
                                break
                            if not (mfn and mfn == primary_fn and tname != primary_rule and pred["win_prob"] >= 0.25):
                                continue

                        _progress(
                            "optimize",
                            f"rule `{tname}` (neural {pred['pred_ratio']:.2f}x, p={pred['win_prob']:.2f}) matched in {mfn or '<module>'}: {mchange.title}",
                            {"title": mchange.title, "rule": tname, "neural": mchange.neural},
                        )
                        ok, res_inc, msg, ver, ab, local_notes = _verify_candidate(
                            st["src"], new_src, tname, mkind, mfn, mchange, orig_cap, orig_exp
                        )
                        mchange.verification = ver
                        mchange.ab = ({"ratio": ab["ratio"], "noise": ab["noise"], "n": ab["n"]} if ab and ab.get("ratio") else None)

                        if ok:
                            mchange.status = "applied"
                            if ver["method"] == "differential testing":
                                mchange.message = (
                                    f"verified against the previous version on {ver['valid']} valid inputs"
                                    + ("; integer inputs capped where the original exceeded 10 ms per call" if ver.get("capped") else "")
                                    + ("; stopped at the 1.5 s verification budget" if ver.get("budget_hit") else "")
                                    + (f" (+{ver['exception_parity']} inputs where both raise the same exception)" if ver["exception_parity"] else "")
                                )
                            else:
                                mchange.message = msg
                            if mchange.ab:
                                mchange.message += (
                                    f"; A/B at n={mchange.ab['n']}: {mchange.ab['ratio']:.2f}× "
                                    f"(noise ±{mchange.ab['noise'] * 100:.0f}%)"
                                )
                            elif mfn and mfn in fn_types:
                                mchange.message += "; A/B timing unavailable for this function"
                            if tname in PORTABLE_RULES:
                                mchange.portable = True
                                mchange.portable_note = _portable_note(mchange)

                            next_applied = set(st["applied_keys"])
                            next_applied.add((tname, mfn, mchange.before))
                            if mkind in WHOLE_FUNCTION_KINDS:
                                next_applied.add((tname, mfn))

                            if mchange.ab and mchange.ab.get("ratio"):
                                step_gain = 0.65 * math.log2(max(mchange.ab["ratio"], 0.125)) + 0.35 * pred["log2_speedup"]
                            else:
                                step_gain = pred["log2_speedup"]

                            succ = {
                                "src": new_src,
                                "sig": _ast_canon_sig(new_src),
                                "cum_score": st["cum_score"] + step_gain,
                                "changes": st["changes"] + [mchange],
                                "notes": st["notes"] + local_notes,
                                "applied_keys": next_applied,
                            }
                            state_succs.append(succ)
                            neural_stats["states_explored"] += 1
                            if len(state_succs) == 1:
                                primary_fn = mfn
                                primary_rule = tname
                            else:
                                neural_stats["branch_splits"] += 1
                            _progress("optimize", f"Applied: {mchange.title}", {"title": mchange.title, "status": "applied"})
                        elif res_inc:
                            mchange.status = "inconclusive"
                            mchange.message = f"not applied — {msg}"
                            skipped.append({"function": mfn or "<module>", "rule": tname, "reason": msg})
                            rejected_keys.add((mchange.title, mchange.before))
                            phase_non_applied.append(mchange)
                            _progress("optimize", f"Inconclusive: {mchange.title} ({msg})", {"title": mchange.title, "status": "inconclusive"})
                        else:
                            mchange.status = "rejected"
                            mchange.message = f"reverted — {msg}"
                            rejected_keys.add((mchange.title, mchange.before))
                            phase_non_applied.append(mchange)
                            _progress("optimize", f"Reverted: {mchange.title} ({msg})", {"title": mchange.title, "status": "rejected"})

                    if state_succs:
                        expanded_any = True
                        next_beam.extend(state_succs)
                    else:
                        next_beam.append(st)

                if not expanded_any:
                    beam = next_beam
                    break

                # Deduplicate beam states by canonical AST signature and retain top `_BEAM_WIDTH_NN`
                dedup = {}
                for cand_st in next_beam:
                    sig = cand_st["sig"]
                    if sig not in dedup or cand_st["cum_score"] > dedup[sig]["cum_score"]:
                        dedup[sig] = cand_st
                beam = sorted(dedup.values(), key=lambda s: s["cum_score"], reverse=True)[:_BEAM_WIDTH_NN]

            best_state = max(beam, key=lambda s: s["cum_score"])
            current = best_state["src"]
            applied_keys = best_state["applied_keys"]
            changes_out.extend(best_state["changes"])
            changes_out.extend(phase_non_applied)
            for nt in best_state["notes"]:
                if nt not in notes:
                    notes.append(nt)

        if _same_code(before_outer, current):
            break

    # Final cleanup pass: dead branches / unused variables / trivial returns left behind by earlier rewrites.
    for tname in ["dead_branch", "dead_code", "cleanup"]:
        for attempt in range(8):
            tree = set_parents(ast.parse(current))
            an_clean = StaticAnalyzer(tree)
            done = False
            for kind, fn_name, payload, change in _run_finder(tname, tree, an_clean):
                if (change.title, change.before) in rejected_keys:
                    continue
                if gate_candidate(tname, fn_name, tree, an_clean, fn_types, change) is not None:
                    continue
                tree_before = set_parents(ast.parse(current))
                an_before = StaticAnalyzer(tree_before)
                try:
                    apply_change(tree, kind, payload, None)
                    new_src = dump_src(tree)
                    compile(new_src, "<opt>", "exec")
                except Exception:
                    continue
                if _same_code(current, new_src):
                    continue
                tree_after = set_parents(ast.parse(new_src))
                an_after = StaticAnalyzer(tree_after)
                pred = COST_MODEL.score_trees(tree_before, tree_after, fn_name, tname, an_before, an_after)
                neural_stats["candidates_scored"] += 1
                change.neural = {
                    "pred_ratio": round(pred["pred_ratio"], 2),
                    "win_prob": round(pred["win_prob"], 3),
                    "beam_score": round(pred["beam_score"], 3),
                }
                current = new_src
                change.rule = tname
                change.status = "applied"
                change.message = "final cleanup pass (covered by the end-to-end verification of the final program)"
                changes_out.append(change)
                done = True
                break
            if not done:
                break

    _ph.done("rewrite search")
    _ph.done("final cleanup pass")
    remaining = []
    tree = set_parents(ast.parse(current))
    an_final = StaticAnalyzer(tree)
    for phase_name in PHASES:
        for tname in PHASE_ORDER[phase_name]:
            try:
                cands = _run_finder(tname, tree, an_final)
            except Exception:
                continue
            for kind, fn_name, payload, change in cands:
                if change.kind == "advice" or (change.title, change.before) in rejected_keys:
                    continue
                if any(sk_["rule"] == tname and sk_["function"] == (fn_name or "<module>") for sk_ in skipped):
                    continue
                if gate_candidate(tname, fn_name, tree, an_final, fn_types, change) is not None:
                    continue
                remaining.append(f"{tname}: {change.title}")
    literal = sum(
        1 for n in ast.walk(tree)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("max", "min")
        and len(n.args) == 1 and isinstance(n.args[0], (ast.Tuple, ast.List)) and not n.args[0].elts
    )
    _LAST_GATE.clear()
    _LAST_GATE.update({"converged": not remaining, "remaining": remaining[:8], "literal_errors": literal})
    _LAST_NEURAL.clear()
    _LAST_NEURAL.update({**_NEURAL_META, **neural_stats})
    _ph.done("convergence check")
    seen = set()
    final = []
    for c in changes_out:
        key = (c.title, c.before, c.status)
        if key in seen:
            continue
        seen.add(key)
        final.append(c)
    seen_skip = {(x["function"], x["rule"], x["reason"]) for x in prescan}
    for x in skipped:
        key = (x["function"], x["rule"], x["reason"])
        if key not in seen_skip:
            prescan.append(x)
            seen_skip.add(key)
    return current, final, notes, prescan


# --------------------------------------------------------------------------
# Pipeline
# --------------------------------------------------------------------------
def _variant_cost(self, fn, node, take_true):
    """Cost of `fn` when the branch `node` is replaced by one of its arms (used for conditional complexity)."""
    try:
        fn2 = ast.parse(ast.unparse(fn)).body[0]
        a, b = list(ast.walk(fn)), list(ast.walk(fn2))
        if len(a) != len(b):
            return None
        idx = next(i for i, x in enumerate(a) if x is node)
        n2 = b[idx]
        if type(n2) is not type(node):
            return None
        mod = ast.Module(body=[fn2], type_ignores=[])
        set_parents(mod)
        if isinstance(n2, ast.IfExp):
            _replace_node(mod, n2, n2.body if take_true else n2.orelse)
            set_parents(mod)
            if take_true:
                while True:
                    sib = next(
                        (s for s in ast.walk(mod)
                         if isinstance(s, ast.IfExp) and isinstance(s.test, ast.Compare)
                         and len(s.test.ops) == 1 and isinstance(s.test.ops[0], ast.IsNot)
                         and isinstance(s.test.left, ast.Name) and s.test.left.id in self.set_like
                         and isinstance(s.test.comparators[0], ast.Constant) and s.test.comparators[0].value is None),
                        None,
                    )
                    if sib is None:
                        break
                    _replace_node(mod, sib, sib.body)
                    set_parents(mod)
        else:
            _splice_stmts(n2, n2.body if take_true else n2.orelse)
        set_parents(mod)
        return StaticAnalyzer(mod).function_cost(fn2.name)
    except Exception:
        return None


def _conditional_costs(self, fn):
    import builtins
    _BUILTIN_NAMES = set(dir(builtins)) | {"None", "True", "False"}   # isinstance(a, (list, tuple, str)) etc.
    """Guarded rewrites keep a fallback branch, so the class has two answers. Report them:
        {'guard': ..., 'guard_true_is_worst': bool, 'worst': O(...), 'otherwise': O(...)}
    The condition shown is the PARAMETER-level one: a local test of the form
    `X is not None` where `X = ... if G else None` displays as `G` (they are equivalent)."""
    params = {a.arg for a in fn.args.args}
    overall = self.function_cost(fn.name)
    out = []

    def free_names(test):
        bound = set()
        for c in ast.walk(test):
            if isinstance(c, ast.comprehension):
                bound |= {t.id for t in ast.walk(c.target) if isinstance(t, ast.Name)}
            if isinstance(c, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
                for g in c.generators:
                    bound |= {t.id for t in ast.walk(g.target) if isinstance(t, ast.Name)}
        calls = {n.func.id for n in ast.walk(test) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        return {x.id for x in ast.walk(test)
                if isinstance(x, ast.Name) and x.id not in bound and x.id not in calls}

    # locals assigned from an expression over a param (`X = f(a) if G else None`) and loop targets
    # are derived from parameters, so a guard on them is still a condition on the input
    loop_vars = set()

    def collect_loop_targets(node):
        cur = getattr(node, "_parent", None)
        while cur is not None:
            if isinstance(cur, ast.For):
                loop_vars.update(t.id for t in ast.walk(cur.target) if isinstance(t, ast.Name))
            cur = getattr(cur, "_parent", None)

    param_derived = set()
    assign_pairs = [
        (n.targets[0].id, {x.id for x in ast.walk(n.value) if isinstance(x, ast.Name)})
        for n in ast.walk(fn)
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
    ]
    for n in ast.walk(fn):
        if isinstance(n, (ast.Assign, ast.AugAssign)):
            tgts = n.targets if isinstance(n, ast.Assign) else [n.target]
            for t in tgts:
                if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name):
                    assign_pairs.append((t.value.id, {x.id for x in ast.walk(n.value) if isinstance(x, ast.Name)} | {x.id for x in ast.walk(t.slice) if isinstance(x, ast.Name)}))
        elif isinstance(n, ast.Call):
            if isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.attr in ("append", "extend", "add", "update"):
                assign_pairs.append((n.func.value.id, {x.id for a in n.args for x in ast.walk(a) if isinstance(x, ast.Name)}))
            elif call_name(n) in ("_count_elements", "._count_elements") and len(n.args) >= 2 and isinstance(n.args[0], ast.Name):
                assign_pairs.append((n.args[0].id, {x.id for x in ast.walk(n.args[1]) if isinstance(x, ast.Name)}))
    changed_pd = True
    while changed_pd:
        changed_pd = False
        known_ids = params | param_derived
        for tgt_id, rhs_ids in assign_pairs:
            if tgt_id not in param_derived and (rhs_ids & known_ids):
                param_derived.add(tgt_id)
                changed_pd = True
    # local defined as `X = expr if G else None`  ->  `X is not None` means G
    local_guard = {}
    for n in ast.walk(fn):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) \
                and isinstance(n.value, ast.IfExp) and isinstance(n.value.orelse, ast.Constant) \
                and n.value.orelse.value is None:
            local_guard[n.targets[0].id] = ast.unparse(n.value.test)

    def display_guard(test):
        parts = []
        for conj in (test.values if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And) else [test]):
            if isinstance(conj, ast.Compare) and len(conj.ops) == 1 and isinstance(conj.ops[0], (ast.Is, ast.IsNot)) \
                    and isinstance(conj.left, ast.Name) and isinstance(conj.comparators[0], ast.Constant) \
                    and conj.comparators[0].value is None and conj.left.id in local_guard:
                parts.append(local_guard[conj.left.id])
            else:
                parts.append(ast.unparse(conj))
        return " and ".join(parts)

    for n in ast.walk(fn):
        if len(out) >= 2:
            break
        if not isinstance(n, (ast.If, ast.IfExp)):
            continue
        if not isinstance(n.test, (ast.Compare, ast.BoolOp, ast.UnaryOp, ast.Call)):
            continue        # guards may be a bare call: isinstance(x, (list, tuple)) / all(...)
        if isinstance(n.test, ast.Call) and is_name(n.test.func, "range"):
            continue        # trivial empty-range boundary check (e.g., `... if range(...) else 1`)
        collect_loop_targets(n)
        names = free_names(n.test) - loop_vars - _BUILTIN_NAMES
        unknown = {x for x in names if x not in params and x not in param_derived}
        if not names or unknown:
            continue
        ct, cf = self._variant_cost(fn, n, True), self._variant_cost(fn, n, False)
        if ct is None or cf is None or ct.key() == cf.key():
            continue
        worst, other, exp_true = (ct, cf, True) if ct.key() > cf.key() else (cf, ct, False)
        if worst.key() != overall.key():
            continue
        g = display_guard(n.test)
        out.append({"when": g if exp_true else f"not ({g})",
                    "guard": g, "guard_true_is_worst": bool(exp_true),
                    "worst": str(worst), "otherwise": str(other),
                    "rank_worst": worst.rank(), "rank_other": other.rank()})
    return out


StaticAnalyzer._variant_cost = _variant_cost
StaticAnalyzer._conditional_costs = _conditional_costs


def _rank_of(label):
    """numeric rank of a complexity label such as 'O(n²)' / 'O(n · log n)' (higher = slower)"""
    try:
        table = {"O(1)": 0, "O(log n)": 1, "O(√n)": 5, "O(n)": 10, "O(n · log n)": 11, "O(n²)": 20, "O(n³)": 30}
        if label in table:
            return table[label]
        import re as _re
        m = _re.match(r"O\((\d+)\^n\)", label or "")
        return 50 + int(m.group(1)) if m else 10
    except Exception:
        return 10


def consistency_check(static, static2, target, speed, fit_o, fit_p):
    """Cross-check the static complexity claim against what the benchmark actually showed, for ONE function."""
    if not speed:
        return {"status": "n/a", "message": "no measurement to compare against"}
    big = speed[-1]["speedup"] or 0
    f1 = next((f for f in static.get("functions", []) if f["name"] == target), None)
    f2 = next((f for f in static2.get("functions", []) if f["name"] == target), None)
    t1_lbl = f1.get("time") if f1 else static.get("overall")
    t2_lbl = f2.get("time") if f2 else static2.get("overall")
    ro = _rank_of(t1_lbl) if f1 else static.get("overall_rank", _rank_of(t1_lbl))
    rp = _rank_of(t2_lbl) if f2 else static2.get("overall_rank", _rank_of(t2_lbl))
    f2 = f2 or {}
    cond = f2.get("conditional") or []
    if cond:
        c0 = cond[0]
        return {"status": "conditional",
                "message": (f"worst case stays {f2.get('time')} because a fallback branch is live ({c0.get('when')}); "
                            f"otherwise {c0.get('otherwise')}. The measured {big:.1f}× is for inputs that take the fast path.")}
    if big and big > 5 and rp >= ro:
        if ro == rp and ro <= 11:
            return {"status": "agree",
                    "message": (f"measured {big:.1f}× constant-factor speedup within {t2_lbl} "
                                "(Python loop pushed down to C-level primitives)")}
        return {"status": "static_mismatch",
                "message": (f"measured {big:.1f}× faster while the static class is unchanged ({t1_lbl} → {t2_lbl}); "
                            "a fallback branch keeps the worst case, so the class is right and the speed-up is input-dependent")}
    if big and big < 1.15 and rp < ro:
        return {"status": "static_over_optimistic",
                "message": (f"static class improves {t1_lbl} → {t2_lbl} but the measured speed-up is only {big:.2f}×; "
                            "the static claim is unconfirmed at this input size")}
    return {"status": "agree", "message": "static class and measurement are consistent"}


def _portable_note(change):
    r = (change.ab or {}).get("ratio")
    seen = ("no measurable difference" if r is None or 0.9 <= r <= 1.1 else (f"{r:.2f}× faster" if r > 1 else f"{1 / r:.2f}× slower"))
    return (f"Portable rewrite kept: `{change.title}`. CPython measured {seen} here — CPython special-cases `s = s + x` when the string has a single "
            "reference, which hides the quadratic copying, but that is an implementation detail: ''.join(...) is O(n) on every interpreter. "
            "The speed-up on PyPy was not measured by this tool.")


def _collect_calls(tree):
    calls = collections.defaultdict(list)
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            calls[n.func.id].append(n)
    return calls


def pick_target_function(tree, static, calls):
    fns = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    if not fns:
        return None
    top_called = []
    for s in tree.body:
        if isinstance(s, ast.FunctionDef):
            continue
        for n in ast.walk(s):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in fns:
                top_called.append(n.func.id)
    ranks = {f["name"]: f["rank"] for f in static["functions"]}
    cands = top_called or list(fns)
    cands = [c for c in cands if fns[c].args.args]
    if not cands:
        return None
    return max(cands, key=lambda c: (ranks.get(c, 0), c in top_called))


def _same_code(a, b):
    try:
        return ast.dump(ast.parse(a)) == ast.dump(ast.parse(b))
    except Exception:
        return a == b


def _run_json(r, times=None):
    ts = times if times else r.times
    return {"ok": r.ok, "error": r.error, "stdout": r.stdout[-4000:],
            "times_ms": [t * 1000 for t in ts],
            "best_ms": min(ts) * 1000 if ts else None,
            "median_ms": _median(ts) * 1000 if ts else None}


def paired_program_times(src_a, src_b, rounds=4, budget=1.5, stdin=""):
    ta, tb = [], []
    start = time.perf_counter()
    for i in range(rounds):
        order = (("a", src_a), ("b", src_b)) if i % 2 == 0 else (("b", src_b), ("a", src_a))
        for tag, s in order:
            res = run_program(s, repeats=1, stdin=stdin)
            if not res.ok or not res.times:
                return None
            (ta if tag == "a" else tb).append(res.times[0])
        if time.perf_counter() - start > budget:
            break
    return ta, tb


def contest_template(code):
    return ("# Contest scaffold — generic boilerplate, NOT verified or benchmarked by the engine.\n"
            "import sys\n"
            "input = sys.stdin.readline          # keeps the trailing newline; returns '' at EOF\n"
            "sys.setrecursionlimit(10**6)        # raise only if you need deep recursion\n\n" + code.strip() + "\n")


def _program_failure_message(program, stdin):
    msg = (program or {}).get("message", "") or ""
    if "EOFError" in msg and not (stdin or "").strip():
        return "program reads input but the stdin box is empty"
    return msg


