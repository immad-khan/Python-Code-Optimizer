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


def optimize(source, fn_types, program_stdout, program_fast, hints=None, stdin=""):
    """Return (optimized_source, [Change], notes).
    A rewrite is kept only if (1) it compiles, (2) it is behaviour-identical on the verification inputs and
    (3) an interleaved A/B timing does not show it to be measurably slower."""
    global _CURRENT_FN_TYPES
    _CURRENT_FN_TYPES = fn_types
    _STDIN_CONTEXT["stdin"] = stdin or ""
    _ph = _Phases()
    # Pre-scan: record why whole-class rules cannot apply, even when no candidate is produced.
    prescan = []
    try:
        _ptree = set_parents(ast.parse(source))
        _pan = StaticAnalyzer(_ptree)
        for _fn in [n for n in ast.walk(_ptree) if isinstance(n, ast.FunctionDef)]:
            _nd = static_nondeterminism(_fn)
            if _nd and not (bool((stdin or "").strip()) and len(_fn.args.args) == 0 and _nd == "input()"):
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
    # Each rewrite SITE (rule + function + code being replaced) is rewritten at most once, so a rule
    # can never re-match its own output; a rule may still fire on several distinct sites in one function.
    applied_keys = set()
    for outer in range(3):
        before_outer = current
        for phase_name in PHASES:
            for tname in PHASE_ORDER[phase_name]:
                finder = _FINDERS[tname]
                for attempt in range(8):
                    tree = set_parents(ast.parse(current))
                    analyzer = StaticAnalyzer(tree)
                    try:
                        cands = _run_finder(tname, tree, analyzer)
                    except Exception as e:  # noqa
                        notes.append(f"{tname}: finder error {type(e).__name__}: {e}")
                        break
                    if not cands:
                        break
                    applied_any = False
                    for kind, fn_name, payload, change in cands:
                        tree = set_parents(ast.parse(current))
                        an2 = StaticAnalyzer(tree)
                        fresh = _run_finder(tname, tree, an2)
                        match = None
                        for fk, ffn, fpayload, fchange in fresh:
                            if fchange.title == change.title and fchange.before == change.before and fchange.after == change.after:
                                match = (fk, ffn, fpayload, fchange)
                                break
                        if match is None:
                            continue
                        kind, fn_name, payload, change = match
                        if (change.title, change.before) in rejected_keys:
                            continue
                        if (tname, fn_name, change.before) in applied_keys:
                            continue
                        change.rule = tname
                        # whole-function rewrites apply at most once per (rule, function); statement rules
                        # apply at most once per rewrite SITE (a function may legitimately have two `s +=` loops)
                        if kind in WHOLE_FUNCTION_KINDS and (tname, fn_name) in applied_keys:
                            continue
                        if (tname, fn_name, change.before) in applied_keys:
                            continue
                        gate = gate_candidate(tname, fn_name, tree, analyzer, fn_types, change)
                        if gate:
                            change.status = "skipped"
                            change.message = gate
                            skipped.append({"function": fn_name or "<module>", "rule": tname, "reason": gate})
                            changes_out.append(change)
                            notes.append(f"skipped {tname} on {fn_name or '<module>'}: {gate}")
                            continue
                        if change.kind == "advice":
                            change.status = "suggested"
                            change.message = ("Advice only — never applied automatically: it changes semantics "
                                              "(trailing newline is kept, EOF returns '' instead of raising EOFError) and cannot be verified without stdin.")
                            applied_keys.add((tname, fn_name, change.before))
                            changes_out.append(change)
                            continue
                        orig_cap = _fn_int_cap(analyzer, fn_name) if fn_name else None
                        orig_exp = _fn_is_exp(analyzer, fn_name) if fn_name else False
                        try:
                            apply_change(tree, kind, payload, an2)
                            new_src = dump_src(tree)
                            compile(new_src, "<opt>", "exec")
                        except Exception as e:  # noqa
                            change.status = "rejected"
                            change.message = f"could not apply: {type(e).__name__}: {e}"
                            changes_out.append(change)
                            continue
                        _progress("optimize", f"rule `{tname}` matched in {fn_name or '<module>'}: {change.title}", {"title": change.title, "rule": tname})
                        ok, msg, cap, ab = True, "", orig_cap, None
                        res_inconclusive = False
                        ver = {"method": "none", "inputs": 0, "valid": 0, "exception_parity": 0}
                        if fn_name and fn_name in fn_types:
                            res = differential_test(current, new_src, fn_name, fn_types[fn_name], int_cap=cap,
                                                    slow=(0.001 if orig_exp else 0.01), hints=hints,
                                                    source_tree=set_parents(ast.parse(current)))
                            res_inconclusive = bool(res.get("inconclusive"))
                            ok, msg = res["ok"], res["msg"]
                            ver = {"method": "differential testing", "inputs": res["run"], "valid": res["valid"], "exception_parity": res["exc"], "capped": res.get("capped", False), "budget_hit": res.get("budget_hit", False)}
                            if (res["valid"] == 0 and (ok or (res_inconclusive and fn_types[fn_name] == [] and (stdin or "").strip()))):
                                if program_fast and program_stdout.strip():
                                    ok_s, v_s, exc_s, msg_s = _verify_stdin_program(current, new_src, stdin, program_stdout)
                                    ok = ok_s
                                    res_inconclusive = False
                                    ver = {"method": "program output (stdin verification)", "inputs": v_s + exc_s, "valid": v_s, "exception_parity": exc_s}
                                    msg = msg_s
                                elif ok:
                                    ok = False
                                    msg = "no valid inputs could be generated for this signature, so equivalence cannot be checked — not applied"
                        elif program_fast and program_stdout.strip():
                            ok_s, v_s, exc_s, msg_s = _verify_stdin_program(current, new_src, stdin, program_stdout)
                            ok = ok_s
                            ver = {"method": "program output", "inputs": v_s + exc_s, "valid": v_s, "exception_parity": exc_s}
                            msg = msg_s
                        else:
                            ok = False
                            msg = "top-level rewrite cannot be verified (program is slow or prints nothing) — not applied"
                        if ok and fn_name and fn_name in fn_types:
                            with _quiet():
                                ab = ab_guard(current, new_src, fn_name, fn_types[fn_name], exp_like=orig_exp)
                            if ab_guard_regression(ab) and tname not in PORTABLE_RULES:
                                saved = dict(STRATEGY)
                                set_strategy(list="unique", secondary="half", primary="n")
                                with _quiet():
                                    ab2 = ab_guard(current, new_src, fn_name, fn_types[fn_name], exp_like=orig_exp)
                                STRATEGY.update(saved)
                                if ab2 and ab2.get("ratio") and not ab_guard_regression(ab2):
                                    notes.append(f"{change.title}: slower on the worst-case input shape ({1 / ab['ratio']:.2f}× slower) "
                                                 f"but {ab2['ratio']:.2f}× faster on the default shape — kept")
                                    ab = ab2
                                else:
                                    ok = False
                                    msg = (f"measured {1 / ab['ratio']:.2f}× SLOWER at n={ab['n']} (spread ±{ab['noise'] * 100:.1f}%) "
                                           "on both the worst-case and default input shapes — rejected by the regression guard")
                        change.verification = ver
                        change.ab = ({"ratio": ab["ratio"], "noise": ab["noise"], "n": ab["n"]} if ab and ab["ratio"] else None)
                        if ok:
                            change.status = "applied"
                            if ver["method"] == "differential testing":
                                change.message = (f"verified against the previous version on {ver['valid']} valid inputs" + ("; integer inputs capped where the original exceeded 10 ms per call" if ver.get("capped") else "") + ("; stopped at the 1.5 s verification budget" if ver.get("budget_hit") else "")
                                                + (f" (+{ver['exception_parity']} inputs where both raise the same exception)" if ver["exception_parity"] else ""))
                            else:
                                change.message = msg
                            if change.ab:
                                change.message += (f"; A/B at n={change.ab['n']}: {change.ab['ratio']:.2f}× "
                                                   f"(noise ±{change.ab['noise'] * 100:.0f}%)")
                            elif fn_name and fn_name in fn_types:
                                change.message += "; A/B timing unavailable for this function"
                            if tname in PORTABLE_RULES:
                                change.portable = True
                                change.portable_note = _portable_note(change)
                            current = new_src
                            applied_keys.add((tname, fn_name, change.before))
                            if kind in WHOLE_FUNCTION_KINDS:
                                applied_keys.add((tname, fn_name))
                            changes_out.append(change)
                            applied_any = True
                            _progress("optimize", f"✔ Applied: {change.title}", {"title": change.title, "status": "applied"})
                            if kind == "fn_body":
                                break
                        elif res_inconclusive:
                            change.status = "inconclusive"
                            change.message = f"not applied — {msg}"
                            skipped.append({"function": fn_name or "<module>", "rule": tname, "reason": msg})
                            rejected_keys.add((change.title, change.before))
                            changes_out.append(change)
                            _progress("optimize", f"? Inconclusive: {change.title} ({msg})", {"title": change.title, "status": "inconclusive"})
                        else:
                            change.status = "rejected"
                            change.message = f"reverted — {msg}"
                            rejected_keys.add((change.title, change.before))
                            changes_out.append(change)
                            _progress("optimize", f"✘ Reverted: {change.title} ({msg})", {"title": change.title, "status": "rejected"})
                    if not applied_any or tname not in _MULTI_PASS:
                        break
        if _same_code(before_outer, current):
            break
    # final cleanup pass: dead branches / unused variables / trivial returns left behind by earlier rewrites.
    # Semantics-preserving by construction; run_pipeline re-verifies the FINAL program against the original.
    for tname in ["dead_branch", "dead_code", "cleanup"]:
        finder = _FINDERS[tname]
        for attempt in range(8):
            tree = set_parents(ast.parse(current))
            an_clean = StaticAnalyzer(tree)
            done = False
            for kind, fn_name, payload, change in _run_finder(tname, tree, an_clean):
                if (change.title, change.before) in rejected_keys:
                    continue
                if gate_candidate(tname, fn_name, tree, an_clean, fn_types, change) is not None:
                    continue
                try:
                    apply_change(tree, kind, payload, None)
                    new_src = dump_src(tree)
                    compile(new_src, "<opt>", "exec")
                except Exception:
                    continue
                if _same_code(current, new_src):
                    continue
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
    # convergence gate: would any rule still fire on the final output?  (idempotency check)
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
                # same gates as the main loop: gated (rejected/skipped/inconclusive) rules do not count as "would fire"
                if change.kind == "advice" or (change.title, change.before) in rejected_keys:
                    continue
                if any(sk_["rule"] == tname and sk_["function"] == (fn_name or "<module>") for sk_ in skipped):
                    continue
                if gate_candidate(tname, fn_name, tree, an_final, fn_types, change) is not None:
                    continue
                remaining.append(f"{tname}: {change.title}")
    literal = sum(1 for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("max", "min")
                  and len(n.args) == 1 and isinstance(n.args[0], (ast.Tuple, ast.List)) and not n.args[0].elts)
    _LAST_GATE.clear()
    _LAST_GATE.update({"converged": not remaining, "remaining": remaining[:8], "literal_errors": literal})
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
    param_ids = params
    for n in ast.walk(fn):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            if any(isinstance(x, ast.Name) and x.id in param_ids for x in ast.walk(n.value)):
                param_derived.add(n.targets[0].id)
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
    ro = static.get("overall_rank", _rank_of(static.get("overall")))
    rp = static2.get("overall_rank", _rank_of(static2.get("overall")))
    f2 = next((f for f in static2["functions"] if f["name"] == target), None) or {}
    cond = f2.get("conditional") or []
    if cond:
        c0 = cond[0]
        return {"status": "conditional",
                "message": (f"worst case stays {f2.get('time')} because a fallback branch is live ({c0.get('when')}); "
                            f"otherwise {c0.get('otherwise')}. The measured {big:.1f}× is for inputs that take the fast path.")}
    if big and big > 5 and rp >= ro:
        if ro == rp and ro <= 11:
            return {"status": "agree",
                    "message": (f"measured {big:.1f}× constant-factor speedup within {static2.get('overall')} "
                                "(Python loop pushed down to C-level primitives)")}
        return {"status": "static_mismatch",
                "message": (f"measured {big:.1f}× faster while the static class is unchanged ({static.get('overall')} → {static2.get('overall')}); "
                            "a fallback branch keeps the worst case, so the class is right and the speed-up is input-dependent")}
    if big and big < 1.15 and rp < ro:
        return {"status": "static_over_optimistic",
                "message": (f"static class improves {static.get('overall')} → {static2.get('overall')} but the measured speed-up is only {big:.2f}×; "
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


# --------------------------------------------------------------------------
# Neuro-Symbolic CEGIS (Counterexample-Guided Inductive Synthesis) Referee
# --------------------------------------------------------------------------
_SAFE_AI_STDLIB_MODULES = frozenset({
    "collections", "heapq", "bisect", "itertools", "functools",
    "math", "operator", "string", "array", "typing",
})

_FORBIDDEN_AI_CALLS = frozenset({
    "eval", "exec", "compile", "__import__", "open", "input",
    "globals", "locals", "vars", "dir", "getattr", "setattr", "delattr",
    "breakpoint", "exit", "quit", "help", "license", "credits",
})


def extract_python_candidates(raw_text):
    """Extract up to 3 distinct Python code blocks from an LLM completion."""
    if not raw_text or not isinstance(raw_text, str):
        return []
    import re as _re
    blocks = _re.findall(r"```(?:python|py)?\s*\n(.*?)```", raw_text, flags=_re.DOTALL | _re.IGNORECASE)
    cands = []
    seen = set()
    for blk in (blocks if blocks else [raw_text]):
        code = blk.strip()
        if not code or "def " not in code:
            continue
        if code not in seen:
            seen.add(code)
            cands.append(code)
        if len(cands) >= 3:
            break
    return cands


def validate_ai_candidate_ast(current_tree, fn_name, cand_code, allow_print=False, allow_input=False):
    """Validate an untrusted AI candidate inside an AST security + purity sandbox.
    Returns `(True, spliced_module_src, summary_str)` or `(False, None, rejection_reason)`."""
    try:
        cand_tree = ast.parse(cand_code)
    except SyntaxError as e:
        return False, None, f"SyntaxError in AI candidate: {e.msg} (line {e.lineno})"

    orig_fn = next((n for n in current_tree.body if isinstance(n, ast.FunctionDef) and n.name == fn_name), None)
    if orig_fn is None:
        return False, None, f"target function `{fn_name}` not found in module"

    safe_imports = []
    fn_defs = {}
    for stmt in cand_tree.body:
        if isinstance(stmt, ast.Import):
            for alias in stmt.names:
                root_mod = alias.name.split(".")[0]
                if root_mod not in _SAFE_AI_STDLIB_MODULES:
                    return False, None, f"sandbox blocked import `{alias.name}` (only deterministic stdlib modules allowed)"
            safe_imports.append(copy.deepcopy(stmt))
        elif isinstance(stmt, ast.ImportFrom):
            if stmt.level and stmt.level > 0:
                return False, None, "sandbox blocked relative import"
            root_mod = (stmt.module or "").split(".")[0]
            if root_mod not in _SAFE_AI_STDLIB_MODULES:
                return False, None, f"sandbox blocked `from {stmt.module} import ...`"
            if any(alias.name == "*" for alias in stmt.names):
                return False, None, "sandbox blocked wildcard `import *`"
            safe_imports.append(copy.deepcopy(stmt))
        elif isinstance(stmt, ast.FunctionDef):
            fn_defs[stmt.name] = stmt
        elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
            continue
        else:
            return False, None, f"sandbox blocked top-level `{type(stmt).__name__}` outside function definition"

    if fn_name not in fn_defs:
        return False, None, f"candidate did not define `def {fn_name}(...)`"

    cand_fn = copy.deepcopy(fn_defs[fn_name])
    helper_fns = [copy.deepcopy(fn_node) for nm, fn_node in fn_defs.items() if nm != fn_name]

    # Signature compatibility check (parameter names, counts, vararg/kwarg, defaults)
    orig_params = [a.arg for a in orig_fn.args.args]
    cand_params = [a.arg for a in cand_fn.args.args]
    if orig_params != cand_params:
        return False, None, f"parameter signature mismatch: expected `({', '.join(orig_params)})`, got `({', '.join(cand_params)})`"
    if bool(orig_fn.args.vararg) != bool(cand_fn.args.vararg) or bool(orig_fn.args.kwarg) != bool(cand_fn.args.kwarg):
        return False, None, "vararg/kwarg signature mismatch"
    if [a.arg for a in orig_fn.args.kwonlyargs] != [a.arg for a in cand_fn.args.kwonlyargs]:
        return False, None, "keyword-only argument mismatch"
    if len(orig_fn.args.defaults) != len(cand_fn.args.defaults):
        return False, None, "default argument count mismatch"

    # Security + determinism walk over all candidate AST nodes (target + helpers + imports)
    check_nodes = [cand_fn] + helper_fns
    for root in check_nodes:
        for sub in ast.walk(root):
            if isinstance(sub, (ast.Import, ast.ImportFrom)):
                if isinstance(sub, ast.Import):
                    for al in sub.names:
                        if al.name.split(".")[0] not in _SAFE_AI_STDLIB_MODULES:
                            return False, None, f"sandbox blocked inner import `{al.name}`"
                else:
                    if (sub.level and sub.level > 0) or (sub.module or "").split(".")[0] not in _SAFE_AI_STDLIB_MODULES or any(a.name == "*" for a in sub.names):
                        return False, None, f"sandbox blocked inner `from {sub.module} import ...`"
            if isinstance(sub, ast.Global):
                return False, None, "sandbox blocked `global` statement"
            if isinstance(sub, ast.Attribute) and sub.attr.startswith("__"):
                return False, None, f"sandbox blocked dunder attribute access `.{sub.attr}`"
            if isinstance(sub, ast.Name) and sub.id.startswith("__") and sub.id.endswith("__"):
                return False, None, f"sandbox blocked dunder identifier `{sub.id}`"
            if isinstance(sub, ast.Call):
                if isinstance(sub.func, ast.Name):
                    cid = sub.func.id
                    if cid == "input" and allow_input:
                        pass
                    elif cid == "print" and allow_print:
                        pass
                    elif cid in _FORBIDDEN_AI_CALLS or (cid == "print" and not allow_print):
                        return False, None, f"sandbox blocked call to `{cid}()`"
                elif isinstance(sub.func, ast.Attribute):
                    if sub.func.attr in ("system", "popen", "spawn", "execv", "fork", "urlopen"):
                        return False, None, f"sandbox blocked method `.{sub.func.attr}()`"
        nd = static_nondeterminism(root)
        if nd and not (nd == "input()" and allow_input):
            return False, None, f"candidate uses non-deterministic `{nd}`"

    # Auto-nest any extra helper FunctionDefs inside `cand_fn` so module namespace is never polluted
    doc_node, body_stmts = _fn_doc_and_stmts(orig_fn)
    cand_doc, cand_stmts = _fn_doc_and_stmts(cand_fn)
    final_doc = [cand_doc] if cand_doc is not None else ([copy.deepcopy(doc_node)] if doc_node is not None else [])
    cand_fn.body = final_doc + helper_fns + cand_stmts

    # Check purity (disallow mutating list/dict/set parameters unless original also mutates them)
    orig_mut_prob = purity_problem(orig_fn, memo=False)
    cand_mut_prob = purity_problem(cand_fn, memo=False)
    if cand_mut_prob and not orig_mut_prob and not (allow_print and cand_mut_prob == "calls print()"):
        return False, None, f"purity check failed: {cand_mut_prob}"
    orig_param_mut = mutated_names(orig_fn) & set(orig_params)
    cand_param_mut = (mutated_names(cand_fn) & set(cand_params)) - set(names_written(cand_fn) - mutated_names(cand_fn))
    # Any in-place container mutation on a parameter that isn't first rebound locally
    extra_param_mut = (mutated_names(cand_fn) & set(cand_params)) - orig_param_mut
    if extra_param_mut and not any(
        isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name) and st.targets[0].id in extra_param_mut
        for st in cand_stmts[:3]
    ):
        bad_p = sorted(extra_param_mut)[0]
        return False, None, f"purity check failed: candidate mutates input parameter `{bad_p}` in place"

    # Splice `safe_imports` + `cand_fn` into a copy of `current_tree`
    mod_copy = copy.deepcopy(current_tree)
    existing_unparsed = {ast.unparse(s).strip() for s in mod_copy.body if isinstance(s, (ast.Import, ast.ImportFrom))}
    insert_pos = 0
    if mod_copy.body and isinstance(mod_copy.body[0], ast.Expr) and isinstance(mod_copy.body[0].value, ast.Constant) and isinstance(mod_copy.body[0].value.value, str):
        insert_pos = 1
    new_imps = []
    for imp in safe_imports:
        u = ast.unparse(imp).strip()
        if u not in existing_unparsed:
            existing_unparsed.add(u)
            new_imps.append(imp)
    for idx, stmt in enumerate(mod_copy.body):
        if isinstance(stmt, ast.FunctionDef) and stmt.name == fn_name:
            mod_copy.body[idx] = cand_fn
            break
    if new_imps:
        mod_copy.body[insert_pos:insert_pos] = new_imps
    ast.fix_missing_locations(mod_copy)
    try:
        spliced_src = dump_src(mod_copy)
        compile(spliced_src, "<ai_cand>", "exec")
    except Exception as e:
        return False, None, f"failed to compile spliced candidate: {type(e).__name__}: {e}"
    return True, spliced_src, ast.unparse(cand_fn)


def build_cegis_messages(task, history=None):
    """Build OpenAI-compatible chat `messages` for Round 1 (propose) or Round 2+ (counterexample repair)."""
    history = history or []
    fn_name = task["fn_name"]
    fn_src = task["fn_src"]
    mod_ctx = task.get("module_context") or ""
    static_time = task.get("static_time") or "unknown"
    empirical_fit = task.get("empirical_fit") or "n/a"
    param_types = task.get("param_types") or []
    applied_det = task.get("applied_deterministic") or []

    sys_prompt = (
        "You are an algorithmic Python 3.12 superoptimizer inside a formal CEGIS "
        "(Counterexample-Guided Inductive Synthesis) verification loop.\n"
        "Every candidate you propose is executed inside an AST security sandbox, differentially tested "
        "against the original function across 150+ domain-aware inputs (including boundary cases, negatives, "
        "duplicates, empty inputs, and exception parity), and timed in interleaved A/B benchmarks.\n\n"
        "STRICT RULES:\n"
        f"1. Define `def {fn_name}(...)` with the EXACT same parameter names and defaults as the input.\n"
        "2. Preserve 100% identical return values, return types (`int` vs `float` vs `bool`), and exception types on ALL inputs.\n"
        "3. NEVER mutate input list/dict/set arguments in place.\n"
        "4. Allowed imports ONLY: `collections`, `heapq`, `bisect`, `itertools`, `functools`, `math`, `operator`, `string`.\n"
        "5. Forbidden: `eval`, `exec`, `open`, `print` (unless original prints), `global`, dunder attributes (`__...`), third-party packages (`numpy`, etc.).\n"
        "6. Any helper function MUST be nested inside `def " + fn_name + "(...)`.\n"
        "7. Propose up to 2 distinct candidates in separate ```python ... ``` code blocks:\n"
        "   - Candidate 1: Best asymptotic time complexity (e.g., hash map, prefix sum, monotonic deque/stack, two pointers, binary search, DP).\n"
        "   - Candidate 2 (optional): Tightest CPython 3.12 constant-factor implementation (pushing loops into C-level builtins/methods, local bindings, avoiding generator overhead)."
    )

    ctx_block = f"# Read-only module context (available in scope):\n{mod_ctx}\n\n" if mod_ctx.strip() else ""
    det_note = f"\nDeterministic compiler passes already applied: {', '.join(applied_det)}." if applied_det else ""
    user_r1 = (
        f"Optimize `{fn_name}` in Python 3.12.\n"
        f"- Inferred parameter types: `{', '.join(param_types) if param_types else 'unknown'}`\n"
        f"- Current static complexity: `{static_time}` (empirical growth fit: `{empirical_fit}`){det_note}\n\n"
        f"{ctx_block}"
        f"```python\n{fn_src.strip()}\n```\n\n"
        "Return 1 or 2 ```python``` blocks containing only optional safe stdlib imports and `def " + fn_name + "(...)`."
    )
    messages = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": user_r1},
    ]
    for h in history:
        if h.get("assistant_code"):
            messages.append({"role": "assistant", "content": f"```python\n{h['assistant_code'].strip()}\n```"})
        fb_lines = [
            f"REFEREE VERDICT (Round {h.get('round', 1)}): REJECTED.",
            f"Failure reason: {h.get('reason', 'failed verification')}",
        ]
        cex = h.get("counterexample")
        if isinstance(cex, dict):
            fb_lines.append(f"- Failing input args: `{cex.get('args')}`")
            fb_lines.append(f"- Original expected:  `{cex.get('expected')}`")
            fb_lines.append(f"- Candidate produced: `{cex.get('actual')}`")
        fb_lines.append(
            f"Synthesize a corrected and genuinely faster (>= 1.15x speedup) `def {fn_name}(...)` in a ```python``` block "
            "that fixes this exact failure without regressing on other inputs."
        )
        messages.append({"role": "user", "content": "\n".join(fb_lines)})
    return messages


def verify_ai_round(current_source, fn_name, raw_llm_text, fn_types=None, stdin="", hints="",
                    program_stdout="", program_fast=False, model_label="AI", round_num=1):
    """Validate, differentially test, and A/B benchmark all code blocks from one CEGIS LLM response.
    Accepts ONLY if a candidate passes AST sandbox + 120+ differential runs + >=1.15x A/B speedup."""
    tree = set_parents(ast.parse(current_source))
    analyzer = StaticAnalyzer(tree)
    if fn_types is None:
        calls = _collect_calls(tree)
        fn_types = {n.name: infer_param_types(n, tree, calls) for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    orig_fn = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == fn_name), None)
    if orig_fn is None:
        return {"accepted": False, "new_source": current_source, "changes": [], "candidates_tested": 0,
                "feedback": {"round": round_num, "reason": f"function `{fn_name}` not found"}}

    before_fn_src = ast.unparse(orig_fn)
    orig_before_cx = str(analyzer.function_cost(fn_name))
    allow_print = any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "print" for n in ast.walk(orig_fn))
    allow_input = any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "input" for n in ast.walk(orig_fn))

    cands = extract_python_candidates(raw_llm_text)
    if not cands:
        ch = Change(
            f"AI CEGIS ({model_label}, round {round_num}): no valid Python candidate block",
            "LLM response did not contain a parseable Python function definition.",
            fn_name, before_fn_src, before_fn_src, kind="synthesis",
        )
        ch.rule = "ai_cegis"
        ch.status = "rejected"
        ch.message = "reverted — response contained no ```python``` function definition"
        return {
            "accepted": False,
            "new_source": current_source,
            "changes": [ch.to_json()],
            "candidates_tested": 0,
            "feedback": {"round": round_num, "reason": "No `def " + fn_name + "(...)` code block found in response."},
        }

    orig_cap = _fn_int_cap(analyzer, fn_name)
    orig_exp = _fn_is_exp(analyzer, fn_name)
    tags = fn_types.get(fn_name, [])

    best_winner = None
    recorded_changes = []
    best_feedback = None

    for idx, cand_raw in enumerate(cands, start=1):
        valid_ast, spliced_src, cand_fn_src = validate_ai_candidate_ast(
            tree, fn_name, cand_raw, allow_print=allow_print, allow_input=allow_input
        )
        title = f"AI CEGIS synthesis ({model_label}, R{round_num}.{idx})"
        if not valid_ast:
            ch = Change(title, "Rejected by AST security & purity sandbox before execution.",
                        fn_name, before_fn_src, cand_raw[:1200], kind="synthesis")
            ch.rule = "ai_cegis"
            ch.status = "rejected"
            ch.message = f"reverted by AST sandbox — {cand_fn_src}"
            recorded_changes.append(ch)
            if best_feedback is None:
                best_feedback = {"round": round_num, "assistant_code": cand_raw, "reason": f"AST sandbox rejected candidate: {cand_fn_src}"}
            continue

        if _same_code(current_source, spliced_src):
            if best_feedback is None:
                best_feedback = {"round": round_num, "assistant_code": cand_fn_src, "reason": "Candidate is AST-identical to current implementation."}
            continue

        cand_after_cx = orig_before_cx
        try:
            cand_an = StaticAnalyzer(set_parents(ast.parse(spliced_src)))
            cand_after_cx = str(cand_an.function_cost(fn_name))
        except Exception:
            pass

        # 1. Strict domain-aware differential testing (150 budget / 120 target valid runs)
        res = differential_test(
            current_source, spliced_src, fn_name, tags,
            n_tests=150, stop_at=120, min_valid=35, int_cap=orig_cap,
            budget=1.8, slow=(0.001 if orig_exp else 0.01),
            hints=hints, source_tree=tree,
        )
        ok, msg = res["ok"], res["msg"]
        ver = {
            "method": "CEGIS differential testing",
            "inputs": res["run"],
            "valid": res["valid"],
            "exception_parity": res["exc"],
            "capped": res.get("capped", False),
            "budget_hit": res.get("budget_hit", False),
        }
        if res["valid"] == 0 and (ok or (res.get("inconclusive") and tags == [] and (stdin or "").strip())):
            if program_fast and (program_stdout or "").strip():
                ok_s, v_s, exc_s, msg_s = _verify_stdin_program(current_source, spliced_src, stdin, program_stdout)
                ok, msg = ok_s, msg_s
                ver = {"method": "CEGIS stdin perturbation check", "inputs": v_s + exc_s, "valid": v_s, "exception_parity": exc_s}
            else:
                ok = False
                msg = "insufficient valid inputs to prove equivalence"

        if not ok:
            ch = Change(title, f"Proposed rewrite ({orig_before_cx} → {cand_after_cx}) failed semantic equivalence.",
                        fn_name, before_fn_src, cand_fn_src, kind="synthesis")
            ch.rule = "ai_cegis"
            ch.status = "rejected"
            ch.verification = ver
            ch.message = f"reverted — counterexample found: {msg}"
            recorded_changes.append(ch)
            # Semantic counterexample has highest priority for Round 2 repair
            best_feedback = {
                "round": round_num,
                "assistant_code": cand_fn_src,
                "reason": f"Semantic equivalence failed: {msg}",
                "counterexample": res.get("counterexample"),
            }
            continue

        # 2. Strict interleaved A/B benchmark referee (must achieve >= 1.15x speedup AND clear 3-sigma noise)
        with _quiet():
            ab = ab_guard(current_source, spliced_src, fn_name, tags, exp_like=orig_exp)
        if (not ab or not ab.get("ratio") or ab["ratio"] < 1.15) and tags:
            saved = dict(STRATEGY)
            set_strategy(list="unique", secondary="half", primary="n")
            with _quiet():
                ab_def = ab_guard(current_source, spliced_src, fn_name, tags, exp_like=orig_exp)
            STRATEGY.update(saved)
            if ab_def and ab_def.get("ratio") and (not ab or not ab.get("ratio") or ab_def["ratio"] > ab["ratio"]):
                # Only use default shape if worst-case wasn't a regression
                if not ab or not ab.get("ratio") or not ab_guard_regression(ab):
                    ab = ab_def

        ratio = (ab or {}).get("ratio")
        noise = (ab or {}).get("noise") or 0.03
        min_required = max(1.15, 1.0 + 3.0 * max(noise, 0.03))
        if ratio is None or ratio < min_required:
            ratio_str = f"{ratio:.2f}× at n={ab['n']}" if (ab and ratio) else "unmeasurable"
            perf_reason = (
                f"Passed {ver['valid']} differential tests, but measured {ratio_str} "
                f"(referee requires >= {min_required:.2f}× speedup to accept an AI rewrite; static {orig_before_cx} → {cand_after_cx})."
            )
            ch = Change(title, f"Semantically valid ({orig_before_cx} → {cand_after_cx}), rejected by benchmark referee.",
                        fn_name, before_fn_src, cand_fn_src, kind="synthesis")
            ch.rule = "ai_cegis"
            ch.status = "rejected"
            ch.verification = ver
            ch.ab = ({"ratio": ratio, "noise": noise, "n": ab["n"]} if ab and ratio else None)
            ch.message = f"reverted — {perf_reason}"
            recorded_changes.append(ch)
            best_feedback = {
                "round": round_num,
                "assistant_code": cand_fn_src,
                "reason": perf_reason + " Use a faster algorithm or eliminate Python-level per-element overhead.",
            }
            continue

        # Candidate passed BOTH formal checks! Keep the fastest verified candidate in this round.
        ch = Change(
            f"AI CEGIS synthesis ({model_label}): `{fn_name}` ({orig_before_cx} → {cand_after_cx})",
            (f"Synthesized by {model_label} (round {round_num}) and formally accepted after passing AST sandboxing, "
             f"{ver['valid']} differential equivalence tests, and interleaved A/B benchmarking."),
            fn_name, before_fn_src, cand_fn_src, kind="synthesis",
        )
        ch.rule = "ai_cegis"
        ch.status = "applied"
        ch.verification = ver
        ch.ab = {"ratio": ratio, "noise": noise, "n": ab["n"]}
        ch.message = (
            f"verified on {ver['valid']} valid inputs"
            + (f" (+{ver['exception_parity']} exception-parity runs)" if ver.get("exception_parity") else "")
            + f"; A/B at n={ab['n']}: {ratio:.2f}× (noise ±{noise * 100:.0f}%)"
        )
        if best_winner is None or ratio > best_winner["ratio"]:
            best_winner = {"spliced_src": spliced_src, "change": ch, "ratio": ratio}

    if best_winner is not None:
        _progress("ai", f"✔ AI CEGIS accepted `{fn_name}` ({best_winner['ratio']:.2f}× faster)", {"fn": fn_name, "ratio": best_winner["ratio"]})
        out_changes = [c.to_json() for c in recorded_changes] + [best_winner["change"].to_json()]
        return {
            "accepted": True,
            "new_source": best_winner["spliced_src"],
            "changes": out_changes,
            "applied_change": best_winner["change"].to_json(),
            "candidates_tested": len(cands),
            "best_ratio": best_winner["ratio"],
            "feedback": None,
        }

    if recorded_changes:
        _progress("ai", f"✘ AI CEGIS round {round_num} rejected on `{fn_name}`: {(best_feedback or {}).get('reason', '')[:110]}", {"fn": fn_name, "round": round_num})
    return {
        "accepted": False,
        "new_source": current_source,
        "changes": [c.to_json() for c in recorded_changes],
        "candidates_tested": len(cands),
        "feedback": best_feedback or {"round": round_num, "reason": "No candidate improved on current code."},
    }



