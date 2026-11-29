def run_pipeline(source, stdin="", hints=""):
    out = {"ok": True}
    t_start = time.perf_counter()
    try:
        tree = set_parents(ast.parse(source))
    except SyntaxError as e:
        return json.dumps({"ok": False, "error": f"SyntaxError: {e.msg} (line {e.lineno})"})
    _phase = _Phases()
    warnings = []          # initialised up-front: phases below append to it as they run
    _progress("parse", "Parsed source into AST")
    _phase.done("parse")

    analyzer = StaticAnalyzer(tree)
    static = analyzer.analyze()
    out["original"] = {"code": source, "static": static}
    _progress("static", f"Static analysis: {static['overall']}", static)
    _phase.done("static analysis + input-shape inference")

    calls = _collect_calls(tree)
    fn_types = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef):
            try:
                fn_types[n.name] = infer_param_types(n, tree, calls)
            except Exception:
                pass
    target = pick_target_function(tree, static, calls)
    out["target_function"] = target
    out["param_types"] = fn_types.get(target) if target else None

    _progress("run", "Executing original program…")
    r = run_program(source, stdin=stdin)
    out["original"]["run"] = _run_json(r)
    _progress("run", f"Original program: {min(r.times)*1000:.3f} ms" if r.times else "Original program failed", out["original"]["run"])
    program_fast = bool(r.ok and r.times and min(r.times) < 1.5)
    if not r.ok and r.error and "EOFError" in r.error and not (stdin or "").strip():
        out["stdin_hint"] = "program reads input but the stdin box is empty"
        warnings.append("program reads input but the stdin box is empty")
    _phase.done("original program run")

    # ---- discovery benchmark of the original (chooses sizes + adversarial input shape)
    orig_ns = r.namespace if r.ok else load_namespace(source)
    static_cx = None
    target_shapes = {}
    orig_points, bench_err = [], None
    fcx = None
    if target and orig_ns is not None and callable(orig_ns.get(target)):
        fcx = next((f for f in static["functions"] if f["name"] == target), None)
        static_cx = _cx_from_rank(fcx["rank"]) if fcx else None
        target_unmemo_rec = False
        try:
            _tfn = next(x for x in ast.walk(tree) if isinstance(x, ast.FunctionDef) and x.name == target)
            target_shapes = shape_map(_tfn, fn_types[target], source_tree=tree)
            target_unmemo_rec = bool(analyzer.recursion_info(_tfn) and not analyzer.is_memoized(_tfn))
        except Exception:
            target_shapes = {}
        _progress("bench", f"Growth benchmark of `{target}` with generated inputs ({', '.join(fn_types[target])})")
        with _quiet():
            try:
                strat = choose_adversarial_strategy(orig_ns.get(target), fn_types[target],
                                                    exp_like=bool((static_cx and (static_cx.e or static_cx.fact)) or target_unmemo_rec),
                                                    shapes=target_shapes)
                out["input_strategy"] = strat
                str_info = f", str: {strat['str']}" if strat.get("str") else ""
                _progress("bench", f"Adversarial input search → list: {strat['list']}, int: {strat['primary']}, scalar arg: {strat['secondary']}{str_info}")
            except Exception:
                pass
            orig_points, bench_err = growth_benchmark(orig_ns, target, fn_types[target], static_cx,
                                                      budget=0.5, label="original", shapes=target_shapes)
    orig_fit = fit_growth(orig_points)
    out["original"]["bench"] = {"points": [{"n": n, "t_ms": t * 1000} for n, t in orig_points],
                                "fit": orig_fit, "error": bench_err}
    if fcx and fcx.get("rank", 0) >= 10 and isinstance(orig_fit, dict) and orig_fit.get("label") == "O(1)":
        warnings.append(f"Static analysis classifies `{target}` as {fcx.get('time')}, while empirical growth fit "
                        f"measured O(1) — generated inputs likely hit an O(1) early-return path; supply `hints` to exercise worst-case inputs.")
    _phase.done("growth benchmark (original)")

    # ---- optimise
    _progress("optimize", "Searching for optimizations…")
    try:
        new_src, changes, notes, skipped = optimize(source, fn_types, r.stdout, program_fast, hints=hints, stdin=stdin)
    except Exception as e:  # noqa
        new_src, changes, notes, skipped = source, [], [f"optimizer crashed: {type(e).__name__}: {e}", traceback.format_exc()[-800:]], []
    final_ver = {"functions": [], "ok": True}
    if not _same_code(source, new_src):
        try:
            old_f = {n.name: ast.dump(n) for n in ast.parse(source).body if isinstance(n, ast.FunctionDef)}
            new_f = {n.name: ast.dump(n) for n in ast.parse(new_src).body if isinstance(n, ast.FunctionDef)}
            for fname, tags in fn_types.items():
                if fname in old_f and fname in new_f and old_f[fname] != new_f[fname]:
                    with _quiet():
                        e_cap = _fn_int_cap(analyzer, fname)
                        e_exp = _fn_is_exp(analyzer, fname)
                        rv = differential_test(source, new_src, fname, tags, n_tests=100, int_cap=e_cap,
                                               budget=0.9, slow=(0.001 if e_exp else 0.01),
                                               hints=hints, source_tree=tree)
                        if rv.get("inconclusive") and rv["valid"] == 0 and tags == [] and (stdin or "").strip() and program_fast and r.stdout.strip():
                            ok_s, v_s, exc_s, msg_s = _verify_stdin_program(source, new_src, stdin, r.stdout)
                            rv = {"ok": ok_s, "run": v_s + exc_s, "valid": v_s, "exc": exc_s, "msg": msg_s}
                    final_ver["functions"].append({"name": fname, "inputs": rv["run"], "valid": rv["valid"], "exception_parity": rv["exc"], "ok": rv["ok"], "msg": rv["msg"]})
                    if not rv["ok"]:
                        final_ver["ok"] = False
        except Exception as e:  # noqa
            notes.append(f"end-to-end verification error: {type(e).__name__}: {e}")
        bad_names = {f["name"] for f in final_ver["functions"] if not f["ok"]}
        if bad_names:
            # Revert ONLY the functions whose final form failed.  Every other function keeps its verified rewrites.
            for c in changes:
                if c.status == "applied" and c.fn in bad_names:
                    c.status = "rejected"
                    bad = next(f for f in final_ver["functions"] if f["name"] == c.fn)
                    c.message = f"reverted by the final check (original vs final `{c.fn}`): {bad['msg']}"
            try:
                t_keep = set_parents(ast.parse(new_src))
                t_orig = set_parents(ast.parse(source))
                for nm in bad_names:
                    o_fn = next(n for n in t_orig.body if isinstance(n, ast.FunctionDef) and n.name == nm)
                    k_fn = next(n for n in t_keep.body if isinstance(n, ast.FunctionDef) and n.name == nm)
                    k_fn.body = copy.deepcopy(o_fn.body)
                    k_fn.decorator_list = copy.deepcopy(o_fn.decorator_list)
                new_src = dump_src(t_keep)
                compile(new_src, "<kept>", "exec")
            except Exception:
                # could not restore surgically -> fall back to restoring the whole function set
                new_src = source
    out["final_verification"] = final_ver
    out["gate"] = dict(_LAST_GATE)
    applied = [c for c in changes if c.status == "applied"]
    rejected = [c for c in changes if c.status == "rejected"]
    suggested = [c for c in changes if c.status == "suggested"]
    inconclusive = [c for c in changes if c.status == "inconclusive"]
    out["changes"] = [c.to_json() for c in changes]
    _phase.done("optimise + final end-to-end verification")
    out["optimizer_notes"] = notes
    out["changed"] = bool(applied)
    identical = _same_code(source, new_src)
    out["identical"] = identical
    infos = []
    for c in changes:
        if c.status == "applied" and c.portable and c.portable_note:
            warnings.append(c.portable_note)
    if out["gate"] and not out["gate"].get("converged", True):
        warnings.append("Pipeline did not fully converge — rules would still fire on the output: " + "; ".join(out["gate"]["remaining"][:3]))

    if identical:
        # Nothing to compare: do NOT time the same code twice and report the difference.
        _progress("static", "No rewrite was applied — optimized code is identical to the input; skipping A/B comparison")
        out["optimized"] = {"code": new_src, "static": static, "run": out["original"]["run"], "bench": out["original"]["bench"]}
        out["noise"] = {"control_pct": None, "method": "nothing was timed — the code is unchanged"}
        out["output_status"] = "unchanged"
        out["output_match"] = True
        out["program_measurable"] = False
        out["report"] = [{"function": f["name"], "applied": [], "skipped": [x for x in skipped if x["function"] == f["name"]],
                          "static_before": f.get("time"), "static_after": f.get("time"), "speedup": None, "aa": None,
                          "verdict": "unchanged"} for f in static["functions"]]
        out["skipped"] = skipped
        out["changed_count"] = 0
        out["per_function"] = []
        out["program"] = None
        if program_fast or not r.ok:
            try:
                with _quiet():
                    out["program"] = compare_programs(source, source, stdin, rounds=5)
                out["program"]["shown"] = False
                if r.ok:
                    out["program"]["message"] = "code unchanged — no comparison"
            except Exception:
                out["program"] = None
        unchanged_tail = (
            f" ({len(rejected)} candidate rewrite(s) were tried and reverted.)"
            if rejected
            else (
                f" Static analysis is {static.get('overall')} — no template in the rule library matched this pattern (see Known Gaps)."
                if (static.get("overall_rank") or 0) >= 20
                else " Already asymptotic O(n) or better and no safe C-pushdown idiom matched — no scaffold offered."
            )
        )
        warnings.append("No optimizations applicable: the output is byte-for-byte the input program, so no speed-up is claimed." + unchanged_tail)
    else:
        try:
            tree2 = set_parents(ast.parse(new_src))
            static2 = StaticAnalyzer(tree2).analyze()
        except Exception as e:  # noqa
            static2 = static
            notes.append(f"static analysis of optimized code failed: {e}")
        _progress("static", f"Optimized static analysis: {static2['overall']}", static2)
        _progress("run", "Executing optimized program…")
        r2 = run_program(new_src, stdin=stdin)
        orun, nrun = _run_json(r), _run_json(r2)
        pt = paired_program_times(source, new_src, stdin=stdin) if (r.ok and r2.ok and program_fast) else None
        if pt:
            orun, nrun = _run_json(r, pt[0]), _run_json(r2, pt[1])
        opt_bench = {"points": [], "fit": {"label": "n/a", "r2": 0, "reliable": False}, "error": None}
        if target and orig_points:
            opt_ns = r2.namespace if (r2.ok and r2.namespace) else load_namespace(new_src)
            if opt_ns is not None and callable(opt_ns.get(target)):
                fcx2 = next((f for f in static2["functions"] if f["name"] == target), None)
                scx2 = _cx_from_rank(fcx2["rank"]) if fcx2 else static_cx
                with _quiet():
                    opt_pts, opt_berr = growth_benchmark(
                        opt_ns, target, fn_types[target], scx2,
                        sizes=[n for n, _ in orig_points], budget=0.35, label="optimized", shapes=target_shapes
                    )
                opt_bench = {"points": [{"n": n, "t_ms": t * 1000} for n, t in opt_pts],
                             "fit": fit_growth(opt_pts), "error": opt_berr}
        out["original"]["run"] = orun
        out["optimized"] = {"code": new_src, "static": static2, "run": nrun, "bench": opt_bench}
        out["output_match"] = bool(r.ok and r2.ok and r.stdout == r2.stdout)
        if not r.ok or not r2.ok:
            out["output_status"] = "error"
        elif not r.stdout.strip() and not r2.stdout.strip():
            out["output_status"] = "no_output"
        elif r.stdout == r2.stdout:
            out["output_status"] = "identical"
        else:
            out["output_status"] = "differs"
        out["program_measurable"] = bool(orun["best_ms"] and nrun["best_ms"] and min(orun["best_ms"], nrun["best_ms"]) >= 0.5)
        if not out["program_measurable"]:
            warnings.append("Whole-program runtime is below ~0.5 ms — dominated by interpreter/timer noise; use the per-size function benchmark instead.")

        # ---- honest per-function measurement (CHANGED functions only) ---------------------
        # One row per changed function.  `a` / `b` are real per-call seconds from the benchmark.
        # There is deliberately no single headline number and no max() across functions.
        # ---- honest per-function measurement (CHANGED functions only) ---------------------
        changed_names = list(dict.fromkeys(f["name"] for f in final_ver["functions"] if f.get("ok")))
        static_by_fn = {}
        try:
            after_res = StaticAnalyzer(set_parents(ast.parse(new_src))).analyze()
            for f in after_res["functions"]:
                static_by_fn.setdefault(f["name"], {})["after"] = f.get("time")
                static_by_fn[f["name"]]["after_fit"] = (f.get("conditional") or [None])[0]
            for f in static["functions"]:
                static_by_fn.setdefault(f["name"], {})["before"] = f.get("time")
        except Exception:
            pass
        sizes_by_fn = {target: [n for n, _ in orig_points]} if target and orig_points else {}
        rows = {}
        try:
            with _quiet():
                rows = bench_changed(source, new_src, changed_names, fn_types, hints, sizes_by_fn, budget=1.5, stdin=stdin)
        except Exception as e:  # noqa
            notes.append(f"per-function benchmark failed: {type(e).__name__}: {e}")
        changed_set = set(changed_names)
        report, per_function, consistency_by_fn = [], [], {}

        def _static_display(nm):
            """`O(n) when <guard>, else O(n²)` when the rewrite kept a guarded fallback."""
            st = static_by_fn.get(nm, {})
            cond = st.get("after_fit")
            if isinstance(cond, dict) and cond.get("worst") and cond.get("otherwise") and cond["worst"] != cond["otherwise"]:
                guard = cond.get("guard") or cond.get("when")
                disp = guard if not cond.get("guard_true_is_worst") else f"not ({guard})"
                return f"{cond['otherwise']} when {disp}, else {cond['worst']}", cond
            return st.get("after"), cond

        for nm in changed_names:
            row = rows.get(nm) or {}
            applied_titles = [c.title for c in applied if c.fn == nm]          # ONLY this function's rewrites
            sk = [x for x in skipped if x["function"] == nm]
            st = static_by_fn.get(nm, {})
            static_display, cond = _static_display(nm)
            base = {"function": nm, "applied": applied_titles, "skipped": sk,
                    "static_before": st.get("before"), "static_after": static_display}
            if row.get("error") or not row.get("a") or not row.get("b"):
                reason = row.get("error") or "no valid inputs"
                report.append({**base, "ratio": None, "spread": None, "n": None, "aa": None, "verdict": reason})
                continue
            verdict, spread, is_claim, _floor = verdict_for(row)
            pf = {"name": nm, "n": row["n"], "orig_ms": row["a"] * 1000, "opt_ms": row["b"] * 1000,
                  "ratio": row["ratio"], "spread": spread, "aa": row["aa"]["ratio"],
                  "verdict": verdict, "claimed": is_claim, "threshold": _floor}
            per_function.append(pf)
            report.append({**base, "ratio": row["ratio"], "spread": spread, "n": row["n"],
                           "orig_ms": pf["orig_ms"], "opt_ms": pf["opt_ms"], "aa": row["aa"]["ratio"],
                           "verdict": verdict})
            # consistency of the static claim vs what was actually measured, PER FUNCTION
            try:
                fo = {"overall": st.get("before") or "O(?)", "functions": [{"name": nm, "time": st.get("before") or "O(?)"}]}
                worst = (cond or {}).get("worst") or st.get("after") or "O(?)"
                fb = {"overall": worst, "functions": [{"name": nm, "time": worst, "conditional": [cond] if cond else []}]}
                consistency_by_fn[nm] = consistency_check(fo, fb, nm, [{"n": row["n"], "speedup": row["ratio"], "significant": is_claim}], None, None)
            except Exception as e:  # noqa
                consistency_by_fn[nm] = {"status": "n/a", "message": f"consistency check failed: {e}"}

        # item 6: EVERY function in the file appears in the report; unchanged ones say why
        for f in static["functions"]:
            nm = f["name"]
            if nm in changed_set:
                continue
            sk = [x for x in skipped if x["function"] == nm]
            rel = [c for c in changes if c.fn == nm and c.status in ("rejected", "inconclusive")]
            if sk:
                reason = f"unchanged - {sk[0]['reason']}"
            elif rel:
                reason = f"unchanged - {rel[0].status}: {rel[0].message[:110]}"
            elif identical:
                reason = "unchanged - already optimal (no rule matched)" if not rejected else "unchanged - no rewrite survived verification"
            else:
                reason = "unchanged - no rule matched"
            report.append({"function": nm, "applied": [], "skipped": sk,
                           "static_before": f.get("time"), "static_after": f.get("time"),
                           "ratio": None, "spread": None, "n": None, "aa": None, "verdict": reason})
        _phase.done("per-function A/B + A/A benchmark")
        out["report"] = report
        out["per_function"] = per_function
        out["consistency_by_fn"] = consistency_by_fn
        out["skipped"] = skipped
        out["changed_count"] = len(changed_names)
        out["measured_count"] = len(per_function)
        out["function_total"] = len(static["functions"])
        out["skipped_count"] = len(skipped)
        # ---- the ONE noise number: control_pct = max |A/A ratio - 1| over the measured functions ----------
        aa_devs = [abs(r["aa_dev"]) for r in rows.values() if r.get("aa_dev") is not None]
        control_pct = max(aa_devs) if aa_devs else None
        out["noise"] = {"control_pct": control_pct,
                        "method": "A/A control: the original timed against a second freshly compiled copy of itself, "
                                  "same protocol (15 rounds, random order, cache cleared, fresh deepcopy of args per call)"}
        for nm, c in consistency_by_fn.items():
            if isinstance(c, dict) and c.get("status") in ("static_mismatch", "static_over_optimistic"):
                infos.append(f"{nm}: {c['message']}")
        out["program"] = None
        if program_fast:
            try:
                with _quiet():
                    out["program"] = compare_programs(source, new_src, stdin, rounds=5)
            except Exception as e:  # noqa
                out["program"] = {"status": "error", "message": str(e), "shown": False}
        if out["program"] and out["program"].get("status") == "original_failed":
            warnings.append(_program_failure_message(out["program"], stdin))
        _phase.done("program comparison (same stdin)")

    # ---- summary: derived only from what actually ran ------------------------------------------------
    items = [{"title": c.title, "status": c.status, "rule": c.rule, "function": c.fn,
              **(c.verification or {"method": "none", "inputs": 0, "valid": 0, "exception_parity": 0})} for c in changes]
    app_items = [i for i in items if i["status"] == "applied"]
    per_candidate_verified = [c for c in applied if c.verification and c.verification.get("method") not in (None, "none")]
    cleanup_only_applied = [c for c in applied if not (c.verification and c.verification.get("method") not in (None, "none"))]
    out["verification"] = {
        "applied": len(applied), "reverted": len(rejected), "suggested": len(suggested), "inconclusive": len(inconclusive),
        "skipped": len(skipped),
        "per_candidate_verified": len(per_candidate_verified),
        "cleanup_only_applied": len(cleanup_only_applied),
        "normal_runs_min": min((i["valid"] for i in app_items), default=None),
        "normal_runs_total": sum(i["valid"] for i in items),
        "both_raised_total": sum(i["exception_parity"] for i in items),
        "items": items,
    }
    fired = {c.rule for c in applied}
    advised = {c.rule for c in suggested}
    out["rules"] = [dict(rl, fired=rl["id"] in fired, suggested=rl["id"] in advised,
                         skipped=any(s["rule"] == rl["id"] for s in skipped)) for rl in RULES]
    out["verification_policy"] = [
        {"class": "O(n!) — factorial or worse", "cap": "n ≤ 7"},
        {"class": "O(2^n) — exponential", "cap": "n ≤ 10"},
        {"class": "O(n³)", "cap": "n ≤ 50"},
        {"class": "O(n²)", "cap": "n ≤ 200"},
        {"class": "O(n log n) and below", "cap": "no cap"},
    ]
    out["known_gaps"] = KNOWN_GAPS
    out["warnings"] = warnings
    out["infos"] = infos
    out["contest_template"] = None if identical else contest_template(new_src)
    # ---- the trust line: ONE number, ONE key.  benchmark_trustworthy is derived from it, nothing else.
    control_pct = (out.get("noise") or {}).get("control_pct")
    if identical:
        trustworthy = None                      # nothing was timed, so there is nothing to trust or distrust
    elif control_pct is None:
        trustworthy = False                     # changed code but the control could not be measured
    else:
        trustworthy = bool(control_pct <= 0.05)
    per_function_all = out.get("per_function") or []
    if identical:
        out.setdefault("report", [
            {"function": f["name"], "applied": [], "skipped": [x for x in skipped if x["function"] == f["name"]],
             "static_before": f.get("time"), "static_after": f.get("time"), "ratio": None, "spread": None,
             "n": None, "aa": None,
             "verdict": (f"unchanged - {[x for x in skipped if x['function'] == f['name']][0]['reason']}"
                         if [x for x in skipped if x["function"] == f["name"]]
                         else "unchanged - no rule matched")}
            for f in static["functions"]])
        out.setdefault("per_function", [])
        out.setdefault("consistency_by_fn", {})
        out.setdefault("changed_count", 0)
        out.setdefault("measured_count", 0)
        out.setdefault("function_total", len(static["functions"]))
        out.setdefault("skipped", skipped)
        out.setdefault("noise", {"control_pct": None, "method": "nothing was timed"})
    best_row = None
    if per_function_all:
        cands = [r for r in per_function_all if r.get("claimed") and r.get("ratio")]
        if cands:
            best_row = max(cands, key=lambda r: r["ratio"])   # picks the ROW to show; its own real ms are displayed
    out["protocol"] = {
        "functions_changed": out.get("changed_count", 0),
        "functions_skipped": out.get("skipped_count", 0),
        "measured_count": out.get("measured_count", 0),
        "function_total": out.get("function_total", 0),
        "stdin_hint": out.get("stdin_hint"),
        "best_function": best_row,
        "control_pct": control_pct,
        "benchmark_trustworthy": trustworthy,
        "trust_reason": ("no code was changed, so nothing was timed" if identical else
                         "the A/A control could not be measured" if control_pct is None else
                         ("A/A control within 5%" if trustworthy else "A/A control outside 5% — timings unreliable")),
        "normal_runs_min": out["verification"]["normal_runs_min"],
        "normal_runs_total": out["verification"]["normal_runs_total"],
        "both_raised_total": out["verification"]["both_raised_total"],
        "converged": bool(out.get("gate", {}).get("converged", True)),
        "final_verification_ok": out["final_verification"]["ok"],
        "final_verification_functions": [f["name"] for f in out["final_verification"]["functions"]],
        "per_candidate_verified": out["verification"].get("per_candidate_verified", 0),
        "cleanup_only_applied": out["verification"].get("cleanup_only_applied", 0),
        "verification_scope": (
            "per-candidate rewrites are differentially tested before applying; "
            "cleanup-only rewrites have no per-candidate differential test and rely on final end-to-end verification of changed functions"
        ),
        "consistency": {nm: c.get("status") for nm, c in (out.get("consistency_by_fn") or {}).items()},
        "has_run_error": bool(out["optimized"].get("run", {}).get("error") or out["original"]["run"].get("error")),
    }
    out["elapsed_ms"] = (time.perf_counter() - t_start) * 1000
    return json.dumps(out, default=str)


def _cx_from_rank(rank):
    if rank >= 100:
        return Cx(fact=True)
    if rank >= 50:
        return Cx(e=max(2, int(rank - 50)))
    return Cx(rank // 10, int(rank % 10))


# --------------------------------------------------------------------------
# Neuro-Symbolic CEGIS Pipeline Orchestration (Pyodide Worker + Python/CLI)
# --------------------------------------------------------------------------
def _change_from_dict(d):
    ch = Change(
        d.get("title", "AI rewrite"),
        d.get("explanation", ""),
        d.get("function", "<module>"),
        d.get("before", ""),
        d.get("after", ""),
        kind=d.get("kind", "synthesis"),
    )
    ch.rule = d.get("rule", "ai_cegis")
    ch.status = d.get("status", "rejected")
    ch.message = d.get("message", "")
    ch.verification = d.get("verification")
    ch.ab = d.get("ab")
    ch.portable = bool(d.get("portable", False))
    ch.portable_note = d.get("portable_note")
    return ch


def build_ai_synthesis_tasks_json(orig_source, base_result_json, mode="smart"):
    """Select candidate functions after deterministic passes and build initial CEGIS tasks + prompts."""
    base = json.loads(base_result_json) if isinstance(base_result_json, str) else base_result_json
    if not base.get("ok"):
        return json.dumps({"tasks": []})
    post_src = (base.get("optimized") or {}).get("code") or orig_source
    try:
        tree = set_parents(ast.parse(post_src))
    except SyntaxError:
        return json.dumps({"tasks": []})
    analyzer = StaticAnalyzer(tree)
    static_post = analyzer.analyze()
    calls = _collect_calls(tree)
    fn_types = {}
    for n in tree.body:
        if isinstance(n, ast.FunctionDef):
            try:
                fn_types[n.name] = infer_param_types(n, tree, calls)
            except Exception:
                fn_types[n.name] = []

    target_fn = base.get("target_function")
    applied_by_fn = collections.defaultdict(list)
    for c in base.get("changes") or []:
        if c.get("status") == "applied" and c.get("function"):
            applied_by_fn[c["function"]].append(c.get("title", c.get("rule", "")))

    # Collect read-only module context (safe imports, immutable constants, and small helpers)
    mod_consts = _immutable_module_consts(tree)
    inline_helpers = _collect_inlineable_helpers(tree, mod_consts)
    ctx_parts = []
    for stmt in tree.body:
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            ctx_parts.append(ast.unparse(stmt))
        elif isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name) and stmt.targets[0].id in mod_consts:
            ctx_parts.append(ast.unparse(stmt))
    base_ctx = "\n".join(ctx_parts)

    fn_stat_map = {f["name"]: f for f in static_post.get("functions") or []}
    bench_fit = (((base.get("optimized") or {}).get("bench") or {}).get("fit") or {}).get("label") or "n/a"

    candidates = []
    for fn_node in [s for s in tree.body if isinstance(s, ast.FunctionDef)]:
        nm = fn_node.name
        if not fn_node.args.args:
            continue
        # Skip tiny single-return helpers unless it IS the primary target function
        if nm in inline_helpers and nm != target_fn:
            continue
        nd = static_nondeterminism(fn_node)
        if nd is not None:
            continue
        pp = purity_problem(fn_node, memo=False, tags=fn_types.get(nm))
        if pp is not None:
            continue
        fstat = fn_stat_map.get(nm) or {}
        rank = fstat.get("rank", 0)
        conds = fstat.get("conditional") or []
        eff_rank = rank
        if conds and isinstance(conds[0], dict) and conds[0].get("rank_other") is not None:
            eff_rank = min(rank, conds[0]["rank_other"])
        was_changed = bool(applied_by_fn.get(nm))
        if mode == "smart":
            # Target functions that either had no deterministic rule match OR still have super-linear / linear loop cost
            if was_changed and eff_rank < 10:
                continue
            if eff_rank == 0 and was_changed:
                continue
            # Also skip trivial O(1) 1-liner functions with no loops/calls
            if rank == 0 and not any(isinstance(x, (ast.For, ast.While, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.Call)) for x in ast.walk(fn_node)):
                continue
        priority = (nm == target_fn, not was_changed, eff_rank, rank)
        candidates.append((priority, fn_node))

    candidates.sort(key=lambda item: item[0], reverse=True)
    tasks = []
    for _, fn_node in candidates[:3]:
        nm = fn_node.name
        helper_ctx = [
            ast.unparse(s) for s in tree.body
            if isinstance(s, ast.FunctionDef) and s.name != nm and s.name in inline_helpers
        ]
        full_ctx = "\n\n".join(p for p in [base_ctx, "\n\n".join(helper_ctx)] if p.strip())
        fstat = fn_stat_map.get(nm) or {}
        task = {
            "fn_name": nm,
            "fn_src": ast.unparse(fn_node),
            "module_context": full_ctx,
            "param_types": fn_types.get(nm, []),
            "static_time": fstat.get("time", "O(?)"),
            "empirical_fit": bench_fit if nm == target_fn else "n/a",
            "applied_deterministic": applied_by_fn.get(nm, []),
        }
        task["initial_messages"] = build_cegis_messages(task, [])
        tasks.append(task)
    return json.dumps({"tasks": tasks, "post_deterministic_source": post_src})


def build_cegis_messages_json(task_json, history_json):
    task = json.loads(task_json) if isinstance(task_json, str) else task_json
    history = json.loads(history_json) if isinstance(history_json, str) else history_json
    return json.dumps(build_cegis_messages(task, history))


def verify_ai_round_json(current_source, fn_name, raw_llm_text, stdin="", hints="", model_label="AI", round_num=1):
    res = verify_ai_round(
        current_source, fn_name, raw_llm_text,
        stdin=stdin or "", hints=hints or "",
        model_label=model_label or "AI", round_num=int(round_num),
    )
    return json.dumps(res, default=str)


def _merge_verification_summary(changes_json, skipped):
    applied = [c for c in changes_json if c.get("status") == "applied"]
    rejected = [c for c in changes_json if c.get("status") == "rejected"]
    suggested = [c for c in changes_json if c.get("status") == "suggested"]
    inconclusive = [c for c in changes_json if c.get("status") == "inconclusive"]
    items = [
        {
            "title": c.get("title", ""),
            "status": c.get("status", ""),
            "rule": c.get("rule", ""),
            "function": c.get("function", "<module>"),
            **(c.get("verification") or {"method": "none", "inputs": 0, "valid": 0, "exception_parity": 0}),
        }
        for c in changes_json
    ]
    app_items = [i for i in items if i["status"] == "applied"]
    per_cand = [c for c in applied if c.get("verification") and c["verification"].get("method") not in (None, "none")]
    cleanup_only = [c for c in applied if not (c.get("verification") and c["verification"].get("method") not in (None, "none"))]
    return {
        "applied": len(applied),
        "reverted": len(rejected),
        "suggested": len(suggested),
        "inconclusive": len(inconclusive),
        "skipped": len(skipped),
        "per_candidate_verified": len(per_cand),
        "cleanup_only_applied": len(cleanup_only),
        "normal_runs_min": min((i["valid"] for i in app_items), default=None),
        "normal_runs_total": sum(i["valid"] for i in items),
        "both_raised_total": sum(i["exception_parity"] for i in items),
        "items": items,
    }


def finalize_ai_pipeline_json(orig_source, final_source, base_result_json, ai_changes_json, ai_meta_json, stdin="", hints=""):
    """Re-verify end-to-end (`orig_source` vs `final_source`), re-benchmark changed functions with A/A control,
    and merge deterministic + AI CEGIS telemetry into the final `PipelineResult` JSON."""
    t_ai_fin = time.perf_counter()
    base = json.loads(base_result_json) if isinstance(base_result_json, str) else copy.deepcopy(base_result_json)
    ai_changes = json.loads(ai_changes_json) if isinstance(ai_changes_json, str) else list(ai_changes_json)
    ai_meta = json.loads(ai_meta_json) if isinstance(ai_meta_json, str) else dict(ai_meta_json)

    post_det_src = (base.get("optimized") or {}).get("code") or orig_source
    all_changes = list(base.get("changes") or []) + ai_changes
    skipped = list(base.get("skipped") or [])

    # Fast path: no AI candidate beat the referee — keep exact deterministic code & benchmarks, attach AI audit trail
    if _same_code(post_det_src, final_source):
        base["changes"] = all_changes
        base["verification"] = _merge_verification_summary(all_changes, skipped)
        fired = {c.get("rule") for c in all_changes if c.get("status") == "applied"}
        advised = {c.get("rule") for c in all_changes if c.get("status") == "suggested"}
        base["rules"] = [
            dict(rl, fired=rl["id"] in fired, suggested=rl["id"] in advised,
                 skipped=any(s["rule"] == rl["id"] for s in skipped))
            for rl in RULES
        ]
        if base.get("protocol"):
            base["protocol"]["normal_runs_total"] = base["verification"]["normal_runs_total"]
            base["protocol"]["both_raised_total"] = base["verification"]["both_raised_total"]
        base["ai_synthesis"] = ai_meta
        base["elapsed_ms"] = (base.get("elapsed_ms") or 0.0) + (time.perf_counter() - t_ai_fin) * 1000
        return json.dumps(base, default=str)

    # At least one AI CEGIS rewrite was accepted: run end-to-end equivalence check against `orig_source`
    tree_orig = set_parents(ast.parse(orig_source))
    analyzer_orig = StaticAnalyzer(tree_orig)
    static_orig = base["original"]["static"]
    calls = _collect_calls(tree_orig)
    fn_types = {n.name: infer_param_types(n, tree_orig, calls) for n in ast.walk(tree_orig) if isinstance(n, ast.FunctionDef)}
    target = base.get("target_function")

    final_ver = {"functions": [], "ok": True}
    old_f = {n.name: ast.dump(n) for n in tree_orig.body if isinstance(n, ast.FunctionDef)}
    new_f = {n.name: ast.dump(n) for n in ast.parse(final_source).body if isinstance(n, ast.FunctionDef)}
    for fname, tags in fn_types.items():
        if fname in old_f and fname in new_f and old_f[fname] != new_f[fname]:
            with _quiet():
                e_cap = _fn_int_cap(analyzer_orig, fname)
                e_exp = _fn_is_exp(analyzer_orig, fname)
                rv = differential_test(orig_source, final_source, fname, tags, n_tests=120, int_cap=e_cap,
                                       budget=1.2, slow=(0.001 if e_exp else 0.01),
                                       hints=hints, source_tree=tree_orig)
            final_ver["functions"].append({
                "name": fname, "inputs": rv["run"], "valid": rv["valid"],
                "exception_parity": rv["exc"], "ok": rv["ok"], "msg": rv["msg"],
            })
            if not rv["ok"]:
                final_ver["ok"] = False

    bad_names = {f["name"] for f in final_ver["functions"] if not f["ok"]}
    if bad_names:
        for c in all_changes:
            if c.get("status") == "applied" and c.get("rule") == "ai_cegis" and c.get("function") in bad_names:
                c["status"] = "rejected"
                bad = next(f for f in final_ver["functions"] if f["name"] == c.get("function"))
                c["message"] = f"reverted by final end-to-end check: {bad['msg']}"
        t_keep = set_parents(ast.parse(final_source))
        t_fallback = set_parents(ast.parse(post_det_src))
        for nm in bad_names:
            fb_fn = next(n for n in t_fallback.body if isinstance(n, ast.FunctionDef) and n.name == nm)
            kp_fn = next(n for n in t_keep.body if isinstance(n, ast.FunctionDef) and n.name == nm)
            kp_fn.body = copy.deepcopy(fb_fn.body)
            kp_fn.decorator_list = copy.deepcopy(fb_fn.decorator_list)
        final_source = dump_src(t_keep)
        if _same_code(post_det_src, final_source):
            ai_meta["accepted_count"] = 0
            return finalize_ai_pipeline_json(orig_source, post_det_src, base, all_changes[len(base.get("changes") or []):], ai_meta, stdin=stdin, hints=hints)

    # Re-run optimized program, static complexity, growth curve, and A/A + A/B per-function benchmark
    r_orig = run_program(orig_source, stdin=stdin)
    r_opt = run_program(final_source, stdin=stdin)
    program_fast = bool(r_orig.ok and r_orig.times and min(r_orig.times) < 1.5)
    orun, nrun = _run_json(r_orig), _run_json(r_opt)
    pt = paired_program_times(orig_source, final_source, stdin=stdin) if (r_orig.ok and r_opt.ok and program_fast) else None
    if pt:
        orun, nrun = _run_json(r_orig, pt[0]), _run_json(r_opt, pt[1])

    tree2 = set_parents(ast.parse(final_source))
    static2 = StaticAnalyzer(tree2).analyze()

    orig_bench_pts = [
        (pt_row["n"], pt_row["t_ms"] / 1000.0)
        for pt_row in (((base.get("original") or {}).get("bench") or {}).get("points") or [])
    ]
    opt_bench = {"points": [], "fit": {"label": "n/a", "r2": 0, "reliable": False}, "error": None}
    if target and orig_bench_pts:
        opt_ns = r_opt.namespace if (r_opt.ok and r_opt.namespace) else load_namespace(final_source)
        if opt_ns is not None and callable(opt_ns.get(target)):
            target_shapes = {}
            try:
                _tfn = next(x for x in ast.walk(tree_orig) if isinstance(x, ast.FunctionDef) and x.name == target)
                target_shapes = shape_map(_tfn, fn_types[target], source_tree=tree_orig)
            except Exception:
                pass
            fcx2 = next((f for f in static2["functions"] if f["name"] == target), None)
            scx2 = _cx_from_rank(fcx2["rank"]) if fcx2 else None
            with _quiet():
                opt_pts, opt_berr = growth_benchmark(
                    opt_ns, target, fn_types[target], scx2,
                    sizes=[n for n, _ in orig_bench_pts], budget=0.35, label="optimized", shapes=target_shapes,
                )
            opt_bench = {"points": [{"n": n, "t_ms": t * 1000} for n, t in opt_pts],
                         "fit": fit_growth(opt_pts), "error": opt_berr}

    changed_names = list(dict.fromkeys(f["name"] for f in final_ver["functions"] if f.get("ok")))
    sizes_by_fn = {target: [n for n, _ in orig_bench_pts]} if target and orig_bench_pts else {}
    with _quiet():
        rows = bench_changed(orig_source, final_source, changed_names, fn_types, hints, sizes_by_fn, budget=1.5, stdin=stdin)

    static_by_fn = {}
    for f in static2["functions"]:
        static_by_fn.setdefault(f["name"], {})["after"] = f.get("time")
        static_by_fn[f["name"]]["after_fit"] = (f.get("conditional") or [None])[0]
    for f in static_orig["functions"]:
        static_by_fn.setdefault(f["name"], {})["before"] = f.get("time")

    def _static_disp(nm):
        st = static_by_fn.get(nm, {})
        cond = st.get("after_fit")
        if isinstance(cond, dict) and cond.get("worst") and cond.get("otherwise") and cond["worst"] != cond["otherwise"]:
            guard = cond.get("guard") or cond.get("when")
            disp = guard if not cond.get("guard_true_is_worst") else f"not ({guard})"
            return f"{cond['otherwise']} when {disp}, else {cond['worst']}", cond
        return st.get("after"), cond

    applied_changes = [c for c in all_changes if c.get("status") == "applied"]
    report, per_function, consistency_by_fn = [], [], {}
    changed_set = set(changed_names)
    for nm in changed_names:
        row = rows.get(nm) or {}
        applied_titles = [c["title"] for c in applied_changes if c.get("function") == nm]
        sk = [x for x in skipped if x["function"] == nm]
        st = static_by_fn.get(nm, {})
        s_disp, cond = _static_disp(nm)
        base_row = {"function": nm, "applied": applied_titles, "skipped": sk,
                    "static_before": st.get("before"), "static_after": s_disp}
        if row.get("error") or not row.get("a") or not row.get("b"):
            report.append({**base_row, "ratio": None, "spread": None, "n": None, "aa": None, "verdict": row.get("error") or "no valid inputs"})
            continue
        verdict, spread, is_claim, _floor = verdict_for(row)
        pf = {"name": nm, "n": row["n"], "orig_ms": row["a"] * 1000, "opt_ms": row["b"] * 1000,
              "ratio": row["ratio"], "spread": spread, "aa": row["aa"]["ratio"],
              "verdict": verdict, "claimed": is_claim, "threshold": _floor}
        per_function.append(pf)
        report.append({**base_row, "ratio": row["ratio"], "spread": spread, "n": row["n"],
                       "orig_ms": pf["orig_ms"], "opt_ms": pf["opt_ms"], "aa": row["aa"]["ratio"], "verdict": verdict})
        fo = {"overall": st.get("before") or "O(?)", "functions": [{"name": nm, "time": st.get("before") or "O(?)"}]}
        worst = (cond or {}).get("worst") or st.get("after") or "O(?)"
        fb = {"overall": worst, "functions": [{"name": nm, "time": worst, "conditional": [cond] if cond else []}]}
        consistency_by_fn[nm] = consistency_check(fo, fb, nm, [{"n": row["n"], "speedup": row["ratio"], "significant": is_claim}], None, None)

    for f in static_orig["functions"]:
        nm = f["name"]
        if nm in changed_set:
            continue
        sk = [x for x in skipped if x["function"] == nm]
        report.append({"function": nm, "applied": [], "skipped": sk,
                       "static_before": f.get("time"), "static_after": f.get("time"),
                       "ratio": None, "spread": None, "n": None, "aa": None, "verdict": "unchanged"})

    aa_devs = [abs(r["aa_dev"]) for r in rows.values() if r.get("aa_dev") is not None]
    control_pct = max(aa_devs) if aa_devs else None
    trustworthy = False if control_pct is None else bool(control_pct <= 0.05)
    best_row = max((r for r in per_function if r.get("claimed") and r.get("ratio")), key=lambda r: r["ratio"], default=None)

    # Filter out stale "No optimizations applicable..." warning from deterministic pass when AI succeeded
    warnings = [w for w in (base.get("warnings") or []) if not w.startswith("No optimizations applicable:")]
    program_measurable = bool(orun["best_ms"] and nrun["best_ms"] and min(orun["best_ms"], nrun["best_ms"]) >= 0.5)
    if not program_measurable and not any("Whole-program runtime is below" in w for w in warnings):
        warnings.append("Whole-program runtime is below ~0.5 ms — dominated by interpreter/timer noise; use the per-size function benchmark instead.")

    base["original"]["run"] = orun
    base["optimized"] = {"code": final_source, "static": static2, "run": nrun, "bench": opt_bench}
    base["changed"] = True
    base["identical"] = False
    base["changed_count"] = len(changed_names)
    base["measured_count"] = len(per_function)
    base["function_total"] = len(static_orig["functions"])
    base["changes"] = all_changes
    base["final_verification"] = final_ver
    base["verification"] = _merge_verification_summary(all_changes, skipped)
    base["report"] = report
    base["per_function"] = per_function
    base["consistency_by_fn"] = consistency_by_fn
    base["output_match"] = bool(r_orig.ok and r_opt.ok and r_orig.stdout == r_opt.stdout)
    base["output_status"] = ("error" if (not r_orig.ok or not r_opt.ok)
                             else "no_output" if (not r_orig.stdout.strip() and not r_opt.stdout.strip())
                             else "identical" if r_orig.stdout == r_opt.stdout else "differs")
    base["program_measurable"] = program_measurable
    base["noise"] = {
        "control_pct": control_pct,
        "method": "A/A control: the original timed against a second freshly compiled copy of itself (15 interleaved rounds)",
    }
    fired = {c.get("rule") for c in applied_changes}
    advised = {c.get("rule") for c in all_changes if c.get("status") == "suggested"}
    base["rules"] = [
        dict(rl, fired=rl["id"] in fired, suggested=rl["id"] in advised,
             skipped=any(s["rule"] == rl["id"] for s in skipped))
        for rl in RULES
    ]
    base["warnings"] = warnings
    base["contest_template"] = contest_template(final_source)
    base["ai_synthesis"] = ai_meta
    base["protocol"] = {
        **(base.get("protocol") or {}),
        "functions_changed": len(changed_names),
        "measured_count": len(per_function),
        "best_function": best_row,
        "control_pct": control_pct,
        "benchmark_trustworthy": trustworthy,
        "trust_reason": ("the A/A control could not be measured" if control_pct is None
                         else ("A/A control within 5%" if trustworthy else "A/A control outside 5% — timings unreliable")),
        "normal_runs_min": base["verification"]["normal_runs_min"],
        "normal_runs_total": base["verification"]["normal_runs_total"],
        "both_raised_total": base["verification"]["both_raised_total"],
        "final_verification_ok": final_ver["ok"],
        "final_verification_functions": [f["name"] for f in final_ver["functions"]],
        "per_candidate_verified": base["verification"]["per_candidate_verified"],
        "consistency": {nm: c.get("status") for nm, c in consistency_by_fn.items()},
    }
    base["elapsed_ms"] = (base.get("elapsed_ms") or 0.0) + (time.perf_counter() - t_ai_fin) * 1000
    return json.dumps(base, default=str)


def openai_compat_complete(messages, base_url="http://localhost:11434/v1", api_key="",
                           model="qwen2.5-coder:7b", temperature=0.2, max_tokens=1600, timeout=45):
    """Zero-dependency OpenAI-compatible `/chat/completions` client (works with Ollama, OpenRouter, Groq, OpenAI, vLLM)."""
    import urllib.request
    url = base_url.rstrip("/")
    if not url.endswith("/chat/completions"):
        url = url + "/chat/completions"
    payload = json.dumps({
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return (((data.get("choices") or [{}])[0].get("message") or {}).get("content")) or ""


def run_cegis_pipeline(source, llm_fn=None, stdin="", hints="", mode="smart", max_rounds=2,
                       model_label="AI", base_url="http://localhost:11434/v1", api_key="", model="qwen2.5-coder:7b"):
    """Full Neuro-Symbolic pipeline: runs deterministic compiler passes first, then up to `max_rounds` of
    counterexample-guided AI synthesis on remaining bottleneck functions."""
    base_json = run_pipeline(source, stdin=stdin, hints=hints)
    base_obj = json.loads(base_json)
    if not base_obj.get("ok"):
        return base_json

    if llm_fn is None:
        llm_fn = lambda msgs: openai_compat_complete(msgs, base_url=base_url, api_key=api_key, model=model)

    plan = json.loads(build_ai_synthesis_tasks_json(source, base_obj, mode=mode))
    tasks = plan.get("tasks") or []
    if not tasks:
        base_obj["ai_synthesis"] = {
            "enabled": True,
            "model": model_label,
            "mode": mode,
            "tasks_considered": 0,
            "rounds_used": 0,
            "candidates_tested": 0,
            "accepted_count": 0,
            "rejected_count": 0,
            "repaired_via_cegis": 0,
            "note": "Deterministic passes already optimized all eligible functions to O(1)/O(log n).",
        }
        return json.dumps(base_obj, default=str)

    current_src = plan["post_deterministic_source"]
    ai_changes = []
    rounds_used = 0
    cands_tested = 0
    accepted_count = 0
    repaired_count = 0

    for task in tasks:
        fn_name = task["fn_name"]
        history = []
        for rnum in range(1, max(1, int(max_rounds)) + 1):
            rounds_used += 1
            msgs = task["initial_messages"] if rnum == 1 else build_cegis_messages(task, history)
            _progress("ai", f"AI CEGIS ({model_label}) proposing `{fn_name}` — round {rnum}/{max_rounds}…", {"fn": fn_name, "round": rnum})
            try:
                raw_reply = llm_fn(msgs)
            except Exception as e:
                ai_meta_err = {
                    "enabled": True, "model": model_label, "mode": mode,
                    "tasks_considered": len(tasks), "rounds_used": rounds_used,
                    "candidates_tested": cands_tested, "accepted_count": accepted_count,
                    "rejected_count": sum(1 for c in ai_changes if c.get("status") == "rejected"),
                    "repaired_via_cegis": repaired_count,
                    "error": f"{type(e).__name__}: {e}",
                }
                return finalize_ai_pipeline_json(source, current_src, base_obj, ai_changes, ai_meta_err, stdin=stdin, hints=hints)

            r_ver = verify_ai_round(
                current_src, fn_name, raw_reply,
                stdin=stdin, hints=hints, model_label=model_label, round_num=rnum,
            )
            cands_tested += r_ver.get("candidates_tested", 0)
            ai_changes.extend(r_ver.get("changes") or [])
            if r_ver.get("accepted"):
                current_src = r_ver["new_source"]
                accepted_count += 1
                if rnum > 1:
                    repaired_count += 1
                break
            if r_ver.get("feedback"):
                history.append(r_ver["feedback"])

    ai_meta = {
        "enabled": True,
        "model": model_label,
        "mode": mode,
        "tasks_considered": len(tasks),
        "rounds_used": rounds_used,
        "candidates_tested": cands_tested,
        "accepted_count": accepted_count,
        "rejected_count": sum(1 for c in ai_changes if c.get("status") == "rejected"),
        "repaired_via_cegis": repaired_count,
    }
    return finalize_ai_pipeline_json(source, current_src, base_obj, ai_changes, ai_meta, stdin=stdin, hints=hints)

