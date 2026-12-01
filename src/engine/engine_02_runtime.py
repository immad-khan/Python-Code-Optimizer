def run_program_stdin(code, stdin="", repeats=1):
    res = ExecResult()
    try:
        compiled = compile(code, "<user_code>", "exec")
    except SyntaxError as e:
        res.ok = False
        res.error = f"SyntaxError: {e.msg} (line {e.lineno})"
        return res
    for i in range(repeats):
        ns = {"__name__": "__main__"}
        buf, inbuf = io.StringIO(), io.StringIO(stdin)
        old_out, old_in = sys.stdout, sys.stdin
        sys.stdout, sys.stdin = buf, inbuf
        t0 = time.perf_counter()
        try:
            with_deadline(exec, 1.0)(compiled, ns)
            dt = time.perf_counter() - t0
        except _Deadline:
            dt = time.perf_counter() - t0
            res.ok = False
            res.error = "TimeoutError: program execution exceeded 1.00s"
        except BaseException as e:  # noqa
            dt = time.perf_counter() - t0
            res.ok = False
            res.error = f"{type(e).__name__}: {e}"
        finally:
            sys.stdout, sys.stdin = old_out, old_in
        if i == 0:
            res.stdout = buf.getvalue()
            res.namespace = ns
        res.times.append(dt)
    return res


def compare_programs(orig_src, new_src, stdin="", rounds=5):
    """Alternate order, at least 5 runs, median. Never compares if the original fails."""
    ra = run_program_stdin(orig_src, stdin, 1)
    if not ra.ok:
        return {"status": "original_failed", "message": f"original failed, no comparison ({ra.error})",
                "orig_ms": None, "opt_ms": None, "median_ms": None, "shown": False}
    rb = run_program_stdin(new_src, stdin, 1)
    ta, tb = [], []
    for r in range(rounds):
        order = ["a", "b"] if r % 2 == 0 else ["b", "a"]
        for which in order:
            if which == "a":
                out = run_program_stdin(orig_src, stdin, 1)
                if not out.ok:
                    return {"status": "original_failed", "message": f"original failed, no comparison ({out.error})",
                            "orig_ms": None, "opt_ms": None, "median_ms": None, "shown": False}
                ta.append(out.times[0])
            else:
                out = run_program_stdin(new_src, stdin, 1)
                if not out.ok:
                    return {"status": "optimized_failed", "message": f"optimized failed ({out.error})",
                            "orig_ms": _median(ta) * 1000 if ta else None, "opt_ms": None, "median_ms": None, "shown": False}
                tb.append(out.times[0])
    ma, mb = _median(ta), _median(tb)
    shown = ma >= 0.0005 and mb >= 0.0005
    return {"status": "ok" if ra.stdout == rb.stdout else "stdout_differs",
            "message": "stdout identical" if ra.stdout == rb.stdout else "stdout differs",
            "orig_ms": ma * 1000, "opt_ms": mb * 1000,
            "ratio": (ma / mb) if mb else None, "median_ms": ma * 1000, "shown": shown,
            "stdout_match": ra.stdout == rb.stdout, "stdin": stdin[:200]}


# --------------------------------------------------------------------------
# Optimizer transformations
# --------------------------------------------------------------------------
class Change:
    def __init__(self, title, detail, fn, before, after, kind="complexity"):
        self.title = title
        self.detail = detail
        self.fn = fn
        self.before = before
        self.after = after
        self.kind = kind  # complexity | constant | advice
        self.status = "pending"
        self.message = ""
        self.rule = None
        self.verification = None  # {"method", "inputs", "valid", "exception_parity"}
        self.ab = None            # {"ratio", "noise", "n"} from the regression guard
        self.portable = False
        self.portable_note = None
        self.neural = None        # {"pred_ratio", "win_prob", "beam_score"} from the neural cost model

    def to_json(self):
        return {"title": self.title, "detail": self.detail, "function": self.fn,
                "before": self.before, "after": self.after, "kind": self.kind,
                "status": self.status, "message": self.message, "rule": self.rule,
                "verification": self.verification, "ab": self.ab,
                "portable": self.portable, "portable_note": self.portable_note,
                "neural": self.neural}


def _enclosing_function(node):
    cur = getattr(node, "_parent", None)
    while cur is not None:
        if isinstance(cur, ast.FunctionDef):
            return cur
        cur = getattr(cur, "_parent", None)
    return None


def _parent_stmt_list(stmt):
    """(container_list, index) where stmt lives"""
    parent = getattr(stmt, "_parent", None)
    if parent is None:
        return None, -1
    for _, lst in iter_stmt_lists(parent):
        for i, s in enumerate(lst):
            if s is stmt:
                return lst, i
    return None, -1


def _iter_owned_stmt_lists(scope):
    """Yield `(owner_node, stmts)` for every statement list inside `scope` owned by `scope`
    (visits nested `if/else`, `for`, `while`, `try`, `with` blocks without crossing into inner defs/classes)."""
    fn = scope if isinstance(scope, ast.FunctionDef) else None
    seen = set()
    stack = [scope]
    while stack:
        cur = stack.pop()
        for _, stmts in iter_stmt_lists(cur):
            if id(stmts) in seen:
                continue
            seen.add(id(stmts))
            if stmts and _enclosing_function(stmts[0]) is not fn:
                continue
            yield cur, stmts
            for st in reversed(stmts):
                if not isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    stack.append(st)


def _loads_outside(nodes, exclude_ids):
    out = set()
    for root in nodes:
        for n in ast.walk(root):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and id(n) not in exclude_ids:
                out.add(n.id)
    return out


def _live_after_in_scope(scope, stmts, end_idx, start_idx=None):
    """Return all variable names potentially read (`ast.Load`) after `stmts[start_idx:end_idx]` within `scope`,
    accounting for statements after enclosing `if`/`try` blocks and subsequent iterations of enclosing loops,
    while excluding loads inside the rewritten region itself."""
    if end_idx > 0 and isinstance(stmts[end_idx - 1], (ast.Return, ast.Raise)):
        return set()
    if start_idx is None:
        start_idx = max(0, end_idx - 2)
    region = stmts[start_idx:end_idx]
    region_ids = {id(x) for r in region for x in ast.walk(r)}
    live = _loads_outside(stmts[end_idx:], region_ids)
    parent_map = {}
    for _, lst in _iter_owned_stmt_lists(scope):
        for idx, st in enumerate(lst):
            for _, child_lst in iter_stmt_lists(st):
                parent_map[id(child_lst)] = (st, lst, idx)
    cur_id = id(stmts)
    while cur_id in parent_map:
        anc, p_lst, p_idx = parent_map[cur_id]
        live |= _loads_outside(p_lst[p_idx + 1:], region_ids)
        if isinstance(anc, (ast.For, ast.While)):
            live |= _loads_outside([anc], region_ids)
        elif isinstance(anc, ast.Try):
            live |= _loads_outside(list(anc.handlers) + list(anc.orelse) + list(anc.finalbody), region_ids)
        cur_id = id(p_lst)
    return live


def _outermost_invariant_loop(node, name):
    """Walk up loops while `name` is not written in the loop; return outermost such loop."""
    loops = enclosing_loops(node)
    chosen = None
    for lp in loops:
        if name in names_written(lp) or name in _loop_targets(lp):
            break
        chosen = lp
    return chosen


def _loop_targets(lp):
    if isinstance(lp, ast.For):
        return node_names(lp.target)
    return set()


def _ensure_import(tree, module, name=None):
    for s in tree.body:
        if name is None and isinstance(s, ast.Import) and any(a.name == module for a in s.names):
            return
        if name is not None and isinstance(s, ast.ImportFrom) and s.module == module and any(a.name == name for a in s.names):
            return
    if name is None:
        node = ast.Import(names=[ast.alias(name=module, asname=None)])
    else:
        node = ast.ImportFrom(module=module, names=[ast.alias(name=name, asname=None)], level=0)
    idx = 0
    if tree.body and isinstance(tree.body[0], ast.Expr) and isinstance(tree.body[0].value, ast.Constant) and isinstance(tree.body[0].value.value, str):
        idx = 1
    tree.body.insert(idx, node)


def _fresh(name, used):
    base = name
    i = 1
    while name in used:
        i += 1
        name = f"{base}{i}"
    used.add(name)
    return name


def _all_names(tree):
    return node_names(tree) | {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef))}


def _stmts_src(stmts):
    return ast.unparse(ast.Module(body=stmts, type_ignores=[]))


def _extract_sort_proj(expr, arr_candidates=None):
    """Match `arr[idx]`, `arr[idx][k]` (const int/str k), or `arr[idx].attr`.
    Returns (arr_name, idx_src, key_spec) or None."""
    if isinstance(expr, ast.Subscript) and isinstance(expr.value, ast.Name):
        nm = expr.value.id
        if arr_candidates is None or nm in arr_candidates:
            return nm, ast.unparse(expr.slice), None
    if (isinstance(expr, ast.Subscript) and isinstance(expr.value, ast.Subscript)
            and isinstance(expr.value.value, ast.Name)
            and isinstance(expr.slice, ast.Constant)
            and type(expr.slice.value) in (int, str)):
        nm = expr.value.value.id
        if arr_candidates is None or nm in arr_candidates:
            return nm, ast.unparse(expr.value.slice), ("item", expr.slice.value)
    if (isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Subscript)
            and isinstance(expr.value.value, ast.Name)):
        nm = expr.value.value.id
        if arr_candidates is None or nm in arr_candidates:
            return nm, ast.unparse(expr.value.slice), ("attr", expr.attr)
    return None


def _is_adjacent_indices(s_a, s_b):
    """True iff index expressions `s_a` and `s_b` differ by exactly 1 (e.g. `j` and `j + 1`, or `j - 1` and `j`)."""
    a, b = s_a.replace(" ", ""), s_b.replace(" ", "")
    return b in (f"{a}+1", f"1+{a}") or a in (f"{b}+1", f"1+{b}", f"{b}-1") or b == f"{a}-1"


def _sort_guard_expr(arr, key_spec, is_stable):
    if key_spec is None:
        if is_stable:
            return (
                f"isinstance({arr}, list) and (len({arr}) <= 1 "
                f"or all(isinstance(_v, (int, bool)) for _v in {arr}) "
                f"or all(type(_v) is str for _v in {arr}) "
                f"or all(type(_v) is bytes for _v in {arr}) "
                f"or all(type(_v) is float and _v == _v for _v in {arr}))"
            )
        return (
            f"isinstance({arr}, list) and (len({arr}) <= 1 "
            f"or (type({arr}[0]) in (int, str, bytes) and all(type(_v) is type({arr}[0]) for _v in {arr})) "
            f"or (type({arr}[0]) is float and all(type(_v) is float and _v == _v and _v != 0.0 for _v in {arr})))"
        )
    kind, k = key_spec
    if kind == "item" and type(k) is int and k >= 0:
        base = (
            f"isinstance({arr}, list) and (len({arr}) <= 1 or ("
            f"all(isinstance(_v, (tuple, list)) and len(_v) > {k} for _v in {arr}) and ("
            f"all(isinstance(_v[{k}], (int, bool)) for _v in {arr}) "
            f"or all(type(_v[{k}]) is str for _v in {arr}) "
            f"or all(type(_v[{k}]) is bytes for _v in {arr}) "
            f"or all(type(_v[{k}]) is float and _v[{k}] == _v[{k}] for _v in {arr}))))"
        )
        if not is_stable:
            base = f"({base}) and len({{_v[{k}] for _v in {arr}}}) == len({arr})"
        return base
    return None


# ---- T1: sort algorithm detection (statement-level & whole-function, keyed & unkeyed) ----
def t_sort_detection(tree):
    changes = []
    handled_fns = set()

    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        alias = len_aliases(fn)
        # 1) Statement-level nested comparison sort on any list variable (param or local)
        for _, stmts in iter_stmt_lists(fn):
            for idx, lp in enumerate(stmts):
                if not isinstance(lp, ast.For) or lp.orelse:
                    continue
                if in_generated_fallback(lp):
                    continue
                inner_loops = [n for n in ast.walk(lp) if n is not lp and isinstance(n, (ast.For, ast.While))]
                if not inner_loops:
                    continue
                if any(isinstance(n, (ast.Return, ast.Yield, ast.YieldFrom, ast.Raise)) for n in ast.walk(lp)):
                    continue
                if any(isinstance(n, ast.Call) and is_name(n.func, "print") for n in ast.walk(lp)):
                    continue

                # Identify candidate array mutated via swap `L[a], L[b] = L[b], L[a]` or shift `L[a] = L[b]`
                swap_arrs = set()
                all_swaps_adjacent = True
                has_shift = False
                bad_mutation = False
                written_scalars = set()
                scalar_assign_rhs = {}
                aug_scalars = set()
                shift_rhs_nodes = []

                for n in ast.walk(lp):
                    if isinstance(n, (ast.For, ast.comprehension)):
                        written_scalars |= node_names(n.target)
                        aug_scalars |= node_names(n.target)
                    elif isinstance(n, ast.AugAssign):
                        if isinstance(n.target, ast.Name):
                            written_scalars.add(n.target.id)
                            aug_scalars.add(n.target.id)
                        else:
                            bad_mutation = True
                    elif isinstance(n, ast.Assign):
                        if len(n.targets) != 1:
                            bad_mutation = True
                            continue
                        t, v = n.targets[0], n.value
                        if isinstance(t, ast.Name):
                            written_scalars.add(t.id)
                            scalar_assign_rhs.setdefault(t.id, []).append(v)
                        elif isinstance(t, ast.Tuple) and isinstance(v, ast.Tuple) and len(t.elts) == 2 == len(v.elts):
                            if all(isinstance(e, ast.Subscript) and isinstance(e.value, ast.Name) and not isinstance(e.slice, ast.Slice) for e in t.elts + v.elts):
                                a_set = {e.value.id for e in t.elts + v.elts}
                                if len(a_set) == 1:
                                    arr_nm = next(iter(a_set))
                                    swap_arrs.add(arr_nm)
                                    t0s, t1s = ast.unparse(t.elts[0].slice), ast.unparse(t.elts[1].slice)
                                    v0s, v1s = ast.unparse(v.elts[0].slice), ast.unparse(v.elts[1].slice)
                                    if not (t0s == v1s and t1s == v0s and _is_adjacent_indices(t0s, t1s)):
                                        all_swaps_adjacent = False
                                else:
                                    bad_mutation = True
                            else:
                                bad_mutation = True
                        elif isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and not isinstance(t.slice, ast.Slice):
                            swap_arrs.add(t.value.id)
                            shift_rhs_nodes.append(v)
                            has_shift = True
                            all_swaps_adjacent = False
                        else:
                            bad_mutation = True
                    elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in MUTATING_METHODS:
                        bad_mutation = True
                    elif isinstance(n, ast.Delete):
                        bad_mutation = True

                if bad_mutation or len(swap_arrs) != 1:
                    continue
                arr = next(iter(swap_arrs))
                if arr in written_scalars:
                    continue

                # Track scalar temporaries holding an element or projected key of `arr` (`key = a[i]` / `kv = a[i][1]`)
                elem_aliases = {}
                raw_elem_temps = set()
                for s_nm, rhs_list in scalar_assign_rhs.items():
                    if s_nm in aug_scalars or len(rhs_list) != 1:
                        continue
                    pr = _extract_sort_proj(rhs_list[0], {arr})
                    if pr is not None:
                        elem_aliases[s_nm] = pr
                        if pr[2] is None:
                            raw_elem_temps.add(s_nm)

                # Every single-element write `arr[...] = rhs` must permute elements of `arr` (never `dp[i] = dp[j] + 1`)
                if shift_rhs_nodes:
                    ok_shifts = True
                    for sr in shift_rhs_nodes:
                        pr_s = _extract_sort_proj(sr, {arr})
                        if pr_s is not None and pr_s[2] is None:
                            continue
                        if isinstance(sr, ast.Name) and sr.id in raw_elem_temps:
                            continue
                        ok_shifts = False
                        break
                    if not ok_shifts:
                        continue

                # Build statement-local length aliases (`n = len(arr)`) valid at `lp` even though `lp` swaps `arr[...]`
                sort_alias = dict(alias)
                for pre in stmts[:idx]:
                    w_pre = names_written(pre)
                    if arr in w_pre:
                        sort_alias = {k_a: v_a for k_a, v_a in sort_alias.items() if v_a != arr}
                    if any(
                        (isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute)
                         and is_name(sub.func.value, arr) and sub.func.attr in ("append", "pop", "extend", "insert", "remove", "clear"))
                        or (isinstance(sub, ast.Delete) and any(isinstance(dt, ast.Subscript) and is_name(dt.value, arr) for dt in sub.targets))
                        or (isinstance(sub, ast.Assign) and any(isinstance(at, ast.Subscript) and is_name(at.value, arr) and isinstance(at.slice, ast.Slice) for at in sub.targets))
                        for sub in ast.walk(pre)
                    ):
                        sort_alias = {k_a: v_a for k_a, v_a in sort_alias.items() if v_a != arr}
                    for w_nm in w_pre:
                        sort_alias.pop(w_nm, None)
                    if (isinstance(pre, ast.Assign) and len(pre.targets) == 1 and isinstance(pre.targets[0], ast.Name)
                            and isinstance(pre.value, ast.Call) and is_name(pre.value.func, "len")
                            and len(pre.value.args) == 1 and is_name(pre.value.args[0], arr)):
                        sort_alias[pre.targets[0].id] = arr
                for w_nm in written_scalars:
                    sort_alias.pop(w_nm, None)

                # Outer `for` bound must iterate full length of `arr` (`range(len(arr))`, `range(len(arr) - 1)`, `range(1, len(arr))`)
                if not (isinstance(lp.iter, ast.Call) and is_name(lp.iter.func, "range") and 1 <= len(lp.iter.args) <= 2 and not lp.iter.keywords):
                    continue
                lo_arg = ast.Constant(value=0) if len(lp.iter.args) == 1 else lp.iter.args[0]
                hi_arg = lp.iter.args[-1]
                if not (is_const_int(lo_arg) and lo_arg.value in (0, 1)):
                    continue
                hi_target = _len_target(hi_arg, sort_alias)
                if hi_target != arr:
                    if isinstance(hi_arg, ast.BinOp) and isinstance(hi_arg.op, ast.Sub) and is_const_int(hi_arg.right) and hi_arg.right.value == 1:
                        hi_target = _len_target(hi_arg.left, sort_alias)
                if hi_target != arr:
                    continue

                # Ensure loop-local index/temp variables are dead after `lp`
                after_names = set().union(*(node_names(st) for st in stmts[idx + 1:])) if idx + 1 < len(stmts) else set()
                if written_scalars & after_names:
                    continue

                def _resolve_proj(side):
                    direct = _extract_sort_proj(side, {arr})
                    if direct is not None:
                        return direct
                    if isinstance(side, ast.Name) and side.id in elem_aliases:
                        return elem_aliases[side.id]
                    if (isinstance(side, ast.Subscript) and isinstance(side.value, ast.Name)
                            and side.value.id in raw_elem_temps and isinstance(side.slice, ast.Constant)
                            and type(side.slice.value) in (int, str)):
                        base_pr = elem_aliases[side.value.id]
                        return (base_pr[0], base_pr[1], ("item", side.slice.value))
                    return None

                # Inspect element-to-element comparisons on `arr`
                proj_cmps = []
                for n in ast.walk(lp):
                    if isinstance(n, ast.Compare) and len(n.ops) == 1 and isinstance(n.ops[0], (ast.Lt, ast.Gt, ast.LtE, ast.GtE)):
                        pL = _resolve_proj(n.left)
                        pR = _resolve_proj(n.comparators[0])
                        if pL is not None and pR is not None and pL[2] == pR[2]:
                            proj_cmps.append((pL[1], n.ops[0], pR[1], pL[2]))
                if not proj_cmps:
                    continue
                key_specs = {c[3] for c in proj_cmps}
                if len(key_specs) != 1:
                    continue
                key_spec = next(iter(key_specs))
                all_strict = all(isinstance(c[1], (ast.Lt, ast.Gt)) for c in proj_cmps)
                is_stable = bool(all_swaps_adjacent and not has_shift and all_strict)
                guard_str = _sort_guard_expr(arr, key_spec, is_stable)
                if guard_str is None:
                    continue

                # Determine candidate directions (for adjacent bubble sort we can order the likely direction first)
                rev_order = (False, True)
                if is_stable and len(proj_cmps) == 1:
                    iL, op_c, iR, _ = proj_cmps[0]
                    if iR.replace(" ", "") in (f"{iL.replace(' ', '')}+1", f"1+{iL.replace(' ', '')}"):
                        rev_order = (True, False) if isinstance(op_c, ast.Lt) else (False, True)

                before_src = ast.unparse(lp)
                for reverse in rev_order:
                    kw_parts = []
                    if key_spec is not None and key_spec[0] == "item":
                        kw_parts.append(f"key=lambda _x: _x[{key_spec[1]!r}]")
                    if reverse:
                        kw_parts.append("reverse=True")
                    sort_call = f"{arr}.sort({', '.join(kw_parts)})"
                    fast_stmts = ast.parse(sort_call).body
                    guarded = ast.fix_missing_locations(ast.If(
                        test=ast.parse(guard_str, mode="eval").body,
                        body=fast_stmts,
                        orelse=[copy.deepcopy(lp)],
                    ))
                    key_desc = f" by key `[{key_spec[1]!r}]`" if key_spec else ""
                    dir_desc = " (descending)" if reverse else ""
                    changes.append(("replace_stmt", fn.name, (stmts, idx, [guarded]), Change(
                        f"Replace hand-written O(n²) sort{key_desc}{dir_desc} with Timsort (fallback kept)",
                        f"Nested comparison sort on `{arr}`{key_desc} is replaced with Python's O(n log n) C Timsort `{sort_call}` when items are orderable.",
                        fn.name, before_src, ast.unparse(guarded))))
                handled_fns.add(fn.name)
                break

        if fn.name in handled_fns:
            continue

        # 2) Whole-function fallback (e.g. while-swapped bubble sort or insertion sort shifting via temporaries)
        if not fn.args.args:
            continue
        arr = fn.args.args[0].arg
        loops = [n for n in ast.walk(fn) if isinstance(n, (ast.For, ast.While)) and not in_generated_fallback(n)]
        if len(loops) < 2 or not any(len(enclosing_loops(lp)) >= 1 for lp in loops):
            continue
        swap = False
        for n in ast.walk(fn):
            if isinstance(n, ast.Assign) and len(n.targets) == 1:
                t, v = n.targets[0], n.value
                if isinstance(t, ast.Tuple) and isinstance(v, ast.Tuple) and len(t.elts) == 2 == len(v.elts):
                    if all(isinstance(e, ast.Subscript) and is_name(e.value, arr) for e in t.elts + v.elts):
                        swap = True
                if isinstance(t, ast.Subscript) and is_name(t.value, arr) and isinstance(v, ast.Subscript) and is_name(v.value, arr):
                    swap = True
        if not swap:
            continue
        cmp = any(isinstance(n, ast.Compare) and isinstance(n.left, ast.Subscript) and is_name(n.left.value, arr)
                  and n.comparators and isinstance(n.comparators[0], ast.Subscript) and is_name(n.comparators[0].value, arr)
                  for n in ast.walk(fn))
        if not cmp or any(isinstance(n, ast.Call) and is_name(n.func, "print") for n in ast.walk(fn)):
            continue
        returns = [n for n in ast.walk(fn) if isinstance(n, ast.Return)]
        returns_arr = any(r.value is not None and is_name(r.value, arr) for r in returns)
        if any(r.value is not None and not is_name(r.value, arr) for r in returns):
            continue
        guard_str = _sort_guard_expr(arr, None, is_stable=False)
        before = _stmts_src(fn.body)
        doc = ast.get_docstring(fn, clean=False)
        for reverse in (False, True):
            keep = [ast.Expr(value=ast.Call(
                func=ast.Attribute(value=ast.Name(id=arr, ctx=ast.Load()), attr="sort", ctx=ast.Load()),
                args=[], keywords=([ast.keyword(arg="reverse", value=ast.Constant(value=True))] if reverse else [])))]
            if returns_arr:
                keep.append(ast.Return(value=ast.Name(id=arr, ctx=ast.Load())))
            fast = ([] if doc is None else [fn.body[0]]) + ast.parse(_stmts_src(keep)).body
            slow = list(fn.body)
            new_body = [ast.fix_missing_locations(ast.If(test=ast.parse(guard_str, mode="eval").body, body=fast, orelse=slow))]
            changes.append(("fn_body", fn.name, (fn.name, new_body), Change(
                "Replace hand-written O(n²) sort with Timsort (orderable items only, fallback kept)",
                f"`{fn.name}` implements a quadratic comparison sort (nested loops + element swaps). Python's built-in `list.sort()` is an O(n log n) Timsort written in C.",
                fn.name, before, _stmts_src(new_body))))
    return changes


# ---- T2: two-sum / duplicate pair patterns ----------------------------------
def _resolve_len_name(node, fn_body_stmts):
    """If node is Name n assigned as `n = len(A)` earlier, return A name."""
    if isinstance(node, ast.Call) and is_name(node.func, "len") and len(node.args) == 1 and isinstance(node.args[0], ast.Name):
        return node.args[0].id
    if isinstance(node, ast.Name):
        for s in fn_body_stmts:
            if isinstance(s, ast.Assign) and len(s.targets) == 1 and is_name(s.targets[0], node.id):
                v = s.value
                if isinstance(v, ast.Call) and is_name(v.func, "len") and len(v.args) == 1 and isinstance(v.args[0], ast.Name):
                    return v.args[0].id
    return None


def _match_pair_loops(outer, fn_stmts):
    """match: for i in range(len(A)) [or enumerate(A)]: for j in range(i+1, len(A)) [or range(len(A)) / enumerate(A) w/ i!=j]: if COND: return X"""
    if not isinstance(outer, ast.For) or outer.orelse:
        return None
    elem_i = None
    A = None
    if isinstance(outer.target, ast.Name):
        if isinstance(outer.iter, ast.Call) and is_name(outer.iter.func, "range") and len(outer.iter.args) == 1 and not outer.iter.keywords:
            A = _resolve_len_name(outer.iter.args[0], fn_stmts)
            i = outer.target.id
    elif isinstance(outer.target, ast.Tuple) and len(outer.target.elts) == 2 and all(isinstance(e, ast.Name) for e in outer.target.elts):
        if isinstance(outer.iter, ast.Call) and is_name(outer.iter.func, "enumerate") and len(outer.iter.args) == 1 and not outer.iter.keywords and isinstance(outer.iter.args[0], ast.Name):
            i, elem_i = outer.target.elts[0].id, outer.target.elts[1].id
            A = outer.iter.args[0].id
    if A is None or len(outer.body) != 1 or not isinstance(outer.body[0], ast.For):
        return None
    inner = outer.body[0]
    if inner.orelse:
        return None
    elem_j = None
    strict_guard = False
    if isinstance(inner.target, ast.Name):
        j = inner.target.id
        if not (isinstance(inner.iter, ast.Call) and is_name(inner.iter.func, "range") and not inner.iter.keywords):
            return None
        ia = inner.iter.args
        if len(ia) == 2:
            lo, hi = ia
            if not (isinstance(lo, ast.BinOp) and isinstance(lo.op, ast.Add) and ((is_name(lo.left, i) and is_const_int(lo.right) and lo.right.value == 1) or (is_name(lo.right, i) and is_const_int(lo.left) and lo.left.value == 1))):
                return None
            if _resolve_len_name(hi, fn_stmts) != A:
                return None
        elif len(ia) == 1:
            if _resolve_len_name(ia[0], fn_stmts) != A:
                return None
            strict_guard = True
        else:
            return None
    elif isinstance(inner.target, ast.Tuple) and len(inner.target.elts) == 2 and all(isinstance(e, ast.Name) for e in inner.target.elts):
        if isinstance(inner.iter, ast.Call) and is_name(inner.iter.func, "enumerate") and len(inner.iter.args) == 1 and not inner.iter.keywords and is_name(inner.iter.args[0], A):
            j, elem_j = inner.target.elts[0].id, inner.target.elts[1].id
            strict_guard = True
        else:
            return None
    else:
        return None
    if len(inner.body) != 1 or not isinstance(inner.body[0], ast.If):
        return None
    iff = inner.body[0]
    if iff.orelse:
        return None
    cond = iff.test
    inner_stmts = iff.body
    if strict_guard:
        # Support either `if i != j and COND:` or nested `if i != j: [tmp = ...;] if COND: return X`
        if isinstance(cond, ast.BoolOp) and isinstance(cond.op, ast.And) and len(cond.values) == 2:
            g, cond = cond.values
            if not (isinstance(g, ast.Compare) and len(g.ops) == 1 and isinstance(g.ops[0], ast.NotEq) and {ast.unparse(g.left), ast.unparse(g.comparators[0])} == {i, j}):
                return None
        elif (isinstance(cond, ast.Compare) and len(cond.ops) == 1 and isinstance(cond.ops[0], ast.NotEq)
              and {ast.unparse(cond.left), ast.unparse(cond.comparators[0])} == {i, j}):
            if len(inner_stmts) == 1 and isinstance(inner_stmts[0], ast.If) and not inner_stmts[0].orelse:
                cond = inner_stmts[0].test
                inner_stmts = inner_stmts[0].body
            elif (len(inner_stmts) == 2 and isinstance(inner_stmts[0], ast.Assign) and len(inner_stmts[0].targets) == 1
                  and isinstance(inner_stmts[0].targets[0], ast.Name) and isinstance(inner_stmts[1], ast.If) and not inner_stmts[1].orelse):
                tmp_nm = inner_stmts[0].targets[0].id
                tmp_val = inner_stmts[0].value
                sub_cond = copy.deepcopy(inner_stmts[1].test)
                class _InlineTmp(ast.NodeTransformer):
                    def visit_Name(self, n):
                        if isinstance(n.ctx, ast.Load) and n.id == tmp_nm:
                            return copy.deepcopy(tmp_val)
                        return n
                cond = _InlineTmp().visit(sub_cond)
                inner_stmts = inner_stmts[1].body
            else:
                return None
        else:
            return None
    if len(inner_stmts) != 1:
        return None
    action = inner_stmts[0]
    acc = None
    if isinstance(action, ast.AugAssign) and isinstance(action.target, ast.Name) and isinstance(action.op, ast.Add) and is_const_int(action.value) and action.value.value == 1:
        acc = action.target.id
    elif not isinstance(action, ast.Return):
        return None
    ret = action.value if acc is None else None
    return {"A": A, "i": i, "j": j, "elem_i": elem_i, "elem_j": elem_j, "cond": cond, "ret": ret, "acc": acc}


def _is_sub(node, A, idx, elem_alias=None):
    if elem_alias is not None and is_name(node, elem_alias):
        return True
    return isinstance(node, ast.Subscript) and is_name(node.value, A) and is_name(node.slice, idx)


def _match_three_sum_loop(outer, fn_stmts):
    """Match `for i in range(len(A)): for j in range(i+1, len(A)): for k in range(j+1, len(A)): if A[i]+A[j]+A[k] == T: return BoolConst`."""
    if not (isinstance(outer, ast.For) and isinstance(outer.target, ast.Name) and not outer.orelse):
        return None
    if not (isinstance(outer.iter, ast.Call) and is_name(outer.iter.func, "range") and len(outer.iter.args) == 1 and not outer.iter.keywords):
        return None
    A = _resolve_len_name(outer.iter.args[0], fn_stmts)
    if A is None or len(outer.body) != 1 or not isinstance(outer.body[0], ast.For):
        return None
    mid = outer.body[0]
    if not (isinstance(mid.target, ast.Name) and not mid.orelse and len(mid.body) == 1 and isinstance(mid.body[0], ast.For)):
        return None
    inner = mid.body[0]
    if not (isinstance(inner.target, ast.Name) and not inner.orelse and len(inner.body) == 1 and isinstance(inner.body[0], ast.If)):
        return None
    i, j, k_var = outer.target.id, mid.target.id, inner.target.id
    for lp, prev_idx in ((mid, i), (inner, j)):
        if not (isinstance(lp.iter, ast.Call) and is_name(lp.iter.func, "range") and len(lp.iter.args) == 2 and not lp.iter.keywords):
            return None
        lo, hi = lp.iter.args
        if not (isinstance(lo, ast.BinOp) and isinstance(lo.op, ast.Add) and ((is_name(lo.left, prev_idx) and is_const_int(lo.right) and lo.right.value == 1) or (is_name(lo.right, prev_idx) and is_const_int(lo.left) and lo.left.value == 1))):
            return None
        if _resolve_len_name(hi, fn_stmts) != A:
            return None
    iff = inner.body[0]
    if iff.orelse or len(iff.body) != 1 or not isinstance(iff.body[0], ast.Return):
        return None
    rv = iff.body[0].value
    if not (isinstance(rv, ast.Constant) and isinstance(rv.value, bool)):
        return None
    cond = iff.test
    if not (isinstance(cond, ast.Compare) and len(cond.ops) == 1 and isinstance(cond.ops[0], ast.Eq)):
        return None
    for X, Y in ((cond.left, cond.comparators[0]), (cond.comparators[0], cond.left)):
        if isinstance(X, ast.BinOp) and isinstance(X.op, ast.Add) and isinstance(X.left, ast.BinOp) and isinstance(X.left.op, ast.Add):
            terms = [X.left.left, X.left.right, X.right]
            matched = set()
            for t in terms:
                for idx_nm in (i, j, k_var):
                    if _is_sub(t, A, idx_nm):
                        matched.add(idx_nm)
            if matched == {i, j, k_var} and not (node_names(Y) & {i, j, k_var}) and _pure(Y):
                return (A, Y, rv.value)
    return None


def t_pair_patterns(tree):
    changes = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        for lst_field, stmts in list(iter_stmt_lists(fn)):
            for k, s in enumerate(list(stmts)):
                if in_generated_fallback(s):
                    continue
                # --- 3-SUM decision: O(n³) -> O(n²) sort + two pointers
                m3 = _match_three_sum_loop(s, fn.body)
                if m3 is not None:
                    A, T_node, ret_bool = m3
                    tsrc = ast.unparse(T_node)
                    used = _all_names(tree)
                    sv = _fresh("_s", used); used.add(sv)
                    nv = _fresh("_n", used); used.add(nv)
                    iv = _fresh("_i", used); used.add(iv)
                    lov = _fresh("_lo", used); used.add(lov)
                    hiv = _fresh("_hi", used); used.add(hiv)
                    tv = _fresh("_tot", used); used.add(tv)
                    body_3sum = (
                        f"{sv} = sorted({A})\n"
                        f"{nv} = len({sv})\n"
                        f"for {iv} in range({nv} - 2):\n"
                        f"    if {iv} > 0 and {sv}[{iv}] == {sv}[{iv} - 1]:\n"
                        f"        continue\n"
                        f"    if {sv}[{iv}] + {sv}[{iv} + 1] + {sv}[{iv} + 2] > ({tsrc}):\n"
                        f"        break\n"
                        f"    if {sv}[{iv}] + {sv}[{nv} - 2] + {sv}[{nv} - 1] < ({tsrc}):\n"
                        f"        continue\n"
                        f"    {lov}, {hiv} = {iv} + 1, {nv} - 1\n"
                        f"    while {lov} < {hiv}:\n"
                        f"        {tv} = {sv}[{iv}] + {sv}[{lov}] + {sv}[{hiv}]\n"
                        f"        if {tv} == ({tsrc}):\n"
                        f"            return {ret_bool!r}\n"
                        f"        if {tv} < ({tsrc}):\n"
                        f"            {lov} += 1\n"
                        f"        else:\n"
                        f"            {hiv} -= 1\n"
                    )
                    guard_3sum = f"isinstance({A}, (list, tuple)) and isinstance(({tsrc}), int) and all(isinstance(_v, int) for _v in {A})"
                    wrapped = [ast.fix_missing_locations(ast.If(
                        test=ast.parse(guard_3sum, mode="eval").body,
                        body=ast.parse(body_3sum).body,
                        orelse=[copy.deepcopy(s)],
                    ))]
                    changes.append(("replace_stmt", fn.name, (stmts, k, wrapped), Change(
                        "3-SUM triple loop → sorted two-pointer scan (O(n³) → O(n²))",
                        f"Sorting `{A}` once in O(n log n) allows a linear two-pointer sweep per anchor index in O(n²) instead of enumerating all n³ triples.",
                        fn.name, ast.unparse(s), _stmts_src(wrapped))))
                    continue

                m = _match_pair_loops(s, fn.body)
                if not m:
                    continue
                A, i, j, cond, ret, acc = m["A"], m["i"], m["j"], m["cond"], m["ret"], m["acc"]
                ei, ej = m.get("elem_i"), m.get("elem_j")
                ret_src = ast.unparse(ret) if ret is not None else "None"
                used = _all_names(tree)

                # --- 1D Close-Elements / Pairwise Distance Threshold: `abs(A[i] - A[j]) < thr` (or `<= thr`) -> O(n log n) sort
                if (acc is None and isinstance(ret, ast.Constant) and isinstance(ret.value, bool)
                        and isinstance(cond, ast.Compare) and len(cond.ops) == 1
                        and isinstance(cond.ops[0], (ast.Lt, ast.LtE))):
                    abs_call, thr_node = cond.left, cond.comparators[0]
                    if (isinstance(abs_call, ast.Call) and is_name(abs_call.func, "abs") and len(abs_call.args) == 1
                            and not abs_call.keywords and isinstance(abs_call.args[0], ast.BinOp)
                            and isinstance(abs_call.args[0].op, ast.Sub)
                            and not (node_names(thr_node) & {i, j, ei, ej}) and _pure(thr_node)):
                        sub_l, sub_r = abs_call.args[0].left, abs_call.args[0].right
                        if ((_is_sub(sub_l, A, i, ei) and _is_sub(sub_r, A, j, ej))
                                or (_is_sub(sub_l, A, j, ej) and _is_sub(sub_r, A, i, ei))):
                            op_str = "<" if isinstance(cond.ops[0], ast.Lt) else "<="
                            thr_s = ast.unparse(thr_node)
                            sv = _fresh("_s", used); used.add(sv)
                            kv = _fresh("_k", used); used.add(kv)
                            tv = _fresh("_thr", used); used.add(tv)
                            pos_chk = f"{tv} > 0" if op_str == "<" else f"{tv} >= 0"
                            close_body = (
                                f"{tv} = {thr_s}\n"
                                f"if {pos_chk} and len({A}) >= 2:\n"
                                f"    if abs({A}[0] - {A}[1]) {op_str} {tv}:\n"
                                f"        return {ret.value!r}\n"
                                f"    {sv} = sorted({A})\n"
                                f"    for {kv} in range(len({sv}) - 1):\n"
                                f"        if {sv}[{kv} + 1] - {sv}[{kv}] {op_str} {tv}:\n"
                                f"            return {ret.value!r}\n"
                            )
                            close_guard = (
                                f"isinstance({A}, (list, tuple)) and isinstance(({thr_s}), (int, float)) "
                                f"and ({thr_s}) == ({thr_s}) and all(isinstance(_v, (int, float)) and _v == _v for _v in {A})"
                            )
                            wrapped = [ast.fix_missing_locations(ast.If(
                                test=ast.parse(close_guard, mode="eval").body,
                                body=ast.parse(close_body).body,
                                orelse=[copy.deepcopy(s)],
                            ))]
                            changes.append(("replace_stmt", fn.name, (stmts, k, wrapped), Change(
                                "Pairwise distance threshold → sorted adjacent scan (O(n²) → O(n log n))",
                                f"In 1D, the minimum `abs(x - y)` always occurs between adjacent elements after sorting `{A}`, reducing O(n²) pair checks to O(n log n).",
                                fn.name, ast.unparse(s), _stmts_src(wrapped))))
                            continue

                if not (isinstance(cond, ast.Compare) and len(cond.ops) == 1 and isinstance(cond.ops[0], ast.Eq)):
                    continue
                L, R = cond.left, cond.comparators[0]
                if acc is not None:
                    # ---- counting pairs
                    cnt = _fresh(f"{A}_counts", used)
                    if (_is_sub(L, A, i, ei) and _is_sub(R, A, j, ej)) or (_is_sub(L, A, j, ej) and _is_sub(R, A, i, ei)):
                        body = f"{cnt} = collections.Counter({A})\n{acc} += sum(c * (c - 1) // 2 for c in {cnt}.values())"
                        title = "Count equal pairs with a Counter"
                        detail = f"Instead of comparing all pairs (O(n²)), count each value once: a value occurring c times forms c·(c−1)/2 equal pairs."
                    else:
                        T = None
                        for X, Y in ((L, R), (R, L)):
                            if isinstance(X, ast.BinOp) and isinstance(X.op, ast.Add):
                                a1, a2 = X.left, X.right
                                if ((_is_sub(a1, A, i, ei) and _is_sub(a2, A, j, ej)) or (_is_sub(a1, A, j, ej) and _is_sub(a2, A, i, ei))) and not (node_names(Y) & {i, j, ei, ej}):
                                    T = Y
                        if T is None:
                            continue
                        tsrc = ast.unparse(T)
                        body = (f"{cnt} = collections.Counter({A})\n"
                                f"for {cnt}_v, {cnt}_c in {cnt}.items():\n"
                                f"    {cnt}_need = {tsrc} - {cnt}_v\n"
                                f"    if {cnt}_need == {cnt}_v:\n"
                                f"        {acc} += {cnt}_c * ({cnt}_c - 1) // 2\n"
                                f"    elif {cnt}_need > {cnt}_v:\n"
                                f"        {acc} += {cnt}_c * {cnt}.get({cnt}_need, 0)")
                        title = "Count pairs with a given sum via Counter"
                        detail = f"All pairs are enumerated (O(n²)). With value frequencies, the number of pairs summing to `{tsrc}` is Σ count(v)·count({tsrc}−v) over distinct values: O(n)."
                    new_stmts = ast.parse(body).body
                    fallback = copy.deepcopy(stmts[k])
                    wrapped = [ast.fix_missing_locations(ast.If(test=ast.parse(INTSAFE.format(var=A), mode="eval").body,
                                                                 body=new_stmts, orelse=[fallback]))]
                    changes.append(("replace_stmt_import", fn.name, (stmts, k, wrapped, ("collections", None)), Change(
                        title + " (ints only, fallback kept)", detail, fn.name, ast.unparse(s), _stmts_src(wrapped))))
                    continue
                # --- duplicates: A[i] == A[j] -> return True/..
                if (_is_sub(L, A, i, ei) and _is_sub(R, A, j, ej)) or (_is_sub(L, A, j, ej) and _is_sub(R, A, i, ei)):
                    if ret_src in ("True", "False", "None") or isinstance(ret, ast.Constant):
                        new = ast.parse(f"if len(set({A})) != len({A}):\n    return {ret_src}").body[0]
                        guarded = ast.If(test=ast.parse(LISTLIKE.format(var=A) + " and " + HASHSAFE.format(var=A), mode="eval").body,
                                         body=[new], orelse=[copy.deepcopy(s)])
                        changes.append(("replace_stmt", fn.name, (stmts, k, [ast.fix_missing_locations(guarded)]), Change(
                            "Duplicate detection via set instead of O(n²) pair scan (hashable items only, fallback kept)",
                            f"Comparing every pair `{A}[{i}] == {A}[{j}]` is quadratic. For hashable scalars a set answers it in O(n); lists/NaN keep the original pair scan.",
                            fn.name, ast.unparse(s), _stmts_src([guarded]))))
                        continue
                # --- two-sum: A[i] + A[j] == T
                T = None
                for X, Y in ((L, R), (R, L)):
                    if isinstance(X, ast.BinOp) and isinstance(X.op, ast.Add):
                        a1, a2 = X.left, X.right
                        if (_is_sub(a1, A, i, ei) and _is_sub(a2, A, j, ej)) or (_is_sub(a1, A, j, ej) and _is_sub(a2, A, i, ei)):
                            if not (node_names(Y) & {i, j, ei, ej}):
                                T = Y
                if T is None:
                    continue
                tsrc = ast.unparse(T)
                ret_names = node_names(ret) if ret is not None else set()
                first = _fresh("first_idx", used)
                second = _fresh("second_idx", used)
                if ret_names & {i, j}:
                    # single dict, single right-to-left pass; returns exactly the pair the nested loops return
                    # (smallest i, then smallest j > i): pos[v] is always the smallest index > current i holding v.
                    pos = _fresh("pos", used)
                    found = _fresh("found", used)
                    ret_src_clean = ret_src
                    if isinstance(ret, (ast.List, ast.Tuple)) and len(ret.elts) == 2 and {ast.unparse(e) for e in ret.elts} == {i, j} and all(is_name(e) and e.id == i or e.id == j for e in ret.elts):
                        ret_src_clean = ("list(found)" if isinstance(ret, ast.List) else "found")
                    body = f"""
{pos} = {{}}
{found} = None
for {i} in range(len({A}) - 1, -1, -1):
    {j} = {pos}.get({tsrc} - {A}[{i}])
    if {j} is not None:
        {found} = ({i}, {j})
    {pos}[{A}[{i}]] = {i}
if {found} is not None:
    return {ret_src_clean}
"""
                    detail = (f"The nested loops test every pair (O(n²)). One right-to-left pass with a dict mapping value → smallest index to the right "
                              f"answers `{tsrc} - value` in O(1) and yields the same (lexicographically smallest) pair.")
                else:
                    seen = _fresh("seen", used)
                    body = f"""
{seen} = set()
for {first}_v in {A}:
    if {tsrc} - {first}_v in {seen}:
        return {ret_src}
    {seen}.add({first}_v)
"""
                    detail = f"The nested loops test every pair (O(n²)). A hash set of previously seen values answers `{tsrc} - value in seen` in O(1), giving O(n) total."
                new_stmts = ast.parse(body.strip("\n")).body
                fallback = copy.deepcopy(stmts[k])
                wrapped = [ast.fix_missing_locations(ast.If(test=ast.parse(INTSAFE.format(var=A), mode="eval").body,
                                                             body=new_stmts, orelse=[fallback]))]
                changes.append(("replace_stmt", fn.name, (stmts, k, wrapped), Change(
                    "Pair-sum search: nested loops → hash lookup (ints only, fallback kept)",
                    detail, fn.name, ast.unparse(s), _stmts_src(wrapped))))
    return changes


# ---- T3: primality trial division up to sqrt ---------------------------------
def _is_mod_zero_test(test_node, num_name, div_name):
    return (
        isinstance(test_node, ast.Compare)
        and len(test_node.ops) == 1
        and isinstance(test_node.ops[0], ast.Eq)
        and len(test_node.comparators) == 1
        and is_const_int(test_node.comparators[0])
        and test_node.comparators[0].value == 0
        and isinstance(test_node.left, ast.BinOp)
        and isinstance(test_node.left.op, ast.Mod)
        and is_name(test_node.left.left, num_name)
        and is_name(test_node.left.right, div_name)
    )


def _match_inner_prime_loop(outer_body, num_name, acc_name, mode):
    """Match either flag-based or `for ... else` inner primality check inside `for num in ...:`."""
    def _valid_div_for(lp):
        if not (isinstance(lp, ast.For) and isinstance(lp.target, ast.Name)):
            return None
        it = lp.iter
        if not (isinstance(it, ast.Call) and is_name(it.func, "range") and len(it.args) == 2 and not it.keywords):
            return None
        if not (is_const_int(it.args[0]) and it.args[0].value == 2):
            return None
        hi_s = ast.unparse(it.args[1])
        if hi_s not in (num_name, f"{num_name} - 1", f"{num_name} // 2 + 1"):
            return None
        return lp.target.id

    def _matches_acc_action(stmt):
        if mode == "list":
            return (
                isinstance(stmt, ast.Expr)
                and isinstance(stmt.value, ast.Call)
                and call_name(stmt.value) == ".append"
                and is_name(stmt.value.func.value, acc_name)
                and len(stmt.value.args) == 1
                and not stmt.value.keywords
                and is_name(stmt.value.args[0], num_name)
            )
        if mode == "count":
            if isinstance(stmt, ast.AugAssign) and is_name(stmt.target, acc_name) and isinstance(stmt.op, ast.Add):
                return is_const_int(stmt.value) and stmt.value.value == 1
            if (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and is_name(stmt.targets[0], acc_name)
                    and isinstance(stmt.value, ast.BinOp) and isinstance(stmt.value.op, ast.Add)):
                return (
                    (is_name(stmt.value.left, acc_name) and is_const_int(stmt.value.right) and stmt.value.right.value == 1)
                    or (is_name(stmt.value.right, acc_name) and is_const_int(stmt.value.left) and stmt.value.left.value == 1)
                )
        return False

    # Shape A: is_p = True; for d in range(2, num): if num % d == 0: is_p = False; break; if is_p: res.append(num)
    if len(outer_body) == 3:
        s0, s1, s2 = outer_body
        if (isinstance(s0, ast.Assign) and len(s0.targets) == 1 and isinstance(s0.targets[0], ast.Name)
                and isinstance(s0.value, ast.Constant) and s0.value.value is True):
            flag_name = s0.targets[0].id
            div_name = _valid_div_for(s1)
            if div_name and not s1.orelse and len(s1.body) == 1 and isinstance(s1.body[0], ast.If) and not s1.body[0].orelse:
                if_div = s1.body[0]
                if _is_mod_zero_test(if_div.test, num_name, div_name) and len(if_div.body) == 2:
                    b0, b1 = if_div.body
                    if (isinstance(b0, ast.Assign) and len(b0.targets) == 1 and is_name(b0.targets[0], flag_name)
                            and isinstance(b0.value, ast.Constant) and b0.value.value is False
                            and isinstance(b1, ast.Break)):
                        if (isinstance(s2, ast.If) and not s2.orelse and is_name(s2.test, flag_name)
                                and len(s2.body) == 1 and _matches_acc_action(s2.body[0])):
                            return {flag_name, div_name}, s1

    # Shape B: for d in range(2, num): if num % d == 0: break; else: res.append(num)
    if len(outer_body) == 1 and isinstance(outer_body[0], ast.For):
        s1 = outer_body[0]
        div_name = _valid_div_for(s1)
        if div_name and len(s1.body) == 1 and isinstance(s1.body[0], ast.If) and not s1.body[0].orelse:
            if_div = s1.body[0]
            if _is_mod_zero_test(if_div.test, num_name, div_name) and len(if_div.body) == 1 and isinstance(if_div.body[0], ast.Break):
                if len(s1.orelse) == 1 and _matches_acc_action(s1.orelse[0]):
                    return {div_name}, s1
    return None, None


def t_prime_sqrt(tree):
    changes = []
    sieve_inner_loops = set()

    # 1. Nested prime enumeration / prime counting over `range(2, hi)` (or `range(hi)` + `if num <= 1: continue`)
    #    -> bytearray Sieve of Eratosthenes O(n log log n)
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        for _, stmts in _iter_owned_stmt_lists(scope):
            for k in range(len(stmts) - 1):
                init, outer = stmts[k], stmts[k + 1]
                if in_generated_fallback(init):
                    continue
                if not (isinstance(init, ast.Assign) and len(init.targets) == 1 and isinstance(init.targets[0], ast.Name)):
                    continue
                acc_name = init.targets[0].id
                if isinstance(init.value, ast.List) and not init.value.elts:
                    mode = "list"
                elif is_const_int(init.value) and init.value.value == 0:
                    mode = "count"
                else:
                    continue
                if not (isinstance(outer, ast.For) and isinstance(outer.target, ast.Name) and not outer.orelse):
                    continue
                num_name = outer.target.id
                eff_outer_body = outer.body
                starts_from_zero_or_one = False
                if (len(eff_outer_body) >= 2 and isinstance(eff_outer_body[0], ast.If)
                        and not eff_outer_body[0].orelse and len(eff_outer_body[0].body) == 1
                        and isinstance(eff_outer_body[0].body[0], ast.Continue)):
                    gt = eff_outer_body[0].test
                    if (isinstance(gt, ast.Compare) and len(gt.ops) == 1 and len(gt.comparators) == 1
                            and is_name(gt.left, num_name) and is_const_int(gt.comparators[0])):
                        cv = gt.comparators[0].value
                        if (isinstance(gt.ops[0], ast.LtE) and cv == 1) or (isinstance(gt.ops[0], ast.Lt) and cv == 2):
                            starts_from_zero_or_one = True
                            eff_outer_body = eff_outer_body[1:]
                aux_vars, inner_lp = _match_inner_prime_loop(eff_outer_body, num_name, acc_name, mode)
                if inner_lp is None:
                    continue
                oit = outer.iter
                sieve_hi = None
                if isinstance(oit, ast.Call) and is_name(oit.func, "range") and not oit.keywords:
                    if len(oit.args) == 2 and is_const_int(oit.args[0]) and oit.args[0].value == 2:
                        sieve_hi = oit.args[1]
                    elif starts_from_zero_or_one and len(oit.args) == 1:
                        sieve_hi = oit.args[0]
                    elif starts_from_zero_or_one and len(oit.args) == 2 and is_const_int(oit.args[0]) and oit.args[0].value in (0, 1, 2):
                        sieve_hi = oit.args[1]
                if sieve_hi is not None and _pure(sieve_hi) and acc_name not in node_names(sieve_hi):
                    after_names = _live_after_in_scope(scope, stmts, k + 2)
                    if ({num_name} | aux_vars) & after_names:
                        continue
                    used = _all_names(tree)
                    lim_v = _fresh("_lim", used); used.add(lim_v)
                    sv_v = _fresh("_sieve", used); used.add(sv_v)
                    p_v = _fresh("_p", used); used.add(p_v)
                    i_v = _fresh("_i", used); used.add(i_v)
                    b_v = _fresh("_v", used); used.add(b_v)
                    hi_src = ast.unparse(sieve_hi)
                    final_expr = f"[{i_v} for {i_v}, {b_v} in enumerate({sv_v}) if {b_v}]" if mode == "list" else f"sum({sv_v})"
                    sieve_code = (
                        f"{lim_v} = ({hi_src}) if range(2, {hi_src}) else 2\n"
                        f"{sv_v} = bytearray([1]) * {lim_v}\n"
                        f"{sv_v}[0:2] = b'\\x00\\x00'\n"
                        f"for {p_v} in range(2, math.isqrt({lim_v} - 1) + 1):\n"
                        f"    if {sv_v}[{p_v}]:\n"
                        f"        {sv_v}[{p_v} * {p_v}:{lim_v}:{p_v}] = bytes(({lim_v} - 1 - {p_v} * {p_v}) // {p_v} + 1)\n"
                        f"{acc_name} = {final_expr}"
                    )
                    new_stmts = ast.parse(sieve_code).body
                    sieve_inner_loops.add(id(inner_lp))
                    changes.append(("replace_region", fn.name if fn else None, (stmts, k, 2, new_stmts, ["math"]), Change(
                        "Nested trial-division loop → Sieve of Eratosthenes",
                        f"Testing every `num < {hi_src}` by trial division up to `num` takes O(n²). "
                        "A `bytearray` Sieve of Eratosthenes crosses out multiples in C-speed slice strides in O(n log log n).",
                        fn.name if fn else "<module>", _stmts_src([init, outer]), sieve_code)))
                else:
                    # General outer iterable (e.g. `for num in candidates:`): tighten inner divisor loop to √num
                    sieve_inner_loops.add(id(inner_lp))
                    before = ast.unparse(inner_lp.iter)
                    new_iter = ast.parse(f"range(2, math.isqrt(max({num_name}, 0)) + 1)").body[0].value
                    changes.append(("replace_iter", fn.name if fn else None, (inner_lp, new_iter, ("math", None)), Change(
                        "Inner primality check only up to √num",
                        f"Checking divisors up to `math.isqrt({num_name})` replaces O(num) inner scans with O(√num).",
                        fn.name if fn else "<module>", before, ast.unparse(new_iter))))

    # 2. General trial-division loop `for d in range(2, X):` (including `for ... else:`) -> check only up to √X
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        for _, stmts in list(_iter_owned_stmt_lists(scope)):
            for idx_s, lp in enumerate(list(stmts)):
                if not isinstance(lp, ast.For) or id(lp) in sieve_inner_loops or in_generated_fallback(lp):
                    continue
                it = lp.iter
                if not (isinstance(it, ast.Call) and is_name(it.func, "range") and len(it.args) == 2 and not it.keywords
                        and is_const_int(it.args[0]) and it.args[0].value == 2):
                    continue
                var = lp.target.id if isinstance(lp.target, ast.Name) else None
                if var is None:
                    continue
                after_names = _live_after_in_scope(scope, stmts, idx_s + 1, start_idx=idx_s)
                orelse_names = node_names(ast.Module(body=lp.orelse, type_ignores=[])) if lp.orelse else set()
                if var in after_names or var in orelse_names or len(lp.body) != 1:
                    continue
                iff = lp.body[0]
                if not (isinstance(iff, ast.If) and not iff.orelse and isinstance(iff.test, ast.Compare)
                        and len(iff.test.ops) == 1 and isinstance(iff.test.ops[0], ast.Eq)
                        and is_const_int(iff.test.comparators[0]) and iff.test.comparators[0].value == 0
                        and isinstance(iff.test.left, ast.BinOp) and isinstance(iff.test.left.op, ast.Mod)
                        and is_name(iff.test.left.right, var)):
                    continue
                num_expr = iff.test.left.left
                if not _pure(num_expr) or var in node_names(num_expr):
                    continue
                num_s = ast.unparse(num_expr)
                hi_s = ast.unparse(it.args[1])
                if hi_s not in (num_s, f"{num_s} - 1", f"({num_s}) - 1", f"{num_s} // 2 + 1", f"({num_s}) // 2 + 1"):
                    continue
                # Accept `return ...` (when `var` not used in return expr), `for...else` with `break`, or monotone flag set
                is_ret_div_indep = (
                    not lp.orelse and len(iff.body) >= 1 and isinstance(iff.body[-1], ast.Return)
                    and var not in node_names(ast.Module(body=iff.body, type_ignores=[]))
                    and all(isinstance(bs, ast.Return) for bs in iff.body)
                )
                is_for_else_break = (
                    bool(lp.orelse) and len(iff.body) >= 1
                    and isinstance(iff.body[-1], (ast.Break, ast.Return))
                    and var not in node_names(ast.Module(body=iff.body, type_ignores=[]))
                )
                is_flag_set = False
                need_break = False
                if (not is_ret_div_indep and not is_for_else_break and not lp.orelse and idx_s >= 1
                        and len(iff.body) in (1, 2)
                        and isinstance(iff.body[0], ast.Assign) and len(iff.body[0].targets) == 1
                        and isinstance(iff.body[0].targets[0], ast.Name)
                        and isinstance(iff.body[0].value, ast.Constant)
                        and isinstance(iff.body[0].value.value, (bool, int))
                        and (len(iff.body) == 1 or isinstance(iff.body[1], ast.Break))):
                    flag_nm = iff.body[0].targets[0].id
                    for prev in stmts[:idx_s]:
                        if (isinstance(prev, ast.Assign) and len(prev.targets) == 1 and is_name(prev.targets[0], flag_nm)
                                and isinstance(prev.value, ast.Constant) and isinstance(prev.value.value, (bool, int))):
                            is_flag_set = True
                            need_break = (len(iff.body) == 1)
                            break
                if not (is_ret_div_indep or is_for_else_break or is_flag_set):
                    continue
                new_iter_src = f"range(2, math.isqrt({num_s}) + 1 if type({num_s}) is int and ({num_s}) >= 4 else ({hi_s}))"
                if need_break:
                    new_lp = copy.deepcopy(lp)
                    new_lp.iter = ast.parse(new_iter_src, mode="eval").body
                    new_lp.body[0].body.append(ast.Break())
                    ast.fix_missing_locations(new_lp)
                    changes.append(("replace_stmt_import", fn.name if fn else None, (stmts, idx_s, [new_lp], ("math", None)), Change(
                        "Trial division only up to √n with early break",
                        f"If `{num_s}` has any composite factor, its smallest divisor is ≤ `isqrt({num_s})`, reducing O(n) checks to O(√n).",
                        fn.name if fn else "<module>", ast.unparse(lp), ast.unparse(new_lp))))
                else:
                    before = ast.unparse(lp.iter)
                    new_iter = ast.parse(new_iter_src, mode="eval").body
                    changes.append(("replace_iter", fn.name if fn else None, (lp, new_iter, ("math", None)), Change(
                        "Trial division only up to √n",
                        f"If `{num_s}` has a divisor larger than √({num_s}), it also has one ≤ `isqrt({num_s})`, so checking up to √n suffices: O(n) → O(√n).",
                        fn.name if fn else "<module>", before, ast.unparse(new_iter))))
    return changes


# ---- T4: memoize recursive functions ------------------------------------------
def t_memoize(tree, analyzer):
    changes = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        rec = analyzer.recursion_info(fn)
        if not rec:
            continue
        if analyzer.is_memoized(fn):
            continue
        loop_rec = analyzer._has_loop_recursion(fn)
        if rec["count"] < 2 and not loop_rec:
            continue
        if any(r == "halve" for r in rec["reductions"]) and rec["count"] >= 2 and not loop_rec:
            continue  # divide & conquer, no overlapping subproblems
        if not fn.args.args or fn.args.vararg or fn.args.kwarg:
            continue
        # The GATE (purity / tags) decides skip vs apply and logs the reason; the finder only checks shape.
        changes.append(("memo_guard", fn.name, (fn, rec), Change(
            "Memoize overlapping recursive calls (unhashable inputs fall back to the original)",
            f"`{fn.name}` calls itself {rec['count']} time(s) per invocation on smaller inputs, so the same sub-problems are recomputed exponentially often. Caching results with `functools.lru_cache` makes each distinct input compute once.",
            fn.name, f"def {fn.name}(...)", f"@functools.lru_cache(maxsize=None)\ndef {fn.name}(...)")))
    return changes


# ---- T5: membership tests on lists inside loops → set --------------------------
def _is_list_like(name, scope, analyzer, fn):
    if name in analyzer.set_like:
        return False
    for n in ast.walk(scope):
        if isinstance(n, ast.Assign) and any(is_name(t, name) for t in n.targets):
            v = n.value
            if isinstance(v, (ast.List, ast.ListComp)):
                return True
            if isinstance(v, ast.Call) and call_name(v) in ("list", "sorted", ".split", "range") and call_name(v) != "range":
                return True
            if isinstance(v, (ast.Set, ast.Dict, ast.SetComp, ast.DictComp, ast.Constant, ast.JoinedStr)):
                return False
            if isinstance(v, ast.Call) and call_name(v) in SET_LIKE_CALLS:
                return False
            if isinstance(v, ast.Call) and call_name(v) == "range":
                return False
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and is_name(n.func.value, name):
            if n.func.attr in ("append", "sort", "extend", "insert"):
                return True
            if n.func.attr in ("add", "keys", "items", "values", "get", "lower", "split"):
                return False
    if fn is not None:
        for a in fn.args.args:
            if a.arg == name:
                if a.annotation is not None:
                    ann = ast.unparse(a.annotation).lower()
                    return "list" in ann or "sequence" in ann
                lp = name.lower()
                if lp in LIST_NAMES or lp.endswith("list") or lp.endswith("arr") or lp.endswith("s") and lp not in STR_NAMES:
                    return True
                if lp not in DICT_NAMES and lp not in STR_NAMES and lp not in INT_NAMES:
                    return True
    return False


def _enclosing_comp_stmt(cmp_node, name):
    """If `cmp_node` is inside a comprehension (`ListComp`/`SetComp`/`DictComp`/`GeneratorExp`) where `name` is invariant
    and `cmp_node` is not in the outermost generator's `.iter`, return the enclosing statement."""
    comp = None
    cur = getattr(cmp_node, "_parent", None)
    while cur is not None and not isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        if isinstance(cur, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            comp = cur
        cur = getattr(cur, "_parent", None)
    if comp is None or not comp.generators:
        return None
    # Reject if `cmp_node` sits inside the outermost generator's `.iter` (evaluated only once)
    if any(sub is cmp_node for sub in ast.walk(comp.generators[0].iter)):
        return None
    bound = set().union(*(node_names(g.target) for g in comp.generators))
    if name in bound or name in names_written(comp):
        return None
    st = comp
    while st is not None and not isinstance(st, ast.stmt):
        st = getattr(st, "_parent", None)
    return st


def t_membership_set(tree, analyzer):
    changes = []
    seen_keys = set()
    for cmp_node in [n for n in ast.walk(tree) if isinstance(n, ast.Compare)]:
        if len(cmp_node.ops) != 1 or not isinstance(cmp_node.ops[0], (ast.In, ast.NotIn)):
            continue
        par = getattr(cmp_node, "_parent", None)
        if isinstance(par, ast.IfExp) and par.orelse is cmp_node:
            continue
        if in_generated_fallback(cmp_node):
            continue
        rhs = cmp_node.comparators[0]
        if not isinstance(rhs, ast.Name):
            continue
        name = rhs.id
        fn = _enclosing_function(cmp_node)
        scope = fn if fn is not None else tree
        if not _is_list_like(name, scope, analyzer, fn):
            continue
        loop = _outermost_invariant_loop(cmp_node, name)
        if loop is None:
            loop = _enclosing_comp_stmt(cmp_node, name)
        if loop is None:
            continue
        # the compare must be inside the loop body / comprehension, not the outer iter
        key = (id(scope), name, id(loop))
        if key in seen_keys:
            continue
        seen_keys.add(key)
        lst, idx = _parent_stmt_list(loop)
        if lst is None:
            continue
        used = _all_names(tree)
        set_name = _fresh(f"{name}_set", used)
        changes.append(("membership", fn.name if fn else None, (scope, name, loop, lst, idx, set_name), Change(
            f"Membership test on list `{name}` inside a loop → set lookup",
            f"`x in {name}` scans the whole list (O(n)) on every iteration. Building `{set_name} = set({name})` once before the loop makes each test O(1).",
            fn.name if fn else "<module>", ast.unparse(cmp_node), ast.unparse(cmp_node).replace(f" {name}", f" {set_name}"))))
    return changes


def _varying_params(fn, rec_calls):
    """params whose value differs between a call site and at least one recursive call (they span the cache states)"""
    params = [a.arg for a in fn.args.args]
    varying = set()
    for c in rec_calls:
        for p, a in zip(params, c.args):
            if not (isinstance(a, ast.Name) and a.id == p):
                varying.add(p)
    return varying


def _is_memo_wrapper(fn):
    """Recognise the generated wrapper -> (orig_name, memo_name) or None.

        def f(a, b):
            try:
                hash((a, b))
            except TypeError:
                return _f_orig(a, b)     # unhashable arguments: run uncached
            return _f_orig(a, b)         # NO try/except around the call

    `_f_orig` holds the original body and its memo lookup, so it IS the cached implementation;
    self-calls target it directly (one Python frame per level, no C-stack nesting)."""
    if len(fn.body) != 2:
        return None
    tr, ret = fn.body[0], fn.body[1]
    if not isinstance(tr, ast.Try) or len(tr.handlers) != 1 or len(tr.body) != 1 or not isinstance(tr.body[0], ast.Expr):
        return None
    h = tr.body[0].value
    if not (isinstance(h, ast.Call) and isinstance(h.func, ast.Name) and h.func.id == "hash"):
        return None
    hd = tr.handlers[0]
    if not (isinstance(hd.type, ast.Name) and hd.type.id == "TypeError" or
            (isinstance(hd.type, (ast.Tuple, ast.List)) and any(isinstance(x, ast.Name) and x.id == "TypeError" for x in hd.type.elts))):
        return None
    if len(hd.body) != 1 or not isinstance(hd.body[0], ast.Return):
        return None
    for r in (hd.body[0], ret):
        if not (isinstance(r, ast.Return) and isinstance(r.value, ast.Call) and isinstance(r.value.func, ast.Name)
                and r.value.func.id.endswith("_orig")):
            return None
    oname = ret.value.func.id
    memo = oname[: -len("_orig")] + "_memo"
    return oname, memo


def apply_memo_guard(tree, payload):
    """Memoisation that costs ONE Python frame per recursion level.

    Why a dict instead of functools.lru_cache: routing a recursive self-call through an
    `lru_cache` wrapper nests C -> Python -> C at every level, and CPython's C-stack guard
    then raises RecursionError around n=600 even though Python-frame depth is unchanged
    (verified: plain recursion returns 601 at n=600, lru_cache recursion raises). So the
    memo lookup lives INSIDE the frame that runs the body:

        _f_memo = {}
        _f_miss = object()

        def _f_orig(a, b):
            try:
                _hit = _f_memo[(a, b)]
            except KeyError:
                _hit = _f_miss
            except TypeError:                 # unhashable arguments: never memoise them
                _hit = _f_miss
                _key = None
            if _hit is not _f_miss:
                return _hit
            ...original body (self-calls -> _f_orig), returns captured...
            finally: store the result

        def f(a, b):                          # public wrapper
            try:
                hash((a, b))
            except TypeError:
                return _f_orig(a, b)          # unhashable: uncached path
            return _f_orig(a, b)              # no try/except around the call

        f.cache_clear = _f_memo.clear
    """
    fn, rec = payload
    used = _all_names(tree)
    orig_name = _fresh(f"_{fn.name}_orig", used)
    memo_name = orig_name[: -len("_orig")] + "_memo"
    miss_name = orig_name[: -len("_orig")] + "_miss"
    res_var = _fresh("_result", used)
    done_var = _fresh("_done", used)
    hit_var = _fresh("_hit", used)
    key_var = _fresh("_key", used)
    args_src = ", ".join(a.arg for a in fn.args.args)
    key_src = f"({args_src})" if len(fn.args.args) != 1 else f"({args_src},)"

    # 1. self-calls target _f_orig (the memoised frame) -> one Python frame per level
    class _Reroute(ast.NodeTransformer):
        def visit_Call(self, node):
            if isinstance(node.func, ast.Name) and node.func.id == fn.name:
                node.func = ast.copy_location(ast.Name(id=orig_name, ctx=ast.Load()), node.func)
                return node
            return self.generic_visit(node)

        def visit_FunctionDef(self, node):
            return node

        visit_AsyncFunctionDef = visit_FunctionDef

        def visit_Lambda(self, node):
            return node

    # 2. capture the return value so the memo can store base cases too
    class _Capture(ast.NodeTransformer):
        def __init__(self):
            self.done = False

        def visit_FunctionDef(self, node):
            return node

        visit_AsyncFunctionDef = visit_FunctionDef

        def visit_Lambda(self, node):
            return node

        def visit_Return(self, node):
            self.done = True
            value = node.value if node.value is not None else ast.Constant(value=None)
            set_assign = ast.Assign(targets=[ast.Name(id=res_var, ctx=ast.Store())], value=value)
            flag_assign = ast.Assign(targets=[ast.Name(id=done_var, ctx=ast.Store())],
                                     value=ast.Constant(value=True))
            ret_stmt = ast.Return(value=ast.Name(id=res_var, ctx=ast.Load()))
            return [ast.fix_missing_locations(x) for x in (set_assign, flag_assign, ret_stmt)]

    rerouted = [_Reroute().visit(b) for b in copy.deepcopy(fn.body)]
    cap = _Capture()
    body = []
    for b in rerouted:
        out = cap.visit(b)
        body.extend(out if isinstance(out, list) else [out])
    body = [ast.fix_missing_locations(x) for x in body]

    prelude_src = (
        f"def {orig_name}({ast.unparse(fn.args)}):\n"
        f"    {key_var} = {key_src}\n"
        f"    try:\n"
        f"        {hit_var} = {memo_name}[{key_var}]\n"
        f"    except KeyError:\n"
        f"        {hit_var} = {miss_name}\n"
        f"    except TypeError:\n"
        f"        {hit_var} = {miss_name}\n"
        f"        {key_var} = None\n"
        f"    if {hit_var} is not {miss_name}:\n"
        f"        return {hit_var}\n"
        f"    {res_var} = None\n"
        f"    {done_var} = False\n")
    prelude = ast.parse(prelude_src).body[0]
    prelude.args = copy.deepcopy(fn.args)
    inner = prelude.body
    try_stmt = ast.Try(body=body, handlers=[], orelse=[],
                       finalbody=[ast.parse(
                           f"if {done_var} and {key_var} is not None:\n"
                           f"    {memo_name}[{key_var}] = {res_var}").body[0]])
    inner.append(ast.fix_missing_locations(try_stmt))
    memo_assign = ast.parse(f"{memo_name} = {{}}\n{miss_name} = object()").body
    args_src_all = ", ".join(a.arg for a in fn.args.args)
    hash_args = f"({args_src_all})" if len(fn.args.args) != 1 else f"({args_src_all},)"
    wrap_src = (f"def {fn.name}({ast.unparse(fn.args)}):\n"
                f"    try:\n        hash({hash_args})\n"
                f"    except TypeError:\n        return {orig_name}({args_src_all})\n"
                f"    return {orig_name}({args_src_all})")
    wrap = ast.parse(wrap_src).body[0]
    wrap.args = copy.deepcopy(fn.args)
    expose = ast.parse(f"{fn.name}.cache_clear = {memo_name}.clear").body[0]

    parent = getattr(fn, "_parent", tree)
    lst = None
    if parent is not tree:
        for _, cand in iter_stmt_lists(parent):
            if fn in cand:
                lst = cand
                break
    if lst is None and fn in tree.body:
        lst = tree.body
    if lst is None:
        return
    i = lst.index(fn)
    lst[i:i + 1] = [ast.fix_missing_locations(x) for x in (memo_assign[0], memo_assign[1], prelude, wrap, expose)]


def apply_membership(tree, payload):
    scope, name, loop, lst, idx, set_name = payload
    for n in list(ast.walk(loop)):
        if isinstance(n, ast.Compare) and len(n.ops) == 1 and isinstance(n.ops[0], (ast.In, ast.NotIn)) and is_name(n.comparators[0], name):
            left = ast.unparse(n.left)
            expr = ast.parse(f"(({left} in {set_name}) if {set_name} is not None else ({left} in {name}))", mode="eval").body
            if isinstance(n.ops[0], ast.NotIn):
                expr = ast.UnaryOp(op=ast.Not(), operand=expr)
            _replace_node(tree, n, expr)
    guard = f"isinstance({name}, (list, tuple)) and " + HASHSAFE.format(var=name)
    lst.insert(idx, ast.parse(f"{set_name} = set({name}) if {guard} else None").body[0])


# ---- T5b: list used purely as a membership collection → set --------------------
def t_list_as_set(tree):
    """seen = []  …  if x not in seen: seen.append(x)   =>   seen = set() / seen.add(x)
    Only when the list is *never* indexed, iterated, sliced, returned or passed on."""
    changes = []
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        for k, s in enumerate(scope.body):
            if not (isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name)):
                continue
            if not (isinstance(s.value, ast.List) and not s.value.elts):
                continue
            name = s.targets[0].id
            member_tests = 0
            appends = 0
            ok = True
            for n in ast.walk(scope):
                if isinstance(n, ast.FunctionDef) and n is not scope:
                    continue
                if isinstance(n, ast.Name) and n.id == name:
                    parent = getattr(n, "_parent", None)
                    if parent is s:
                        continue
                    if isinstance(parent, ast.Compare) and len(parent.ops) == 1 and isinstance(parent.ops[0], (ast.In, ast.NotIn)) and parent.comparators[0] is n:
                        member_tests += 1
                    elif isinstance(parent, ast.Attribute) and parent.attr == "append" and isinstance(getattr(parent, "_parent", None), ast.Call):
                        appends += 1
                    elif isinstance(parent, ast.Call) and is_name(parent.func, "len") and parent.args and parent.args[0] is n:
                        pass
                    else:
                        ok = False
            if not ok or member_tests == 0 or appends == 0:
                continue
            # the membership test should be inside a loop for this to matter
            in_loop = any(isinstance(n, ast.Compare) and len(n.ops) == 1 and isinstance(n.ops[0], (ast.In, ast.NotIn)) and is_name(n.comparators[0], name) and enclosing_loops(n) for n in ast.walk(scope))
            if not in_loop:
                continue
            fn = scope if isinstance(scope, ast.FunctionDef) else None
            changes.append(("list_as_set", fn.name if fn else None, (scope, s, name), Change(
                f"`{name}` is only used for membership → make it a set",
                f"`{name}` is appended to and tested with `in`, but never indexed or iterated. As a list each `in` test is O(n); as a set it is O(1).",
                fn.name if fn else "<module>", f"{name} = []\n… if x not in {name}: {name}.append(x)", f"{name} = set()\n… if x not in {name}: {name}.add(x)")))
    return changes


def apply_list_as_set(tree, payload):
    scope, s, name = payload
    s.value = ast.Call(func=ast.Name(id="set", ctx=ast.Load()), args=[], keywords=[])
    for n in ast.walk(scope):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and is_name(n.func.value, name) and n.func.attr == "append":
            n.func.attr = "add"


# ---- T5c: membership on a list that is also appended to → shadow set ------------
def t_shadow_set(tree):
    """result = [] … if x not in result: result.append(x) … return result
    => keep the list, but mirror its contents in a set used for the membership tests."""
    changes = []
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        for s in scope.body:
            if not (isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name) and isinstance(s.value, ast.List) and not s.value.elts):
                continue
            name = s.targets[0].id
            tests, appends = [], []
            ok = True
            if any(isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
                   and n.targets[0].id.startswith(f"{name}_seen") for n in ast.walk(scope)):
                continue
            for n in ast.walk(scope):
                if isinstance(n, ast.FunctionDef) and n is not scope:
                    continue
                if isinstance(n, ast.Compare) and len(n.ops) == 1 and isinstance(n.ops[0], (ast.In, ast.NotIn)) and is_name(n.comparators[0], name):
                    if enclosing_loops(n):
                        tests.append(n)
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and is_name(n.func.value, name):
                    if n.func.attr == "append" and len(n.args) == 1:
                        appends.append(n)
                    elif n.func.attr in MUTATING_METHODS:
                        ok = False
                if isinstance(n, (ast.Assign, ast.AugAssign)) and n is not s:
                    tg = n.targets if isinstance(n, ast.Assign) else [n.target]
                    for t in tg:
                        if is_name(t, name) or (isinstance(t, ast.Subscript) and is_name(t.value, name)):
                            ok = False
                if isinstance(n, ast.Delete) and any(name in node_names(t) for t in n.targets):
                    ok = False
            if not ok or not tests or not appends:
                continue
            # appends must be expression statements (so we can add a sibling statement)
            if not all(isinstance(getattr(a, "_parent", None), ast.Expr) for a in appends):
                continue
            fn = scope if isinstance(scope, ast.FunctionDef) else None
            used = _all_names(tree)
            sname = _fresh(f"{name}_seen", used)
            changes.append(("shadow_set", fn.name if fn else None, (scope, s, name, sname, tests, appends), Change(
                f"Mirror `{name}` in a set for O(1) membership tests",
                f"`x in {name}` scans the growing list on every iteration (O(n²) overall). Keeping a parallel set `{sname}` that is updated on each append makes the test O(1) while preserving the list and its order.",
                fn.name if fn else "<module>", f"if x not in {name}:\n    {name}.append(x)", f"if x not in {sname}:\n    {name}.append(x)\n    {sname}.add(x)")))
    return changes


def apply_shadow_set(tree, payload):
    scope, s, name, sname, tests, appends = payload
    guard_src = HASHSAFE.format(var=name)
    _src_iter = None
    if tests:
        loops = enclosing_loops(tests[0])
        if loops and isinstance(loops[0], ast.For) and isinstance(loops[0].iter, ast.Name):
            guard_src = "isinstance(%s, (list, tuple)) and " % loops[0].iter.id + HASHSAFE.format(var=loops[0].iter.id)
    for t in tests:
        left = ast.unparse(t.left)
        expr = ast.parse(f"(({left} in {sname}) if {sname} is not None else ({left} in {name}))", mode="eval").body
        if isinstance(t.ops[0], ast.NotIn):
            expr = ast.UnaryOp(op=ast.Not(), operand=expr)
        _replace_node(tree, t, expr)
    for a in appends:
        expr_stmt = a._parent
        lst, idx = _parent_stmt_list(expr_stmt)
        if lst is None:
            continue
        add = ast.parse(f"if {sname} is not None:\n    {sname}.add({ast.unparse(a.args[0])})").body[0]
        lst.insert(idx + 1, ast.fix_missing_locations(add))
    lst, idx = _parent_stmt_list(s)
    if lst is not None:
        lst.insert(idx + 1, ast.parse(f"{sname} = set() if {guard_src} else None").body[0])


def _is_dict_sub(node, d_name, w_name):
    return isinstance(node, ast.Subscript) and is_name(node.value, d_name) and is_name(node.slice, w_name)


def _is_exact_int_const(node, val):
    return isinstance(node, ast.Constant) and type(node.value) is int and node.value == val


def _is_dict_inc_one(stmt, d_name, w_name):
    if isinstance(stmt, ast.AugAssign) and isinstance(stmt.op, ast.Add) and _is_dict_sub(stmt.target, d_name, w_name):
        return _is_exact_int_const(stmt.value, 1)
    if (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and _is_dict_sub(stmt.targets[0], d_name, w_name)
            and isinstance(stmt.value, ast.BinOp) and isinstance(stmt.value.op, ast.Add)):
        l, r = stmt.value.left, stmt.value.right
        return (_is_dict_sub(l, d_name, w_name) and _is_exact_int_const(r, 1)) or (
            _is_dict_sub(r, d_name, w_name) and _is_exact_int_const(l, 1)
        )
    return False


def _is_dict_set_int(stmt, d_name, w_name, val):
    return (
        isinstance(stmt, ast.Assign)
        and len(stmt.targets) == 1
        and _is_dict_sub(stmt.targets[0], d_name, w_name)
        and _is_exact_int_const(stmt.value, val)
    )


def _matches_freq_dict_body(body, d_name, w_name):
    # Pattern 1 & 2: if w in d: d[w] += 1 else: d[w] = 1  (or `if w not in d: d[w] = 1 else: d[w] += 1`)
    if len(body) == 1 and isinstance(body[0], ast.If) and len(body[0].body) == 1 and len(body[0].orelse) == 1:
        t = body[0].test
        if isinstance(t, ast.Compare) and len(t.ops) == 1 and len(t.comparators) == 1 and is_name(t.left, w_name) and is_name(t.comparators[0], d_name):
            if isinstance(t.ops[0], ast.In):
                return _is_dict_inc_one(body[0].body[0], d_name, w_name) and _is_dict_set_int(body[0].orelse[0], d_name, w_name, 1)
            if isinstance(t.ops[0], ast.NotIn):
                return _is_dict_set_int(body[0].body[0], d_name, w_name, 1) and _is_dict_inc_one(body[0].orelse[0], d_name, w_name)
    # Pattern 3: if w not in d: d[w] = 0; d[w] += 1
    if len(body) == 2 and isinstance(body[0], ast.If) and not body[0].orelse and len(body[0].body) == 1:
        t = body[0].test
        if (isinstance(t, ast.Compare) and len(t.ops) == 1 and isinstance(t.ops[0], ast.NotIn)
                and len(t.comparators) == 1 and is_name(t.left, w_name) and is_name(t.comparators[0], d_name)):
            if _is_dict_set_int(body[0].body[0], d_name, w_name, 0) and _is_dict_inc_one(body[1], d_name, w_name):
                return True
    # Pattern 4: d[w] = d.get(w, 0) + 1
    if len(body) == 1 and isinstance(body[0], ast.Assign) and len(body[0].targets) == 1 and _is_dict_sub(body[0].targets[0], d_name, w_name):
        v = body[0].value
        if isinstance(v, ast.BinOp) and isinstance(v.op, ast.Add):
            for get_cand, one_cand in ((v.left, v.right), (v.right, v.left)):
                if (isinstance(get_cand, ast.Call) and call_name(get_cand) == ".get" and is_name(get_cand.func.value, d_name)
                        and not get_cand.keywords and len(get_cand.args) == 2 and is_name(get_cand.args[0], w_name)
                        and _is_exact_int_const(get_cand.args[1], 0) and _is_exact_int_const(one_cand, 1)):
                    return True
    return False


# ---- T6: list.count inside loop / manual frequency dict / nested freq scan → Counter ----
def _match_seq_iter_elem(lp, alias):
    """If `lp` iterates over sequence `A` either as `for x in A:` or `for i in range(N):` (N = len(A)),
    return `(A_name, idx_var_or_None, elem_var_or_None)` or None."""
    if not (isinstance(lp, ast.For) and isinstance(lp.target, ast.Name) and not lp.orelse):
        return None
    tv = lp.target.id
    if isinstance(lp.iter, ast.Name):
        return lp.iter.id, None, tv
    if isinstance(lp.iter, ast.Call) and is_name(lp.iter.func, "range") and len(lp.iter.args) == 1 and not lp.iter.keywords:
        a0 = lp.iter.args[0]
        if isinstance(a0, ast.Call) and is_name(a0.func, "len") and len(a0.args) == 1 and isinstance(a0.args[0], ast.Name):
            return a0.args[0].id, tv, None
        if isinstance(a0, ast.Name) and a0.id in alias:
            return alias[a0.id], tv, None
    return None


def _is_seq_elem_expr(expr, A, idx_v, elem_v):
    if elem_v is not None and is_name(expr, elem_v):
        return True
    if idx_v is not None and isinstance(expr, ast.Subscript) and is_name(expr.value, A) and is_name(expr.slice, idx_v):
        return True
    return False


def t_count_counter(tree):
    changes = []
    done = set()
    for call in [n for n in ast.walk(tree) if isinstance(n, ast.Call)]:
        if call_name(call) != ".count" or not isinstance(call.func.value, ast.Name) or len(call.args) != 1:
            continue
        par = getattr(call, "_parent", None)
        if isinstance(par, ast.IfExp) and par.orelse is call:
            continue
        if in_generated_fallback(call):
            continue
        name = call.func.value.id
        loop = _outermost_invariant_loop(call, name)
        if loop is None:
            loop = _enclosing_comp_stmt(call, name)
        if loop is None:
            continue
        # be sure it's a list-ish count (not str.count with substring): arg should be a Name/Subscript
        if not isinstance(call.args[0], (ast.Name, ast.Subscript)):
            continue
        fn = _enclosing_function(call)
        key = (name, id(loop))
        if key in done:
            continue
        done.add(key)
        lst, idx = _parent_stmt_list(loop)
        if lst is None:
            continue
        used = _all_names(tree)
        cname = _fresh(f"{name}_counts", used)
        changes.append(("counter", fn.name if fn else None, (name, loop, lst, idx, cname), Change(
            f"`{name}.count(x)` inside a loop → precomputed Counter",
            f"Each `{name}.count(...)` call scans the whole list (O(n)), so calling it inside a loop or comprehension is O(n²). A `collections.Counter` built once gives O(1) frequency lookups.",
            fn.name if fn else "<module>", ast.unparse(call), f"{cname}[{ast.unparse(call.args[0])}]")))

    # Manual frequency dictionary accumulation -> C-accelerated `dict(collections.Counter(iter(...)))`
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        alias = len_aliases(scope)
        for _, stmts in _iter_owned_stmt_lists(scope):
            for k in range(len(stmts) - 1):
                init, lp = stmts[k], stmts[k + 1]
                if in_generated_fallback(init):
                    continue
                is_plain_dict = (
                    isinstance(init, ast.Assign) and len(init.targets) == 1 and isinstance(init.targets[0], ast.Name)
                    and isinstance(init.value, ast.Dict) and len(init.value.keys) == 0
                )
                is_dd_int = (
                    isinstance(init, ast.Assign) and len(init.targets) == 1 and isinstance(init.targets[0], ast.Name)
                    and isinstance(init.value, ast.Call) and call_name(init.value) in ("defaultdict", ".defaultdict")
                    and len(init.value.args) == 1 and not init.value.keywords and is_name(init.value.args[0], "int")
                )
                if not (is_plain_dict or is_dd_int):
                    continue
                if not (isinstance(lp, ast.For) and isinstance(lp.target, ast.Name) and not lp.orelse):
                    continue
                d_name, w_name = init.targets[0].id, lp.target.id
                if d_name == w_name or d_name in node_names(lp.iter) or not _pure(lp.iter):
                    continue
                after_names = _live_after_in_scope(scope, stmts, k + 2)
                if w_name in after_names:
                    continue
                matched_dd = is_dd_int and len(lp.body) == 1 and _is_dict_inc_one(lp.body[0], d_name, w_name)
                if not (matched_dd or (is_plain_dict and _matches_freq_dict_body(lp.body, d_name, w_name))):
                    continue
                it_src = ast.unparse(lp.iter)
                if is_dd_int:
                    new_code = f"{d_name} = collections.defaultdict(int, collections.Counter(iter({it_src})))"
                else:
                    new_code = f"{d_name} = {{}}\ncollections._count_elements({d_name}, {it_src})"
                new_stmts = ast.parse(new_code).body
                changes.append(("replace_region", fn.name if fn else None, (stmts, k, 2, new_stmts, ["collections"]), Change(
                    "Frequency-counting loop → `collections._count_elements`",
                    f"Counting element frequencies in Python bytecode performs 2–3 dict hash lookups per element; "
                    f"CPython's C `collections._count_elements` kernel populates `{d_name}` in-place in a single pass.",
                    fn.name if fn else "<module>", _stmts_src([init, lp]), new_code)))

            # Nested equality-count scan (e.g. b9 first unique: `cnt = 0; for j: if a[i] == a[j]: cnt += 1; if cnt == 1: return a[i]`)
            for k, outer in enumerate(stmts):
                if in_generated_fallback(outer):
                    continue
                om = _match_seq_iter_elem(outer, alias)
                if om is None:
                    continue
                A, i_var, x_var = om
                # Also catch prefix-slice first-repeat: `for i in range(len(s)): if s[i] in s[:i]: return s[i]`
                if (i_var is not None and len(outer.body) == 1 and isinstance(outer.body[0], ast.If)
                        and not outer.body[0].orelse and len(outer.body[0].body) == 1
                        and isinstance(outer.body[0].body[0], ast.Return)):
                    iff_p = outer.body[0]
                    ret_p = iff_p.body[0].value
                    tp = iff_p.test
                    if (isinstance(tp, ast.Compare) and len(tp.ops) == 1 and isinstance(tp.ops[0], ast.In)
                            and _is_seq_elem_expr(tp.left, A, i_var, None)
                            and isinstance(tp.comparators[0], ast.Subscript) and is_name(tp.comparators[0].value, A)
                            and isinstance(tp.comparators[0].slice, ast.Slice)
                            and (tp.comparators[0].slice.lower is None or (is_const_int(tp.comparators[0].slice.lower) and tp.comparators[0].slice.lower.value == 0))
                            and is_name(tp.comparators[0].slice.upper, i_var) and tp.comparators[0].slice.step is None
                            and ret_p is not None and (_is_seq_elem_expr(ret_p, A, i_var, None) or is_name(ret_p, i_var))):
                        after_names = _live_after_in_scope(scope, stmts, k + 1, start_idx=k)
                        if i_var not in after_names:
                            used = _all_names(tree)
                            sn = _fresh("_seen", used); used.add(sn)
                            iv = _fresh("_idx", used); used.add(iv)
                            vv = _fresh("_val", used); used.add(vv)
                            guard_s = f"isinstance({A}, (list, tuple, str)) and " + HASHSAFE.format(var=A)
                            if is_name(ret_p, i_var):
                                fast_s = f"{sn} = set()\nfor {iv}, {vv} in enumerate({A}):\n    if {vv} in {sn}:\n        return {iv}\n    {sn}.add({vv})"
                            else:
                                fast_s = f"{sn} = set()\nfor {vv} in {A}:\n    if {vv} in {sn}:\n        return {vv}\n    {sn}.add({vv})"
                            wrapped = [ast.fix_missing_locations(ast.If(
                                test=ast.parse(guard_s, mode="eval").body,
                                body=ast.parse(fast_s).body,
                                orelse=[copy.deepcopy(outer)],
                            ))]
                            changes.append(("replace_stmt", fn.name if fn else None, (stmts, k, wrapped), Change(
                                "Prefix-slice repeat check → `set` membership (`O(n²)` → `O(n)`)",
                                f"`{A}[{i_var}] in {A}[:{i_var}]` slices and scans the prefix on every step (O(n²)). Tracking seen elements in a hash set finds the first repeat in O(n).",
                                fn.name if fn else "<module>", ast.unparse(outer), _stmts_src(wrapped))))
                            continue

                # Match `cnt = 0; for j in ...: if a[i] == a[j]: cnt += 1; if <cond on cnt>: <action>`
                # (with optional `x = a[i]` before `cnt = 0`)
                ob = outer.body
                elem_alias = x_var
                off = 0
                if (i_var is not None and len(ob) == 4 and isinstance(ob[0], ast.Assign)
                        and len(ob[0].targets) == 1 and isinstance(ob[0].targets[0], ast.Name)
                        and _is_seq_elem_expr(ob[0].value, A, i_var, None)):
                    elem_alias = ob[0].targets[0].id
                    off = 1
                if len(ob) - off != 3:
                    continue
                cnt_init, inner_lp, post_if = ob[off], ob[off + 1], ob[off + 2]
                im = _match_seq_iter_elem(inner_lp, alias)
                if im is None or im[0] != A:
                    continue
                _, j_var, y_var = im
                if not (isinstance(cnt_init, ast.Assign) and len(cnt_init.targets) == 1 and isinstance(cnt_init.targets[0], ast.Name)):
                    continue
                cnt_var = cnt_init.targets[0].id
                is_bool_unique = isinstance(cnt_init.value, ast.Constant) and cnt_init.value.value is True
                is_int_zero = _is_exact_int_const(cnt_init.value, 0)
                if not (is_int_zero or is_bool_unique):
                    continue
                if len(inner_lp.body) != 1 or not isinstance(inner_lp.body[0], ast.If) or inner_lp.body[0].orelse:
                    continue
                in_if = inner_lp.body[0]
                matched_inner_eq = False
                if is_int_zero:
                    # `if a[i] == a[j]: cnt += 1`
                    t_in = in_if.test
                    if (isinstance(t_in, ast.Compare) and len(t_in.ops) == 1 and isinstance(t_in.ops[0], ast.Eq)
                            and len(in_if.body) == 1):
                        L_in, R_in = t_in.left, t_in.comparators[0]
                        pair_ok = (
                            (_is_seq_elem_expr(L_in, A, i_var, elem_alias) and _is_seq_elem_expr(R_in, A, j_var, y_var))
                            or (_is_seq_elem_expr(R_in, A, i_var, elem_alias) and _is_seq_elem_expr(L_in, A, j_var, y_var))
                        )
                        acc_c, op_c, rhs_c = _as_acc_update(in_if.body[0], expect_acc=cnt_var)
                        if pair_ok and acc_c == cnt_var and isinstance(op_c, ast.Add) and _is_exact_int_const(rhs_c, 1):
                            matched_inner_eq = True
                elif is_bool_unique and i_var is not None and j_var is not None:
                    # `if i != j and a[i] == a[j]: unique = False; [break]`
                    t_in = in_if.test
                    if (isinstance(t_in, ast.BoolOp) and isinstance(t_in.op, ast.And) and len(t_in.values) == 2
                            and len(in_if.body) in (1, 2)
                            and isinstance(in_if.body[0], ast.Assign) and len(in_if.body[0].targets) == 1
                            and is_name(in_if.body[0].targets[0], cnt_var)
                            and isinstance(in_if.body[0].value, ast.Constant) and in_if.body[0].value.value is False
                            and (len(in_if.body) == 1 or isinstance(in_if.body[1], ast.Break))):
                        c0, c1 = t_in.values
                        neq_ok = (isinstance(c0, ast.Compare) and len(c0.ops) == 1 and isinstance(c0.ops[0], ast.NotEq)
                                  and {ast.unparse(c0.left), ast.unparse(c0.comparators[0])} == {i_var, j_var})
                        eq_ok = (isinstance(c1, ast.Compare) and len(c1.ops) == 1 and isinstance(c1.ops[0], ast.Eq)
                                 and ((_is_seq_elem_expr(c1.left, A, i_var, elem_alias) and _is_seq_elem_expr(c1.comparators[0], A, j_var, y_var))
                                      or (_is_seq_elem_expr(c1.comparators[0], A, i_var, elem_alias) and _is_seq_elem_expr(c1.left, A, j_var, y_var))))
                        if neq_ok and eq_ok:
                            matched_inner_eq = True
                if not matched_inner_eq:
                    continue
                if not (isinstance(post_if, ast.If) and not post_if.orelse and len(post_if.body) >= 1):
                    continue
                after_names = _live_after_in_scope(scope, stmts, k + 1, start_idx=k)
                loop_locals = {v for v in (i_var, x_var, elem_alias, j_var, y_var, cnt_var) if v is not None}
                if loop_locals & after_names:
                    continue
                # Classify post_if condition & action
                pt = post_if.test
                cnt_cond_tpl = None
                if is_bool_unique and is_name(pt, cnt_var):
                    cnt_cond_tpl = "{c} == 1"
                elif (is_int_zero and isinstance(pt, ast.Compare) and len(pt.ops) == 1 and len(pt.comparators) == 1
                      and is_name(pt.left, cnt_var) and is_const_int(pt.comparators[0])):
                    op_map = {ast.Eq: "==", ast.NotEq: "!=", ast.Gt: ">", ast.GtE: ">=", ast.Lt: "<", ast.LtE: "<="}
                    op_sym = op_map.get(type(pt.ops[0]))
                    if op_sym is not None:
                        cnt_cond_tpl = f"{{c}} {op_sym} {pt.comparators[0].value}"

                used = _all_names(tree)
                cv = _fresh("_cnt", used); used.add(cv)
                vv = _fresh("_v", used); used.add(vv)
                iv = _fresh("_i", used); used.add(iv)
                guard_c = f"isinstance({A}, (list, tuple, str)) and " + HASHSAFE.format(var=A)

                # Action 1: Early return (`return a[i]` / `return x` / `return i`) — e.g. `b9_first_unique`!
                if cnt_cond_tpl is not None and len(post_if.body) == 1 and isinstance(post_if.body[0], ast.Return) and post_if.body[0].value is not None:
                    rv = post_if.body[0].value
                    cond_s = cnt_cond_tpl.format(c=f"{cv}[{vv}]")
                    if _is_seq_elem_expr(rv, A, i_var, elem_alias):
                        fast_code = f"{cv} = collections.Counter({A})\nfor {vv} in {A}:\n    if {cond_s}:\n        return {vv}"
                    elif i_var is not None and is_name(rv, i_var):
                        fast_code = f"{cv} = collections.Counter({A})\nfor {iv}, {vv} in enumerate({A}):\n    if {cond_s}:\n        return {iv}"
                    else:
                        fast_code = None
                    if fast_code is not None:
                        # Include trailing `return <default>` inside fast branch if immediately following `outer`!
                        has_next_ret = (k + 1 < len(stmts) and isinstance(stmts[k + 1], ast.Return))
                        if has_next_ret:
                            fast_code += "\n" + ast.unparse(stmts[k + 1])
                        wrapped = [ast.fix_missing_locations(ast.If(
                            test=ast.parse(guard_c, mode="eval").body,
                            body=ast.parse(fast_code).body,
                            orelse=[copy.deepcopy(outer)],
                        ))]
                        changes.append(("replace_region", fn.name if fn else None, (stmts, k, 1, wrapped, ["collections"]), Change(
                            "Nested frequency scan → `collections.Counter` + single pass (`O(n²)` → `O(n)`)",
                            f"Counting occurrences of each `{A}[i]` with an inner loop takes O(n²). Building `collections.Counter({A})` once in C and scanning `{A}` once preserves exact element order and type in O(n).",
                            fn.name if fn else "<module>", ast.unparse(outer), _stmts_src(wrapped))))
                        continue

                # Action 2: Append matching elements `out.append(a[i])` -> list comprehension over Counter
                if (cnt_cond_tpl is not None and len(post_if.body) == 1 and isinstance(post_if.body[0], ast.Expr)
                        and isinstance(post_if.body[0].value, ast.Call) and call_name(post_if.body[0].value) == ".append"
                        and isinstance(post_if.body[0].value.func.value, ast.Name)
                        and len(post_if.body[0].value.args) == 1
                        and _is_seq_elem_expr(post_if.body[0].value.args[0], A, i_var, elem_alias)):
                    out_nm = post_if.body[0].value.func.value.id
                    if out_nm != A:
                        cond_s = cnt_cond_tpl.format(c=f"{cv}[{vv}]")
                        fast_code = f"{cv} = collections.Counter({A})\n{out_nm}.extend({vv} for {vv} in {A} if {cond_s})"
                        wrapped = [ast.fix_missing_locations(ast.If(
                            test=ast.parse(guard_c, mode="eval").body,
                            body=ast.parse(fast_code).body,
                            orelse=[copy.deepcopy(outer)],
                        ))]
                        changes.append(("replace_region", fn.name if fn else None, (stmts, k, 1, wrapped, ["collections"]), Change(
                            "Nested frequency filter → `collections.Counter` + single pass (`O(n²)` → `O(n)`)",
                            f"Tallying `{A}` once with `collections.Counter` turns the quadratic filter into a linear pass.",
                            fn.name if fn else "<module>", ast.unparse(outer), _stmts_src(wrapped))))
                        continue
    return changes


def apply_counter(tree, payload):
    name, loop, lst, idx, cname = payload
    class R(ast.NodeTransformer):
        def visit_Call(self, node):
            self.generic_visit(node)
            if call_name(node) == ".count" and is_name(node.func.value, name) and len(node.args) == 1 and isinstance(node.args[0], (ast.Name, ast.Subscript)):
                inner = ast.Subscript(value=ast.Name(id=cname, ctx=ast.Load()), slice=node.args[0], ctx=ast.Load())
                cond = ast.Compare(left=ast.Name(id=cname, ctx=ast.Load()), ops=[ast.IsNot()], comparators=[ast.Constant(value=None)])
                return ast.copy_location(ast.IfExp(test=cond, body=inner, orelse=node), node)
            return node
    R().visit(loop)
    guard = LISTLIKE.format(var=name) + " and " + HASHSAFE.format(var=name)
    lst.insert(idx, ast.parse(f"{cname} = collections.Counter({name}) if {guard} else None").body[0])
    _ensure_import(tree, "collections")


# ---- T7: nested loop equality search → membership ------------------------------
def t_nested_equality(tree):
    """for x in A: for y in B: if x == y: <stmts>; break   =>  for x in A: if x in B_set: <stmts>"""
    changes = []
    for inner in [n for n in ast.walk(tree) if isinstance(n, ast.For)]:
        outer_loops = enclosing_loops(inner)
        if not outer_loops or not isinstance(outer_loops[0], ast.For):
            continue
        outer = outer_loops[0]
        if not (isinstance(inner.target, ast.Name) and isinstance(inner.iter, ast.Name) and isinstance(outer.target, ast.Name)):
            continue
        x, y, B = outer.target.id, inner.target.id, inner.iter.id
        if len(inner.body) != 1 or not isinstance(inner.body[0], ast.If) or inner.body[0].orelse or inner.orelse:
            continue
        iff = inner.body[0]
        t = iff.test
        if not (isinstance(t, ast.Compare) and len(t.ops) == 1 and isinstance(t.ops[0], ast.Eq) and {ast.unparse(t.left), ast.unparse(t.comparators[0])} == {x, y}):
            continue
        body = iff.body
        has_break = isinstance(body[-1], ast.Break)
        ends_return = isinstance(body[-1], ast.Return)
        fn = _enclosing_function(inner)
        scope_root = fn if fn is not None else tree
        known_sets = {
            st.targets[0].id
            for st in ast.walk(scope_root)
            if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name)
            and isinstance(st.value, ast.Call) and is_name(st.value.func, "set") and not st.value.args and not st.value.keywords
        }
        is_idempotent = False
        if len(body) == 1:
            b0 = body[0]
            if (isinstance(b0, ast.Expr) and isinstance(b0.value, ast.Call) and call_name(b0.value) == ".add"
                    and isinstance(b0.value.func.value, ast.Name) and b0.value.func.value.id in known_sets
                    and len(b0.value.args) == 1 and _pure(b0.value.args[0]) and y not in node_names(b0.value.args[0])):
                is_idempotent = True
            elif (isinstance(b0, ast.Assign) and len(b0.targets) == 1 and isinstance(b0.targets[0], ast.Name)
                  and isinstance(b0.value, ast.Constant)):
                is_idempotent = True
        if not (has_break or ends_return or is_idempotent):
            continue
        inner_stmts = body[:-1] if has_break else body
        if y in set().union(*[node_names(s) for s in inner_stmts]) if inner_stmts else False:
            continue
        if B in names_written(outer):
            continue
        lst, idx = _parent_stmt_list(outer)
        if lst is None:
            continue
        used = _all_names(tree)
        set_name = _fresh(f"{B}_set", used)
        changes.append(("nested_eq", fn.name if fn else None, (inner, outer, lst, idx, B, set_name, x, inner_stmts), Change(
            "Nested equality scan → set membership",
            f"Scanning `{B}` for every element of the outer loop is O(n·m). A set built once turns the inner loop into an O(1) `in` check.",
            fn.name if fn else "<module>", ast.unparse(inner), f"if {x} in {set_name}:\n    ...")))
        break  # one at a time; re-run picks up more

    # Index-based or element-based nested overlap test:
    # `for i in range(len(A)): for j in range(len(B)): if A[i] == B[j]: return Bool` + `return not Bool`
    if not changes:
        for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
            fn = scope if isinstance(scope, ast.FunctionDef) else None
            alias = len_aliases(scope)
            for _, stmts in _iter_owned_stmt_lists(scope):
                for k in range(len(stmts) - 1):
                    outer, nxt = stmts[k], stmts[k + 1]
                    if in_generated_fallback(outer) or not isinstance(nxt, ast.Return) or not isinstance(nxt.value, ast.Constant) or not isinstance(nxt.value.value, bool):
                        continue
                    om = _match_seq_iter_elem(outer, alias)
                    if om is None or len(outer.body) != 1:
                        continue
                    A, i_v, x_v = om
                    im = _match_seq_iter_elem(outer.body[0], alias)
                    if im is None or len(outer.body[0].body) != 1:
                        continue
                    B, j_v, y_v = im
                    iff = outer.body[0].body[0]
                    if not (isinstance(iff, ast.If) and not iff.orelse and len(iff.body) == 1
                            and isinstance(iff.body[0], ast.Return) and isinstance(iff.body[0].value, ast.Constant)
                            and isinstance(iff.body[0].value.value, bool) and iff.body[0].value.value != nxt.value.value):
                        continue
                    tc = iff.test
                    if not (isinstance(tc, ast.Compare) and len(tc.ops) == 1 and isinstance(tc.ops[0], ast.Eq)):
                        continue
                    L_c, R_c = tc.left, tc.comparators[0]
                    ok_ab = (
                        (_is_seq_elem_expr(L_c, A, i_v, x_v) and _is_seq_elem_expr(R_c, B, j_v, y_v))
                        or (_is_seq_elem_expr(R_c, A, i_v, x_v) and _is_seq_elem_expr(L_c, B, j_v, y_v))
                    )
                    if not ok_ab:
                        continue
                    found_val = iff.body[0].value.value
                    expr_s = f"not set({A}).isdisjoint({B})" if found_val else f"set({A}).isdisjoint({B})"
                    guard_ab = (f"isinstance({A}, (list, tuple, str)) and isinstance({B}, (list, tuple, str)) and "
                                + HASHSAFE.format(var=A) + " and " + HASHSAFE.format(var=B))
                    wrapped = [ast.fix_missing_locations(ast.If(
                        test=ast.parse(guard_ab, mode="eval").body,
                        body=ast.parse(f"return {expr_s}").body,
                        orelse=[copy.deepcopy(outer), copy.deepcopy(nxt)],
                    ))]
                    changes.append(("replace_region", fn.name if fn else None, (stmts, k, 2, wrapped, []), Change(
                        "Nested overlap scan → `not set(A).isdisjoint(B)` (`O(n·m)` → `O(n + m)`)",
                        f"Checking every `(A[i], B[j])` pair takes O(n·m). `set({A}).isdisjoint({B})` hashes `{A}` in C and short-circuits on the first shared element in O(n + m).",
                        fn.name if fn else "<module>", _stmts_src([outer, nxt]), _stmts_src(wrapped))))
                    break
    return changes


def apply_nested_eq(tree, payload):
    inner, outer, lst, idx, B, set_name, x, inner_stmts = payload
    yv = "_y_guard"
    fast = ast.parse(f"not isinstance({x}, (list, dict, set)) and {x} in {set_name}", mode="eval").body
    slow = ast.Call(func=ast.Name(id="any", ctx=ast.Load()), args=[ast.GeneratorExp(
        elt=ast.Compare(left=ast.Name(id=x, ctx=ast.Load()), ops=[ast.Eq()], comparators=[ast.Name(id=yv, ctx=ast.Load())]),
        generators=[ast.comprehension(target=ast.Name(id=yv, ctx=ast.Store()), iter=ast.Name(id=B, ctx=ast.Load()), ifs=[], is_async=0)])], keywords=[])
    test = ast.IfExp(test=ast.Compare(left=ast.Name(id=set_name, ctx=ast.Load()), ops=[ast.IsNot()], comparators=[ast.Constant(value=None)]),
                     body=fast, orelse=slow)
    new_if = ast.If(test=test, body=inner_stmts or [ast.Pass()], orelse=[])
    plist, pidx = _parent_stmt_list(inner)
    if plist is None:
        return
    plist[pidx] = ast.fix_missing_locations(new_if)
    guard = HASHSAFE.format(var=B)
    lst.insert(idx, ast.parse(f"{set_name} = set({B}) if {guard} else None").body[0])


# ---- T8: loop-invariant hoisting -----------------------------------------------
def t_hoist(tree):
    changes = []
    done = set()
    for call in [n for n in ast.walk(tree) if isinstance(n, ast.Call)]:
        cn = call_name(call)
        if cn not in ("max", "min", "sum", "sorted", "len") or len(call.args) != 1 or call.keywords or not isinstance(call.args[0], ast.Name):
            continue
        if cn == "len":
            continue  # O(1) anyway
        name = call.args[0].id
        loop = _outermost_invariant_loop(call, name)
        if loop is None:
            continue
        # ensure call isn't in the loop header
        if any(call is n or call in list(ast.walk(loop.iter if isinstance(loop, ast.For) else loop.test)) for n in []):
            continue
        hdr = loop.iter if isinstance(loop, ast.For) else loop.test
        if any(n is call for n in ast.walk(hdr)):
            continue
        key = (cn, name, id(loop))
        if key in done:
            continue
        done.add(key)
        fn = _enclosing_function(call)
        lst, idx = _parent_stmt_list(loop)
        if lst is None:
            continue
        used = _all_names(tree)
        hname = _fresh(f"{name}_{cn}", used)
        changes.append(("hoist", fn.name if fn else None, (cn, name, loop, lst, idx, hname), Change(
            f"Hoist loop-invariant `{cn}({name})` out of the loop",
            f"`{name}` is not modified inside the loop, yet `{cn}({name})` (an O(n) scan) is recomputed every iteration. Computing it once removes a factor of n.",
            fn.name if fn else "<module>", ast.unparse(call), hname)))
    return changes


def apply_hoist(tree, payload):
    cn, name, loop, lst, idx, hname = payload
    class R(ast.NodeTransformer):
        def visit_Call(self, node):
            self.generic_visit(node)
            if call_name(node) == cn and len(node.args) == 1 and is_name(node.args[0], name) and not node.keywords:
                return ast.Name(id=hname, ctx=ast.Load())
            return node
    for s in loop.body:
        R().visit(s)
    if cn in ("max", "min"):
        lst.insert(idx, ast.parse(f"{hname} = {cn}({name}) if {name} else None").body[0])
    else:
        lst.insert(idx, ast.parse(f"{hname} = {cn}({name})").body[0])


# ---- T8b: palindrome idiom collapse -------------------------------------------
def t_palindrome_idiom(tree):
    """Recognize manual palindrome checks and collapse to sequence == sequence[::-1]."""
    changes = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        stmts = fn.body
        if not stmts:
            continue
        last = stmts[-1]
        seq_target = None
        redundant_vars = set()
        # Pattern 1: `return original == reversed_str` where reversed_str is built with reversed(...)
        if isinstance(last, ast.Return) and isinstance(last.value, ast.Compare) and len(last.value.ops) == 1 and isinstance(last.value.ops[0], ast.Eq):
            L = ast.unparse(last.value.left)
            R = ast.unparse(last.value.comparators[0])
            for s in stmts:
                if isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name):
                    var = s.targets[0].id
                    if var in (L, R):
                        src = ast.unparse(s.value)
                        import re
                        m = re.search(r"reversed\((\w+)\)", src)
                        if m:
                            seq_target = m.group(1)
                            redundant_vars.add(L)
                            redundant_vars.add(R)
                            break
        # Pattern 2: two-pointer while loop or half-range for loop
        if seq_target is None:
            for s in stmts:
                if isinstance(s, ast.While) and "<" in ast.unparse(s.test):
                    for b in s.body:
                        if isinstance(b, ast.If) and len(b.body) == 1 and isinstance(b.body[0], ast.Return) and isinstance(b.body[0].value, ast.Constant) and b.body[0].value.value is False:
                            cmp = b.test
                            if isinstance(cmp, ast.Compare) and len(cmp.ops) == 1 and isinstance(cmp.ops[0], ast.NotEq):
                                if isinstance(cmp.left, ast.Subscript) and isinstance(cmp.left.value, ast.Name):
                                    seq_target = cmp.left.value.id
                                    break
                elif isinstance(s, ast.For) and isinstance(s.target, ast.Name):
                    it_src = ast.unparse(s.iter)
                    if ("len(" in it_src) and ("// 2" in it_src or "/ 2" in it_src or ">> 1" in it_src):
                        if len(s.body) == 1 and isinstance(s.body[0], ast.If):
                            iff = s.body[0]
                            if len(iff.body) == 1 and isinstance(iff.body[0], ast.Return) and isinstance(iff.body[0].value, ast.Constant) and iff.body[0].value.value is False:
                                cmp = iff.test
                                if isinstance(cmp, ast.Compare) and len(cmp.ops) == 1 and isinstance(cmp.ops[0], ast.NotEq):
                                    if isinstance(cmp.left, ast.Subscript) and isinstance(cmp.left.value, ast.Name):
                                        seq_target = cmp.left.value.id
                                        break
        if seq_target is not None:
            # Build cleaned body: keep preparation steps (like chars = [c for c in s.lower() if ...])
            keep = []
            for s in stmts[:-1]:
                # Discard redundant variables like original and reversed_str
                if isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name) and s.targets[0].id in redundant_vars:
                    continue
                # Discard manual loops if seq_target is checked
                if isinstance(s, (ast.For, ast.While)):
                    continue
                # Discard length guards on redundant variables
                if isinstance(s, ast.If) and any(rv in node_names(s) for rv in redundant_vars):
                    continue
                keep.append(s)
            keep.append(ast.parse(f"return {seq_target} == {seq_target}[::-1]").body[0])
            before_src = _stmts_src(stmts)
            after_src = _stmts_src(keep)
            if before_src != after_src:
                changes.append(("fn_body", fn.name, (fn.name, keep), Change(
                    "Idiomatic palindrome check: s == s[::-1]",
                    f"Redundant string copies, length checks, and character comparison loops collapsed into idiomatic `{seq_target} == {seq_target}[::-1]`: O(n) time, single pass in C.",
                    fn.name, before_src, after_src)))
    return changes


# ---- T8c: manual sequence equality loop → native equality ---------------------
def _match_neq_subscripts(cmp, ivar):
    if not (isinstance(cmp, ast.Compare) and len(cmp.ops) == 1 and isinstance(cmp.ops[0], ast.NotEq)):
        return None
    L, R = cmp.left, cmp.comparators[0]
    if (isinstance(L, ast.Subscript) and isinstance(R, ast.Subscript)
            and isinstance(L.value, ast.Name) and isinstance(R.value, ast.Name)
            and is_name(L.slice, ivar) and is_name(R.slice, ivar)):
        return L.value.id, R.value.id
    return None


def t_manual_seq_eq(tree):
    """Recognise manual element-by-element equality checks:
      1) `for i in range(len(A)): if A[i] != B[i]: return False` + `return True` -> `return A == B`
      2) `flag = True` + `for i in range(len(A)): if A[i] != B[i]: flag = False` -> `flag = A == B`
      3) mismatch-count (`count = sum([1 for i in range(len(A)) if A[i] != B[i]])` + `if count > 0: ...`) -> `if A != B: ...`"""
    changes = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        alias = len_aliases(fn)
        der = derivations(fn)
        counts = _scope_assign_counts(fn)
        for node in ast.walk(fn):
            for _, stmts in iter_stmt_lists(node):
                for i in range(len(stmts) - 1):
                    s1, s2 = stmts[i], stmts[i + 1]
                    if _enclosing_function(s1) is not fn:
                        continue
                    # Form 1: early-return loop + `return True`
                    if (isinstance(s2, ast.Return) and isinstance(s2.value, ast.Constant) and s2.value.value is True
                            and isinstance(s1, ast.For) and isinstance(s1.target, ast.Name) and not s1.orelse
                            and len(s1.body) == 1 and isinstance(s1.body[0], ast.If) and not s1.body[0].orelse):
                        iff = s1.body[0]
                        if (len(iff.body) == 1 and isinstance(iff.body[0], ast.Return)
                                and isinstance(iff.body[0].value, ast.Constant) and iff.body[0].value.value is False):
                            pair = _match_neq_subscripts(iff.test, s1.target.id)
                            if pair:
                                A, B = pair
                                new_node = ast.parse(f"return {A} == {B}").body[0]
                                changes.append(("replace_pair", fn.name, (stmts, i, new_node), Change(
                                    f"Sequence equality loop → `{A} == {B}`",
                                    f"Bytecode index-by-index comparison loop replaced by Python's built-in `{A} == {B}`, which compares buffers in C.",
                                    fn.name, _stmts_src([s1, s2]), ast.unparse(new_node))))
                                break
                    # Form 2: `flag = True` + `for i in range(len(A)): if A[i] != B[i]: flag = False`
                    if (isinstance(s1, ast.Assign) and len(s1.targets) == 1 and isinstance(s1.targets[0], ast.Name)
                            and isinstance(s1.value, ast.Constant) and s1.value.value is True
                            and isinstance(s2, ast.For) and isinstance(s2.target, ast.Name) and not s2.orelse
                            and len(s2.body) == 1 and isinstance(s2.body[0], ast.If) and not s2.body[0].orelse):
                        flag = s1.targets[0].id
                        iff = s2.body[0]
                        if (len(iff.body) == 1 and isinstance(iff.body[0], ast.Assign) and len(iff.body[0].targets) == 1
                                and is_name(iff.body[0].targets[0], flag) and isinstance(iff.body[0].value, ast.Constant)
                                and iff.body[0].value.value is False):
                            pair = _match_neq_subscripts(iff.test, s2.target.id)
                            rng_t = _is_plain_range_len(s2.iter, alias)
                            if pair and rng_t in pair and same_length(pair[0], pair[1], der):
                                A, B = pair
                                new_node = ast.parse(f"{flag} = {A} == {B}").body[0]
                                changes.append(("replace_pair", fn.name, (stmts, i, new_node), Change(
                                    f"Flag equality loop → `{flag} = {A} == {B}`",
                                    f"`{A}` and `{B}` have provably equal length; scanning every index to clear `{flag}` is `{flag} = {A} == {B}`.",
                                    fn.name, _stmts_src([s1, s2]), ast.unparse(new_node))))
                                break
                    # Form 3: `count = sum([1 for i in range(len(A)) if A[i] != B[i]])` + `if count > 0: body`
                    if (isinstance(s1, ast.Assign) and len(s1.targets) == 1 and isinstance(s1.targets[0], ast.Name)
                            and isinstance(s2, ast.If) and not s2.orelse and isinstance(s2.test, ast.Compare)
                            and len(s2.test.ops) == 1 and isinstance(s2.test.ops[0], (ast.Gt, ast.NotEq))
                            and is_name(s2.test.left, s1.targets[0].id) and is_const_int(s2.test.comparators[0]) and s2.test.comparators[0].value == 0):
                        cname = s1.targets[0].id
                        if counts.get(cname, 0) == 1 and _load_count(fn, cname) == 1:
                            v = s1.value
                            if isinstance(v, ast.Call) and is_name(v.func, "sum") and len(v.args) == 1 and isinstance(v.args[0], (ast.ListComp, ast.GeneratorExp)):
                                lc = v.args[0]
                                if (is_const_int(lc.elt) and lc.elt.value == 1 and len(lc.generators) == 1
                                        and len(lc.generators[0].ifs) == 1 and isinstance(lc.generators[0].target, ast.Name)):
                                    g = lc.generators[0]
                                    pair = _match_neq_subscripts(g.ifs[0], g.target.id)
                                    rng_t = _is_plain_range_len(g.iter, alias)
                                    if pair and rng_t in pair and same_length(pair[0], pair[1], der):
                                        A, B = pair
                                        new_if = ast.If(test=ast.parse(f"{A} != {B}", mode="eval").body, body=copy.deepcopy(s2.body), orelse=[])
                                        new_if = ast.fix_missing_locations(new_if)
                                        changes.append(("replace_pair", fn.name, (stmts, i, new_if), Change(
                                            f"Mismatch count > 0 → `{A} != {B}`",
                                            f"Counting index mismatches just to check `> 0` is `{A} != {B}` (equal lengths proven).",
                                            fn.name, _stmts_src([s1, s2]), ast.unparse(new_if))))
                                        break
    return changes


# ---- T8d: dead length comparison elimination ----------------------------------
def t_dead_len_check(tree):
    """Eliminate if len(A) != len(B): return False where A and B are provably equal length."""
    changes = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        stmts = fn.body
        seq_sources = {}
        for s in stmts:
            if isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name):
                var = s.targets[0].id
                src = ast.unparse(s.value)
                import re
                m_rev = re.search(r"reversed\((\w+)\)", src)
                if m_rev:
                    seq_sources[var] = m_rev.group(1)
                else:
                    m_join = re.search(r"\.join\((\w+)\)", src)
                    if m_join:
                        seq_sources[var] = m_join.group(1)
        for i, s in enumerate(stmts):
            if isinstance(s, ast.If) and isinstance(s.test, ast.Compare) and len(s.body) == 1 and isinstance(s.body[0], ast.Return):
                t = s.test
                if len(t.ops) == 1 and isinstance(t.ops[0], ast.NotEq):
                    L, R = t.left, t.comparators[0]
                    if isinstance(L, ast.Call) and getattr(L.func, "id", None) == "len" and isinstance(R, ast.Call) and getattr(R.func, "id", None) == "len":
                        a = ast.unparse(L.args[0])
                        b = ast.unparse(R.args[0])
                        src_a = seq_sources.get(a, a)
                        src_b = seq_sources.get(b, b)
                        if src_a == src_b:
                            pass_node = ast.Pass()
                            changes.append(("replace_stmt", fn.name, (stmts, i, []), Change(
                                f"Eliminate dead length guard: `len({a}) != len({b})`",
                                f"`{a}` and `{b}` are both constructed from `{src_a}`, so their lengths are identically equal. The guard is unreachable dead code.",
                                fn.name, ast.unparse(s), "# Dead guard removed")))
    return changes


def _strip_left_add(node, acc_name):
    """If `node` is `acc + x` or `(acc + x) + y ...`, return the RHS AST `x` or `x + y ...`."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        if is_name(node.left, acc_name) and acc_name not in node_names(node.right):
            return node.right
        if is_name(node.right, acc_name) and acc_name not in node_names(node.left):
            return node.left
        sub = _strip_left_add(node.left, acc_name)
        if sub is not None and acc_name not in node_names(node.right):
            return ast.BinOp(left=sub, op=ast.Add(), right=node.right)
    return None


def _as_acc_update(stmt, expect_acc=None):
    """Normalize `acc += rhs`, `acc *= rhs`, `acc = acc + rhs`, or `acc = acc * rhs` into (acc, op, rhs)."""
    if isinstance(stmt, ast.AugAssign) and isinstance(stmt.target, ast.Name):
        acc = stmt.target.id
        if expect_acc is not None and acc != expect_acc:
            return None, None, None
        return acc, stmt.op, stmt.value
    if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
        acc = stmt.targets[0].id
        if expect_acc is not None and acc != expect_acc:
            return None, None, None
        rhs_add = _strip_left_add(stmt.value, acc)
        if rhs_add is not None:
            return acc, ast.Add(), rhs_add
        if isinstance(stmt.value, ast.BinOp) and isinstance(stmt.value.op, ast.Mult):
            if is_name(stmt.value.left, acc) and acc not in node_names(stmt.value.right):
                return acc, ast.Mult(), stmt.value.right
            if is_name(stmt.value.right, acc) and acc not in node_names(stmt.value.left):
                return acc, ast.Mult(), stmt.value.left
    return None, None, None


def _strip_str_append(node, acc_name):
    """Strictly left-anchored `acc + x` or `(acc + x) + y` (preserving string order)."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        if is_name(node.left, acc_name) and acc_name not in node_names(node.right):
            return node.right
        sub = _strip_str_append(node.left, acc_name)
        if sub is not None and acc_name not in node_names(node.right):
            return ast.BinOp(left=sub, op=ast.Add(), right=node.right)
    return None


def _strip_str_prepend(node, acc_name):
    """Strictly right-anchored `x + acc` where `acc` is not in `x` (prepend / reverse string build)."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        if is_name(node.right, acc_name) and acc_name not in node_names(node.left):
            return node.left
    return None


# ---- T8e: direct join & prepend-reverse for loop string concatenation -----------
def t_direct_join(tree):
    """1) var = ''; for c in chars: var = var + c  =>  var = ''.join(chars)
       2) var = ''; for c in s: var = c + var      =>  var = s[::-1] if type(s) is str else ''.join(reversed(list(s)))"""
    changes = []
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        for _, stmts in _iter_owned_stmt_lists(scope):
            i = 0
            while i < len(stmts) - 1:
                s1, s2 = stmts[i], stmts[i + 1]
                if in_generated_fallback(s1):
                    i += 1
                    continue
                if (isinstance(s1, ast.Assign) and len(s1.targets) == 1 and isinstance(s1.targets[0], ast.Name)
                        and isinstance(s1.value, ast.Constant) and s1.value.value == ""
                        and isinstance(s2, ast.For) and isinstance(s2.target, ast.Name) and not s2.orelse):
                    var = s1.targets[0].id
                    loop_var = s2.target.id
                    after_names = _live_after_in_scope(scope, stmts, i + 2)
                    if var not in node_names(s2.iter) and loop_var != var and loop_var not in after_names:
                        cond = None
                        act = None
                        if len(s2.body) == 1 and isinstance(s2.body[0], ast.If) and not s2.body[0].orelse and len(s2.body[0].body) == 1:
                            if var not in node_names(s2.body[0].test):
                                cond = ast.unparse(s2.body[0].test)
                                act = s2.body[0].body[0]
                        elif len(s2.body) == 1:
                            act = s2.body[0]

                        append_rhs = None
                        prepend_rhs = None
                        if isinstance(act, ast.AugAssign) and isinstance(act.target, ast.Name) and act.target.id == var and isinstance(act.op, ast.Add):
                            if var not in node_names(act.value):
                                append_rhs = act.value
                        elif isinstance(act, ast.Assign) and len(act.targets) == 1 and isinstance(act.targets[0], ast.Name) and act.targets[0].id == var:
                            append_rhs = _strip_str_append(act.value, var)
                            if append_rhs is None:
                                prepend_rhs = _strip_str_prepend(act.value, var)

                        it_src = ast.unparse(s2.iter)
                        if append_rhs is not None:
                            rhs_src = ast.unparse(append_rhs)
                            if rhs_src == loop_var and cond is None:
                                new_code = f"{var} = ''.join({it_src})"
                            else:
                                filt = f" if {cond}" if cond else ""
                                new_code = f"{var} = ''.join({rhs_src} for {loop_var} in {it_src}{filt})"
                            new_node = ast.parse(new_code).body[0]
                            changes.append(("replace_pair", fn.name if fn else None, (stmts, i, new_node), Change(
                                f"Build string `{var}` with `''.join(...)` instead of loop concatenation",
                                f"String concatenation in a loop reallocates and copies the string on each iteration (O(n²) total). `''.join(...)` pre-allocates a single contiguous buffer in C (O(n)).",
                                fn.name if fn else "<module>", _stmts_src([s1, s2]), new_code)))
                            break
                        elif prepend_rhs is not None:
                            rhs_src = ast.unparse(prepend_rhs)
                            if rhs_src == loop_var and cond is None and isinstance(s2.iter, ast.Name):
                                new_code = f"{var} = {it_src}[::-1] if type({it_src}) is str else ''.join(reversed(list({it_src})))"
                                title = f"Reverse-prepend loop → `{it_src}[::-1]` / `''.join(reversed(...))`"
                            else:
                                filt = f" if {cond}" if cond else ""
                                new_code = f"{var} = ''.join(reversed([{rhs_src} for {loop_var} in {it_src}{filt}]))"
                                title = f"Reverse-prepend string loop → `''.join(reversed(...))`"
                            new_node = ast.parse(new_code).body[0]
                            changes.append(("replace_pair", fn.name if fn else None, (stmts, i, new_node), Change(
                                title,
                                f"Prepending `{var} = ... + {var}` in a loop copies the entire growing string on every character (O(n²)). C-level slice reversal / `''.join(reversed(...))` runs in O(n).",
                                fn.name if fn else "<module>", _stmts_src([s1, s2]), new_code)))
                            break
                i += 1
    return changes


# ---- T8f: ICPC Fast I/O --------------------------------------------------------
def t_fast_io(tree):
    """input() -> sys.stdin.readline for competitive programming speed."""
    changes = []
    has_input = False
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and is_name(n.func, "input"):
            has_input = True
            break
    if has_input:
        # Check if sys.stdin.readline is already assigned
        already = any(isinstance(s, ast.Assign) and any(is_name(t, "input") for t in s.targets) for s in tree.body)
        if not already:
            node = ast.parse("import sys\ninput = sys.stdin.readline").body
            changes.append(("insert_top", None, (tree, node), Change(
                "Consider sys.stdin.readline for bulk input (advice only, not measured)",
                "sys.stdin.readline avoids one layer of interpreter overhead per line versus input(). This tool does not measure I/O; the rewrite is never applied automatically because it changes semantics.",
                "<module>", "input()", "import sys; input = sys.stdin.readline", kind="advice")))
    return changes



# ---- T9: string building with += in loop → join ---------------------------------
def t_string_join(tree):
    changes = []
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        for _, stmts in _iter_owned_stmt_lists(scope):
            for k, s in enumerate(stmts):
                if in_generated_fallback(s):
                    continue
                if not (isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name) and isinstance(s.value, ast.Constant) and s.value.value == ""):
                    continue
                name = s.targets[0].id
                # find the next statement (loop) that mentions name via string concatenation
                nxt = None
                for k2 in range(k + 1, len(stmts)):
                    cand = stmts[k2]
                    if isinstance(cand, (ast.For, ast.While)):
                        nxt = cand
                        break
                    if name in node_names(cand):
                        break
                if nxt is None:
                    continue
                # collect string-concat augs in the loop (with their conditioning if any)
                augs = []          # list of (aug_node, rhs_node, if_node|None)
                misuse = False
                for n in ast.walk(nxt):
                    if isinstance(n, ast.AugAssign) and is_name(n.target, name):
                        if not isinstance(n.op, ast.Add):
                            misuse = True
                        else:
                            p = getattr(n, "_parent", None)
                            augs.append((n, n.value, p if isinstance(p, ast.If) else None))
                    elif isinstance(n, ast.Assign) and len(n.targets) == 1 and is_name(n.targets[0], name) and isinstance(n.value, ast.BinOp) and isinstance(n.value.op, ast.Add) and is_name(n.value.left, name):
                        p = getattr(n, "_parent", None)
                        augs.append((n, n.value.right, p if isinstance(p, ast.If) else None))
                    elif isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Load):
                        p = getattr(n, "_parent", None)
                        legit = (isinstance(p, ast.AugAssign) and p.target is n) or (isinstance(p, ast.BinOp) and (p.left is n or p.right is n))
                        if not legit:
                            misuse = True
                if misuse or not augs:
                    continue
                if not all(any(len(enclosing_loops(a)) >= 1 for a in (augs[0][0],)) for _ in [0]):
                    continue
                cond_if = augs[0][2]
                cond = cond_if.test if cond_if is not None else None
                consistent = True
                for _, _, ifnode in augs:
                    if (ifnode is None) != (cond_if is None):
                        consistent = False
                    elif ifnode is not None and ast.unparse(ifnode.test) != ast.unparse(cond_if.test):
                        consistent = False
                if not consistent:
                    continue
                if cond is None:
                    # unconditional rewrite (parts list + join)
                    fn = scope if isinstance(scope, ast.FunctionDef) else None
                    used = _all_names(tree)
                    parts = _fresh(f"{name}_parts", used)
                    plain_augs = [a for a, _, _ in augs]
                    changes.append(("strjoin", fn.name if fn else None, (stmts, k, name, parts, plain_augs, nxt), Change(
                        f"Build string `{name}` with a list and `''.join()`",
                        f"`{name} += ...` inside a loop copies the growing string each time (O(n²) in the worst case). Collecting parts in a list and joining once is O(n).",
                        fn.name if fn else "<module>", f"{name} = ''\n...\n{name} += ...", f"{parts} = []\n...\n{parts}.append(...)\n{name} = ''.join({parts})")))
                    continue
                # conditional rewrite: result = ''.join(transform(var) for var in iter if cond)
                if not isinstance(nxt, ast.For) or not isinstance(nxt.target, ast.Name):
                    continue
                if nxt.orelse or nxt.body != [cond_if]:
                    continue
                if name in node_names(cond):
                    continue
                rhs_nodes = [r for _, r, _ in augs]
                if any(name in node_names(r) for r in rhs_nodes):
                    continue
                if len(rhs_nodes) != 1:
                    continue
                if not (len(cond_if.body) == 1 and cond_if.body[0] in [a for a, _, _ in augs]):
                    continue
                loop_var = nxt.target.id
                iter_src = ast.unparse(nxt.iter)
                rhs_src = ast.unparse(rhs_nodes[0])
                if loop_var in node_names(cond) and False:
                    pass
                new_src = f"{name} = ''.join({rhs_src} for {loop_var} in {iter_src} if {ast.unparse(cond)})"
                new_stmt = ast.parse(new_src).body[0]
                changes.append(("replace_pair", scope.name if isinstance(scope, ast.FunctionDef) else None, (stmts, k, new_stmt), Change(
                    f"Build string `{name}` with `''.join()` (conditional)",
                    f"`{name} += ...` inside a conditional inside a loop copies the growing string on every iteration. Collecting the transformed parts in one generator and joining once is O(n).",
                    scope.name if isinstance(scope, ast.FunctionDef) else "<module>", f"{name} = ''\n{ast.unparse(nxt)}", new_src)))
    return changes


def apply_strjoin(tree, payload):
    stmts, k, k2, name, parts, augs, loop = payload
    stmts[k] = ast.parse(f"{parts} = []").body[0]
    for a in augs:
        plist, pidx = _parent_stmt_list(a)
        plist[pidx] = ast.parse(f"{parts}.append(str({ast.unparse(a.value)}))").body[0] if not _is_str_expr(a.value) else ast.parse(f"{parts}.append({ast.unparse(a.value)})").body[0]
    # insert join right after loop
    for i, s in enumerate(stmts):
        if s is loop:
            stmts.insert(i + 1, ast.parse(f"{name} = ''.join({parts})").body[0])
            break


def _is_str_expr(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return True
    if isinstance(node, ast.JoinedStr):
        return True
    if isinstance(node, ast.Call) and call_name(node) in ("str", "chr", ".upper", ".lower", ".join", ".strip", "repr", ".format"):
        return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) and (_is_str_expr(node.left) or _is_str_expr(node.right)):
        return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod) and _is_str_expr(node.left):
        return True
    return False


# ---- T10: list used as queue → deque -------------------------------------------
def t_deque(tree):
    changes = []
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        body_stmts = scope.body
        for k, s in enumerate(body_stmts):
            if not (isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name)):
                continue
            if not (isinstance(s.value, ast.List) or (isinstance(s.value, ast.Call) and call_name(s.value) == "list")):
                continue
            name = s.targets[0].id
            front_ops = 0
            ok = True
            for n in ast.walk(scope):
                if isinstance(n, ast.FunctionDef) and n is not scope:
                    continue
                if isinstance(n, ast.Name) and n.id == name:
                    parent = getattr(n, "_parent", None)
                    if parent is s:
                        continue
                    if isinstance(parent, ast.Attribute) and isinstance(getattr(parent, "_parent", None), ast.Call) and parent._parent.func is parent:
                        call = parent._parent
                        attr = parent.attr
                        if attr == "pop" and call.args and is_const_int(call.args[0]) and call.args[0].value == 0:
                            front_ops += 1
                        elif attr == "insert" and len(call.args) == 2 and is_const_int(call.args[0]) and call.args[0].value == 0:
                            front_ops += 1
                        elif attr in ("append", "extend", "popleft", "appendleft", "clear"):
                            pass
                        elif attr == "pop" and not call.args:
                            pass
                        else:
                            ok = False
                    elif isinstance(parent, ast.Call) and is_name(parent.func, "len"):
                        pass
                    elif isinstance(parent, (ast.While, ast.If)) and parent.test is n:
                        pass
                    elif isinstance(parent, ast.UnaryOp) and isinstance(parent.op, ast.Not):
                        pass
                    elif isinstance(parent, ast.For) and parent.iter is n:
                        pass
                    elif isinstance(parent, ast.Subscript) and isinstance(parent.slice, ast.Constant) and parent.slice.value in (0, -1):
                        pass
                    elif isinstance(parent, ast.BoolOp):
                        pass
                    else:
                        ok = False
            if not ok or front_ops == 0:
                continue
            # the front op must be in a loop to matter
            fn = scope if isinstance(scope, ast.FunctionDef) else None
            changes.append(("deque", fn.name if fn else None, (scope, s, name), Change(
                f"Use `collections.deque` for queue `{name}`",
                f"`{name}.pop(0)` / `{name}.insert(0, …)` shift every element (O(n) each). `deque.popleft()` / `appendleft()` are O(1), removing a factor of n from the loop.",
                fn.name if fn else "<module>", f"{name}.pop(0)", f"{name}.popleft()")))
    return changes


def apply_deque(tree, payload):
    scope, s, name = payload
    if isinstance(s.value, ast.List):
        s.value = ast.Call(func=ast.Name(id="deque", ctx=ast.Load()), args=[s.value] if s.value.elts else [], keywords=[])
    else:
        s.value = ast.Call(func=ast.Name(id="deque", ctx=ast.Load()), args=s.value.args, keywords=[])
    for n in ast.walk(scope):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and is_name(n.func.value, name):
            if n.func.attr == "pop" and n.args and is_const_int(n.args[0]) and n.args[0].value == 0:
                n.func.attr = "popleft"
                n.args = []
            elif n.func.attr == "insert" and len(n.args) == 2 and is_const_int(n.args[0]) and n.args[0].value == 0:
                n.func.attr = "appendleft"
                n.args = [n.args[1]]
    _ensure_import(tree, "collections", "deque")


# ---- T11: closed-form arithmetic, digit, and bit-manipulation loops ------------
def _is_div10_update(stmt, n_name):
    if isinstance(stmt, ast.AugAssign) and is_name(stmt.target, n_name) and isinstance(stmt.op, ast.FloorDiv):
        return _is_exact_int_const(stmt.value, 10)
    if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and is_name(stmt.targets[0], n_name):
        v = stmt.value
        if isinstance(v, ast.Call) and is_name(v.func, "int") and len(v.args) == 1 and not v.keywords:
            v = v.args[0]
        if isinstance(v, ast.BinOp) and isinstance(v.op, ast.FloorDiv) and is_name(v.left, n_name) and _is_exact_int_const(v.right, 10):
            return True
    return False


def _is_mod10_of(expr, n_name):
    return (
        isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Mod)
        and is_name(expr.left, n_name) and _is_exact_int_const(expr.right, 10)
    )


def _while_pos_or_nonzero(test_node):
    """If `test_node` is `n > 0`, `n >= 1`, `n != 0`, or `n`, return `(n_name, mode)` where mode in ('pos', 'nz')."""
    if isinstance(test_node, ast.Name):
        return test_node.id, "nz"
    if isinstance(test_node, ast.Compare) and len(test_node.ops) == 1 and len(test_node.comparators) == 1:
        L, op, R = test_node.left, test_node.ops[0], test_node.comparators[0]
        if isinstance(L, ast.Name) and _is_exact_int_const(R, 0):
            if isinstance(op, ast.Gt):
                return L.id, "pos"
            if isinstance(op, ast.NotEq):
                return L.id, "nz"
        if isinstance(L, ast.Name) and _is_exact_int_const(R, 1) and isinstance(op, ast.GtE):
            return L.id, "pos"
    return None, None


def t_closed_form(tree):
    changes = []
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        for _, stmts in _iter_owned_stmt_lists(scope):
            # A) Init + While / For digit, bit, power-of-2, and modular-pow closed forms
            for k in range(len(stmts) - 1):
                init, lp = stmts[k], stmts[k + 1]
                if in_generated_fallback(init):
                    continue
                if not (isinstance(init, ast.Assign) and len(init.targets) == 1 and isinstance(init.targets[0], ast.Name)):
                    continue
                acc = init.targets[0].id
                after_names = _live_after_in_scope(scope, stmts, k + 2)

                # A1) `while` digit sum (`b2`), digit reverse (`MBPP/56`), popcount (`MBPP/224`), next power of 2 (`MBPP/167`)
                if isinstance(lp, ast.While) and not lp.orelse:
                    n_var, wmode = _while_pos_or_nonzero(lp.test)
                    if n_var is not None and n_var != acc and is_const_int(init.value):
                        init_v = init.value.value
                        wb = lp.body
                        used = _all_names(tree)
                        bv = _fresh("_b", used); used.add(bv)
                        n_live = n_var in after_names
                        n_zero_line = f"\n    {n_var} = 0" if n_live else ""

                        # Digit sum: `s += n % 10; n //= 10` OR `d = n % 10; s += d; n //= 10`
                        d_alias = None
                        is_dsum = False
                        if len(wb) == 2 and _is_div10_update(wb[1], n_var):
                            a_c, op_c, rhs_c = _as_acc_update(wb[0], expect_acc=acc)
                            if a_c == acc and isinstance(op_c, ast.Add) and _is_mod10_of(rhs_c, n_var):
                                is_dsum = True
                        elif (len(wb) == 3 and isinstance(wb[0], ast.Assign) and len(wb[0].targets) == 1
                              and isinstance(wb[0].targets[0], ast.Name) and _is_mod10_of(wb[0].value, n_var)
                              and _is_div10_update(wb[2], n_var)):
                            d_alias = wb[0].targets[0].id
                            a_c, op_c, rhs_c = _as_acc_update(wb[1], expect_acc=acc)
                            if d_alias not in after_names and a_c == acc and isinstance(op_c, ast.Add) and is_name(rhs_c, d_alias):
                                is_dsum = True
                        if is_dsum:
                            base_s = f"{init_v} + " if init_v != 0 else ""
                            guard_n = (f"type({n_var}) is int and {n_var}.bit_length() <= 14000"
                                       if wmode == "pos"
                                       else f"type({n_var}) is int and {n_var} >= 0 and {n_var}.bit_length() <= 14000")
                            fast_dsum = (
                                f"if {n_var} > 0:\n"
                                f"    {bv} = str({n_var}).encode()\n"
                                f"    {acc} = {base_s}sum({bv}) - 48 * len({bv}){n_zero_line}\n"
                                f"else:\n"
                                f"    {acc} = {init_v}"
                            )
                            wrapped = [ast.fix_missing_locations(ast.If(
                                test=ast.parse(guard_n, mode="eval").body,
                                body=ast.parse(fast_dsum).body,
                                orelse=[copy.deepcopy(init), copy.deepcopy(lp)],
                            ))]
                            changes.append(("replace_region", fn.name if fn else None, (stmts, k, 2, wrapped, []), Change(
                                "Base-10 digit-extraction loop → C-level ASCII digit sum",
                                f"Repeated `% 10` and `//= 10` execute Python bytecode and multi-limb division per digit. Converting `{n_var}` once in C and summing its ASCII bytes (`sum(b) - 48 * len(b)`) runs inside CPython's C buffer loop.",
                                fn.name if fn else "<module>", _stmts_src([init, lp]), _stmts_src(wrapped))))
                            continue

                        # Digit reversal (`rev = 0; while n > 0: [d = n % 10;] rev = rev * 10 + d; n //= 10`)
                        is_drev = False
                        if init_v == 0:
                            rev_stmt = None
                            rem_ok = None
                            if len(wb) == 2 and _is_div10_update(wb[1], n_var):
                                rev_stmt = wb[0]
                                rem_ok = lambda e: _is_mod10_of(e, n_var)
                            elif (len(wb) == 3 and isinstance(wb[0], ast.Assign) and len(wb[0].targets) == 1
                                  and isinstance(wb[0].targets[0], ast.Name) and _is_mod10_of(wb[0].value, n_var)
                                  and _is_div10_update(wb[2], n_var)):
                                d_nm = wb[0].targets[0].id
                                if d_nm not in after_names:
                                    rev_stmt = wb[1]
                                    rem_ok = lambda e, _d=d_nm: is_name(e, _d)
                            if (rev_stmt is not None and isinstance(rev_stmt, ast.Assign)
                                    and len(rev_stmt.targets) == 1 and is_name(rev_stmt.targets[0], acc)
                                    and isinstance(rev_stmt.value, ast.BinOp) and isinstance(rev_stmt.value.op, ast.Add)):
                                for mul_side, rem_side in ((rev_stmt.value.left, rev_stmt.value.right), (rev_stmt.value.right, rev_stmt.value.left)):
                                    if (rem_ok(rem_side) and isinstance(mul_side, ast.BinOp) and isinstance(mul_side.op, ast.Mult)
                                            and ((is_name(mul_side.left, acc) and _is_exact_int_const(mul_side.right, 10))
                                                 or (is_name(mul_side.right, acc) and _is_exact_int_const(mul_side.left, 10)))):
                                        is_drev = True
                        if is_drev:
                            guard_n = (f"type({n_var}) is int and {n_var}.bit_length() <= 14000"
                                       if wmode == "pos"
                                       else f"type({n_var}) is int and {n_var} >= 0 and {n_var}.bit_length() <= 14000")
                            fast_drev = (
                                f"if {n_var} > 0:\n"
                                f"    {acc} = int(str({n_var})[::-1]){n_zero_line}\n"
                                f"else:\n"
                                f"    {acc} = 0"
                            )
                            wrapped = [ast.fix_missing_locations(ast.If(
                                test=ast.parse(guard_n, mode="eval").body,
                                body=ast.parse(fast_drev).body,
                                orelse=[copy.deepcopy(init), copy.deepcopy(lp)],
                            ))]
                            changes.append(("replace_region", fn.name if fn else None, (stmts, k, 2, wrapped, []), Change(
                                "Base-10 digit-reversal loop → C-level string slice reversal",
                                f"`int(str({n_var})[::-1])` performs base conversion and buffer reversal entirely in C instead of per-digit Python arithmetic.",
                                fn.name if fn else "<module>", _stmts_src([init, lp]), _stmts_src(wrapped))))
                            continue

                        # Popcount / set-bits (`cnt = 0; while n: cnt += n & 1; n >>= 1` OR `n &= n - 1; cnt += 1`)
                        is_popcnt = False
                        if len(wb) == 2:
                            # Form 1: `cnt += n & 1; n >>= 1`
                            a_c, op_c, rhs_c = _as_acc_update(wb[0], expect_acc=acc)
                            shr_ok = (
                                (isinstance(wb[1], ast.AugAssign) and is_name(wb[1].target, n_var) and isinstance(wb[1].op, ast.RShift) and _is_exact_int_const(wb[1].value, 1))
                                or (isinstance(wb[1], ast.Assign) and len(wb[1].targets) == 1 and is_name(wb[1].targets[0], n_var)
                                    and isinstance(wb[1].value, ast.BinOp) and isinstance(wb[1].value.op, ast.RShift)
                                    and is_name(wb[1].value.left, n_var) and _is_exact_int_const(wb[1].value.right, 1))
                            )
                            if (shr_ok and a_c == acc and isinstance(op_c, ast.Add)
                                    and isinstance(rhs_c, ast.BinOp) and isinstance(rhs_c.op, ast.BitAnd)
                                    and ((is_name(rhs_c.left, n_var) and _is_exact_int_const(rhs_c.right, 1))
                                         or (is_name(rhs_c.right, n_var) and _is_exact_int_const(rhs_c.left, 1)))):
                                is_popcnt = True
                            # Form 2 (Brian Kernighan): `n &= n - 1; cnt += 1` (either order)
                            for st_and, st_inc in ((wb[0], wb[1]), (wb[1], wb[0])):
                                a_i, op_i, rhs_i = _as_acc_update(st_inc, expect_acc=acc)
                                if not (a_i == acc and isinstance(op_i, ast.Add) and _is_exact_int_const(rhs_i, 1)):
                                    continue
                                if (isinstance(st_and, ast.AugAssign) and is_name(st_and.target, n_var) and isinstance(st_and.op, ast.BitAnd)
                                        and isinstance(st_and.value, ast.BinOp) and isinstance(st_and.value.op, ast.Sub)
                                        and is_name(st_and.value.left, n_var) and _is_exact_int_const(st_and.value.right, 1)):
                                    is_popcnt = True
                                elif (isinstance(st_and, ast.Assign) and len(st_and.targets) == 1 and is_name(st_and.targets[0], n_var)
                                      and isinstance(st_and.value, ast.BinOp) and isinstance(st_and.value.op, ast.BitAnd)
                                      and is_name(st_and.value.left, n_var) and isinstance(st_and.value.right, ast.BinOp)
                                      and isinstance(st_and.value.right.op, ast.Sub) and is_name(st_and.value.right.left, n_var)
                                      and _is_exact_int_const(st_and.value.right.right, 1)):
                                    is_popcnt = True
                        if is_popcnt:
                            base_s = f"{init_v} + " if init_v != 0 else ""
                            guard_p = f"type({n_var}) is int" if wmode == "pos" else f"type({n_var}) is int and {n_var} >= 0"
                            fast_pop = (
                                f"if {n_var} > 0:\n"
                                f"    {acc} = {base_s}{n_var}.bit_count(){n_zero_line}\n"
                                f"else:\n"
                                f"    {acc} = {init_v}"
                            )
                            wrapped = [ast.fix_missing_locations(ast.If(
                                test=ast.parse(guard_p, mode="eval").body,
                                body=ast.parse(fast_pop).body,
                                orelse=[copy.deepcopy(init), copy.deepcopy(lp)],
                            ))]
                            changes.append(("replace_region", fn.name if fn else None, (stmts, k, 2, wrapped, []), Change(
                                "Bit-counting loop → `int.bit_count()` (`O(log n)` → hardware popcount)",
                                f"Python 3.10+ `int.bit_count()` counts set bits directly using native CPU popcount instructions in C.",
                                fn.name if fn else "<module>", _stmts_src([init, lp]), _stmts_src(wrapped))))
                            continue

                    # Next power of 2: `p = 1; while p < n: p <<= 1` (or `p *= 2`)
                    if (_is_exact_int_const(init.value, 1) and len(lp.body) == 1
                            and isinstance(lp.test, ast.Compare) and len(lp.test.ops) == 1
                            and isinstance(lp.test.ops[0], ast.Lt) and is_name(lp.test.left, acc)
                            and isinstance(lp.test.comparators[0], ast.Name) and lp.test.comparators[0].id != acc):
                        lim_nm = lp.test.comparators[0].id
                        st0 = lp.body[0]
                        is_dbl = (
                            (isinstance(st0, ast.AugAssign) and is_name(st0.target, acc) and isinstance(st0.op, ast.LShift) and _is_exact_int_const(st0.value, 1))
                            or (isinstance(st0, ast.AugAssign) and is_name(st0.target, acc) and isinstance(st0.op, ast.Mult) and _is_exact_int_const(st0.value, 2))
                            or (isinstance(st0, ast.Assign) and len(st0.targets) == 1 and is_name(st0.targets[0], acc)
                                and isinstance(st0.value, ast.BinOp)
                                and ((isinstance(st0.value.op, ast.LShift) and is_name(st0.value.left, acc) and _is_exact_int_const(st0.value.right, 1))
                                     or (isinstance(st0.value.op, ast.Mult) and ((is_name(st0.value.left, acc) and _is_exact_int_const(st0.value.right, 2))
                                                                                 or (is_name(st0.value.right, acc) and _is_exact_int_const(st0.value.left, 2))))))
                        )
                        if is_dbl:
                            wrapped = [ast.fix_missing_locations(ast.If(
                                test=ast.parse(f"type({lim_nm}) is int", mode="eval").body,
                                body=ast.parse(f"{acc} = 1 if {lim_nm} <= 1 else 1 << ({lim_nm} - 1).bit_length()").body,
                                orelse=[copy.deepcopy(init), copy.deepcopy(lp)],
                            ))]
                            changes.append(("replace_region", fn.name if fn else None, (stmts, k, 2, wrapped, []), Change(
                                "Power-of-2 doubling loop → `(n - 1).bit_length()` (`O(log n)` → `O(1)`)",
                                f"`1 << ({lim_nm} - 1).bit_length()` computes the smallest power of 2 ≥ `{lim_nm}` in O(1) via bit-length inspection.",
                                fn.name if fn else "<module>", _stmts_src([init, lp]), _stmts_src(wrapped))))
                            continue

                # A2) `for` closed forms with `init`:
                #  - Modular exponentiation `ret = 1; for _ in range(n): ret = (ret * base) % mod` (`HE/49`)
                #  - Highest power of 2 `res = 0; for i in range(n, 0, -1): if (i & (i - 1)) == 0: res = i; break` (`MBPP/388`)
                #  - String digit sum `s = 0; for c in str(n): s += int(c)` (`HE/84`)
                if isinstance(lp, ast.For) and isinstance(lp.target, ast.Name) and not lp.orelse:
                    lv = lp.target.id
                    if lv not in after_names and is_const_int(init.value):
                        init_v = init.value.value
                        # Modular pow: `for _ in range(n): ret = (ret * base) % mod`
                        if (isinstance(lp.iter, ast.Call) and is_name(lp.iter.func, "range")
                                and len(lp.iter.args) == 1 and not lp.iter.keywords and len(lp.body) == 1):
                            n_arg = lp.iter.args[0]
                            st_m = lp.body[0]
                            mod_base = mod_m = None
                            if (isinstance(st_m, ast.Assign) and len(st_m.targets) == 1 and is_name(st_m.targets[0], acc)
                                    and isinstance(st_m.value, ast.BinOp) and isinstance(st_m.value.op, ast.Mod)
                                    and isinstance(st_m.value.left, ast.BinOp) and isinstance(st_m.value.left.op, ast.Mult)):
                                ml, mr = st_m.value.left.left, st_m.value.left.right
                                if is_name(ml, acc):
                                    mod_base, mod_m = mr, st_m.value.right
                                elif is_name(mr, acc):
                                    mod_base, mod_m = ml, st_m.value.right
                            if (mod_base is not None and _pure(n_arg) and _pure(mod_base) and _pure(mod_m)
                                    and not ((node_names(n_arg) | node_names(mod_base) | node_names(mod_m)) & {acc, lv})):
                                ns_s, bs_s, ms_s = ast.unparse(n_arg), ast.unparse(mod_base), ast.unparse(mod_m)
                                core_pow = f"pow({bs_s}, {ns_s}, {ms_s})" if init_v == 1 else f"({init_v} * pow({bs_s}, {ns_s}, {ms_s})) % ({ms_s})"
                                guard_mp = f"type({ns_s}) is int and type({bs_s}) is int and type({ms_s}) is int and (({ns_s}) <= 0 or ({ms_s}) != 0)"
                                fast_mp = f"{acc} = {init_v} if ({ns_s}) <= 0 else {core_pow}"
                                wrapped = [ast.fix_missing_locations(ast.If(
                                    test=ast.parse(guard_mp, mode="eval").body,
                                    body=ast.parse(fast_mp).body,
                                    orelse=[copy.deepcopy(init), copy.deepcopy(lp)],
                                ))]
                                changes.append(("replace_region", fn.name if fn else None, (stmts, k, 2, wrapped, []), Change(
                                    "Modular multiplication loop → `pow(base, exp, mod)` (`O(n)` → `O(log n)`)",
                                    f"Built-in 3-argument `pow({bs_s}, {ns_s}, {ms_s})` uses C binary modular exponentiation in O(log n) instead of O(n) modular multiplications.",
                                    fn.name if fn else "<module>", _stmts_src([init, lp]), _stmts_src(wrapped))))
                                continue

                        # Highest power of 2 <= n: `res = 0; for i in range(n, 0, -1): if (i & (i - 1)) == 0: res = i; break`
                        if (isinstance(lp.iter, ast.Call) and is_name(lp.iter.func, "range")
                                and len(lp.iter.args) == 3 and not lp.iter.keywords
                                and _is_exact_int_const(lp.iter.args[1], 0)
                                and is_const_int(lp.iter.args[2]) and lp.iter.args[2].value == -1
                                and len(lp.body) == 1 and isinstance(lp.body[0], ast.If) and not lp.body[0].orelse):
                            n_arg = lp.iter.args[0]
                            iff_h = lp.body[0]
                            if (_pure(n_arg) and acc not in node_names(n_arg) and len(iff_h.body) == 2
                                    and isinstance(iff_h.body[0], ast.Assign) and len(iff_h.body[0].targets) == 1
                                    and is_name(iff_h.body[0].targets[0], acc) and is_name(iff_h.body[0].value, lv)
                                    and isinstance(iff_h.body[1], ast.Break)):
                                th = iff_h.test
                                is_pow2_chk = False
                                if (isinstance(th, ast.Compare) and len(th.ops) == 1 and isinstance(th.ops[0], ast.Eq)
                                        and _is_exact_int_const(th.comparators[0], 0)
                                        and isinstance(th.left, ast.BinOp) and isinstance(th.left.op, ast.BitAnd)
                                        and is_name(th.left.left, lv) and isinstance(th.left.right, ast.BinOp)
                                        and isinstance(th.left.right.op, ast.Sub) and is_name(th.left.right.left, lv)
                                        and _is_exact_int_const(th.left.right.right, 1)):
                                    is_pow2_chk = True
                                if is_pow2_chk:
                                    ns_s = ast.unparse(n_arg)
                                    wrapped = [ast.fix_missing_locations(ast.If(
                                        test=ast.parse(f"type({ns_s}) is int", mode="eval").body,
                                        body=ast.parse(f"{acc} = {init_v} if ({ns_s}) <= 0 else 1 << ({ns_s}).bit_length() - 1").body,
                                        orelse=[copy.deepcopy(init), copy.deepcopy(lp)],
                                    ))]
                                    changes.append(("replace_region", fn.name if fn else None, (stmts, k, 2, wrapped, []), Change(
                                        "Downward power-of-2 scan → `1 << (n.bit_length() - 1)` (`O(n)` → `O(1)`)",
                                        f"Scanning downward from `{ns_s}` visits up to n/2 integers. `1 << ({ns_s}.bit_length() - 1)` extracts the highest set bit in O(1).",
                                        fn.name if fn else "<module>", _stmts_src([init, lp]), _stmts_src(wrapped))))
                                    continue

                        # `s = 0; for c in str(n): s += int(c)`
                        if (isinstance(lp.iter, ast.Call) and is_name(lp.iter.func, "str")
                                and len(lp.iter.args) == 1 and not lp.iter.keywords
                                and isinstance(lp.iter.args[0], ast.Name) and len(lp.body) == 1):
                            n_nm = lp.iter.args[0].id
                            a_c, op_c, rhs_c = _as_acc_update(lp.body[0], expect_acc=acc)
                            if (n_nm != acc and a_c == acc and isinstance(op_c, ast.Add)
                                    and isinstance(rhs_c, ast.Call) and is_name(rhs_c.func, "int")
                                    and len(rhs_c.args) == 1 and not rhs_c.keywords and is_name(rhs_c.args[0], lv)):
                                used = _all_names(tree)
                                bv = _fresh("_b", used)
                                base_s = f"{init_v} + " if init_v != 0 else ""
                                fast_sd = f"{bv} = str({n_nm}).encode()\n{acc} = {base_s}sum({bv}) - 48 * len({bv})"
                                wrapped = [ast.fix_missing_locations(ast.If(
                                    test=ast.parse(f"type({n_nm}) is int and {n_nm} >= 0 and {n_nm}.bit_length() <= 14000", mode="eval").body,
                                    body=ast.parse(fast_sd).body,
                                    orelse=[copy.deepcopy(init), copy.deepcopy(lp)],
                                ))]
                                changes.append(("replace_region", fn.name if fn else None, (stmts, k, 2, wrapped, []), Change(
                                    "String-digit loop → C-level ASCII byte sum",
                                    f"Avoids calling `int(ch)` per digit by summing the ASCII byte buffer `str({n_nm}).encode()` directly in C.",
                                    fn.name if fn else "<module>", _stmts_src([init, lp]), _stmts_src(wrapped), kind="constant")))
                                continue

            for k, s in enumerate(stmts):
                if in_generated_fallback(s):
                    continue
                if not (isinstance(s, ast.For) and isinstance(s.target, ast.Name) and len(s.body) == 1 and not s.orelse):
                    continue
                it = s.iter
                if not (isinstance(it, ast.Call) and is_name(it.func, "range") and 1 <= len(it.args) <= 2 and not it.keywords):
                    continue
                acc, op, rhs_val = _as_acc_update(s.body[0])
                if acc is None:
                    continue
                var = s.target.id
                after_names = set().union(*(node_names(st) for st in stmts[k + 1:])) if k + 1 < len(stmts) else set()
                if var in after_names or acc in node_names(it):
                    continue
                lo = "0" if len(it.args) == 1 else ast.unparse(it.args[0])
                hi_node = it.args[-1]
                hi = ast.unparse(hi_node)
                hi_m1 = (ast.unparse(hi_node.left)
                         if (isinstance(hi_node, ast.BinOp) and isinstance(hi_node.op, ast.Add)
                             and is_const_int(hi_node.right) and hi_node.right.value == 1)
                         else f"(({hi}) - 1)")
                rng_call = ast.unparse(it)
                fn = scope if isinstance(scope, ast.FunctionDef) else None
                vsrc = ast.unparse(rhs_val)
                acc_is_const_int = (
                    k > 0 and isinstance(stmts[k - 1], ast.Assign)
                    and len(stmts[k - 1].targets) == 1 and is_name(stmts[k - 1].targets[0], acc)
                    and is_const_int(stmts[k - 1].value)
                )
                rhs_is_const_int = is_const_int(rhs_val)
                new_stmt = None
                new_src_disp = None
                needs_math = False
                ch_kind = "complexity"
                guard_cond = None
                if isinstance(op, ast.Add) and vsrc == var:
                    fast_expr = f"{acc} += ({hi} - ({lo})) * (({lo}) + {hi} - 1) // 2 if {rng_call} else 0"
                    if not acc_is_const_int:
                        guard_cond = f"type({acc}) is int"
                    title = "Arithmetic series in closed form"
                    detail = f"`sum(range({lo}, {hi}))` equals (count × (first + last)) / 2 — a constant-time formula replaces the O(n) loop."
                elif isinstance(op, ast.Add) and vsrc in (f"{var} * {var}", f"{var} ** 2") and lo in ("0", "1"):
                    fast_expr = f"{acc} += ({hi} - 1) * {hi} * (2 * {hi} - 1) // 6 if {rng_call} and {hi} > 1 else 0"
                    if not acc_is_const_int:
                        guard_cond = f"type({acc}) is int"
                    title = "Sum of squares in closed form"
                    detail = "Σ i² = (n−1)·n·(2n−1)/6 — constant time instead of a linear loop."
                elif isinstance(op, ast.Add) and vsrc in (f"{var} * {var} * {var}", f"{var} ** 3") and lo in ("0", "1"):
                    fast_expr = f"{acc} += (({hi} - 1) * {hi} // 2) ** 2 if {rng_call} and {hi} > 1 else 0"
                    if not acc_is_const_int:
                        guard_cond = f"type({acc}) is int"
                    title = "Sum of cubes in closed form"
                    detail = "Σ i³ = ((n−1)·n/2)² — Nicomachus's closed-form identity replaces the O(n) loop in O(1)."
                elif isinstance(op, ast.Mult) and vsrc == var and lo in ("1", "2"):
                    fast_expr = f"{acc} *= math.factorial({hi_m1}) if {rng_call} else 1"
                    if not acc_is_const_int:
                        guard_cond = f"type({acc}) is int"
                    needs_math = True
                    ch_kind = "constant"
                    title = "Rising product loop → `math.factorial()`"
                    detail = "Product of consecutive integers `1..n` is `math.factorial(n)`, computed in C via divide-and-conquer binary splitting."
                elif isinstance(op, ast.Mult) and var not in node_names(rhs_val) and acc not in node_names(rhs_val) and lo == "0" and _pure(rhs_val):
                    fast_expr = f"{acc} *= ({vsrc}) ** ({hi}) if {rng_call} else 1"
                    if not (acc_is_const_int and rhs_is_const_int):
                        rhs_chk = f"isinstance({vsrc}, int)" if isinstance(rhs_val, ast.Name) else f"(not {rng_call} or isinstance(({vsrc}), int))"
                        guard_cond = rhs_chk if acc_is_const_int else f"type({acc}) is int and {rhs_chk}"
                    title = "Repeated multiplication → exponentiation"
                    detail = "Multiplying an integer factor n times is `base ** n` (O(log n) binary squaring), falling back to sequential multiplication for floats to preserve IEEE-754 rounding."
                elif isinstance(op, ast.Add) and var not in node_names(rhs_val) and acc not in node_names(rhs_val) and _pure(rhs_val):
                    fast_expr = f"{acc} += ({vsrc}) * ({hi} - ({lo})) if {rng_call} else 0"
                    if not (acc_is_const_int and rhs_is_const_int):
                        rhs_chk = f"isinstance({vsrc}, int)" if isinstance(rhs_val, ast.Name) else f"(not {rng_call} or isinstance(({vsrc}), int))"
                        guard_cond = rhs_chk if acc_is_const_int else f"type({acc}) is int and {rhs_chk}"
                    title = "Repeated addition → multiplication"
                    detail = "Adding a loop-invariant integer n times is `value * n`: O(n) → O(1) (preserving sequential rounding for floats)."
                else:
                    continue
                fast_stmt = ast.parse(fast_expr).body[0]
                if guard_cond is not None:
                    new_stmt = ast.If(
                        test=ast.parse(guard_cond, mode="eval").body,
                        body=[fast_stmt],
                        orelse=[copy.deepcopy(s)],
                    )
                    ast.fix_missing_locations(new_stmt)
                    new_src_disp = ast.unparse(new_stmt)
                else:
                    new_stmt = fast_stmt
                    new_src_disp = fast_expr
                if needs_math:
                    changes.append(("replace_stmt_import", fn.name if fn else None, (stmts, k, [new_stmt], ("math",)), Change(
                        title, detail, fn.name if fn else "<module>", ast.unparse(s), new_src_disp, kind=ch_kind)))
                else:
                    changes.append(("replace_stmt", fn.name if fn else None, (stmts, k, [new_stmt]), Change(
                        title, detail, fn.name if fn else "<module>", ast.unparse(s), new_src_disp, kind=ch_kind)))
    return changes


def _is_noop_orelse(orelse):
    if not orelse:
        return True
    return all(
        isinstance(st, ast.Pass) or (isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant))
        for st in orelse
    )


def _peel_comp_clauses(lp, acc):
    """Peel 1 or more nested `for target in iter: [if cond:]` clauses down to a single leaf statement."""
    clauses = []
    bound = set()
    cur = lp
    while isinstance(cur, ast.For) and not cur.orelse:
        if acc in node_names(cur.iter) or acc in node_names(cur.target):
            return None, None, set()
        bound |= node_names(cur.target)
        ifs = []
        body = cur.body
        while len(body) == 1 and isinstance(body[0], ast.If) and _is_noop_orelse(body[0].orelse):
            if acc in node_names(body[0].test):
                return None, None, set()
            ifs.append(ast.unparse(body[0].test))
            body = body[0].body
        clauses.append((cur.target, cur.iter, ifs))
        if len(body) == 1 and isinstance(body[0], ast.For) and not body[0].orelse:
            cur = body[0]
        elif len(body) == 1:
            return clauses, body[0], bound
        else:
            return None, None, set()
    return None, None, set()


def _col_len_aliases(scope):
    """Map local variable `cols` -> `(mat_name, cols_expr_src)` when `cols = len(m[0])` once in `scope`."""
    counts = {}
    for n in ast.walk(scope):
        if isinstance(n, ast.Assign):
            for t in n.targets:
                for nm in node_names(t):
                    counts[nm] = counts.get(nm, 0) + 1
        elif isinstance(n, ast.AugAssign):
            for nm in node_names(n.target):
                counts[nm] = counts.get(nm, 0) + 1
    out = {}
    for n in ast.walk(scope):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            nm = n.targets[0].id
            v = n.value
            if (counts.get(nm, 0) == 1 and isinstance(v, ast.Call) and is_name(v.func, "len")
                    and len(v.args) == 1 and isinstance(v.args[0], ast.Subscript)
                    and isinstance(v.args[0].value, ast.Name) and _is_exact_int_const(v.args[0].slice, 0)):
                out[nm] = v.args[0].value.id
    return out


def _is_col_len_of(expr, mat_name, col_alias):
    if isinstance(expr, ast.Name) and col_alias.get(expr.id) == mat_name:
        return True
    return (
        isinstance(expr, ast.Call) and is_name(expr.func, "len") and len(expr.args) == 1
        and isinstance(expr.args[0], ast.Subscript) and is_name(expr.args[0].value, mat_name)
        and _is_exact_int_const(expr.args[0].slice, 0)
    )


def _match_transpose_loop(init, lp, alias, col_alias, after_names):
    """Match `b6_transpose`:
      `out = []`
      `for c in range(cols):`
          `row = []`
          `for r in range(rows):`
              `row.append(m[r][c])`
          `out.append(row)`
    Returns `(out_name, m_name, cols_src)` or None."""
    if not (isinstance(init, ast.Assign) and len(init.targets) == 1 and isinstance(init.targets[0], ast.Name)
            and isinstance(init.value, ast.List) and not init.value.elts):
        return None
    out_nm = init.targets[0].id
    if not (isinstance(lp, ast.For) and isinstance(lp.target, ast.Name) and not lp.orelse):
        return None
    c_var = lp.target.id
    if not (isinstance(lp.iter, ast.Call) and is_name(lp.iter.func, "range") and len(lp.iter.args) == 1 and not lp.iter.keywords):
        return None
    cols_expr = lp.iter.args[0]

    # Case A: explicit inner row loop `row = []; for r in ...: row.append(m[r][c]); out.append(row)`
    if len(lp.body) == 3:
        r_init, r_lp, out_app = lp.body
        if not (isinstance(r_init, ast.Assign) and len(r_init.targets) == 1 and isinstance(r_init.targets[0], ast.Name)
                and isinstance(r_init.value, ast.List) and not r_init.value.elts):
            return None
        row_nm = r_init.targets[0].id
        if len({out_nm, c_var, row_nm}) != 3:
            return None
        if not (isinstance(out_app, ast.Expr) and isinstance(out_app.value, ast.Call)
                and call_name(out_app.value) == ".append" and is_name(out_app.value.func.value, out_nm)
                and len(out_app.value.args) == 1 and is_name(out_app.value.args[0], row_nm)):
            return None
        if not (isinstance(r_lp, ast.For) and isinstance(r_lp.target, ast.Name) and not r_lp.orelse and len(r_lp.body) == 1):
            return None
        r_var = r_lp.target.id
        in_st = r_lp.body[0]
        if not (isinstance(in_st, ast.Expr) and isinstance(in_st.value, ast.Call)
                and call_name(in_st.value) == ".append" and is_name(in_st.value.func.value, row_nm)
                and len(in_st.value.args) == 1):
            return None
        elt = in_st.value.args[0]
        m_nm = None
        # Either `for r in range(rows): row.append(m[r][c])` OR `for r_row in m: row.append(r_row[c])`
        if (isinstance(r_lp.iter, ast.Call) and is_name(r_lp.iter.func, "range") and len(r_lp.iter.args) == 1
                and not r_lp.iter.keywords
                and isinstance(elt, ast.Subscript) and is_name(elt.slice, c_var)
                and isinstance(elt.value, ast.Subscript) and isinstance(elt.value.value, ast.Name)
                and is_name(elt.value.slice, r_var)):
            cand_m = elt.value.value.id
            if _is_len_of(r_lp.iter.args[0], cand_m, alias) and _is_col_len_of(cols_expr, cand_m, col_alias):
                m_nm = cand_m
        elif (isinstance(r_lp.iter, ast.Name) and isinstance(elt, ast.Subscript)
              and is_name(elt.value, r_var) and is_name(elt.slice, c_var)):
            cand_m = r_lp.iter.id
            if _is_col_len_of(cols_expr, cand_m, col_alias):
                m_nm = cand_m
        if m_nm and m_nm not in {out_nm, c_var, row_nm, r_var} and not ({c_var, row_nm, r_var} & after_names):
            return out_nm, m_nm, ast.unparse(cols_expr)

    # Case B: `out = []; for c in range(cols): out.append([m[r][c] for r in range(rows)])`
    if len(lp.body) == 1 and isinstance(lp.body[0], ast.Expr) and isinstance(lp.body[0].value, ast.Call):
        ap = lp.body[0].value
        if (call_name(ap) == ".append" and is_name(ap.func.value, out_nm) and len(ap.args) == 1
                and isinstance(ap.args[0], ast.ListComp) and len(ap.args[0].generators) == 1
                and not ap.args[0].generators[0].ifs):
            lc = ap.args[0]
            g = lc.generators[0]
            if isinstance(g.target, ast.Name):
                r_var = g.target.id
                elt = lc.elt
                m_nm = None
                if (isinstance(g.iter, ast.Call) and is_name(g.iter.func, "range") and len(g.iter.args) == 1
                        and isinstance(elt, ast.Subscript) and is_name(elt.slice, c_var)
                        and isinstance(elt.value, ast.Subscript) and isinstance(elt.value.value, ast.Name)
                        and is_name(elt.value.slice, r_var)):
                    cand_m = elt.value.value.id
                    if _is_len_of(g.iter.args[0], cand_m, alias) and _is_col_len_of(cols_expr, cand_m, col_alias):
                        m_nm = cand_m
                elif isinstance(g.iter, ast.Name) and isinstance(elt, ast.Subscript) and is_name(elt.value, r_var) and is_name(elt.slice, c_var):
                    cand_m = g.iter.id
                    if _is_col_len_of(cols_expr, cand_m, col_alias):
                        m_nm = cand_m
                if m_nm and m_nm not in {out_nm, c_var, r_var} and (c_var not in after_names):
                    return out_nm, m_nm, ast.unparse(cols_expr)
    return None


def _match_transpose_listcomp(lc, alias, col_alias):
    """Match `[[m[r][c] for r in range(rows)] for c in range(cols)]` or `[[row[c] for row in m] for c in range(cols)]`."""
    if not (isinstance(lc, ast.ListComp) and len(lc.generators) == 1 and not lc.generators[0].ifs and not lc.generators[0].is_async):
        return None
    g_out = lc.generators[0]
    if not (isinstance(g_out.target, ast.Name) and isinstance(g_out.iter, ast.Call) and is_name(g_out.iter.func, "range")
            and len(g_out.iter.args) == 1 and not g_out.iter.keywords):
        return None
    c_var = g_out.target.id
    cols_expr = g_out.iter.args[0]
    in_lc = lc.elt
    if not (isinstance(in_lc, ast.ListComp) and len(in_lc.generators) == 1 and not in_lc.generators[0].ifs and not in_lc.generators[0].is_async):
        return None
    g_in = in_lc.generators[0]
    if not isinstance(g_in.target, ast.Name) or g_in.target.id == c_var:
        return None
    r_var = g_in.target.id
    elt = in_lc.elt
    m_nm = None
    if (isinstance(g_in.iter, ast.Call) and is_name(g_in.iter.func, "range") and len(g_in.iter.args) == 1 and not g_in.iter.keywords
            and isinstance(elt, ast.Subscript) and is_name(elt.slice, c_var)
            and isinstance(elt.value, ast.Subscript) and isinstance(elt.value.value, ast.Name) and is_name(elt.value.slice, r_var)):
        cand_m = elt.value.value.id
        if _is_len_of(g_in.iter.args[0], cand_m, alias) and _is_col_len_of(cols_expr, cand_m, col_alias):
            m_nm = cand_m
    elif isinstance(g_in.iter, ast.Name) and isinstance(elt, ast.Subscript) and is_name(elt.value, r_var) and is_name(elt.slice, c_var):
        cand_m = g_in.iter.id
        if _is_col_len_of(cols_expr, cand_m, col_alias):
            m_nm = cand_m
    if m_nm and m_nm not in {c_var, r_var}:
        return m_nm, ast.unparse(cols_expr)
    return None


# ---- T12: idiomatic constant-factor & multi-clause comprehension rewrites ------
def t_idioms(tree):
    changes = []
    # x in d.keys()  -> x in d
    for cmp_node in [n for n in ast.walk(tree) if isinstance(n, ast.Compare)]:
        if len(cmp_node.ops) == 1 and isinstance(cmp_node.ops[0], (ast.In, ast.NotIn)):
            rhs = cmp_node.comparators[0]
            if isinstance(rhs, ast.Call) and call_name(rhs) == ".keys" and not rhs.args:
                fn = _enclosing_function(cmp_node)
                changes.append(("keys", fn.name if fn else None, (cmp_node, rhs.func.value), Change(
                    "`x in d.keys()` → `x in d`", "Dictionary membership is already a hash lookup; `.keys()` creates an unnecessary view object.",
                    fn.name if fn else "<module>", ast.unparse(cmp_node), ast.unparse(cmp_node).replace(".keys()", ""), kind="constant")))
            elif isinstance(rhs, (ast.List, ast.Tuple)) and len(rhs.elts) >= 3 and all(isinstance(e, ast.Constant) and not isinstance(e.value, float) for e in rhs.elts) and enclosing_loops(cmp_node):
                fn = _enclosing_function(cmp_node)
                changes.append(("literal_set", fn.name if fn else None, (cmp_node, rhs), Change(
                    "Membership in a literal list → set literal", "Checking membership in a constant list is a linear scan; a set literal is hashed and folded into a constant by the compiler.",
                    fn.name if fn else "<module>", ast.unparse(cmp_node), ast.unparse(cmp_node).replace(ast.unparse(rhs), "{" + ", ".join(ast.unparse(e) for e in rhs.elts) + "}"), kind="constant")))
    # accumulation, transpose, running-prefix, & comprehension loops (single-level and multi-level nested)
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        alias = len_aliases(scope)
        col_alias = _col_len_aliases(scope)
        shadowed_builtins = names_written(scope) & {"min", "max", "sum", "list", "zip", "len"}

        # Nested listcomp transpose `return [[m[r][c] ...] ...]` or `out = [[m[r][c] ...] ...]`
        for _, stmts in _iter_owned_stmt_lists(scope):
            for k, st_lc in enumerate(stmts):
                if in_generated_fallback(st_lc) or ("zip" in shadowed_builtins or "list" in shadowed_builtins):
                    continue
                lc_node = None
                lhs_nm = None
                if isinstance(st_lc, ast.Return) and isinstance(st_lc.value, ast.ListComp):
                    lc_node = st_lc.value
                elif isinstance(st_lc, ast.Assign) and len(st_lc.targets) == 1 and isinstance(st_lc.targets[0], ast.Name) and isinstance(st_lc.value, ast.ListComp):
                    lc_node = st_lc.value
                    lhs_nm = st_lc.targets[0].id
                if lc_node is not None:
                    tm = _match_transpose_listcomp(lc_node, alias, col_alias)
                    if tm is not None:
                        m_nm, cols_s = tm
                        used = _all_names(tree)
                        cv = _fresh("_c", used); used.add(cv)
                        rv = _fresh("_r", used)
                        guard_tr = (f"isinstance({m_nm}, (list, tuple)) and {m_nm} and isinstance({m_nm}[0], (list, tuple, str)) "
                                    f"and all(isinstance({rv}, (list, tuple, str)) and len({rv}) == ({cols_s}) for {rv} in {m_nm})")
                        fast_tr = f"[list({cv}) for {cv} in zip(*{m_nm})]"
                        act_tr = f"return {fast_tr}" if lhs_nm is None else f"{lhs_nm} = {fast_tr}"
                        wrapped = [ast.fix_missing_locations(ast.If(
                            test=ast.parse(guard_tr, mode="eval").body,
                            body=ast.parse(act_tr).body,
                            orelse=[copy.deepcopy(st_lc)],
                        ))]
                        changes.append(("replace_stmt", fn.name if fn else None, (stmts, k, wrapped), Change(
                            "Matrix transpose comprehension → `[list(c) for c in zip(*m)]`",
                            f"`zip(*{m_nm})` gathers every column directly inside CPython's C `zip_next` iterator instead of double-indexed Python subscripting.",
                            fn.name if fn else "<module>", ast.unparse(st_lc), _stmts_src(wrapped))))

            # Set union rebind in loop: `for x in ...: s = s | {x}` -> `s.add(x)` (`O(n²)` -> `O(n)`)
            local_empty_sets = {
                st.targets[0].id for st in stmts
                if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name)
                and isinstance(st.value, ast.Call) and is_name(st.value.func, "set") and not st.value.args and not st.value.keywords
            }
            if local_empty_sets:
                for k, st_lp in enumerate(stmts):
                    if not isinstance(st_lp, (ast.For, ast.While)) or in_generated_fallback(st_lp):
                        continue
                    for sub_lst_owner, sub_lst in _iter_owned_stmt_lists(st_lp):
                        for si, sub_st in enumerate(sub_lst):
                            s_nm = elt_u = None
                            if (isinstance(sub_st, ast.Assign) and len(sub_st.targets) == 1 and isinstance(sub_st.targets[0], ast.Name)
                                    and sub_st.targets[0].id in local_empty_sets
                                    and isinstance(sub_st.value, ast.BinOp) and isinstance(sub_st.value.op, ast.BitOr)):
                                bl, br = sub_st.value.left, sub_st.value.right
                                if is_name(bl, sub_st.targets[0].id) and isinstance(br, ast.Set) and len(br.elts) == 1 and not isinstance(br.elts[0], ast.Starred):
                                    s_nm, elt_u = sub_st.targets[0].id, br.elts[0]
                                elif is_name(br, sub_st.targets[0].id) and isinstance(bl, ast.Set) and len(bl.elts) == 1 and not isinstance(bl.elts[0], ast.Starred):
                                    s_nm, elt_u = sub_st.targets[0].id, bl.elts[0]
                            if s_nm is not None and s_nm not in node_names(elt_u):
                                new_add = ast.parse(f"{s_nm}.add({ast.unparse(elt_u)})").body[0]
                                changes.append(("replace_stmt", fn.name if fn else None, (sub_lst, si, [new_add]), Change(
                                    f"Quadratic set union `{s_nm} = {s_nm} | {{...}}` → `{s_nm}.add(...)` (`O(n²)` → `O(n)`)",
                                    f"`{s_nm} | {{x}}` allocates and copies the entire set on every step (O(n²)). `{s_nm}.add(x)` mutates the hash table in amortized O(1).",
                                    fn.name if fn else "<module>", ast.unparse(sub_st), ast.unparse(new_add))))

            # 3-statement idioms (`init1; init2; for ...`):
            #  - Running prefix sum (`cur = 0; out = []; for x in arr: cur += x; out.append(cur)`)
            #  - Running max / min (`running = None; out = []; for x in arr: ...; out.append(running)` — `HE/9`)
            #  - Dual `(sum, math.prod)` (`s = 0; p = 1; for x in arr: s += x; p *= x` — `HE/8`)
            for k in range(len(stmts) - 2):
                s0, s1, lp3 = stmts[k], stmts[k + 1], stmts[k + 2]
                if in_generated_fallback(s0) or not (isinstance(lp3, ast.For) and isinstance(lp3.target, ast.Name) and not lp3.orelse):
                    continue
                if not (isinstance(s0, ast.Assign) and len(s0.targets) == 1 and isinstance(s0.targets[0], ast.Name)
                        and isinstance(s1, ast.Assign) and len(s1.targets) == 1 and isinstance(s1.targets[0], ast.Name)):
                    continue
                v0, v1 = s0.targets[0].id, s1.targets[0].id
                xv = lp3.target.id
                after3 = _live_after_in_scope(scope, stmts, k + 3)
                if xv in after3 or len({v0, v1, xv}) != 3 or not _pure(lp3.iter) or ({v0, v1} & node_names(lp3.iter)):
                    continue
                it_s3 = ast.unparse(lp3.iter)

                # Dual `(sum, math.prod)`: `s = 0; p = 1; for x in arr: s += x; p *= x`
                if len(lp3.body) == 2 and "sum" not in shadowed_builtins and isinstance(lp3.iter, ast.Name):
                    sum_nm = prod_nm = None
                    if _is_exact_int_const(s0.value, 0) and _is_exact_int_const(s1.value, 1):
                        sum_nm, prod_nm = v0, v1
                    elif _is_exact_int_const(s1.value, 0) and _is_exact_int_const(s0.value, 1):
                        sum_nm, prod_nm = v1, v0
                    if sum_nm is not None:
                        b_a, b_b = lp3.body
                        u0 = _as_acc_update(b_a)
                        u1 = _as_acc_update(b_b)
                        got = {u0[0]: (u0[1], u0[2]), u1[0]: (u1[1], u1[2])}
                        if (sum_nm in got and prod_nm in got
                                and isinstance(got[sum_nm][0], ast.Add) and is_name(got[sum_nm][1], xv)
                                and isinstance(got[prod_nm][0], ast.Mult) and is_name(got[prod_nm][1], xv)):
                            used = _all_names(tree)
                            ev = _fresh("_v", used)
                            guard_sp = f"isinstance({it_s3}, (list, tuple)) and all(isinstance({ev}, (int, bool)) for {ev} in {it_s3})"
                            fast_sp = f"{sum_nm} = sum({it_s3})\n{prod_nm} = math.prod({it_s3})"
                            wrapped = [ast.fix_missing_locations(ast.If(
                                test=ast.parse(guard_sp, mode="eval").body,
                                body=ast.parse(fast_sp).body,
                                orelse=[copy.deepcopy(s0), copy.deepcopy(s1), copy.deepcopy(lp3)],
                            ))]
                            changes.append(("replace_region", fn.name if fn else None, (stmts, k, 3, wrapped, ["math"]), Change(
                                "Sum + product loop → `sum(...)` and `math.prod(...)`",
                                f"Replaces Python loop updates with C-level `sum({it_s3})` and Karatsuba-accelerated `math.prod({it_s3})`.",
                                fn.name if fn else "<module>", _stmts_src([s0, s1, lp3]), _stmts_src(wrapped), kind="constant")))
                            continue

                # Running prefix sum OR running max/min (`HE/9`)
                if len(lp3.body) == 2 and "list" not in shadowed_builtins and isinstance(lp3.iter, ast.Name):
                    cur_nm = out_nm = cur_init_val = None
                    if isinstance(s1.value, ast.List) and not s1.value.elts:
                        cur_nm, cur_init_val, out_nm = v0, s0.value, v1
                    elif isinstance(s0.value, ast.List) and not s0.value.elts:
                        cur_nm, cur_init_val, out_nm = v1, s1.value, v0
                    if cur_nm is not None and isinstance(lp3.body[1], ast.Expr) and isinstance(lp3.body[1].value, ast.Call):
                        ap_c = lp3.body[1].value
                        if (call_name(ap_c) == ".append" and is_name(ap_c.func.value, out_nm)
                                and len(ap_c.args) == 1 and is_name(ap_c.args[0], cur_nm)
                                and cur_nm not in after3):
                            st_u = lp3.body[0]
                            # Case 1: `cur = 0; cur += x` -> `list(itertools.accumulate(arr))`
                            au = _as_acc_update(st_u, expect_acc=cur_nm)
                            if _is_exact_int_const(cur_init_val, 0) and au[0] == cur_nm and isinstance(au[1], ast.Add) and is_name(au[2], xv):
                                guard_ac = f"isinstance({it_s3}, (list, tuple))"
                                fast_ac = (
                                    f"{out_nm} = list(itertools.accumulate({it_s3})) "
                                    f"if (not {it_s3} or type({it_s3}[0]) is int) "
                                    f"else list(itertools.accumulate({it_s3}, initial=0))[1:]"
                                )
                                wrapped = [ast.fix_missing_locations(ast.If(
                                    test=ast.parse(guard_ac, mode="eval").body,
                                    body=ast.parse(fast_ac).body,
                                    orelse=[copy.deepcopy(s0), copy.deepcopy(s1), copy.deepcopy(lp3)],
                                ))]
                                changes.append(("replace_region", fn.name if fn else None, (stmts, k, 3, wrapped, ["itertools"]), Change(
                                    "Running-sum loop → `list(itertools.accumulate(...))`",
                                    f"Computes prefix sums inside CPython's C `itertools.accumulate` iterator while preserving exact `0 + arr[0]` coercion semantics.",
                                    fn.name if fn else "<module>", _stmts_src([s0, s1, lp3]), _stmts_src(wrapped), kind="constant")))
                                continue
                            # Case 2: `running = None; if running is None: running = x else: running = max(running, x)` (`HE/9`)
                            if (isinstance(cur_init_val, ast.Constant) and cur_init_val.value is None
                                    and isinstance(st_u, ast.If) and len(st_u.body) == 1 and len(st_u.orelse) == 1):
                                t_none = st_u.test
                                if (isinstance(t_none, ast.Compare) and len(t_none.ops) == 1 and isinstance(t_none.ops[0], ast.Is)
                                        and is_name(t_none.left, cur_nm) and isinstance(t_none.comparators[0], ast.Constant)
                                        and t_none.comparators[0].value is None
                                        and isinstance(st_u.body[0], ast.Assign) and len(st_u.body[0].targets) == 1
                                        and is_name(st_u.body[0].targets[0], cur_nm) and is_name(st_u.body[0].value, xv)
                                        and isinstance(st_u.orelse[0], ast.Assign) and len(st_u.orelse[0].targets) == 1
                                        and is_name(st_u.orelse[0].targets[0], cur_nm)
                                        and isinstance(st_u.orelse[0].value, ast.Call)
                                        and call_name(st_u.orelse[0].value) in ("max", "min")
                                        and call_name(st_u.orelse[0].value) not in shadowed_builtins
                                        and len(st_u.orelse[0].value.args) == 2 and not st_u.orelse[0].value.keywords
                                        and is_name(st_u.orelse[0].value.args[0], cur_nm)
                                        and is_name(st_u.orelse[0].value.args[1], xv)):
                                    fn_mm = call_name(st_u.orelse[0].value)
                                    guard_rm = f"isinstance({it_s3}, (list, tuple)) and None not in {it_s3}"
                                    fast_rm = f"{out_nm} = list(itertools.accumulate({it_s3}, {fn_mm}))"
                                    wrapped = [ast.fix_missing_locations(ast.If(
                                        test=ast.parse(guard_rm, mode="eval").body,
                                        body=ast.parse(fast_rm).body,
                                        orelse=[copy.deepcopy(s0), copy.deepcopy(s1), copy.deepcopy(lp3)],
                                    ))]
                                    changes.append(("replace_region", fn.name if fn else None, (stmts, k, 3, wrapped, ["itertools"]), Change(
                                        f"Rolling `{fn_mm}` loop → `list(itertools.accumulate(..., {fn_mm}))`",
                                        f"Executes the running `{fn_mm}` scan inside CPython's C `itertools.accumulate` iterator.",
                                        fn.name if fn else "<module>", _stmts_src([s0, s1, lp3]), _stmts_src(wrapped), kind="constant")))
                                    continue

            for k in range(len(stmts) - 1):
                init, lp = stmts[k], stmts[k + 1]
                if in_generated_fallback(init):
                    continue
                if not (isinstance(init, ast.Assign) and len(init.targets) == 1 and isinstance(init.targets[0], ast.Name) and isinstance(lp, ast.For) and not lp.orelse):
                    continue
                after_names = _live_after_in_scope(scope, stmts, k + 2)
                # Matrix transpose loop (`b6_transpose`): `out = []; for c in range(cols): row = []; for r in range(rows): row.append(m[r][c]); out.append(row)`
                if "zip" not in shadowed_builtins and "list" not in shadowed_builtins:
                    tr_m = _match_transpose_loop(init, lp, alias, col_alias, after_names)
                    if tr_m is not None:
                        out_nm, m_nm, cols_s = tr_m
                        used = _all_names(tree)
                        cv = _fresh("_c", used); used.add(cv)
                        rv = _fresh("_r", used)
                        guard_tr = (f"isinstance({m_nm}, (list, tuple)) and {m_nm} and isinstance({m_nm}[0], (list, tuple, str)) "
                                    f"and all(isinstance({rv}, (list, tuple, str)) and len({rv}) == ({cols_s}) for {rv} in {m_nm})")
                        fast_tr = f"{out_nm} = [list({cv}) for {cv} in zip(*{m_nm})]"
                        wrapped = [ast.fix_missing_locations(ast.If(
                            test=ast.parse(guard_tr, mode="eval").body,
                            body=ast.parse(fast_tr).body,
                            orelse=[copy.deepcopy(init), copy.deepcopy(lp)],
                        ))]
                        changes.append(("replace_region", fn.name if fn else None, (stmts, k, 2, wrapped, []), Change(
                            "Nested matrix-transpose loops → `[list(c) for c in zip(*m)]`",
                            f"Replaces O(rows·cols) double-indexed Python `.append(m[r][c])` bytecode with CPython's C `zip(*{m_nm})` column gatherer (preserving ragged-matrix `IndexError` parity via rectangular guard).",
                            fn.name if fn else "<module>", _stmts_src([init, lp]), _stmts_src(wrapped))))
                        continue

                acc = init.targets[0].id
                clauses, inner, bound_vars = _peel_comp_clauses(lp, acc)
                if not clauses or inner is None:
                    continue
                if bound_vars & after_names:
                    continue
                suffix = "".join(
                    f" for {ast.unparse(t_node)} in {ast.unparse(it_node)}" + "".join(f" if {c}" for c in ifs)
                    for t_node, it_node, ifs in clauses
                )
                is_pure_2d_chain = (
                    len(clauses) == 2
                    and not clauses[0][2] and not clauses[1][2]
                    and isinstance(clauses[0][0], ast.Name) and isinstance(clauses[1][0], ast.Name)
                    and clauses[0][0].id != clauses[1][0].id
                    and is_name(clauses[1][1], clauses[0][0].id)
                )
                new = None
                imp = None
                ch_kind = "constant"
                _, upd_op, upd_rhs = _as_acc_update(inner, expect_acc=acc)
                # 1) sum (including C-level `sum(map(operator.mul, a, b))` dot product)
                if isinstance(init.value, ast.Constant) and type(init.value.value) is int and init.value.value == 0 and isinstance(upd_op, ast.Add) and upd_rhs is not None and acc not in node_names(upd_rhs):
                    v = ast.unparse(upd_rhs)
                    if not _pure(upd_rhs):
                        continue
                    if any(isinstance(x, ast.Constant) and isinstance(x.value, float) for x in ast.walk(upd_rhs)):
                        continue
                    if is_pure_2d_chain and is_name(upd_rhs, clauses[1][0].id):
                        outer_src = ast.unparse(clauses[0][1])
                        new = f"{acc} = sum(itertools.chain.from_iterable({outer_src}))"
                        imp = ("itertools",)
                        title, detail = "Nested 2D sum loop → `sum(itertools.chain.from_iterable(...))`", "Chains inner iterables and sums elements directly in C without nested Python loop dispatch."
                    elif len(clauses) == 1 and not clauses[0][2] and v == ast.unparse(clauses[0][0]):
                        new = f"{acc} = sum({ast.unparse(clauses[0][1])})"
                        title, detail = "Accumulation loop → `sum()`", "The built-in `sum` iterates in C, avoiding per-iteration bytecode dispatch."
                    else:
                        new = f"{acc} = sum([{v}{suffix}])"
                        title, detail = "Accumulation loop → `sum()`", "The built-in `sum` iterates in C, avoiding per-iteration bytecode dispatch."
                # 2) list append / 2D flatten
                elif isinstance(init.value, ast.List) and not init.value.elts and isinstance(inner, ast.Expr) and isinstance(inner.value, ast.Call) and call_name(inner.value) == ".append" and is_name(inner.value.func.value, acc) and len(inner.value.args) == 1 and acc not in node_names(inner.value.args[0]):
                    arg0 = inner.value.args[0]
                    v = ast.unparse(arg0)
                    if is_pure_2d_chain and is_name(arg0, clauses[1][0].id):
                        outer_src = ast.unparse(clauses[0][1])
                        new = f"{acc} = list(itertools.chain.from_iterable({outer_src}))"
                        imp = ("itertools",)
                        ch_kind = "complexity"
                        title, detail = "Nested flatten loop → `list(itertools.chain.from_iterable(...))`", "`itertools.chain.from_iterable` flattens nested iterables entirely in C without per-element `.append` dispatch."
                    else:
                        new = f"{acc} = [{v}{suffix}]"
                        title, detail = "Append loop → list comprehension", "List comprehensions build the list with a specialised `LIST_APPEND` bytecode path and avoid repeated attribute lookups."
                # 2b) quadratic list concatenation `res = res + [elt]` / `res = [elt] + res` / `res += [elt]`
                elif isinstance(init.value, ast.List) and not init.value.elts and (
                    (isinstance(inner, ast.Assign) and len(inner.targets) == 1 and is_name(inner.targets[0], acc)
                     and isinstance(inner.value, ast.BinOp) and isinstance(inner.value.op, ast.Add))
                    or (isinstance(inner, ast.AugAssign) and is_name(inner.target, acc) and isinstance(inner.op, ast.Add))
                ):
                    elt_node = None
                    is_prepend = False
                    is_quadratic = False
                    if isinstance(inner, ast.AugAssign):
                        if isinstance(inner.value, ast.List) and len(inner.value.elts) == 1 and not isinstance(inner.value.elts[0], ast.Starred):
                            elt_node = inner.value.elts[0]
                    else:
                        bL, bR = inner.value.left, inner.value.right
                        if is_name(bL, acc) and isinstance(bR, ast.List) and len(bR.elts) == 1 and not isinstance(bR.elts[0], ast.Starred):
                            elt_node = bR.elts[0]
                            is_quadratic = True
                        elif is_name(bR, acc) and isinstance(bL, ast.List) and len(bL.elts) == 1 and not isinstance(bL.elts[0], ast.Starred):
                            elt_node = bL.elts[0]
                            is_prepend = True
                            is_quadratic = True
                    if elt_node is not None and acc not in node_names(elt_node):
                        v = ast.unparse(elt_node)
                        if is_prepend:
                            new = f"{acc} = [{v}{suffix}][::-1]"
                            ch_kind = "complexity"
                            title, detail = "Quadratic list-prepend loop → reversed list comprehension", f"`{acc} = [...] + {acc}` copies the entire list on every iteration (O(n²)). Building via comprehension and reversing once is O(n)."
                        elif is_quadratic:
                            new = f"{acc} = [{v}{suffix}]"
                            ch_kind = "complexity"
                            title, detail = "Quadratic list-concatenation loop → list comprehension", f"`{acc} = {acc} + [...]` allocates and copies a full list on every iteration (O(n²)). A list comprehension builds `{acc}` in O(n)."
                        else:
                            new = f"{acc} = [{v}{suffix}]"
                            title, detail = "`+= [x]` loop → list comprehension", "Replaces single-element list allocation + extension per step with `LIST_APPEND` bytecode."
                # 3) set add -> set comprehension
                elif (isinstance(init.value, ast.Call) and is_name(init.value.func, "set") and not init.value.args and not init.value.keywords
                      and isinstance(inner, ast.Expr) and isinstance(inner.value, ast.Call) and call_name(inner.value) == ".add"
                      and is_name(inner.value.func.value, acc) and len(inner.value.args) == 1 and acc not in node_names(inner.value.args[0])):
                    v = ast.unparse(inner.value.args[0])
                    new = f"{acc} = {{{v}{suffix}}}"
                    title, detail = "Set `.add` loop → set comprehension", "Set comprehensions use dedicated `SET_ADD` C-loop bytecode without repeated `.add` method lookups."
                # 4) dict item assign -> dict comprehension
                elif (isinstance(init.value, ast.Dict) and not init.value.keys
                      and isinstance(inner, ast.Assign) and len(inner.targets) == 1
                      and isinstance(inner.targets[0], ast.Subscript) and is_name(inner.targets[0].value, acc)
                      and acc not in node_names(inner.targets[0].slice) and acc not in node_names(inner.value)):
                    k_src = ast.unparse(inner.targets[0].slice)
                    v_src = ast.unparse(inner.value)
                    new = f"{acc} = {{{k_src}: {v_src}{suffix}}}"
                    title, detail = "Dict assignment loop → dict comprehension", "Dict comprehensions build hash tables directly via `MAP_ADD` bytecode."
                # 5) flag loop -> any()
                elif (len(clauses) == 1 and clauses[0][2] and isinstance(init.value, ast.Constant) and init.value.value is False
                      and isinstance(inner, ast.Assign) and len(inner.targets) == 1 and is_name(inner.targets[0], acc)
                      and isinstance(inner.value, ast.Constant) and inner.value.value is True):
                    tgt_s, it_s = ast.unparse(clauses[0][0]), ast.unparse(clauses[0][1])
                    cond_s = " and ".join(f"({c})" for c in clauses[0][2]) if len(clauses[0][2]) > 1 else clauses[0][2][0]
                    new = f"{acc} = any({cond_s} for {tgt_s} in {it_s})"
                    title, detail = "Flag loop → `any()`", "`any` short-circuits in C as soon as the condition is met."
                # 6) integer product loop `p = 1; for x in seq: p *= x` -> `math.prod(...)` (`MBPP/98`, `MBPP/573`)
                elif (len(clauses) == 1 and not clauses[0][2] and _is_exact_int_const(init.value, 1)
                      and isinstance(upd_op, ast.Mult) and upd_rhs is not None
                      and isinstance(clauses[0][0], ast.Name) and is_name(upd_rhs, clauses[0][0].id)
                      and isinstance(clauses[0][1], (ast.Name, ast.Call))):
                    it_p = ast.unparse(clauses[0][1])
                    if isinstance(clauses[0][1], ast.Name):
                        used = _all_names(tree)
                        ev = _fresh("_v", used)
                        guard_pr = f"isinstance({it_p}, (list, tuple, set, frozenset)) and all(isinstance({ev}, (int, bool)) for {ev} in {it_p})"
                        wrapped_pr = [ast.fix_missing_locations(ast.If(
                            test=ast.parse(guard_pr, mode="eval").body,
                            body=ast.parse(f"{acc} = math.prod({it_p})").body,
                            orelse=[copy.deepcopy(init), copy.deepcopy(lp)],
                        ))]
                        changes.append(("replace_region", fn.name if fn else None, (stmts, k, 2, wrapped_pr, ["math"]), Change(
                            "Product loop → `math.prod()`",
                            f"`math.prod({it_p})` multiplies integer elements directly in C (using Karatsuba multiplication on large ints).",
                            fn.name if fn else "<module>", _stmts_src([init, lp]), _stmts_src(wrapped_pr), kind="constant")))
                        continue
                    elif isinstance(clauses[0][1], ast.Call) and is_name(clauses[0][1].func, "set") and len(clauses[0][1].args) == 1 and isinstance(clauses[0][1].args[0], ast.Name):
                        src_nm = clauses[0][1].args[0].id
                        used = _all_names(tree)
                        ev = _fresh("_v", used)
                        guard_pr = f"isinstance({src_nm}, (list, tuple, set, frozenset)) and all(isinstance({ev}, (int, bool)) for {ev} in {src_nm})"
                        wrapped_pr = [ast.fix_missing_locations(ast.If(
                            test=ast.parse(guard_pr, mode="eval").body,
                            body=ast.parse(f"{acc} = math.prod(set({src_nm}))").body,
                            orelse=[copy.deepcopy(init), copy.deepcopy(lp)],
                        ))]
                        changes.append(("replace_region", fn.name if fn else None, (stmts, k, 2, wrapped_pr, ["math"]), Change(
                            "Unique-element product loop → `math.prod(set(...))`",
                            f"Multiplies unique integers directly inside CPython's C `math.prod` kernel.",
                            fn.name if fn else "<module>", _stmts_src([init, lp]), _stmts_src(wrapped_pr), kind="constant")))
                        continue
                if new is None:
                    continue
                new_stmt = ast.parse(new).body[0]
                if imp is not None:
                    changes.append(("replace_pair_import", fn.name if fn else None, (stmts, k, new_stmt, imp), Change(
                        title, detail, fn.name if fn else "<module>", _stmts_src([init, lp]), new, kind=ch_kind)))
                else:
                    changes.append(("replace_pair", fn.name if fn else None, (stmts, k, new_stmt), Change(
                        title, detail, fn.name if fn else "<module>", _stmts_src([init, lp]), new, kind=ch_kind)))

    # Expression-level idioms:
    #  - `[x for x in seq]` -> `list(seq)` (`MBPP/565`)
    #  - `[C for _ in range(k)]` -> `[C] * max(0, k)` for immutable constant `C` and `int` `k`
    for lc in [n for n in ast.walk(tree) if isinstance(n, ast.ListComp)]:
        if in_generated_fallback(lc) or len(lc.generators) != 1 or lc.generators[0].ifs or lc.generators[0].is_async:
            continue
        par = getattr(lc, "_parent", None)
        if isinstance(par, ast.IfExp) and par.orelse is lc:
            continue
        fn = _enclosing_function(lc)
        scope_here = fn if fn is not None else tree
        if "list" in names_written(scope_here):
            continue
        g = lc.generators[0]
        if isinstance(g.target, ast.Name) and isinstance(lc.elt, ast.Name) and lc.elt.id == g.target.id:
            # Skip `range(...)` where `[i for i in range(...)]` vs `list(range(...))` — both good, `list(seq)` is strictly faster!
            it_s = ast.unparse(g.iter)
            new_expr = ast.parse(f"list({it_s})", mode="eval").body
            changes.append(("replace_expr", fn.name if fn else None, (lc, new_expr, None), Change(
                f"Identity list comprehension `[x for x in {it_s}]` → `list({it_s})`",
                "`list(...)` pre-sizes and copies from the iterable directly in C without comprehension frame/bytecode overhead.",
                fn.name if fn else "<module>", ast.unparse(lc), f"list({it_s})", kind="constant")))
        elif (isinstance(g.target, ast.Name) and isinstance(lc.elt, ast.Constant)
              and type(lc.elt.value) in (int, float, str, bytes, bool, type(None))
              and isinstance(g.iter, ast.Call) and is_name(g.iter.func, "range")
              and len(g.iter.args) == 1 and not g.iter.keywords and isinstance(g.iter.args[0], ast.Name)):
            k_nm = g.iter.args[0].id
            c_src = repr(lc.elt.value)
            orig_lc_s = ast.unparse(lc)
            new_s = f"[{c_src}] * ({k_nm} if {k_nm} > 0 else 0) if type({k_nm}) is int else {orig_lc_s}"
            new_expr = ast.parse(new_s, mode="eval").body
            changes.append(("replace_expr", fn.name if fn else None, (lc, new_expr, None), Change(
                f"Constant-fill comprehension `[{c_src} for _ in range({k_nm})]` → list repetition",
                "`[const] * k` allocates and fills pointer slots via `memcpy`-style C `list_repeat` (~8–12x faster than comprehension bytecode).",
                fn.name if fn else "<module>", orig_lc_s, f"[{c_src}] * max(0, {k_nm})", kind="constant")))
    return changes


# ==========================================================================
# Layer 1 — algorithm library
#   * template unification engine (metavariables `Q_*`)
#   * linear-inequality prover (proves 0 <= lo <= hi <= len(a) from loop bounds)
#   * prefix-sum / sliding-window rewriting
#   * namespace helpers, paired benchmarking and A/B regression guard
# ==========================================================================

# ---- purity / alias / name-flow helpers -----------------------------------
def _is_pure_expr(node):
    for n in ast.walk(node):
        if isinstance(n, (ast.Name, ast.Constant, ast.BinOp, ast.UnaryOp, ast.operator, ast.unaryop, ast.expr_context)):
            continue
        if isinstance(n, ast.Call) and is_name(n.func, "len") and len(n.args) == 1 and isinstance(n.args[0], ast.Name):
            continue
        return False
    return True


def _scope_assign_counts(scope):
    counts = {}

    def add(t):
        for s in ast.walk(t):
            if isinstance(s, ast.Name):
                counts[s.id] = counts.get(s.id, 0) + 1

    for n in ast.walk(scope):
        if isinstance(n, ast.Assign):
            for t in n.targets:
                add(t)
        elif isinstance(n, (ast.AugAssign, ast.AnnAssign)):
            add(n.target)
        elif isinstance(n, (ast.For, ast.comprehension)):
            add(n.target)
        elif isinstance(n, ast.NamedExpr):
            add(n.target)
    return counts


def len_aliases(scope):
    """{name: array} for `n = len(a)` when n is assigned once and `a` is never mutated/rebound in scope."""
    counts = _scope_assign_counts(scope)
    written = mutated_names(scope)
    params = set()
    if isinstance(scope, ast.FunctionDef):
        params = {a.arg for a in scope.args.args + scope.args.kwonlyargs}
    out = {}
    for n in ast.walk(scope):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            v = n.value
            if isinstance(v, ast.Call) and is_name(v.func, "len") and len(v.args) == 1 and isinstance(v.args[0], ast.Name):
                name, arr = n.targets[0].id, v.args[0].id
                if counts.get(name, 0) == 1 and name not in params and arr not in written and counts.get(arr, 0) <= 1:
                    out[name] = arr
    return out


def _is_len_of(expr, arr, alias):
    if isinstance(expr, ast.Call) and is_name(expr.func, "len") and len(expr.args) == 1 and is_name(expr.args[0], arr):
        return True
    return isinstance(expr, ast.Name) and alias.get(expr.id) == arr


def _ancestors(node):
    cur = getattr(node, "_parent", None)
    while cur is not None:
        yield cur
        cur = getattr(cur, "_parent", None)


def _names_used_after(scope, region, names):
    """Conservative: is any of `names` read after the region (or elsewhere inside an enclosing loop)?"""
    region_ids = {id(x) for r in region for x in ast.walk(r)}
    end = max(getattr(n, "end_lineno", 0) or 0 for n in region)
    for n in ast.walk(scope):
        if isinstance(n, ast.Name) and n.id in names and isinstance(n.ctx, ast.Load) and id(n) not in region_ids:
            if (getattr(n, "lineno", 0) or 0) > end:
                return True
    loops = enclosing_loops(region[0])
    if loops:
        outer = loops[-1]
        for n in ast.walk(outer):
            if isinstance(n, ast.Name) and n.id in names and isinstance(n.ctx, ast.Load) and id(n) not in region_ids:
                return True
    return False


def _replace_node(root, old, new):
    for parent in ast.walk(root):
        for field, value in ast.iter_fields(parent):
            if value is old:
                setattr(parent, field, new)
                return True
            if isinstance(value, list):
                for i, item in enumerate(value):
                    if item is old:
                        value[i] = new
                        return True
    return False


# ---- linear forms + inequality prover ---------------------------------------
def lin_add(a, b, sign=1):
    out = dict(a)
    for k, v in b.items():
        out[k] = out.get(k, 0) + sign * v
    return out


def lin_parse(node, alias):
    """expr -> {symbol: coeff, '#': const}  (None if not affine)"""
    if isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
        return {"#": node.value}
    if isinstance(node, ast.Name):
        if node.id in alias:
            return {"len:" + alias[node.id]: 1}
        return {node.id: 1}
    if isinstance(node, ast.Call) and is_name(node.func, "len") and len(node.args) == 1 and isinstance(node.args[0], ast.Name):
        return {"len:" + node.args[0].id: 1}
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        f = lin_parse(node.operand, alias)
        return None if f is None else {k: -v for k, v in f.items()}
    if isinstance(node, ast.BinOp):
        l, r = lin_parse(node.left, alias), lin_parse(node.right, alias)
        if l is None or r is None:
            return None
        if isinstance(node.op, ast.Add):
            return lin_add(l, r, 1)
        if isinstance(node.op, ast.Sub):
            return lin_add(l, r, -1)
        if isinstance(node.op, ast.Mult):
            if set(l) <= {"#"}:
                return {k: v * l.get("#", 0) for k, v in r.items()}
            if set(r) <= {"#"}:
                return {k: v * r.get("#", 0) for k, v in l.items()}
    return None


def loop_bounds(node, alias, scope):
    """Facts from enclosing `for v in range(..)` loops: v >= lo, v <= hi.  Innermost loop first."""
    counts = _scope_assign_counts(scope)
    order, bounds = [], {}
    loop_vars = set()
    cand = []
    for lp in enclosing_loops(node):
        if not (isinstance(lp, ast.For) and isinstance(lp.target, ast.Name)):
            continue
        it = lp.iter
        if not (isinstance(it, ast.Call) and is_name(it.func, "range") and 1 <= len(it.args) <= 3 and not it.keywords):
            continue
        v = lp.target.id
        if v in names_written(ast.Module(body=lp.body, type_ignores=[])) or v in loop_vars:
            continue
        a = it.args
        if len(a) == 3 and not (is_const_int(a[2]) and a[2].value > 0):
            continue
        start = lin_parse(a[0], alias) if len(a) >= 2 else {"#": 0}
        stop = lin_parse(a[1] if len(a) >= 2 else a[0], alias)
        hi = None if stop is None else lin_add(stop, {"#": 1}, -1)
        loop_vars.add(v)
        cand.append((v, start, hi))
    for v, lo, hi in cand:
        def stable(f):
            if f is None:
                return None
            for s in f:
                if s == "#" or s.startswith("len:") or s in loop_vars:
                    continue
                if counts.get(s, 0) == 0:  # parameter / global never rebound here
                    continue
                return None
            return f
        bounds[v] = (stable(lo), stable(hi))
        order.append(v)
    return order, bounds


from fractions import Fraction


def lin_src(f):
    """Render a linear form {sym: coeff, '#': const} as Python source."""
    parts = []
    for s in sorted((k for k in f if k != "#" and f[k] != 0), key=lambda k: (k.startswith("len:"), k)):
        c = f[s]
        c = int(c) if float(c).is_integer() else c
        name = f"len({s[4:]})" if s.startswith("len:") else s
        mag = abs(c)
        parts.append(("-" if c < 0 else "+", name if mag == 1 else f"{mag} * {name}"))
    const = f.get("#", 0)
    const = int(const) if float(const).is_integer() else const
    if const or not parts:
        parts.append(("-" if const < 0 else "+", str(abs(const))))
    out = ""
    for i, (sign, term) in enumerate(parts):
        out = (("-" if sign == "-" else "") + term) if i == 0 else out + f" {sign} {term}"
    return out


def _cmp_leaves(test):
    if not isinstance(test, ast.Compare):
        return []
    parts = [test.left] + list(test.comparators)
    return list(zip(parts, test.ops, parts[1:]))


def _m1(f):
    g = dict(f)
    g["#"] = g.get("#", 0) - 1
    return g


def _neg(f):
    return {k: -v for k, v in f.items()}


_FLIP = {ast.Lt: ast.GtE, ast.LtE: ast.Gt, ast.Gt: ast.LtE, ast.GtE: ast.Lt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}


def _leaf_forms(L, op, R, alias, positive=True):
    """Linear facts (each form >= 0) implied by `L op R` (or by its negation).  Integer semantics."""
    lf, rf = lin_parse(L, alias), lin_parse(R, alias)
    if lf is None or rf is None:
        return []
    d = lin_add(lf, rf, -1)
    nd = _neg(d)
    t = type(op) if positive else _FLIP.get(type(op))
    if t is ast.Lt:
        return [_m1(nd)]
    if t is ast.LtE:
        return [nd]
    if t is ast.Gt:
        return [_m1(d)]
    if t is ast.GtE:
        return [d]
    if t is ast.Eq:
        return [d, nd]
    if t is ast.NotEq:
        syms = [k for k, v in d.items() if k != "#" and v != 0]
        if len(syms) == 1 and syms[0].startswith("len:") and d.get("#", 0) == 0:   # len(x) != 0  =>  len(x) >= 1
            return [_m1(d)] if d[syms[0]] == 1 else ([_m1(nd)] if d[syms[0]] == -1 else [])
    return []


def test_facts(test, alias, positive=True):
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        return test_facts(test.operand, alias, not positive)
    if isinstance(test, ast.BoolOp):
        if (isinstance(test.op, ast.And) and positive) or (isinstance(test.op, ast.Or) and not positive):
            out = []
            for v in test.values:
                out += test_facts(v, alias, positive)
            return out
        return []
    if isinstance(test, ast.Name):
        return [{"len:" + test.id: 1, "#": -1}] if positive else []    # truthy sequence => len >= 1
    if isinstance(test, ast.Compare):
        leaves = _cmp_leaves(test)
        if positive:
            out = []
            for L, op, R in leaves:
                out += _leaf_forms(L, op, R, alias, True)
            return out
        if len(leaves) == 1:
            return _leaf_forms(leaves[0][0], leaves[0][1], leaves[0][2], alias, False)
    return []


def _exits(stmts):
    return bool(stmts) and isinstance(stmts[-1], (ast.Return, ast.Raise, ast.Continue, ast.Break))


def collect_facts(node, alias):
    """Facts that hold at `node`: earlier `if C: return/raise`, asserts, enclosing if/else/ternary branches."""
    facts = []
    cur = node
    while True:
        parent = getattr(cur, "_parent", None)
        if parent is None:
            break
        if isinstance(parent, ast.IfExp):
            if cur is parent.body:
                facts += test_facts(parent.test, alias, True)
            elif cur is parent.orelse:
                facts += test_facts(parent.test, alias, False)
        for field, lst in iter_stmt_lists(parent):
            idx = next((i for i, st in enumerate(lst) if st is cur), None)
            if idx is None:
                continue
            for q in lst[:idx]:
                if isinstance(q, ast.If) and _exits(q.body) and not q.orelse:
                    facts += test_facts(q.test, alias, False)
                elif isinstance(q, ast.Assert):
                    facts += test_facts(q.test, alias, True)
            if isinstance(parent, ast.If) and field in ("body", "orelse"):
                facts += test_facts(parent.test, alias, field == "body")
        if isinstance(parent, (ast.FunctionDef, ast.Lambda)):
            break
        cur = parent
    return facts


def _stable_facts(facts, scope):
    """Keep only facts about names that are never rebound / containers that are never mutated in scope."""
    counts = _scope_assign_counts(scope)
    mut = mutated_names(scope)
    out = []
    for f in facts:
        ok = True
        for s, cf in f.items():
            if s == "#" or cf == 0:
                continue
            base = s[4:] if s.startswith("len:") else s
            if counts.get(base, 0) > 0 or (s.startswith("len:") and base in mut):
                ok = False
        if ok:
            out.append(f)
    return out


def prove_nonneg(form, order, bounds, allow_zero=True, strict=False, facts=()):
    f = dict(form)
    for _ in range(40):
        syms = [s for s, c in f.items() if s != "#" and c != 0]
        if not syms:
            return f.get("#", 0) > 0 if strict else f.get("#", 0) >= 0
        pick = None
        for v in order:
            if v in syms and bounds[v][0 if f[v] > 0 else 1] is not None:
                pick = v
                break
        if pick is None:
            return _prove_with_facts(f, facts, strict)
        c = f.pop(pick)
        repl = bounds[pick][0 if c > 0 else 1]
        for k, val in repl.items():
            f[k] = f.get(k, 0) + c * val
    return False


def _prove_with_facts(f, facts, strict, depth=0):
    f = {k: v for k, v in f.items() if v != 0 or k == "#"}
    syms = [s for s in f if s != "#"]
    const = f.get("#", 0)
    if not syms:
        return const > 0 if strict else const >= 0
    if all(s.startswith("len:") and f[s] > 0 for s in syms) and (const > 0 if strict else const >= 0):
        return True                                   # len(x) >= 0 always
    if depth >= 6:
        return False
    for s in syms:
        c = f[s]
        for g in facts:
            gs = g.get(s, 0)
            if gs == 0:
                continue
            lam = Fraction(c) / Fraction(gs)
            if lam <= 0:
                continue
            f2 = dict(f)
            for kk, vv in g.items():
                f2[kk] = f2.get(kk, 0) - lam * vv
            f2[s] = 0
            if _prove_with_facts(f2, facts, strict, depth + 1):
                return True
    return False


def prove_leaf(L, op, R, alias, order, bounds, facts, mut=frozenset()):
    """True / False if `L op R` is provably true / false at this point, else None."""
    lf, rf = lin_parse(L, alias), lin_parse(R, alias)
    if lf is None or rf is None:
        return None
    if any(s.startswith("len:") and s[4:] in mut for s in list(lf) + list(rf)):
        return None
    d = lin_add(lf, rf, -1)
    nd = _neg(d)

    def P(f):
        return prove_nonneg(f, order, bounds, facts=facts)
    t = type(op)
    if t is ast.Lt:
        tr, fl = P(_m1(nd)), P(d)
    elif t is ast.LtE:
        tr, fl = P(nd), P(_m1(d))
    elif t is ast.Gt:
        tr, fl = P(_m1(d)), P(nd)
    elif t is ast.GtE:
        tr, fl = P(d), P(_m1(nd))
    elif t is ast.Eq:
        tr, fl = (P(d) and P(nd)), (P(_m1(d)) or P(_m1(nd)))
    elif t is ast.NotEq:
        tr, fl = (P(_m1(d)) or P(_m1(nd))), (P(d) and P(nd))
    else:
        return None
    return True if tr else (False if fl else None)


def simplify_guard(test, node, alias, scope):
    """Use loop bounds + dominating guards to simplify `test` at `node`.
    Returns (mode, dropped_conjuncts, extra): mode in keep|true|false|new."""
    order, bounds = loop_bounds(node, alias, scope)
    facts = _stable_facts(collect_facts(node, alias), scope)
    mut = mutated_names(scope)
    conj = list(test.values) if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And) else [test]
    kept, dropped = [], []
    for c in conj:
        leaves = _cmp_leaves(c)
        if not leaves:
            kept.append(c)
            continue
        verdicts = [prove_leaf(a, op, b, alias, order, bounds, facts, mut) for a, op, b in leaves]
        if any(v is False for v in verdicts):
            return "false", [], ast.unparse(c)
        if all(v is True for v in verdicts):
            dropped.append(ast.unparse(c))
            continue
        if len(leaves) > 1 and all(_is_pure_expr(a) and _is_pure_expr(b) for a, _, b in leaves):
            for (a, op, b), v in zip(leaves, verdicts):
                leaf = ast.Compare(left=a, ops=[op], comparators=[b])
                if v is True:
                    dropped.append(ast.unparse(leaf))
                else:
                    kept.append(leaf)
        else:
            kept.append(c)
    if not dropped:
        return "keep", [], None
    if not kept:
        return "true", dropped, None
    return "new", dropped, (kept[0] if len(kept) == 1 else ast.BoolOp(op=ast.And(), values=kept))


# ---- template unification engine ----------------------------------------------
def _is_mv(n):
    return isinstance(n, ast.Name) and n.id.startswith("Q_")


def unify(p, n, b):
    """Structural match of pattern AST `p` against code AST `n`; `Q_*` names are metavariables."""
    if _is_mv(p):
        if p.id in b:
            return ast.unparse(b[p.id]) == ast.unparse(n)
        b[p.id] = n
        return True
    if isinstance(p, list):
        return isinstance(n, list) and len(p) == len(n) and all(unify(x, y, b) for x, y in zip(p, n))
    if isinstance(p, ast.AST):
        if (isinstance(p, ast.AugAssign) and isinstance(p.op, ast.Add) and isinstance(n, ast.Assign)
                and len(n.targets) == 1 and isinstance(n.value, ast.BinOp) and isinstance(n.value.op, ast.Add)):
            return unify(p.target, n.targets[0], b) and unify(p.target, n.value.left, b) and unify(p.value, n.value.right, b)
        if type(p) is not type(n):
            return False
        for f in p._fields:
            if f in ("ctx", "type_comment"):
                continue
            if not unify(getattr(p, f, None), getattr(n, f, None), b):
                return False
        return True
    return p == n and type(p) is type(n)


def _pat(lines):
    return ast.parse("\n".join(lines)).body


def _upd_variants(expr, ind):
    pad = " " * ind
    return [
        [f"{pad}if {expr} > Q_best:", f"{pad}    Q_best = {expr}"],
        [f"{pad}Q_best = max(Q_best, {expr})"],
        [f"{pad}Q_best = max({expr}, Q_best)"],
    ]


def _kadane_patterns():
    pats = []
    for form in ("incl", "excl"):
        if form == "incl":
            jl, kl, sl, run = "    for Q_j in range(Q_i, Q_N2):", "range(Q_i, Q_j + 1)", "Q_A[Q_i:Q_j + 1]", "Q_A[Q_j]"
        else:
            jl, kl, sl, run = "    for Q_j in range(Q_i + 1, Q_N2 + 1):", "range(Q_i, Q_j)", "Q_A[Q_i:Q_j]", "Q_A[Q_j - 1]"
        outer = "for Q_i in range(Q_N1):"
        for upd in _upd_variants("Q_s", 8):
            pats.append(("cubic loop", _pat([outer, jl, "        Q_s = 0", f"        for Q_k in {kl}:", "            Q_s += Q_A[Q_k]"] + upd)))
            pats.append(("cubic sum()", _pat([outer, jl, f"        Q_s = sum(Q_A[Q_k] for Q_k in {kl})"] + upd)))
            pats.append(("slice sum", _pat([outer, jl, f"        Q_s = sum({sl})"] + upd)))
        for upd in _upd_variants("Q_s", 8):
            pats.append(("running sum", _pat([outer, "    Q_s = 0", jl, f"        Q_s += {run}"] + upd)))
        for upd in _upd_variants(f"sum({sl})", 8):
            pats.append(("inline slice sum", _pat([outer, jl] + upd)))
    return pats


def _kadane_check(b, scope, alias, region):
    A = b.get("Q_A")
    if not isinstance(A, ast.Name):
        return False
    for key in ("Q_N1", "Q_N2"):
        if key in b and not _is_len_of(b[key], A.id, alias):
            return False
    loopvars = []
    for key in ("Q_i", "Q_j", "Q_k", "Q_s"):
        if key in b:
            if not isinstance(b[key], ast.Name):
                return False
            loopvars.append(b[key].id)
    if len(set(loopvars)) != len(loopvars) or A.id in loopvars:
        return False
    best = b["Q_best"]
    if node_names(best) & set(loopvars):
        return False
    return not _names_used_after(scope, region, set(loopvars))


def _kadane_build(b, used):
    A = b["Q_A"].id
    best = ast.unparse(b["Q_best"])
    cur, x = _fresh("cur", used), _fresh("x", used)
    return ast.parse(
        f"{cur} = 0\nfor {x} in {A}:\n    {cur} = {x} + ({cur} if {cur} > 0 else 0)\n"
        f"    if {cur} > {best}:\n        {best} = {cur}").body


def _lis_patterns():
    pats = []
    for strict in (True, False):
        op, flip = ("<", ">") if strict else ("<=", ">=")
        conds = [f"Q_A[Q_j] {op} Q_A[Q_i]", f"Q_A[Q_i] {flip} Q_A[Q_j]"]
        for init in ("Q_dp = [1] * Q_N", "Q_dp = [1 for _ in range(Q_N)]"):
            for iloop in ("for Q_i in range(Q_N):", "for Q_i in range(1, Q_N):"):
                for cond in conds:
                    for upd in range(2):
                        if upd == 0:
                            body = [f"        if {cond}:", "            Q_dp[Q_i] = max(Q_dp[Q_i], Q_dp[Q_j] + 1)"]
                        else:
                            body = [f"        if {cond} and Q_dp[Q_j] + 1 > Q_dp[Q_i]:", "            Q_dp[Q_i] = Q_dp[Q_j] + 1"]
                        for ret in ("raise", "default", "ifelse"):
                            rl = {"raise": "return max(Q_dp)", "default": "return max(Q_dp, default=Q_D)",
                                  "ifelse": "return max(Q_dp) if Q_dp else Q_D"}[ret]
                            lines = [init, iloop, "    for Q_j in range(Q_i):"] + body + [rl]
                            pats.append(((strict, ret), _pat(lines)))
    return pats


def _lis_check(b, scope, alias, region):
    A = b.get("Q_A")
    if not isinstance(A, ast.Name) or not _is_len_of(b["Q_N"], A.id, alias):
        return False
    names = [b[k].id for k in ("Q_dp", "Q_i", "Q_j") if isinstance(b.get(k), ast.Name)]
    if len(names) != 3 or len(set(names)) != 3 or A.id in names:
        return False
    return True


def _lis_build(b, used, info):
    strict, ret = info
    A = b["Q_A"].id
    tails, x, pos = _fresh("tails", used), _fresh("x", used), _fresh("pos", used)
    fn = "bisect_left" if strict else "bisect_right"
    core = (f"{tails} = []\nfor {x} in {A}:\n    {pos} = bisect.{fn}({tails}, {x})\n"
            f"    if {pos} == len({tails}):\n        {tails}.append({x})\n    else:\n        {tails}[{pos}] = {x}\n")
    if ret == "raise":
        core = f"if len({A}) == 0:\n    raise ValueError('max() arg is an empty sequence')\n" + core + f"return len({tails})"
    else:
        d = ast.unparse(b["Q_D"])
        core += f"return len({tails}) if {A} else {d}"
    return ast.parse(core).body


def _sumk_patterns():
    pats = []
    for form in ("incl", "excl"):
        if form == "incl":
            jl, kl, sl, run = "    for Q_j in range(Q_i, Q_N2):", "range(Q_i, Q_j + 1)", "Q_A[Q_i:Q_j + 1]", "Q_A[Q_j]"
        else:
            jl, kl, sl, run = "    for Q_j in range(Q_i + 1, Q_N2 + 1):", "range(Q_i, Q_j)", "Q_A[Q_i:Q_j]", "Q_A[Q_j - 1]"
        head = ["Q_c = 0", "for Q_i in range(Q_N1):"]
        for flip in (False, True):
            def ifl(x, flip=flip):
                return [f"        if {('Q_K == ' + x) if flip else (x + ' == Q_K')}:", "            Q_c += 1"]
            pats.append(("slice sum", _pat(head + [jl, f"        Q_s = sum({sl})"] + ifl("Q_s"))))
            pats.append(("cubic loop", _pat(head + [jl, "        Q_s = 0", f"        for Q_k in {kl}:", "            Q_s += Q_A[Q_k]"] + ifl("Q_s"))))
            pats.append(("cubic sum()", _pat(head + [jl, f"        Q_s = sum(Q_A[Q_k] for Q_k in {kl})"] + ifl("Q_s"))))
            pats.append(("running sum", _pat(head + ["    Q_s = 0", jl, f"        Q_s += {run}"] + ifl("Q_s"))))
            pats.append(("inline slice sum", _pat(head + [jl] + ifl(f"sum({sl})"))))
    return pats


def _sumk_check(b, scope, alias, region):
    A, C = b.get("Q_A"), b.get("Q_c")
    if not (isinstance(A, ast.Name) and isinstance(C, ast.Name)):
        return False
    for key in ("Q_N1", "Q_N2"):
        if key in b and not _is_len_of(b[key], A.id, alias):
            return False
    loopvars = []
    for key in ("Q_i", "Q_j", "Q_k", "Q_s"):
        if key in b:
            if not isinstance(b[key], ast.Name):
                return False
            loopvars.append(b[key].id)
    names = loopvars + [C.id]
    if len(set(names)) != len(names) or A.id in names:
        return False
    K = b["Q_K"]
    written = names_written(ast.Module(body=list(region), type_ignores=[]))
    if not _is_pure_expr(K) or (node_names(K) & written) or A.id in written:
        return False
    return not _names_used_after(scope, region, set(loopvars))


def _sumk_build(b, used, info):
    A, C, K = b["Q_A"].id, b["Q_c"].id, ast.unparse(b["Q_K"])
    seen, pref, x = _fresh("seen", used), _fresh("pref", used), _fresh("x", used)
    return ast.parse(f"{C} = 0\n{seen} = collections.Counter({{0: 1}})\n{pref} = 0\nfor {x} in {A}:\n"
                     f"    {pref} += {x}\n    {C} += {seen}[{pref} - {K}]\n    {seen}[{pref}] += 1").body


_ALGO_TEMPLATES = None


def _algo_templates():
    global _ALGO_TEMPLATES
    if _ALGO_TEMPLATES is None:
        t = []
        for label, pat in _kadane_patterns():
            t.append({
                "pattern": pat, "check": _kadane_check, "build": lambda b, used, info=None: _kadane_build(b, used),
                "imports": [], "info": label,
                "title": "Max-subarray brute force → Kadane's algorithm",
                "detail": ("Recognised the all-subarrays scan (" + label + "). The best sum ending at each element is "
                           "cur = x + max(0, cur_prev), and the maximum over all non-empty subarrays is the maximum of those values. "
                           "The initial value of the result variable is left untouched, so empty-input and negative-only behaviour are preserved."),
            })
        for info, pat in _lis_patterns():
            t.append({
                "pattern": pat, "check": _lis_check, "build": _lis_build, "imports": ["bisect"], "info": info,
                "title": "O(n²) LIS dynamic programme → patience sorting with bisect",
                "detail": ("dp[i] = 1 + max dp[j] over earlier smaller elements is the textbook quadratic LIS. Keeping the smallest tail of an "
                           "increasing subsequence of every length and binary-searching it gives the same length in O(n log n)."),
            })
        for label, pat in _sumk_patterns():
            t.append({"pattern": pat, "check": _sumk_check, "build": _sumk_build, "imports": ["collections"], "info": label,
                      "title": "Subarray sum == K → Counter of prefix sums (O(n))",
                      "detail": ("A subarray a[i..j] sums to K iff prefix[j+1] - prefix[i] == K. One pass keeps a Counter of the prefix sums seen so far "
                                 "and adds seen[prefix - K] for each element: O(n) instead of O(n²)/O(n³). Matched shape: " + label + ". "
                                 "Exact for ints; with floats equality of differences of prefix sums can differ from direct sums.")})
        _ALGO_TEMPLATES = t
    return _ALGO_TEMPLATES


_ALGO_TEMPLATES_BY_SIG = None


def _algo_templates_by_sig():
    global _ALGO_TEMPLATES_BY_SIG
    if _ALGO_TEMPLATES_BY_SIG is None:
        by_sig = {}
        for tpl in _algo_templates():
            pat = tpl["pattern"]
            sig = (len(pat), type(pat[0]), type(pat[1]) if len(pat) > 1 else None)
            by_sig.setdefault(sig, []).append(tpl)
        _ALGO_TEMPLATES_BY_SIG = by_sig
    return _ALGO_TEMPLATES_BY_SIG


def t_algo_templates(tree):
    changes = []
    by_sig = _algo_templates_by_sig()
    scopes = [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
    for scope in scopes:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        owned_lists = [
            lst for _, lst in _iter_owned_stmt_lists(scope)
            if lst and any(isinstance(st, ast.For) for st in lst)
        ]
        if not owned_lists:
            continue
        alias = len_aliases(scope)
        for lst in owned_lists:
            n_st = len(lst)
            for st in range(n_st):
                t0 = type(lst[st])
                for L in (1, 2, 3):
                    if st + L > n_st:
                        break
                    t1 = type(lst[st + 1]) if L > 1 else None
                    cands = by_sig.get((L, t0, t1))
                    if not cands:
                        continue
                    region = lst[st:st + L]
                    for tpl in cands:
                        b = {}
                        if not unify(tpl["pattern"], region, b):
                            continue
                        if not tpl["check"](b, scope, alias, region):
                            continue
                        new_stmts = tpl["build"](b, _all_names(tree), tpl["info"])
                        changes.append(("replace_region", fn.name if fn else None,
                                        (lst, st, L, new_stmts, tpl["imports"]),
                                        Change(tpl["title"], tpl["detail"], fn.name if fn else "<module>",
                                               _stmts_src(region), _stmts_src(new_stmts))))
    return changes


# ---- prefix sums / sliding windows ----------------------------------------------
def _range_args(it):
    if isinstance(it, ast.Call) and is_name(it.func, "range") and not it.keywords:
        if len(it.args) == 1:
            return ast.Constant(value=0), it.args[0]
        if len(it.args) == 2:
            return it.args[0], it.args[1]
    return None


def _find_prefix_var(scope, A):
    want = f"list(itertools.accumulate({A}, initial=0))"
    for n in ast.walk(scope):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and ast.unparse(n.value) == want:
            return n.targets[0].id, n
    return None, None


def _ind(src, n=1):
    pad = "    " * n
    return "\n".join(pad + ln if ln.strip() else ln for ln in src.split("\n"))


def t_prefix_sum(tree):
    """sum(a[lo:hi]) / `s = 0; for k in range(lo, hi): s += a[k]` inside loops → prefix array lookups.
    Guard conjuncts (0 <= lo, lo <= hi, hi <= len(a)) are proven from loop bounds and dominating guards;
    only the unproven ones remain as a runtime check."""
    changes = []
    scopes = [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
    for scope in scopes:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        alias = len_aliases(scope)
        mut = mutated_names(scope)
        cands = []
        for call in ast.walk(scope):
            if not (isinstance(call, ast.Call) and is_name(call.func, "sum") and len(call.args) == 1 and not call.keywords):
                continue
            if _enclosing_function(call) is not fn:
                continue
            arg = call.args[0]
            A = lo = hi = None
            if isinstance(arg, ast.Subscript) and isinstance(arg.value, ast.Name) and isinstance(arg.slice, ast.Slice) and arg.slice.step is None:
                A = arg.value.id
                lo = arg.slice.lower if arg.slice.lower is not None else ast.Constant(value=0)
                hi = arg.slice.upper if arg.slice.upper is not None else ast.Call(func=ast.Name(id="len", ctx=ast.Load()), args=[ast.Name(id=A, ctx=ast.Load())], keywords=[])
            elif isinstance(arg, ast.GeneratorExp) and len(arg.generators) == 1 and not arg.generators[0].ifs and not arg.generators[0].is_async:
                g = arg.generators[0]
                ra = _range_args(g.iter)
                if (ra and isinstance(g.target, ast.Name) and isinstance(arg.elt, ast.Subscript) and isinstance(arg.elt.value, ast.Name)
                        and is_name(arg.elt.slice, g.target.id)):
                    A = arg.elt.value.id
                    lo, hi = ra
            if A is not None:
                cands.append(("expr", call, A, lo, hi, None))
        for node in ast.walk(scope):
            for _, lst in iter_stmt_lists(node):
                for k in range(len(lst) - 1):
                    init, lp = lst[k], lst[k + 1]
                    if _enclosing_function(init) is not fn:
                        continue
                    if not (isinstance(init, ast.Assign) and len(init.targets) == 1 and isinstance(init.targets[0], ast.Name)
                            and isinstance(init.value, ast.Constant) and isinstance(init.value.value, (int, float)) and not isinstance(init.value.value, bool)):
                        continue
                    s = init.targets[0].id
                    if not (isinstance(lp, ast.For) and isinstance(lp.target, ast.Name) and not lp.orelse and len(lp.body) == 1):
                        continue
                    ra = _range_args(lp.iter)
                    body, kv = lp.body[0], lp.target.id
                    if ra is None:
                        continue
                    if isinstance(body, ast.AugAssign) and isinstance(body.op, ast.Add) and is_name(body.target, s):
                        val = body.value
                    elif (isinstance(body, ast.Assign) and len(body.targets) == 1 and is_name(body.targets[0], s)
                          and isinstance(body.value, ast.BinOp) and isinstance(body.value.op, ast.Add) and is_name(body.value.left, s)):
                        val = body.value.right
                    else:
                        continue
                    if not (isinstance(val, ast.Subscript) and isinstance(val.value, ast.Name) and is_name(val.slice, kv)):
                        continue
                    cands.append(("stmt", init, val.value.id, ra[0], ra[1], (lst, k, s, kv, lp)))
        for kind, node, A, lo, hi, extra in cands:
            loop = _outermost_invariant_loop(node, A)
            if loop is None or not (_is_pure_expr(lo) and _is_pure_expr(hi)):
                continue
            lvars = set()
            for lp_ in enclosing_loops(node):
                if isinstance(lp_, ast.For):
                    lvars |= node_names(lp_.target)
            if not ((node_names(lo) | node_names(hi)) & lvars):
                continue
            P, P_assign = _find_prefix_var(scope, A)
            if P and any(P in node_names(anc) for anc in _ancestors(node) if isinstance(anc, (ast.If, ast.IfExp))):
                continue  # already inside a generated guard
            if P_assign is not None and (getattr(P_assign, "lineno", 0) or 0) > (getattr(loop, "lineno", 0) or 0):
                continue
            if extra is not None and _names_used_after(scope, [extra[4]], {extra[3]}):
                continue
            order, bounds = loop_bounds(node, alias, scope)
            facts = _stable_facts(collect_facts(node, alias), scope)
            lo_l, hi_l = lin_parse(lo, alias), lin_parse(hi, alias)
            lo_s, hi_s = ast.unparse(lo), ast.unparse(hi)
            if lo_l is not None and hi_l is not None and not any(sy.startswith("len:") and sy[4:] in mut for sy in list(lo_l) + list(hi_l)):
                forms = [lo_l, lin_add(hi_l, lo_l, -1), lin_add({"len:" + A: 1}, hi_l, -1)]
                if any(prove_nonneg(_m1(_neg(f)), order, bounds, facts=facts) for f in forms):
                    continue                       # a conjunct is provably FALSE here: the fast path can never apply
                remaining = [f for f in forms if not prove_nonneg(f, order, bounds, facts=facts)]
                # an invariant condition that an enclosing branch already specialised on (e.g. we are inside `if k < 1:`)
                def _sy(form):
                    return {k for k, v in form.items() if k != "#" and v != 0}
                if any(_sy(f) and not (_sy(f) & lvars) and any(_sy(f) & _sy(g) for g in facts) for f in remaining):
                    continue
                guard_src = " and ".join(f"{lin_src(f)} >= 0" for f in remaining)
                proven = not remaining
            else:
                remaining, proven = None, False
                guard_src = f"0 <= {lo_s} <= {hi_s} <= len({A})"
            used = _all_names(tree)
            need_assign = P is None
            if need_assign:
                P = _fresh(f"{A}_prefix", used)
            # The fast path ALWAYS requires P is not None (P is None exactly when the input is not all-int,
            # because summation order can change float results). The ORIGINAL range computation is the fallback.
            fast = f"{P}[{hi_s}] - {P}[{lo_s}]"
            full_guard = f"{P} is not None" + ("" if proven else f" and ({guard_src})")
            if kind == "expr":
                orig_src = ast.unparse(node)
                new_src = f"({fast}) if {full_guard} else ({orig_src})"
                new_node = ast.parse(new_src, mode="eval").body
                payload = ("expr", node, new_node, P, A, loop, need_assign)
                before, after = orig_src, ast.unparse(new_node)
            else:
                lst, k, s_name, kv, lp = extra
                cval = node.value.value
                total = fast if (cval == 0 and isinstance(cval, int)) else f"{ast.unparse(node.value)} + ({fast})"
                assign = ast.parse(f"{s_name} = {total}").body[0]
                new_stmt = ast.If(test=ast.parse(full_guard, mode="eval").body, body=[assign], orelse=[node, lp])
                payload = ("stmt", (lst, k), new_stmt, P, A, loop, need_assign)
                before, after = _stmts_src([node, lp]), ast.unparse(new_stmt)
            how = ("bounds proven from loop ranges / earlier guards (0 ≤ lo ≤ hi ≤ len)" if proven else
                   f"bounds `{guard_src}` checked at runtime")
            changes.append(("prefix", fn.name if fn else None, payload, Change(
                "Range sums via a prefix array (O(1) per query)",
                (f"`{A}` is not modified inside the loop, but every iteration re-adds a contiguous range of it. "
                 f"`{P}` is built once in O(n) when every element is an int; each range sum becomes `{P}[hi] - {P}[lo]` — {how}. "
                 f"Non-int input keeps the original loop (`{P} is None` falls back), because summation order affects floats."),
                fn.name if fn else "<module>", before, after)))
    return changes


def apply_prefix(tree, payload):
    """The prefix array is built ONLY when every element is an int, so P[hi]-P[lo] is exact.
    For floats or mixed input P is None and the original range-sum loop runs (sum order matters)."""
    kind, target, new, P, A, loop, need_assign = payload
    if kind == "expr":
        _replace_node(tree, target, new)
    else:
        lst, k = target
        lst[k:k + 2] = [new]
    if need_assign:
        lst, idx = _parent_stmt_list(loop)
        cond = INTSAFE.format(var=A)
        body = ast.parse(f"{P} = list(itertools.accumulate({A}, initial=0))").body[0]
        fb = ast.parse(f"{P} = None").body[0]
        lst.insert(idx, ast.fix_missing_locations(ast.If(test=ast.parse(cond, mode="eval").body, body=[body], orelse=[fb])))
    _ensure_import(tree, "itertools")


# ---- namespaces ---------------------------------------------------------------------
_SAFE_CALLS = {"float", "int", "set", "dict", "list", "tuple", "range", "str", "len", "max", "min", "abs", "frozenset", "bool", "bytes", "sorted", "sum", "object"}


def defs_only_source(source):
    """Imports, defs, classes and constant-ish globals only — no top-level side effects or heavy calls."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return source
    keep = []
    for s in tree.body:
        if isinstance(s, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            keep.append(s)
        elif isinstance(s, (ast.Assign, ast.AnnAssign)) and s.value is not None:
            def _safe_call(n):
                if not isinstance(n, ast.Call):
                    return True
                if isinstance(n.func, ast.Name) and n.func.id in _SAFE_CALLS:
                    return True
                # the memo wrapper's cache cell: _f_cached = functools.lru_cache(maxsize=None)(_f_orig).
                # The outer call's func is itself a call, so unwrap to the root before checking.
                f = n.func
                while isinstance(f, ast.Call):
                    f = f.func
                if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "functools" and f.attr == "lru_cache":
                    return True
                if isinstance(f, ast.Name) and f.id == "object":      # the memo miss sentinel
                    return True
                return False
            if all(_safe_call(n) for n in ast.walk(s.value)):
                keep.append(s)
    tree.body = keep
    return ast.unparse(tree)


def load_namespace(source, name="__bench__", full=False):
    import typing as _typing_mod
    _typing_fallbacks = {
        k: getattr(_typing_mod, k)
        for k in ("Any", "Callable", "Deque", "Dict", "FrozenSet", "Iterable", "Iterator",
                  "List", "Mapping", "Optional", "Sequence", "Set", "Tuple", "Union")
        if hasattr(_typing_mod, k)
    }
    srcs = [source] if full else [defs_only_source(source), source]
    for src in srcs:
        for with_typing in (False, True):
            ns = {"__name__": name}
            if with_typing:
                ns.update(_typing_fallbacks)
            old = sys.stdout
            old_in = sys.stdin
            sys.stdout = io.StringIO()
            sys.stdin = io.StringIO("")
            try:
                with_deadline(exec, 0.35)(compile(src, "<ns>", "exec"), ns)
                return ns
            except NameError:
                continue
            except BaseException:  # noqa
                break
            finally:
                sys.stdout = old
                sys.stdin = old_in
    return None


# ---- paired benchmarking + regression guard ----------------------------------------
def _median(xs):
    xs = sorted(xs)
    k = len(xs)
    return xs[k // 2] if k % 2 else 0.5 * (xs[k // 2 - 1] + xs[k // 2])


def calibrate_n(fn, tags, target=0.003, start=16, cap=4096, exp_like=False, shapes=None):
    n = 6 if exp_like else start
    cap = 20 if exp_like else cap
    while n <= cap:
        try:
            a = make_args(tags, n, 1000 + n, shapes)
            t0 = time.perf_counter()
            with_deadline(fn, 0.15)(*a)
            dt = time.perf_counter() - t0
        except _Deadline:
            return max(4, n // 2) if n > 4 else None
        except Exception:
            return None
        if dt >= target:
            return n
        n = n + 2 if exp_like else n * 2
    return min(n, cap)


def _guard_argsets(tags, n, shapes=None):
    """Small, deterministic argset pool for in-loop regression guards.
    bench_pair deepcopies every call, so the same logical inputs are safe to reuse."""
    n = max(1, int(n))
    return [make_args(tags, n, 1000 + n + j, shapes) for j in range(4)]


_AB_STRAT_CACHE = {}


def ab_guard(cur_src, new_src, fn_name, tags, exp_like=False):
    """Fast in-loop regression guard using the same measurement discipline as bench_pair.

    Returns {ratio, noise, n, a, b} where ratio = median(orig)/median(opt) (>1 means faster),
    and noise is the MAD-based relative spread of per-round ratios.  None means unmeasurable."""
    try:
        na, nb = load_namespace(cur_src, "__guard_a__"), load_namespace(new_src, "__guard_b__")
        if na is None or nb is None:
            return None
        fa, fb = _resolve_fn_callable(na, fn_name), _resolve_fn_callable(nb, fn_name)
        if not callable(fa) or not callable(fb):
            return None
        tags = probe_signature_prioritized(fa, tags)
        try:
            _gt = set_parents(ast.parse(cur_src))
            _gfn = next(x for x in ast.walk(_gt) if isinstance(x, ast.FunctionDef) and x.name == fn_name)
            shapes = shape_map(_gfn, tags, source_tree=_gt)
        except Exception:
            shapes = {}
        # Align in-beam guard inputs with adversarial worst-case inputs (e.g. palindromes, paired duplicates, reversed lists)
        strat_key = (fn_name, tuple(tags), exp_like, hash(cur_src))
        st_cached = _AB_STRAT_CACHE.get(strat_key)
        if st_cached is None:
            if len(_AB_STRAT_CACHE) > 256:
                _AB_STRAT_CACHE.clear()
            st_cached = choose_adversarial_strategy(fa, tags, exp_like=exp_like, shapes=shapes)
            _AB_STRAT_CACHE[strat_key] = st_cached
        else:
            set_strategy(list=st_cached["list"], secondary=st_cached["secondary"],
                         primary=st_cached["primary"], str=st_cached["str"])
        n = calibrate_n(fa, tags, exp_like=exp_like, shapes=shapes)
        if n is None:
            return None
        argsets = _guard_argsets(tags, n, shapes=shapes)
        # Guard profile: same primitive/discipline as bench_pair, cheaper budget.
        row = bench_pair(fa, fb, argsets, rounds=5, warm=1, min_sample=0.003,
                         ns_a=na, ns_b=nb, budget=0.35)
        ratio = row.get("ratio")
        if not ratio:
            return None
        return {"ratio": ratio, "noise": float(row.get("spread") or 0.0),
                "n": n, "a": row.get("a"), "b": row.get("b")}
    except Exception:
        return None


def ab_guard_regression(ab):
    """True when an ab_guard result shows a measurable slowdown.

    Uses the same spread semantics as bench_pair (MAD of per-round ratios): reject only when
    the candidate is at least 10% slower AND the slowdown is outside 3*spread (3% floor).
    This keeps the guard conservative while aligning its decision with the reported benchmark."""
    if not ab or not ab.get("ratio"):
        return False
    ratio = float(ab["ratio"])
    spread = max(float(ab.get("noise") or 0.0), 0.03)
    return ratio <= 1.0 / 1.10 and ratio < 1.0 / (1.0 + 3.0 * spread)

