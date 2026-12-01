
# ---- rule library metadata (shown in the UI; nothing here is marketing — see KNOWN_GAPS) ----
RULES = [
    {"id": "algo", "layer": "algorithm", "name": "Algorithm templates",
     "desc": "Maximum-subarray brute force (30 loop shapes) → Kadane; subarray-sum-equals-K (20 loop shapes) → Counter of prefix sums; O(n²) LIS DP (strict & non-strict) → bisect."},
    {"id": "prefix_sum", "layer": "algorithm", "name": "Range sums → prefix array",
     "desc": "sum(a[lo:hi]) and accumulate-loops inside loops → O(1) lookups; covers fixed-size sliding windows. Bounds are proven with a linear-inequality prover or guarded at runtime."},
    {"id": "sort", "layer": "algorithm", "name": "Hand-written sort → Timsort", "desc": "Bubble/insertion/selection patterns."},
    {"id": "count_diff", "layer": "algorithm", "name": "Count difference pairs → running Counter", "desc": "Nested pairs with a[j]-a[i] == k in one pass; ints only, fallback kept."},
    {"id": "reverse_build", "layer": "algorithm", "name": "insert(0) loop → reversed copy", "desc": "Quadratic front insertion → one O(n) reversed copy."},
    {"id": "sliding_window_loop", "layer": "algorithm", "name": "Window-sum inner loop → sliding window + edge guards", "desc": "s = 0; for j in range(i, i+k): s += a[j] per window → O(1) update, O(1) space, exact `k <= 0` / `k > len(a)` guards."},
    {"id": "sliding_window", "layer": "algorithm", "name": "Fixed-size window sums → sliding window", "desc": "sum(a[i:i+k]) per window → O(1) update; keeps the original loop as a fallback only when k >= 1 cannot be proven."},
    {"id": "sliding_extrema", "layer": "algorithm", "name": "Sliding-window max/min → monotonic deque",
     "desc": "O(n·k) window `max(a[i:i+k])` / `min(a[i:i+k])` (and inner-loop extrema) → O(n) monotonic `collections.deque` with exact int/bound guards."},
    {"id": "inline_helper", "layer": "idiom", "name": "Pure helper inlining in loops",
     "desc": "Inlines small non-recursive single-return pure helper calls inside loops to remove call-frame overhead and expose patterns to algorithmic rules."},
    {"id": "loop_fusion", "layer": "idiom", "name": "Single-use comprehension fusion",
     "desc": "Fuses adjacent producer→consumer list comprehensions when the intermediate list is dead and element expressions are not recomputed."},
    {"id": "dead_branch", "layer": "idiom", "name": "Reachability / constant dead-branch elimination", "desc": "Linear integer facts from loop bounds, earlier `if C: return/raise` guards, asserts, and unmutated module constants prove guards true/false; dead branches are removed."},
    {"id": "dead_code", "layer": "idiom", "name": "Unused pure variables", "desc": "Pure assignments (and mutation-only statements on them) that are never read."},
    {"id": "pairs", "layer": "algorithm", "name": "Pair search → hash", "desc": "Two-sum, duplicate detection, pair counting."},
    {"id": "memo", "layer": "algorithm", "name": "Memoization", "desc": "Overlapping recursion → lru_cache."},
    {"id": "prime", "layer": "algorithm", "name": "√n trial division", "desc": "Primality loops."},
    {"id": "divisor", "layer": "algorithm", "name": "Divisor loop → O(√n) paired trial division", "desc": "Divisor count, divisor sum, proper-divisor sum, and divisor list → O(√n) `math.isqrt` pairing."},
    {"id": "gcd", "layer": "algorithm", "name": "Divisor scan / subtractive Euclid → math.gcd", "desc": "Upward/downward common-divisor loops and subtractive Euclidean loops → O(log n) C `math.gcd`."},
    {"id": "order_dedup", "layer": "algorithm", "name": "Order-preserving dedupe & intersection → dict.fromkeys", "desc": "`x not in res` / `x in b and x not in res` → O(n) C `dict.fromkeys` + `set`."},
    {"id": "dp_rolling", "layer": "algorithm", "name": "1D DP tabulation → O(log n) recurrence / O(1)-space scalars", "desc": "2-term linear recurrences → O(log n) fast doubling / matrix exponentiation; general 2-state 1D DP → O(1)-space rolling scalars."},
    {"id": "membership", "layer": "algorithm", "name": "List membership → set", "desc": "`x in list` inside loops."},
    {"id": "shadow_set", "layer": "algorithm", "name": "Shadow set", "desc": "Order-preserving dedupe."},
    {"id": "counter", "layer": "algorithm", "name": "count() in loop → Counter", "desc": "Frequency lookups."},
    {"id": "nested_eq", "layer": "algorithm", "name": "Nested equality scan → set", "desc": "for x: for y: if x == y."},
    {"id": "hoist", "layer": "algorithm", "name": "Loop-invariant hoisting", "desc": "max/min/sum/sorted of an unchanged list."},
    {"id": "deque", "layer": "algorithm", "name": "list queue → deque", "desc": "pop(0) / insert(0)."},
    {"id": "closed_form", "layer": "algorithm", "name": "Closed forms", "desc": "Arithmetic series, sum of squares, repeated multiply."},
    {"id": "strjoin", "layer": "algorithm", "name": "String += in loop → join", "desc": "Quadratic copying."},
    {"id": "direct_join", "layer": "algorithm", "name": "Concat loop → ''.join", "desc": "s = s + c forms."},
    {"id": "manual_seq_eq", "layer": "idiom", "name": "Index loop → ==", "desc": "Element-wise comparison loops."},
    {"id": "dead_len", "layer": "idiom", "name": "Dead length guards", "desc": "len(a) != len(b) when b derives from a."},
    {"id": "canon_reverse", "layer": "idiom", "name": "Canonicalize copies/reversals", "desc": "append-gathers, reversed index lists → list(x) / list(reversed(x))."},
    {"id": "canon_revrange", "layer": "idiom", "name": "Sorted index list → reversed range", "desc": "list(range(n)); sort(reverse=True) → range(n-1,-1,-1)."},
    {"id": "canon_diagonal", "layer": "algorithm", "name": "Diagonal nested loop → single loop", "desc": "for i: for j: if i == j: … → one O(n) pass."},
    {"id": "palindrome_general", "layer": "algorithm", "name": "Palindrome idiom (provenance-based)", "desc": "A == B where A, B derive from one sequence with opposite orientation → root == root[::-1]; hoists through copies."},
    {"id": "bracket_balance", "layer": "idiom", "name": "Bracket / Dyck loop → C string scan",
     "desc": "Counter or stack bracket-matching loops (`<>`, `()`, `[]`, `{}`) → O(1) parity/endpoint checks + C `count`/`replace`/`find` scan."},
    {"id": "char_check", "layer": "idiom", "name": "Character-set loop → C lstrip / fastsearch",
     "desc": "Per-character membership validation loops over strings → C-level `lstrip` / substring search."},
    {"id": "linear_scan", "layer": "idiom", "name": "Linear max/min/count/find → C builtins",
     "desc": "Manual `max`/`min` scans, element-equality counting, and first-index search loops → `max`/`min`/`.count()`/`.find()`/`.index()`."},
    {"id": "cleanup", "layer": "idiom", "name": "Cleanup", "desc": "if X: return True/False → return X; temp-before-return; unused pure assignments."},
    {"id": "idioms", "layer": "idiom", "name": "Loop idioms", "desc": "append→comprehension, accumulate→sum, flag→any."},
    {"id": "fast_io", "layer": "advisory", "name": "Fast input() (advice only)", "desc": "Never applied automatically: sys.stdin.readline keeps the newline and returns '' at EOF."},
]

KNOWN_GAPS = [
    "Algorithm templates cover max-subarray, subarray-sum-equals-K, LIS, fixed-window sums, and sliding-window max/min (monotonic deque) — not arbitrary graph/DP/greedy problems.",
    "Reachability reasoning uses linear integer facts and unmutated module constants only. It cannot prove k >= 0 from nothing — an unvalidated parameter keeps a live fallback branch, reported as conditional complexity.",
    "Join rewrites are kept even when CPython shows no gain (CPython hides quadratic str concatenation); their PyPy benefit is not measured here.",
    "No deferred-modulo, bulk stdin/stdout rewriting, or general recursion → iteration conversion.",
    "No PyPy / Numba / Cython backends. Nothing here is benchmarked on a JIT.",
    "Prefix sums are exact for ints; float data can differ in the last bits.",
    "Verification is randomized + domain-aware differential testing on bounded inputs, not a formal SMT proof.",
]



# ==========================================================================
# Canonicalization + cleanup layer
#   derivation tracking (copy / reversal provenance), reversed-index shapes,
#   equal-index nested loops, generalized palindrome collapse, dead/unused code.
# ==========================================================================

def mutated_names(scope):
    out = set()
    for n in ast.walk(scope):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in MUTATING_METHODS and isinstance(n.func.value, ast.Name):
            out.add(n.func.value.id)
        if isinstance(n, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            tg = n.targets if isinstance(n, ast.Assign) else [n.target]
            for t in tg:
                if isinstance(t, (ast.Subscript, ast.Attribute)):
                    base = t
                    while isinstance(base, (ast.Subscript, ast.Attribute)):
                        base = base.value
                    if isinstance(base, ast.Name):
                        out.add(base.id)
            if isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name):
                out.add(n.target.id)
        if isinstance(n, ast.Delete):
            out |= set().union(*[node_names(t) for t in n.targets]) if n.targets else set()
    return out


def _load_count(scope, name):
    return sum(1 for n in ast.walk(scope) if isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Load))


def _derive_expr(e):
    """expr -> (base_name, 'copy'|'reverse') if expr is a pure copy / reversal of a name."""
    if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id in ("list", "tuple") and len(e.args) == 1 and not e.keywords:
        a = e.args[0]
        if isinstance(a, ast.Name):
            return (a.id, "copy")
        if isinstance(a, ast.Call) and is_name(a.func, "reversed") and len(a.args) == 1 and isinstance(a.args[0], ast.Name):
            return (a.args[0].id, "reverse")
        return _derive_expr(a)
    if isinstance(e, ast.Subscript) and isinstance(e.value, ast.Name) and isinstance(e.slice, ast.Slice):
        s = e.slice
        if s.lower is None and s.upper is None:
            if s.step is None:
                return (e.value.id, "copy")
            if isinstance(s.step, ast.UnaryOp) and isinstance(s.step.op, ast.USub) and is_const_int(s.step.operand) and s.step.operand.value == 1:
                return (e.value.id, "reverse")
            if is_const_int(s.step) and s.step.value == -1:
                return (e.value.id, "reverse")
    if isinstance(e, ast.ListComp) and len(e.generators) == 1 and not e.generators[0].ifs:
        g = e.generators[0]
        if isinstance(g.target, ast.Name) and is_name(e.elt, g.target.id):
            if isinstance(g.iter, ast.Name):
                return (g.iter.id, "copy")
            if isinstance(g.iter, ast.Call) and is_name(g.iter.func, "reversed") and len(g.iter.args) == 1 and isinstance(g.iter.args[0], ast.Name):
                return (g.iter.args[0].id, "reverse")
    return None


def _char_list(scope, name):
    """name is assigned once from a comprehension / list() over a string-typed expression (elements are 1-char strings)."""
    for n in ast.walk(scope):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and is_name(n.targets[0], name):
            v = n.value
            src = None
            if isinstance(v, ast.ListComp) and len(v.generators) == 1 and isinstance(v.generators[0].target, ast.Name) and is_name(v.elt, v.generators[0].target.id):
                src = v.generators[0].iter
            elif isinstance(v, ast.Call) and is_name(v.func, "list") and len(v.args) == 1:
                src = v.args[0]
            if src is None:
                return False
            if isinstance(src, ast.Call) and isinstance(src.func, ast.Attribute) and src.func.attr in ("lower", "upper", "strip", "casefold", "replace"):
                return True
            if isinstance(src, ast.Name):
                tags = _CURRENT_FN_TYPES.get(scope.name) if isinstance(scope, ast.FunctionDef) else None
                params = [a.arg for a in scope.args.args] if isinstance(scope, ast.FunctionDef) else []
                return bool(tags and src.id in params and tags[params.index(src.id)] == "str")
    return False


def _derive_join(e, scope):
    if isinstance(e, ast.Call) and isinstance(e.func, ast.Attribute) and e.func.attr == "join" and isinstance(e.func.value, ast.Constant) \
            and e.func.value.value == "" and len(e.args) == 1:
        a = e.args[0]
        if isinstance(a, ast.Name) and _char_list(scope, a.id):
            return (a.id, "copy")
        if isinstance(a, ast.Call) and is_name(a.func, "reversed") and len(a.args) == 1 and isinstance(a.args[0], ast.Name) and _char_list(scope, a.args[0].id):
            return (a.args[0].id, "reverse")
        if isinstance(a, ast.Subscript) and isinstance(a.value, ast.Name) and _char_list(scope, a.value.id):
            d = _derive_expr(a)
            if d:
                return d
    return None


def derivations(scope):
    """var -> (base, kind) for single-assignment variables whose base is never mutated/rebound."""
    counts = _scope_assign_counts(scope)
    mut = mutated_names(scope)
    params = {a.arg for a in scope.args.args} if isinstance(scope, ast.FunctionDef) else set()
    out = {}
    for n in ast.walk(scope):
        if not (isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)):
            continue
        v = n.targets[0].id
        if counts.get(v, 0) != 1 or v in mut:
            continue
        d = _derive_expr(n.value) or _derive_join(n.value, scope)
        if d is None:
            continue
        base = d[0]
        if base in mut or (counts.get(base, 0) > 1) or (base in params and counts.get(base, 0) > 0):
            continue
        out[v] = d
    return out


def resolve_chain(name, der):
    chain = [(name, 0)]
    seen = {name}
    par = 0
    while name in der:
        base, kind = der[name]
        if base in seen:
            break
        par ^= 1 if kind == "reverse" else 0
        name = base
        seen.add(name)
        chain.append((name, par))
    return chain


def same_length(a, b, der):
    ca = {n for n, _ in resolve_chain(a, der)}
    return any(n in ca for n, _ in resolve_chain(b, der))


def _seq_evidence(scope, name, tags=None):
    for n in ast.walk(scope):
        if isinstance(n, ast.Subscript) and is_name(n.value, name):
            return True
        if isinstance(n, ast.Call) and is_name(n.func, "len") and n.args and is_name(n.args[0], name):
            return True
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and is_name(n.func.value, name) and n.func.attr in (
                "lower", "upper", "strip", "split", "isalnum", "isalpha", "sort", "index", "count", "join", "replace"):
            return True
    if tags and isinstance(scope, ast.FunctionDef):
        params = [a.arg for a in scope.args.args]
        if name in params and tags[params.index(name)] in ("str", "list", "strlist"):
            return True
    return False


# ---- reversed-range recognisers ------------------------------------------------------
def _len_target(e, alias):
    if isinstance(e, ast.Call) and is_name(e.func, "len") and len(e.args) == 1 and isinstance(e.args[0], ast.Name):
        return e.args[0].id
    if isinstance(e, ast.Name) and e.id in alias:
        return alias[e.id]
    return None


def _is_plain_range_len(e, alias):
    """range(len(L)) -> L"""
    if isinstance(e, ast.Call) and is_name(e.func, "range") and len(e.args) == 1 and not e.keywords:
        return _len_target(e.args[0], alias)
    return None


def rev_range_target(e, alias):
    """Does e iterate len(L)-1 .. 0 ?  Returns L or None."""
    if isinstance(e, ast.Call) and is_name(e.func, "range") and len(e.args) == 3 and not e.keywords:
        a0, a1, a2 = e.args
        neg1 = (isinstance(a2, ast.UnaryOp) and isinstance(a2.op, ast.USub) and is_const_int(a2.operand) and a2.operand.value == 1)
        if neg1 and isinstance(a1, ast.UnaryOp) and isinstance(a1.op, ast.USub) and is_const_int(a1.operand) and a1.operand.value == 1:
            if isinstance(a0, ast.BinOp) and isinstance(a0.op, ast.Sub) and is_const_int(a0.right) and a0.right.value == 1:
                return _len_target(a0.left, alias)
    if isinstance(e, ast.Call) and is_name(e.func, "reversed") and len(e.args) == 1:
        return _is_plain_range_len(e.args[0], alias)
    if isinstance(e, ast.Call) and is_name(e.func, "sorted") and len(e.args) == 1 and len(e.keywords) == 1 and e.keywords[0].arg == "reverse" \
            and isinstance(e.keywords[0].value, ast.Constant) and e.keywords[0].value.value is True:
        return _is_plain_range_len(e.args[0], alias)
    if isinstance(e, ast.Subscript) and isinstance(e.slice, ast.Slice) and e.slice.lower is None and e.slice.upper is None:
        st = e.slice.step
        if (is_const_int(st) and st.value == -1) or (isinstance(st, ast.UnaryOp) and isinstance(st.op, ast.USub) and is_const_int(st.operand) and st.operand.value == 1):
            inner = e.value
            if isinstance(inner, ast.Call) and is_name(inner.func, "list") and len(inner.args) == 1:
                inner = inner.args[0]
            return _is_plain_range_len(inner, alias)
    if isinstance(e, ast.Call) and is_name(e.func, "list") and len(e.args) == 1:
        return rev_range_target(e.args[0], alias)
    return None


def _index_list_range_arg(v):
    """`list(range(E))` or `[i for i in range(E)]` -> E, else None."""
    if isinstance(v, ast.Call) and is_name(v.func, "list") and len(v.args) == 1 and not v.keywords:
        r = v.args[0]
        if isinstance(r, ast.Call) and is_name(r.func, "range") and len(r.args) == 1 and not r.keywords:
            return r.args[0]
    if isinstance(v, ast.ListComp) and len(v.generators) == 1 and not v.generators[0].ifs:
        g = v.generators[0]
        if isinstance(g.target, ast.Name) and is_name(v.elt, g.target.id) and isinstance(g.iter, ast.Call) and is_name(g.iter.func, "range") \
                and len(g.iter.args) == 1 and not g.iter.keywords:
            return g.iter.args[0]
    return None


def _is_list_var(scope, name):
    if _scope_assign_counts(scope).get(name, 0) != 1:
        return False
    if isinstance(scope, ast.FunctionDef) and name in {a.arg for a in scope.args.args}:
        return False
    for n in ast.walk(scope):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and is_name(n.targets[0], name):
            v = n.value
            return isinstance(v, (ast.List, ast.ListComp)) or (isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and v.func.id in ("list", "sorted"))
    return False


def _rev_src(scope, L):
    return f"{L}[::-1]" if _is_list_var(scope, L) else f"list(reversed({L}))"


def _named_rev_range(name, lst, upto, scope, alias):
    """`name` is a reversed index range of L built in statement list `lst` before index `upto`:
       name = <rev-range expr>              or
       name = list(range(len(L))) ; name.sort(reverse=True) | name.reverse()
       Returns (L, [stmts_to_remove]) or None.  `name` must have no other uses in scope."""
    assign = None
    sort_stmt = None
    for s in lst[:upto]:
        if isinstance(s, ast.Assign) and len(s.targets) == 1 and is_name(s.targets[0], name):
            assign, sort_stmt = s, None
        elif assign is not None and isinstance(s, ast.Expr) and isinstance(s.value, ast.Call) and isinstance(s.value.func, ast.Attribute) \
                and is_name(s.value.func.value, name):
            c = s.value
            if c.func.attr == "reverse" and not c.args:
                sort_stmt = s
            elif c.func.attr == "sort" and not c.args and len(c.keywords) == 1 and c.keywords[0].arg == "reverse" \
                    and isinstance(c.keywords[0].value, ast.Constant) and c.keywords[0].value.value is True:
                sort_stmt = s
            else:
                return None
    if assign is None:
        return None
    other_uses = _load_count(scope, name) - (1 if sort_stmt is not None else 0) - 1  # minus the for-iter use
    if other_uses != 0 or _scope_assign_counts(scope).get(name, 0) != 1:
        return None
    if sort_stmt is None:
        L = rev_range_target(assign.value, alias)
        return (L, [assign]) if L else None
    E = _index_list_range_arg(assign.value)
    if E is not None:
        L = _len_target(E, alias)
        if L:
            return (L, [assign, sort_stmt])
    return None


# ---- C1/C2: build-by-append / reversed gather → list(...) ---------------------------------
def t_canon_reverse(tree):
    changes = []
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        alias = len_aliases(scope)
        der = derivations(scope)
        for node in ast.walk(scope):
            for _, lst in iter_stmt_lists(node):
                for k, s in enumerate(lst):
                    if _enclosing_function(s) is not fn:
                        continue
                    # form A: rev = [L[i] for i in R]   (after idiom pass)   form B: rev = []; for i in R: rev.append(L[i])
                    target = iter_expr = elt = loop_var = None
                    region = [s]
                    if isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name) and isinstance(s.value, ast.ListComp) \
                            and len(s.value.generators) == 1 and not s.value.generators[0].ifs and isinstance(s.value.generators[0].target, ast.Name):
                        target = s.targets[0].id
                        g = s.value.generators[0]
                        iter_expr, elt, loop_var = g.iter, s.value.elt, g.target.id
                    elif isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name) and isinstance(s.value, ast.List) \
                            and not s.value.elts and k + 1 < len(lst) and isinstance(lst[k + 1], ast.For):
                        lp = lst[k + 1]
                        target = s.targets[0].id
                        if isinstance(lp.target, ast.Name) and len(lp.body) == 1 and not lp.orelse and isinstance(lp.body[0], ast.Expr) \
                                and isinstance(lp.body[0].value, ast.Call) and call_name(lp.body[0].value) == ".append" \
                                and is_name(lp.body[0].value.func.value, target) and len(lp.body[0].value.args) == 1:
                            iter_expr, elt, loop_var = lp.iter, lp.body[0].value.args[0], lp.target.id
                            region = [s, lp]
                    if target is None or iter_expr is None:
                        continue
                    new_expr = None
                    remove = []
                    # gather L[i] over reversed index range
                    if isinstance(elt, ast.Subscript) and isinstance(elt.value, ast.Name) and is_name(elt.slice, loop_var):
                        L = elt.value.id
                        if isinstance(iter_expr, ast.Name):
                            got = _named_rev_range(iter_expr.id, lst, k, scope, alias)
                            if got and (got[0] == L or same_length(got[0], L, der)):
                                remove = got[1]
                                new_expr = _rev_src(scope, L)
                        elif rev_range_target(iter_expr, alias) == L:
                            new_expr = _rev_src(scope, L)
                        elif _is_plain_range_len(iter_expr, alias) == L:
                            new_expr = f"list({L})"
                    elif is_name(elt, loop_var):
                        if isinstance(iter_expr, ast.Name):
                            new_expr = f"list({iter_expr.id})"
                        elif isinstance(iter_expr, ast.Call) and is_name(iter_expr.func, "reversed") and len(iter_expr.args) == 1 and isinstance(iter_expr.args[0], ast.Name):
                            new_expr = f"list(reversed({iter_expr.args[0].id}))"
                    if new_expr is None:
                        continue
                    new_stmt = ast.parse(f"{target} = {new_expr}").body[0]
                    before = _stmts_src(remove + region) if remove else _stmts_src(region)
                    changes.append(("canon", fn.name if fn else None, (lst, region, remove, new_stmt), Change(
                        f"Canonicalize construction of `{target}` → `{new_expr}`",
                        "Element-by-element gathering (optionally through a reversed index list) is the same as a single C-level copy/reversal. "
                        "This exposes the provenance of the sequence to later rules.",
                        fn.name if fn else "<module>", before, ast.unparse(new_stmt), kind="constant")))
        # Copy-chain collapse: `a = list(X)` / `tuple(X)` followed by `b = list(a)` / `tuple(a)` where `a` is read nowhere else
        counts = _scope_assign_counts(scope)
        mut = mutated_names(scope)
        for node in ast.walk(scope):
            for _, lst in iter_stmt_lists(node):
                for k in range(len(lst) - 1):
                    s1, s2 = lst[k], lst[k + 1]
                    if _enclosing_function(s1) is not fn:
                        continue
                    if not (isinstance(s1, ast.Assign) and len(s1.targets) == 1 and isinstance(s1.targets[0], ast.Name)
                            and isinstance(s2, ast.Assign) and len(s2.targets) == 1 and isinstance(s2.targets[0], ast.Name)):
                        continue
                    a, b = s1.targets[0].id, s2.targets[0].id
                    if counts.get(a, 0) != 1 or a in mut or _load_count(scope, a) != 1:
                        continue
                    if not (isinstance(s1.value, ast.Call) and isinstance(s1.value.func, ast.Name) and s1.value.func.id in ("list", "tuple")
                            and len(s1.value.args) == 1 and not s1.value.keywords and isinstance(s1.value.args[0], ast.Name)):
                        continue
                    if not (isinstance(s2.value, ast.Call) and isinstance(s2.value.func, ast.Name) and s2.value.func.id in ("list", "tuple")
                            and len(s2.value.args) == 1 and not s2.value.keywords and is_name(s2.value.args[0], a)):
                        continue
                    X = s1.value.args[0].id
                    outer_ctor = s2.value.func.id
                    new_stmt = ast.parse(f"{b} = {outer_ctor}({X})").body[0]
                    changes.append(("replace_pair", fn.name if fn else None, (lst, k, new_stmt), Change(
                        f"Collapse redundant copy `{a}` → `{b} = {outer_ctor}({X})`",
                        f"`{a}` is only created to be immediately copied into `{b}`.",
                        fn.name if fn else "<module>", _stmts_src([s1, s2]), ast.unparse(new_stmt), kind="constant")))
    return changes


def apply_canon(tree, payload):
    lst, region, remove, new_stmt = payload
    idx = next(i for i, s in enumerate(lst) if s is region[0])
    lst[idx:idx + len(region)] = [new_stmt]
    for r in remove:
        for i, s in enumerate(lst):
            if s is r:
                del lst[i]
                break


# ---- C3: index list sorted descending, only iterated → range(n-1, -1, -1) ----------------
def t_canon_revrange(tree):
    changes = []
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        for node in ast.walk(scope):
            for _, lst in iter_stmt_lists(node):
                for k in range(len(lst) - 1):
                    a, b = lst[k], lst[k + 1]
                    if _enclosing_function(a) is not fn:
                        continue
                    if not (isinstance(a, ast.Assign) and len(a.targets) == 1 and isinstance(a.targets[0], ast.Name)):
                        continue
                    name = a.targets[0].id
                    v = a.value
                    E_node = _index_list_range_arg(v)
                    if E_node is None:
                        continue
                    if not (isinstance(b, ast.Expr) and isinstance(b.value, ast.Call) and isinstance(b.value.func, ast.Attribute)
                            and is_name(b.value.func.value, name) and b.value.func.attr == "sort" and not b.value.args
                            and len(b.value.keywords) == 1 and b.value.keywords[0].arg == "reverse"
                            and isinstance(b.value.keywords[0].value, ast.Constant) and b.value.keywords[0].value.value is True):
                        continue
                    # every other use must be `for _ in name`
                    ok = True
                    for n in ast.walk(scope):
                        if isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Load):
                            p = getattr(n, "_parent", None)
                            if p is b.value.func:
                                continue
                            if not (isinstance(p, ast.For) and p.iter is n):
                                ok = False
                    if not ok or name in mutated_names(scope) - {name} and False:
                        continue
                    E = ast.unparse(E_node)
                    new_stmt = ast.parse(f"{name} = range({E} - 1, -1, -1)").body[0]
                    changes.append(("replace_pair", fn.name if fn else None, (lst, k, new_stmt), Change(
                        f"`{name}` = sorted descending index list → `range({E} - 1, -1, -1)`",
                        "Building a list of indices and sorting it (O(n log n), O(n) memory) just to iterate downwards is a lazy reversed range.",
                        fn.name if fn else "<module>", _stmts_src([a, b]), ast.unparse(new_stmt), kind="constant")))
    return changes


# ---- C4: nested loops that only act on the diagonal i == j --------------------------------
class _Rename(ast.NodeTransformer):
    def __init__(self, old, new):
        self.old, self.new = old, new

    def visit_Name(self, node):
        if node.id == self.old:
            return ast.copy_location(ast.Name(id=self.new, ctx=node.ctx), node)
        return node


def t_canon_diagonal(tree):
    changes = []
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        alias = len_aliases(scope)
        der = derivations(scope)
        for outer in [n for n in ast.walk(scope) if isinstance(n, ast.For)]:
            if _enclosing_function(outer) is not fn or outer.orelse or len(outer.body) != 1:
                continue
            inner = outer.body[0]
            if not (isinstance(inner, ast.For) and not inner.orelse and len(inner.body) == 1 and isinstance(inner.body[0], ast.If)):
                continue
            if not (isinstance(outer.target, ast.Name) and isinstance(inner.target, ast.Name)):
                continue
            i, j = outer.target.id, inner.target.id
            r1, r2 = _range_args(outer.iter), _range_args(inner.iter)
            if not (r1 and r2 and is_const_int(r1[0]) and r1[0].value == 0 and is_const_int(r2[0]) and r2[0].value == 0):
                continue
            iff = inner.body[0]
            if iff.orelse:
                continue
            t = iff.test
            rest = None
            if isinstance(t, ast.Compare) and len(t.ops) == 1 and isinstance(t.ops[0], ast.Eq) and {ast.unparse(t.left), ast.unparse(t.comparators[0])} == {i, j}:
                rest = None
            elif isinstance(t, ast.BoolOp) and isinstance(t.op, ast.And) and len(t.values) >= 2:
                g = t.values[0]
                if isinstance(g, ast.Compare) and len(g.ops) == 1 and isinstance(g.ops[0], ast.Eq) and {ast.unparse(g.left), ast.unparse(g.comparators[0])} == {i, j}:
                    rest = t.values[1] if len(t.values) == 2 else ast.BoolOp(op=ast.And(), values=t.values[1:])
                else:
                    continue
            else:
                continue
            body = iff.body
            if {i, j} & names_written(ast.Module(body=body, type_ignores=[])):
                continue
            if any(isinstance(n, (ast.Break, ast.Continue)) for b in body for n in ast.walk(b)):
                continue
            N1, N2 = r1[1], r2[1]
            A, B = _len_target(N1, alias), _len_target(N2, alias)
            if A and B and (A == B or same_length(A, B, der)):
                bound = ast.unparse(N1)
            else:
                bound = f"min({ast.unparse(N1)}, {ast.unparse(N2)})"
            new_body = [_Rename(j, i).visit(copy.deepcopy(b)) for b in body]
            if rest is not None:
                new_body = [ast.If(test=_Rename(j, i).visit(copy.deepcopy(rest)), body=new_body, orelse=[])]
            new_loop = ast.For(target=ast.Name(id=i, ctx=ast.Store()), iter=ast.parse(f"range({bound})", mode="eval").body, body=new_body, orelse=[])
            new_loop = ast.fix_missing_locations(ast.copy_location(new_loop, outer))
            new_loop.type_comment = None
            lst, k = _parent_stmt_list(outer)
            if lst is None:
                continue
            changes.append(("replace_stmt", fn.name if fn else None, (lst, k, [new_loop]), Change(
                "Nested loop that only acts on the diagonal (i == j) → single loop",
                "The inner loop does nothing except when i == j, so the O(n²) scan is a single O(n) pass over the shared index."
                + ("" if "min(" in bound else " Lengths are provably equal, so the bound is the plain length."),
                fn.name if fn else "<module>", ast.unparse(outer), ast.unparse(new_loop))))
    return changes


# ---- C5: generalized palindrome collapse -------------------------------------------------
def _common_root(a, b, der):
    ca = resolve_chain(a, der)
    cb = resolve_chain(b, der)
    pos = {n: p for n, p in cb}
    for n, p in ca:
        if n in pos:
            return n, p, pos[n]
    return None, None, None


def t_palindrome_general(tree, fn_types=None):
    """Fully collapse palindrome constructions in a function body.
    Supported shape: `return A == B` (or `if A != B: return False / return True`)
    where A and B are derived from one common root sequence by pure copies/reversals.
    Collapses the entire construction down to `return root == root[::-1]` and removes the
    intermediate assignments when they are pure, single-assignment and never read elsewhere."""
    changes = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        der = derivations(fn)
        for node in ast.walk(fn):
            for _, lst in iter_stmt_lists(node):
                for k, s in enumerate(lst):
                    if _enclosing_function(s) is not fn:
                        continue
                    if not (isinstance(s, ast.Return) and isinstance(s.value, ast.Compare)
                            and len(s.value.ops) == 1 and isinstance(s.value.ops[0], (ast.Eq, ast.NotEq))):
                        continue
                    cmp = s.value
                    negate = isinstance(cmp.ops[0], ast.NotEq)
                    L, R = cmp.left, cmp.comparators[0]
                    # normalize: `R = X[::-1]` means reversed copy of X
                    R_name = None
                    if isinstance(R, ast.Subscript) and isinstance(R.value, ast.Name) and isinstance(R.slice, ast.Slice):
                        sl = R.slice
                        step = sl.step
                        reversed_slice = (sl.lower is None and sl.upper is None
                                          and (is_const_int(step) and step.value == -1
                                               or (isinstance(step, ast.UnaryOp) and isinstance(step.op, ast.USub) and is_const_int(step.operand) and step.operand.value == 1)))
                        if reversed_slice:
                            R_name = R.value.id
                    elif isinstance(R, ast.Name):
                        R_name = R.id
                    if R_name is None or not isinstance(L, ast.Name):
                        continue
                    root, pa, pb = _common_root(L.id, R_name, der)
                    if root is None or pa == pb:
                        continue
                    # propagate the collapse target down to the outermost common pure-copy ancestor
                    while root in der:
                        base, kind = der[root]
                        if kind != "copy":
                            break
                        root = base
                    names = set()
                    for v in (L.id, R_name):
                        names |= {n for n, _ in resolve_chain(v, der)}
                    names.discard(root)
                    if not names:
                        continue
                    # chain-assign statement indices (pure single assignments to chain names)
                    removable_idx = []
                    for idx, st in enumerate(lst):
                        if idx == k:
                            continue
                        if not (isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name)):
                            continue
                        nm = st.targets[0].id
                        if nm not in names:
                            continue
                        if not _pure(st.value):
                            continue
                        removable_idx.append(idx)
                    removable_idx = sorted(i for i in removable_idx if i < k)
                    if not removable_idx:
                        # nothing removable — minimal collapse of the comparison
                        new = ast.parse(f"return {root} {'!=' if negate else '=='} {root}[::-1]").body[0]
                        changes.append(("replace_region", fn.name, (lst, k, 1, [new], []), Change(
                            "Sequence compared with its own reversal → palindrome idiom",
                            f"`{L.id}` and `{R.id if isinstance(R, ast.Name) else R_name}` are copies of `{root}` with opposite orientation.",
                            fn.name, _stmts_src([s]), ast.unparse(new))))
                        continue
                    # every Load of a chain name must be:
                    #   - inside the return statement (will be replaced), or
                    #   - inside the value of a chain-assign (it will be deleted)
                    safe = True
                    for nm in names:
                        for n in ast.walk(fn):
                            if not (isinstance(n, ast.Name) and n.id == nm and isinstance(n.ctx, ast.Load)):
                                continue
                            anc = getattr(n, "_parent", None)
                            inside_return = False
                            seen = set()
                            while anc is not None and id(anc) not in seen:
                                seen.add(id(anc))
                                if anc is s:
                                    inside_return = True
                                    break
                                anc = getattr(anc, "_parent", None)
                            if inside_return:
                                continue
                            anc = getattr(n, "_parent", None)
                            seen = set()
                            inside_assign = False
                            while anc is not None and id(anc) not in seen:
                                seen.add(id(anc))
                                if isinstance(anc, ast.Assign) and len(anc.targets) == 1 and isinstance(anc.targets[0], ast.Name):
                                    if anc.targets[0].id in names:
                                        inside_assign = True
                                        break
                                anc = getattr(anc, "_parent", None)
                            if not inside_assign:
                                safe = False
                                break
                        if not safe:
                            break
                    # no statements other than the return referencing a chain name before the return
                    bad = False
                    region_start = min(removable_idx)
                    for idx, q in enumerate(lst[region_start:k]):
                        q_idx = region_start + idx
                        if q_idx in removable_idx:
                            continue
                        if node_names(q) & names:
                            bad = True
                            break
                    if bad:
                        continue
                    new = ast.parse(f"return {root} {'!=' if negate else '=='} {root}[::-1]").body[0]
                    before_src = _stmts_src(lst[region_start:k + 1])
                    changes.append(("replace_multi", fn.name, (lst, region_start, k, removable_idx, [new], []), Change(
                        "Palindrome construction collapsed → root == root[::-1]",
                        f"`{L.id}` and `{R.id if isinstance(R, ast.Name) else R_name}` are pure copies/reversals of `{root}` — the intermediate lists and the one O(n) scan are removed.",
                        fn.name, before_src, ast.unparse(new))))

        # Two-pointer `while l < r:` (`b3`, `HE/72`) & mirror-index `for i in range(...)` (`HE/48`) palindrome loops
        alias = len_aliases(fn)
        for _, lst in _iter_owned_stmt_lists(fn):
            # A) Two-pointer `l, r = 0, len(s) - 1` (or 2 assigns) + `while l < r: if s[l] != s[r]: return False; l += 1; r -= 1`
            for k in range(len(lst) - 1):
                if in_generated_fallback(lst[k]):
                    continue
                l_nm = r_nm = seq_p = None
                init_cnt = 0
                # 1-stmt tuple init: `l, r = 0, len(s) - 1`
                s0 = lst[k]
                if (isinstance(s0, ast.Assign) and len(s0.targets) == 1 and isinstance(s0.targets[0], ast.Tuple)
                        and len(s0.targets[0].elts) == 2 and all(isinstance(e, ast.Name) for e in s0.targets[0].elts)
                        and isinstance(s0.value, ast.Tuple) and len(s0.value.elts) == 2):
                    e0, e1 = s0.value.elts
                    if is_const_int(e0) and e0.value == 0 and isinstance(e1, ast.BinOp) and isinstance(e1.op, ast.Sub) and is_const_int(e1.right) and e1.right.value == 1:
                        cand_s = None
                        if isinstance(e1.left, ast.Call) and is_name(e1.left.func, "len") and len(e1.left.args) == 1 and isinstance(e1.left.args[0], ast.Name):
                            cand_s = e1.left.args[0].id
                        elif isinstance(e1.left, ast.Name) and e1.left.id in alias:
                            cand_s = alias[e1.left.id]
                        if cand_s:
                            l_nm, r_nm, seq_p, init_cnt = s0.targets[0].elts[0].id, s0.targets[0].elts[1].id, cand_s, 1
                # 2-stmt scalar init: `l = 0; r = len(s) - 1` (either order)
                if seq_p is None and k + 2 <= len(lst) - 1:
                    sa, sb = lst[k], lst[k + 1]
                    if (isinstance(sa, ast.Assign) and len(sa.targets) == 1 and isinstance(sa.targets[0], ast.Name)
                            and isinstance(sb, ast.Assign) and len(sb.targets) == 1 and isinstance(sb.targets[0], ast.Name)):
                        for z_st, r_st in ((sa, sb), (sb, sa)):
                            if is_const_int(z_st.value) and z_st.value == 0 and isinstance(r_st.value, ast.BinOp) and isinstance(r_st.value.op, ast.Sub) and is_const_int(r_st.value.right) and r_st.value.right.value == 1:
                                cand_s = None
                                if isinstance(r_st.value.left, ast.Call) and is_name(r_st.value.left.func, "len") and len(r_st.value.left.args) == 1 and isinstance(r_st.value.left.args[0], ast.Name):
                                    cand_s = r_st.value.left.args[0].id
                                elif isinstance(r_st.value.left, ast.Name) and r_st.value.left.id in alias:
                                    cand_s = alias[r_st.value.left.id]
                                if cand_s:
                                    l_nm, r_nm, seq_p, init_cnt = z_st.targets[0].id, r_st.targets[0].id, cand_s, 2
                                    break
                if seq_p is None or k + init_cnt >= len(lst):
                    continue
                w_st = lst[k + init_cnt]
                if not (isinstance(w_st, ast.While) and not w_st.orelse and len(w_st.body) == 3
                        and len({l_nm, r_nm, seq_p}) == 3):
                    continue
                wt = w_st.test
                if not (isinstance(wt, ast.Compare) and len(wt.ops) == 1 and isinstance(wt.ops[0], (ast.Lt, ast.LtE))
                        and is_name(wt.left, l_nm) and is_name(wt.comparators[0], r_nm)):
                    continue
                checks_mid = isinstance(wt.ops[0], ast.LtE)
                wb0, wb1, wb2 = w_st.body
                if not (isinstance(wb0, ast.If) and not wb0.orelse and len(wb0.body) == 1
                        and isinstance(wb0.body[0], ast.Return) and isinstance(wb0.body[0].value, ast.Constant)
                        and wb0.body[0].value.value is False):
                    continue
                ct = wb0.test
                if not (isinstance(ct, ast.Compare) and len(ct.ops) == 1 and isinstance(ct.ops[0], ast.NotEq)):
                    continue
                cL, cR = ct.left, ct.comparators[0]
                sub_ok = (
                    (isinstance(cL, ast.Subscript) and is_name(cL.value, seq_p) and is_name(cL.slice, l_nm)
                     and isinstance(cR, ast.Subscript) and is_name(cR.value, seq_p) and is_name(cR.slice, r_nm))
                    or (isinstance(cL, ast.Subscript) and is_name(cL.value, seq_p) and is_name(cL.slice, r_nm)
                        and isinstance(cR, ast.Subscript) and is_name(cR.value, seq_p) and is_name(cR.slice, l_nm))
                )
                step_ok = (
                    (_is_inc1(wb1, l_nm) and _is_dec1(wb2, r_nm))
                    or (_is_dec1(wb1, r_nm) and _is_inc1(wb2, l_nm))
                )
                if not (sub_ok and step_ok):
                    continue
                has_ret_true = (
                    k + init_cnt + 1 < len(lst)
                    and isinstance(lst[k + init_cnt + 1], ast.Return)
                    and isinstance(lst[k + init_cnt + 1].value, ast.Constant)
                    and lst[k + init_cnt + 1].value.value is True
                )
                total_len = init_cnt + 1 + (1 if has_ret_true else 0)
                after_p = _live_after_in_scope(fn, lst, k + total_len, start_idx=k)
                if {l_nm, r_nm} & after_p:
                    continue
                pal_expr = f"{seq_p} == {seq_p}[::-1]"
                fast_pal = f"return {pal_expr}" if has_ret_true else f"if not ({pal_expr}):\n    return False"
                orig_pal = [copy.deepcopy(x) for x in lst[k:k + total_len]]
                guard_p = (
                    f"isinstance({seq_p}, (str, bytes, bytearray)) or "
                    f"(isinstance({seq_p}, (list, tuple)) and set(map(type, {seq_p})) <= {{int, str, bytes, bool}})"
                )
                guarded_pal = ast.fix_missing_locations(ast.If(
                    test=ast.parse(guard_p, mode="eval").body,
                    body=ast.parse(fast_pal).body,
                    orelse=orig_pal,
                ))
                changes.append(("replace_region", fn.name, (lst, k, total_len, [guarded_pal], []), Change(
                    f"Two-pointer palindrome loop → `{seq_p} == {seq_p}[::-1]`",
                    f"Replaces O(n) per-element Python index comparisons with CPython's C buffer slice reversal + `memcmp` equality (preserving odd-midpoint `NaN` semantics).",
                    fn.name, _stmts_src(lst[k:k + total_len]), ast.unparse(guarded_pal), kind="constant")))
                break

            # B) Mirror-index `for i in range(len(s))` or `range(len(s) // 2)`: `if s[i] != s[len(s) - 1 - i]: return False` (`HE/48`)
            for k, f_st in enumerate(lst):
                if in_generated_fallback(f_st) or not (isinstance(f_st, ast.For) and isinstance(f_st.target, ast.Name) and not f_st.orelse and len(f_st.body) == 1):
                    continue
                iv = f_st.target.id
                if not (isinstance(f_st.iter, ast.Call) and is_name(f_st.iter.func, "range") and len(f_st.iter.args) == 1 and not f_st.iter.keywords):
                    continue
                r_bound = f_st.iter.args[0]
                iff_m = f_st.body[0]
                if not (isinstance(iff_m, ast.If) and not iff_m.orelse and len(iff_m.body) == 1
                        and isinstance(iff_m.body[0], ast.Return) and isinstance(iff_m.body[0].value, ast.Constant)
                        and iff_m.body[0].value.value is False
                        and isinstance(iff_m.test, ast.Compare) and len(iff_m.test.ops) == 1 and isinstance(iff_m.test.ops[0], ast.NotEq)):
                    continue
                mL, mR = iff_m.test.left, iff_m.test.comparators[0]
                if not (isinstance(mL, ast.Subscript) and isinstance(mL.value, ast.Name)
                        and isinstance(mR, ast.Subscript) and is_name(mR.value, mL.value.id)):
                    continue
                seq_m = mL.value.id
                if seq_m == iv:
                    continue
                # Check range bound is `len(seq_m)` (full) or `len(seq_m) // 2` (half)
                full_m = _is_len_of(r_bound, seq_m, alias)
                half_m = (
                    not full_m and isinstance(r_bound, ast.BinOp) and isinstance(r_bound.op, ast.FloorDiv)
                    and _is_len_of(r_bound.left, seq_m, alias) and is_const_int(r_bound.right) and r_bound.right.value == 2
                )
                if not (full_m or half_m):
                    continue
                # Check mirror slices: one side is `i`, other is `len(seq_m) - 1 - i` / `len(seq_m) - i - 1` / `-1 - i` / `-(i + 1)` / `~i`
                sl_a, sl_b = mL.slice, mR.slice
                other_sl = sl_b if is_name(sl_a, iv) else (sl_a if is_name(sl_b, iv) else None)
                if other_sl is None:
                    continue
                os_s = ast.unparse(other_sl).replace(" ", "")
                valid_mirrors = {
                    f"len({seq_m})-1-{iv}", f"len({seq_m})-{iv}-1", f"(len({seq_m})-1)-{iv}",
                    f"-1-{iv}", f"-({iv}+1)", f"-(1+{iv})", f"~{iv}",
                }
                for al_nm, al_arr in alias.items():
                    if al_arr == seq_m:
                        valid_mirrors.update({f"{al_nm}-1-{iv}", f"{al_nm}-{iv}-1", f"({al_nm}-1)-{iv}"})
                if os_s not in valid_mirrors:
                    continue
                has_ret_true = (
                    k + 1 < len(lst) and isinstance(lst[k + 1], ast.Return)
                    and isinstance(lst[k + 1].value, ast.Constant) and lst[k + 1].value.value is True
                )
                total_len = 1 + (1 if has_ret_true else 0)
                if iv in _live_after_in_scope(fn, lst, k + total_len, start_idx=k):
                    continue
                pal_expr = f"{seq_m} == {seq_m}[::-1]"
                fast_pal = f"return {pal_expr}" if has_ret_true else f"if not ({pal_expr}):\n    return False"
                orig_pal = [copy.deepcopy(x) for x in lst[k:k + total_len]]
                guard_m = (
                    f"isinstance({seq_m}, (str, bytes, bytearray)) or "
                    f"(isinstance({seq_m}, (list, tuple)) and set(map(type, {seq_m})) <= {{int, str, bytes, bool}})"
                )
                guarded_pal = ast.fix_missing_locations(ast.If(
                    test=ast.parse(guard_m, mode="eval").body,
                    body=ast.parse(fast_pal).body,
                    orelse=orig_pal,
                ))
                changes.append(("replace_region", fn.name, (lst, k, total_len, [guarded_pal], []), Change(
                    f"Mirror-index palindrome loop → `{seq_m} == {seq_m}[::-1]`",
                    f"Collapses the O(n) character-by-character mirror comparison loop into C-level `{seq_m} == {seq_m}[::-1]`.",
                    fn.name, _stmts_src(lst[k:k + total_len]), ast.unparse(guarded_pal), kind="constant")))
                break
    return changes


def _comp_elt_cannot_raise(lc: ast.ListComp) -> bool:
    """True iff `lc.elt` cannot raise any exception not already raised by `lc.generators`."""
    bound = set()
    guard_exprs = set()
    for g in lc.generators:
        bound |= names_written(g.target)
        for cond in g.ifs:
            for sub in ast.walk(cond):
                if isinstance(sub, ast.expr):
                    guard_exprs.add(ast.unparse(sub))

    def _safe(e):
        if isinstance(e, ast.Constant):
            return True
        if isinstance(e, ast.Name):
            return e.id in bound
        if ast.unparse(e) in guard_exprs and not any(
            isinstance(x, (ast.Call, ast.NamedExpr, ast.Yield, ast.YieldFrom, ast.Await)) for x in ast.walk(e)
        ):
            return True
        if isinstance(e, (ast.Tuple, ast.List)):
            return all(_safe(x) for x in e.elts)
        return False

    return _safe(lc.elt)


def t_cleanup(tree):
    changes = []
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        counts = _scope_assign_counts(scope)
        for node in ast.walk(scope):
            for _, lst in iter_stmt_lists(node):
                for k, s in enumerate(lst):
                    if _enclosing_function(s) is not fn:
                        continue
                    if isinstance(s, ast.If) and _is_guard_test(s.test):
                        continue
                    nxt = lst[k + 1] if k + 1 < len(lst) else None
                    # K1: if X: return True / return False  -> return X
                    if (isinstance(s, ast.If) and not s.orelse and len(s.body) == 1 and isinstance(s.body[0], ast.Return)
                            and isinstance(s.body[0].value, ast.Constant) and isinstance(s.body[0].value.value, bool)
                            and isinstance(nxt, ast.Return) and isinstance(nxt.value, ast.Constant) and isinstance(nxt.value.value, bool)
                            and nxt.value.value != s.body[0].value.value):
                        test_copy = copy.deepcopy(s.test)
                        if s.body[0].value.value is True:
                            val_node = test_copy if _is_boolish(test_copy) else ast.Call(
                                func=ast.Name(id="bool", ctx=ast.Load()), args=[test_copy], keywords=[])
                        else:
                            val_node = ast.UnaryOp(op=ast.Not(), operand=test_copy)
                        new = ast.fix_missing_locations(ast.Return(value=val_node))
                        changes.append(("replace_pair", fn.name if fn else None, (lst, k, new), Change(
                            "Boolean branch → direct return", "`if X: return True` followed by `return False` is just `return X`.",
                            fn.name if fn else "<module>", _stmts_src([s, nxt]), ast.unparse(new), kind="constant")))
                        continue
                    # K2a: `x = [safe_elt for ...]; return len(x)` -> `return sum(1 for ...)` (avoids O(k) list/tuple allocation)
                    if (isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name)
                            and isinstance(s.value, ast.ListComp) and _comp_elt_cannot_raise(s.value)
                            and isinstance(nxt, ast.Return) and isinstance(nxt.value, ast.Call)
                            and is_name(nxt.value.func, "len") and len(nxt.value.args) == 1 and not nxt.value.keywords
                            and is_name(nxt.value.args[0], s.targets[0].id)
                            and counts.get(s.targets[0].id, 0) == 1 and _load_count(scope, s.targets[0].id) == 1):
                        gen = ast.GeneratorExp(elt=ast.Constant(value=1), generators=copy.deepcopy(s.value.generators))
                        new = ast.fix_missing_locations(ast.Return(value=ast.Call(
                            func=ast.Name(id="sum", ctx=ast.Load()), args=[gen], keywords=[])))
                        changes.append(("replace_pair", fn.name if fn else None, (lst, k, new), Change(
                            "Count list comprehension → `sum(1 for ...)`",
                            "Counts matching items directly in C without allocating an intermediate list or per-item tuples.",
                            fn.name if fn else "<module>", _stmts_src([s, nxt]), ast.unparse(new), kind="constant")))
                        continue
                    # K2: x = expr ; return x   (x used nowhere else)
                    if (isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name)
                            and isinstance(nxt, ast.Return) and is_name(nxt.value, s.targets[0].id)
                            and counts.get(s.targets[0].id, 0) == 1 and _load_count(scope, s.targets[0].id) == 1):
                        new = ast.Return(value=s.value)
                        changes.append(("replace_pair", fn.name if fn else None, (lst, k, new), Change(
                            "Temporary before return removed", "The value is returned immediately; the temporary is not used anywhere else.",
                            fn.name if fn else "<module>", _stmts_src([s, nxt]), ast.unparse(new), kind="constant")))
                        continue
                    # K4: `if C: x = E1; else: x = E2` -> ternary expression `x = E1 if C else E2`
                    if (isinstance(s, ast.If) and len(s.body) == 1 and len(s.orelse) == 1
                            and isinstance(s.body[0], ast.Assign) and isinstance(s.orelse[0], ast.Assign)
                            and len(s.body[0].targets) == 1 and len(s.orelse[0].targets) == 1
                            and isinstance(s.body[0].targets[0], ast.Name) and isinstance(s.orelse[0].targets[0], ast.Name)
                            and s.body[0].targets[0].id == s.orelse[0].targets[0].id):
                        vname = s.body[0].targets[0].id
                        e1, e2 = ast.unparse(s.body[0].value), ast.unparse(s.orelse[0].value)
                        if e1 == e2:
                            new_val = copy.deepcopy(s.body[0].value) if _pure(s.test) else ast.IfExp(
                                test=copy.deepcopy(s.test), body=copy.deepcopy(s.body[0].value), orelse=copy.deepcopy(s.orelse[0].value))
                        else:
                            new_val = ast.IfExp(
                                test=copy.deepcopy(s.test), body=copy.deepcopy(s.body[0].value), orelse=copy.deepcopy(s.orelse[0].value))
                        new = ast.fix_missing_locations(ast.Assign(targets=[ast.Name(id=vname, ctx=ast.Store())], value=new_val))
                        new_src = ast.unparse(new)
                        changes.append(("replace_stmt", fn.name if fn else None, (lst, k, [new]), Change(
                            "Single-assignment if/else → conditional expression",
                            f"Both branches only assign `{vname}`.",
                            fn.name if fn else "<module>", ast.unparse(s), new_src, kind="constant")))
                        continue
                    # K5: `flag = A == B` followed by `if A != B: flag = False` -> redundant check removed
                    if (isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name)
                            and isinstance(s.value, ast.Compare) and len(s.value.ops) == 1 and isinstance(s.value.ops[0], ast.Eq)
                            and isinstance(nxt, ast.If) and not nxt.orelse and len(nxt.body) == 1
                            and isinstance(nxt.body[0], ast.Assign) and len(nxt.body[0].targets) == 1
                            and is_name(nxt.body[0].targets[0], s.targets[0].id)
                            and isinstance(nxt.body[0].value, ast.Constant) and nxt.body[0].value.value is False
                            and isinstance(nxt.test, ast.Compare) and len(nxt.test.ops) == 1 and isinstance(nxt.test.ops[0], ast.NotEq)):
                        p1 = {ast.unparse(s.value.left), ast.unparse(s.value.comparators[0])}
                        p2 = {ast.unparse(nxt.test.left), ast.unparse(nxt.test.comparators[0])}
                        if p1 == p2:
                            changes.append(("replace_pair", fn.name if fn else None, (lst, k, copy.deepcopy(s)), Change(
                                "Redundant mismatch check removed",
                                f"`{s.targets[0].id}` is already `False` whenever `{ast.unparse(nxt.test)}` holds.",
                                fn.name if fn else "<module>", _stmts_src([s, nxt]), ast.unparse(s), kind="constant")))
                            continue
                    # K6: `if len(X) == 0: return True` right before `return X == X[::-1]` -> redundant (empty sequence equals its reverse)
                    if (isinstance(s, ast.If) and not s.orelse and len(s.body) == 1 and isinstance(s.body[0], ast.Return)
                            and isinstance(s.body[0].value, ast.Constant) and s.body[0].value.value is True
                            and isinstance(s.test, ast.Compare) and len(s.test.ops) == 1 and isinstance(s.test.ops[0], ast.Eq)
                            and isinstance(s.test.left, ast.Call) and is_name(s.test.left.func, "len") and len(s.test.left.args) == 1
                            and isinstance(s.test.left.args[0], ast.Name) and is_const_int(s.test.comparators[0]) and s.test.comparators[0].value == 0
                            and isinstance(nxt, ast.Return) and isinstance(nxt.value, ast.Compare) and len(nxt.value.ops) == 1
                            and isinstance(nxt.value.ops[0], ast.Eq) and is_name(nxt.value.left, s.test.left.args[0].id)
                            and ast.unparse(nxt.value.comparators[0]) == f"{s.test.left.args[0].id}[::-1]"):
                        changes.append(("replace_pair", fn.name if fn else None, (lst, k, copy.deepcopy(nxt)), Change(
                            "Redundant empty-length guard removed",
                            f"For any sequence with `len({s.test.left.args[0].id}) == 0`, `{s.test.left.args[0].id} == {s.test.left.args[0].id}[::-1]` is already `True`.",
                            fn.name if fn else "<module>", _stmts_src([s, nxt]), ast.unparse(nxt), kind="constant")))
                        continue
                    # K3: unused pure assignment — moved to t_dead_code (phase 4); skip here
                    if False:
                        name = s.targets[0].id
                        if fn is None and name in _all_names(tree) and any(isinstance(n, ast.FunctionDef) and name in node_names(n) for n in ast.walk(tree)):
                            continue
                        mut_only = []
                        other = False
                        for n in ast.walk(scope):
                            if isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Load):
                                p = getattr(n, "_parent", None)
                                pp = getattr(p, "_parent", None)
                                ppp = getattr(pp, "_parent", None)
                                if (isinstance(p, ast.Attribute) and isinstance(pp, ast.Call) and pp.func is p and isinstance(ppp, ast.Expr)
                                        and p.attr in ("sort", "reverse", "append", "extend", "clear") and all(_pure(a) for a in pp.args)):
                                    mut_only.append(ppp)
                                else:
                                    other = True
                        if other or counts.get(name, 0) != 1:
                            continue
                        if isinstance(scope, ast.FunctionDef) and name in {a.arg for a in scope.args.args}:
                            continue
                        if any(isinstance(n, (ast.Global, ast.Nonlocal)) for n in ast.walk(scope)):
                            continue
                        region = [s] + mut_only
                        changes.append(("remove_stmts", fn.name if fn else None, (scope, region), Change(
                            f"Unused variable `{name}` removed",
                            "The value is pure (no side effects) and never read after the preceding rewrites made it redundant.",
                            fn.name if fn else "<module>", _stmts_src(region), "# removed", kind="constant")))
    return changes


def apply_remove_stmts(tree, payload):
    scope, region = payload
    ids = {id(r) for r in region}
    for node in ast.walk(scope):
        for field, lst in iter_stmt_lists(node):
            new_list = [s for s in lst if id(s) not in ids]
            if new_list:
                lst[:] = new_list
            elif field == "orelse":
                lst[:] = []  # empty orelse is valid (loop/if has no else)
            else:
                lst[:] = [ast.Pass()]  # body must not be empty


# ==========================================================================
# Algorithmic additions
# ==========================================================================
def _step_vars(x):
    return [a for a in ("count", "total", "c", "k", "found", "best") for a in x] if isinstance(x, list) else []

# ---- S1: subarray-sum-equals-K via Counter prefix sums ----------------------



# ---- S2: fixed-window maximum sum → sliding window --------------------------
def _match_window_update(upd, sv):
    """`if s > best: best = s` | `best = max(best, s)` | `best = max(s, best)`  -> best name"""
    if (isinstance(upd, ast.If) and not upd.orelse and len(upd.body) == 1 and isinstance(upd.test, ast.Compare)
            and len(upd.test.ops) == 1 and isinstance(upd.test.ops[0], ast.Gt) and is_name(upd.test.left, sv)
            and isinstance(upd.test.comparators[0], ast.Name)):
        b = upd.test.comparators[0].id
        a = upd.body[0]
        if isinstance(a, ast.Assign) and len(a.targets) == 1 and is_name(a.targets[0], b) and is_name(a.value, sv):
            return b
    if (isinstance(upd, ast.Assign) and len(upd.targets) == 1 and isinstance(upd.targets[0], ast.Name)
            and isinstance(upd.value, ast.Call) and is_name(upd.value.func, "max") and len(upd.value.args) == 2 and not upd.value.keywords):
        b = upd.targets[0].id
        if {ast.unparse(x) for x in upd.value.args} == {b, sv}:
            return b
    return None




def t_count_diff_pairs(tree):
    """for i: for j>i: if a[j] - a[i] == k: c += 1  ->  one pass with a Counter of earlier values.
    Exact for all integer k (k = 0 and negatives included thanks to the sign-dependent lookup)."""
    changes = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        alias = len_aliases(fn)
        for node in ast.walk(fn):
            for _, lst in iter_stmt_lists(node):
                for k, s in enumerate(lst):
                    if not (isinstance(s, ast.For) and isinstance(s.target, ast.Name) and not s.orelse and len(s.body) == 1):
                        continue
                    if _enclosing_function(s) is not fn:
                        continue
                    i_name = s.target.id
                    A = _is_plain_range_len(s.iter, alias)
                    if A is None:
                        continue
                    inner = s.body[0]
                    if not (isinstance(inner, ast.For) and isinstance(inner.target, ast.Name) and not inner.orelse and len(inner.body) == 1):
                        continue
                    j_name = inner.target.id
                    ib = _range_args(inner.iter)
                    if not (ib and isinstance(ib[0], ast.BinOp) and isinstance(ib[0].op, ast.Add)
                            and is_name(ib[0].left, i_name) and is_const_int(ib[0].right) and ib[0].right.value == 1):
                        continue
                    iff = inner.body[0]
                    if not (isinstance(iff, ast.If) and not iff.orelse and len(iff.body) == 1 and isinstance(iff.test, ast.Compare)):
                        continue
                    cmp = iff.test
                    if not (len(cmp.ops) == 1 and isinstance(cmp.ops[0], ast.Eq)):
                        continue
                    L, R = cmp.left, cmp.comparators[0]
                    if not (isinstance(L, ast.BinOp) and isinstance(L.op, ast.Sub) and isinstance(L.left, ast.Subscript)
                            and is_name(L.left.value, A) and is_name(L.left.slice, j_name)
                            and isinstance(L.right, ast.Subscript) and is_name(L.right.value, A) and is_name(L.right.slice, i_name)):
                        continue
                    # the difference is a[j] - a[i]; for a_i - a_j, flip the sign of the lookup
                    sign = 1
                    if not (isinstance(R, ast.Name) and True):
                        if is_const_int(R):
                            sign = 1
                    K = R
                    act = iff.body[0]
                    if not (isinstance(act, ast.AugAssign) and isinstance(act.op, ast.Add) and is_const_int(act.value) and act.value.value == 1):
                        continue
                    C = act.target.id if isinstance(act.target, ast.Name) else None
                    if C is None or C in (A, i_name, j_name):
                        continue
                    # K must be loop-invariant and independent of the match: it may not use the loop
                    # indices, the counter, or the array (else the Counter lookup is wrong)
                    if (node_names(K) & {i_name, j_name, C}) or (A in node_names(K)) or not _is_pure_expr(K):
                        continue
                    # R may be a negative constant (a[j] - a[i] == -2) -> lookup x + 2
                    kexpr = ast.unparse(K)
                    k_is_name = isinstance(K, ast.Name)
                    used = _all_names(tree)
                    seen, x = _fresh("seen_diff", used), _fresh("x_diff", used)
                    # a[j] - a[i] == K  =>  earlier value a[i] == a[j] - K
                    body = (f"{seen} = {{}}\nfor {x} in {A}:\n    {C} += {seen}.get({x} - ({kexpr}), 0)\n"
                            f"    {seen}[{x}] = {seen}.get({x}, 0) + 1")
                    fast = ast.parse(body).body
                    fallback = copy.deepcopy(s)
                    guard = INTSAFE.format(var=A) + (f" and type({ast.unparse(K)}) is int" if k_is_name else "")
                    wrapped = [ast.fix_missing_locations(ast.If(test=ast.parse(guard, mode="eval").body, body=fast, orelse=[fallback]))]
                    changes.append(("replace_stmt", fn.name, (lst, k, wrapped), Change(
                        "Count value-difference pairs → running Counter (ints only, fallback kept)",
                        f"Pairs with `{A}[{j_name}] - {A}[{i_name}] == {kexpr}` can be counted in one pass: keep a dict of values seen so far and add "
                        f"`seen[x - ({kexpr})]` for each element. Works for k = 0, k < 0 and duplicates. Exact for ints; "
                        "non-int items fall back to the original nested loop.",
                        fn.name, ast.unparse(s), _stmts_src(wrapped))))
    return changes


def t_reverse_build(tree):
    """res = [] ; for x in items: res.insert(0, x)  ->  res = list(reversed(items))."""
    changes = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        stmts = fn.body
        for k in range(len(stmts) - 1):
            init, lp = stmts[k], stmts[k + 1]
            if not (isinstance(init, ast.Assign) and len(init.targets) == 1 and isinstance(init.targets[0], ast.Name)
                    and isinstance(init.value, ast.List) and not init.value.elts):
                continue
            res = init.targets[0].id
            if not (isinstance(lp, ast.For) and isinstance(lp.target, ast.Name) and not lp.orelse and len(lp.body) == 1
                    and isinstance(lp.body[0], ast.Expr) and isinstance(lp.body[0].value, ast.Call)
                    and call_name(lp.body[0].value) == ".insert"):
                continue
            call = lp.body[0].value
            if not (is_name(call.func.value, res) and len(call.args) == 2 and is_const_int(call.args[0]) and call.args[0].value == 0
                    and is_name(call.args[1], lp.target.id)):
                continue
            if not isinstance(lp.iter, ast.Name):
                continue
            fast = ast.parse(f"{res} = list(reversed({lp.iter.id}))").body[0]
            guarded = ast.If(test=ast.parse(f"isinstance({lp.iter.id}, (list, tuple))", mode="eval").body,
                             body=[fast], orelse=[init, lp])
            changes.append(("replace_pair", fn.name, (stmts, k, ast.fix_missing_locations(guarded)), Change(
                "Repeated insert(0) → one reversed copy (list/tuple input, fallback kept)",
                f"`{res}.insert(0, x)` shifts every element on each iteration (O(n²)). For list/tuple input the reversed copy is built once in O(n); "
                f"any other iterable keeps the original loop.",
                fn.name, _stmts_src([init, lp]), ast.unparse(guarded))))
    return changes


def t_sliding_window_loop(tree):
    """for i in range(len(a) - k + 1):
           s = 0
           for j in range(i, i + k): s += a[j]
           <best = max(best, s)>
       return best
    -> edge guards + O(n) time / O(1) extra space sliding window.
    Guards are exact: for k <= 0 every window sum is 0 (empty inner range), for k > len(a) the loop never runs."""
    changes = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        alias = len_aliases(fn)
        counts = _scope_assign_counts(fn)
        mut = mutated_names(fn)
        stmts = fn.body
        for idx, lp in enumerate(stmts):
            if not (isinstance(lp, ast.For) and isinstance(lp.target, ast.Name) and not lp.orelse and len(lp.body) == 3):
                continue
            it = lp.iter
            if not (isinstance(it, ast.Call) and is_name(it.func, "range") and not it.keywords):
                continue
            args = list(it.args)
            if len(args) == 2 and is_const_int(args[0]) and args[0].value == 0:
                args = args[1:]
            if len(args) != 1:
                continue
            stop = args[0]
            if not (isinstance(stop, ast.BinOp) and isinstance(stop.op, ast.Add) and is_const_int(stop.right) and stop.right.value == 1
                    and isinstance(stop.left, ast.BinOp) and isinstance(stop.left.op, ast.Sub)):
                continue
            arr = _len_target(stop.left.left, alias)
            K = stop.left.right
            if arr is None or not _is_pure_expr(K):
                continue
            iv = lp.target.id
            init, inner, upd = lp.body
            if not (isinstance(init, ast.Assign) and len(init.targets) == 1 and isinstance(init.targets[0], ast.Name)
                    and is_const_int(init.value) and init.value.value == 0):
                continue
            sv = init.targets[0].id
            if not (isinstance(inner, ast.For) and isinstance(inner.target, ast.Name) and not inner.orelse and len(inner.body) == 1):
                continue
            ra = _range_args(inner.iter)
            jv = inner.target.id
            if not (ra and is_name(ra[0], iv) and isinstance(ra[1], ast.BinOp) and isinstance(ra[1].op, ast.Add)
                    and is_name(ra[1].left, iv) and ast.unparse(ra[1].right) == ast.unparse(K)):
                continue
            b0 = inner.body[0]
            if isinstance(b0, ast.AugAssign) and isinstance(b0.op, ast.Add) and is_name(b0.target, sv):
                val = b0.value
            elif (isinstance(b0, ast.Assign) and len(b0.targets) == 1 and is_name(b0.targets[0], sv)
                  and isinstance(b0.value, ast.BinOp) and isinstance(b0.value.op, ast.Add) and is_name(b0.value.left, sv)):
                val = b0.value.right
            else:
                continue
            if not (isinstance(val, ast.Subscript) and is_name(val.value, arr) and is_name(val.slice, jv)):
                continue
            best = _match_window_update(upd, sv)
            if best is None or best in (sv, iv, jv, arr):
                continue
            if not (idx + 1 < len(stmts) and isinstance(stmts[idx + 1], ast.Return) and is_name(stmts[idx + 1].value, best)):
                continue
            c = None
            for q in stmts[:idx]:
                if isinstance(q, ast.Assign) and len(q.targets) == 1 and is_name(q.targets[0], best):
                    c = q.value
            if not (isinstance(c, ast.Constant) and isinstance(c.value, (int, float)) and not isinstance(c.value, bool)):
                continue
            if counts.get(best, 0) != 2 or arr in mut or counts.get(arr, 0) > 0:
                continue
            if any(counts.get(nm, 0) > 0 for nm in node_names(K)):
                continue
            c_val = c.value
            g0 = max(c_val, 0)
            ksrc = ast.unparse(K)
            kp = ksrc if isinstance(K, (ast.Name, ast.Constant)) else f"({ksrc})"
            upd_src = ast.unparse(upd)
            src = (f"if {kp} <= 0:\n    return {g0!r}\n"
                   f"if {kp} > len({arr}):\n    return {c_val!r}\n"
                   f"{sv} = sum(itertools.islice({arr}, {kp}))\n{upd_src}\n"
                   f"for {iv} in range(1, len({arr}) - {kp} + 1):\n"
                   f"    {sv} = {sv} - {arr}[{iv} - 1] + {arr}[{iv} + {kp} - 1]\n{_ind(upd_src)}")
            new = ast.parse(src).body
            changes.append(("replace_stmt_import", fn.name, (stmts, idx, new, ("itertools", None)), Change(
                "Fixed-size window sum → sliding window (O(n) time, O(1) space)",
                (f"Each window differs from the previous by one element out and one in, so `{sv}` is updated in O(1). "
                 f"Edge guards are exact, not assumed: for `{ksrc} <= 0` the inner `range(i, i + {ksrc})` is empty, so every window sum is 0 "
                 f"and the result is max({c_val!r}, 0) = {g0!r}; for `{ksrc} > len({arr})` the outer loop never runs, so the result is {c_val!r}. "
                 "The first window uses itertools.islice (no slice copy). Exact for ints; floats can differ in the last bits."),
                fn.name, _stmts_src([lp]), _stmts_src(new))))
    return changes


def t_sliding_window(tree):
    """for i in range(len(a) - K + 1): w = sum(a[i:i+K]); <update best from w>   →  O(n) sliding window.
    The original loop is kept as a fallback only when K >= 1 cannot be proven (negative K wraps around in slices)."""
    changes = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        alias = len_aliases(fn)
        for node in list(ast.walk(fn)):
            for _, lst in iter_stmt_lists(node):
                for idx, lp in enumerate(lst):
                    if _enclosing_function(lp) is not fn:
                        continue
                    if not (isinstance(lp, ast.For) and isinstance(lp.target, ast.Name) and not lp.orelse and len(lp.body) == 2):
                        continue
                    it = lp.iter
                    if not (isinstance(it, ast.Call) and is_name(it.func, "range") and not it.keywords):
                        continue
                    args = list(it.args)
                    if len(args) == 2 and is_const_int(args[0]) and args[0].value == 0:
                        args = args[1:]
                    if len(args) != 1:
                        continue
                    stop = args[0]
                    if not (isinstance(stop, ast.BinOp) and isinstance(stop.op, ast.Add) and is_const_int(stop.right) and stop.right.value == 1
                            and isinstance(stop.left, ast.BinOp) and isinstance(stop.left.op, ast.Sub)):
                        continue
                    arr = _len_target(stop.left.left, alias)
                    K = stop.left.right
                    if arr is None or not _is_pure_expr(K):
                        continue
                    iv = lp.target.id
                    assign, upd = lp.body
                    if not (isinstance(assign, ast.Assign) and len(assign.targets) == 1 and isinstance(assign.targets[0], ast.Name)
                            and isinstance(assign.value, ast.Call) and is_name(assign.value.func, "sum") and len(assign.value.args) == 1
                            and not assign.value.keywords and isinstance(assign.value.args[0], ast.Subscript)):
                        continue
                    wv = assign.targets[0].id
                    sub = assign.value.args[0]
                    sl = sub.slice
                    if not (is_name(sub.value, arr) and isinstance(sl, ast.Slice) and sl.step is None and sl.lower is not None and is_name(sl.lower, iv)
                            and isinstance(sl.upper, ast.BinOp) and isinstance(sl.upper.op, ast.Add)
                            and is_name(sl.upper.left, iv) and ast.unparse(sl.upper.right) == ast.unparse(K)):
                        continue
                    if iv in node_names(upd) or wv not in node_names(upd):
                        continue
                    written = names_written(ast.Module(body=[upd], type_ignores=[]))
                    if len(written) != 1 or wv in written or iv in written:
                        continue
                    if (node_names(K) | {arr}) & names_written(ast.Module(body=lp.body, type_ignores=[])):
                        continue
                    if _names_used_after(fn, [lp], {iv, wv}):
                        continue
                    kform = lin_parse(K, alias)
                    order, bounds = loop_bounds(lp, alias, fn)
                    facts = _stable_facts(collect_facts(lp, alias), fn)
                    k_pos = kform is not None and prove_nonneg(_m1(kform), order, bounds, facts=facts)
                    ksrc = ast.unparse(K)
                    kp = ksrc if isinstance(K, (ast.Name, ast.Constant)) else f"({ksrc})"
                    upd_src = ast.unparse(upd)
                    fast = (f"{wv} = sum({arr}[:{kp}])\n{upd_src}\n"
                            f"for {iv} in range(1, len({arr}) - {kp} + 1):\n"
                            f"    {wv} = {wv} - {arr}[{iv} - 1] + {arr}[{iv} + {kp} - 1]\n{_ind(upd_src)}")
                    if k_pos:
                        src = f"if len({arr}) >= {kp}:\n{_ind(fast)}"
                        why = f"`{ksrc} >= 1` is proven from earlier guards, so no fallback is needed."
                    else:
                        src = f"if {kp} < 1:\n{_ind(ast.unparse(lp))}\nelif len({arr}) >= {kp}:\n{_ind(fast)}"
                        why = (f"`{ksrc} >= 1` is NOT provable here (a negative window size makes Python slices wrap around), so the original loop is kept "
                               f"as the `{kp} < 1` fallback. Add a guard such as `if {kp} <= 0: return …` and the fallback disappears.")
                    new_node = ast.parse(src).body[0]
                    changes.append(("replace_stmt", fn.name, (lst, idx, [new_node]), Change(
                        "Sliding window for fixed-size window sums",
                        f"Each window sum differs from the previous by one element in and one out ({wv} -= a[i-1]; {wv} += a[i+k-1]): O(n) time, O(1) extra space. "
                        f"{why} Exact for ints; floats can differ in the last bits.",
                        fn.name, _stmts_src([lp]), ast.unparse(new_node))))
    return changes


# ---- S3: reachability / dead-branch elimination -----------------------------
def _splice_stmts(stmt, new):
    parent = getattr(stmt, "_parent", None)
    if parent is None:
        return False
    for field, lst in iter_stmt_lists(parent):
        for i, s in enumerate(lst):
            if s is stmt:
                lst[i:i + 1] = list(new)
                if not lst and field not in ("orelse", "finalbody"):
                    lst.append(ast.Pass())
                return True
    return False


def _immutable_module_consts(tree):
    """Return {name: literal_value} for top-level literal constants assigned exactly once and never mutated/rebound."""
    cands = {}
    for st in getattr(tree, "body", []):
        if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name) and isinstance(st.value, ast.Constant):
            if isinstance(st.value.value, (bool, int, float, str, bytes, type(None))):
                cands[st.targets[0].id] = st.value.value
        elif isinstance(st, ast.AnnAssign) and isinstance(st.target, ast.Name) and isinstance(st.value, ast.Constant):
            if isinstance(st.value.value, (bool, int, float, str, bytes, type(None))):
                cands[st.target.id] = st.value.value
    if not cands:
        return {}
    bind_counts = {k: 0 for k in cands}
    mut = mutated_names(tree)
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)) and n.id in bind_counts:
            bind_counts[n.id] += 1
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name in bind_counts:
            bind_counts[n.name] += 2
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            for alias in n.names:
                nm = alias.asname or alias.name.split(".")[0]
                if nm in bind_counts:
                    bind_counts[nm] += 2
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            for nm in n.names:
                if nm in bind_counts:
                    bind_counts[nm] += 2
    return {k: v for k, v in cands.items() if bind_counts.get(k) == 1 and k not in mut}


def _eval_const_expr(node, env):
    """Safely evaluate a side-effect-free constant/boolean/comparison expression under `env` -> (ok, val)."""
    if isinstance(node, ast.Constant):
        return True, node.value
    if isinstance(node, ast.Name) and node.id in env:
        return True, env[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.Not, ast.USub, ast.UAdd)):
        ok, v = _eval_const_expr(node.operand, env)
        if not ok:
            return False, None
        if isinstance(node.op, ast.Not):
            return True, (not v)
        if isinstance(node.op, ast.USub) and isinstance(v, (int, float)):
            return True, -v
        if isinstance(node.op, ast.UAdd) and isinstance(v, (int, float)):
            return True, +v
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            last = True
            for sub in node.values:
                ok, v = _eval_const_expr(sub, env)
                if not ok:
                    return False, None
                last = v
                if not v:
                    return True, v
            return True, last
        if isinstance(node.op, ast.Or):
            last = False
            for sub in node.values:
                ok, v = _eval_const_expr(sub, env)
                if not ok:
                    return False, None
                last = v
                if v:
                    return True, v
            return True, last
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and len(node.comparators) == 1:
        ok_l, vl = _eval_const_expr(node.left, env)
        ok_r, vr = _eval_const_expr(node.comparators[0], env)
        if not (ok_l and ok_r):
            return False, None
        op = node.ops[0]
        try:
            if isinstance(op, ast.Eq):
                return True, vl == vr
            if isinstance(op, ast.NotEq):
                return True, vl != vr
            if isinstance(op, ast.Lt):
                return True, vl < vr
            if isinstance(op, ast.LtE):
                return True, vl <= vr
            if isinstance(op, ast.Gt):
                return True, vl > vr
            if isinstance(op, ast.GtE):
                return True, vl >= vr
            if isinstance(op, ast.Is):
                return True, vl is vr
            if isinstance(op, ast.IsNot):
                return True, vl is not vr
        except TypeError:
            return False, None
    return False, None


def t_dead_branch(tree):
    """Reachability pass.  Uses enclosing loop bounds, dominating `if C: return/raise` guards, asserts,
    and unmutated module constants to (a) delete branches whose guard is provably false, (b) drop provably-true conjuncts."""
    changes = []
    mod_consts = _immutable_module_consts(tree)
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        fn_shadow = ({a.arg for a in fn.args.args} | names_written(fn)) if fn is not None else set()
        local_consts = {k: v for k, v in mod_consts.items() if k not in fn_shadow}
        alias = len_aliases(scope)
        for n in list(ast.walk(scope)):
            if not isinstance(n, (ast.If, ast.IfExp)) or _enclosing_function(n) is not fn:
                continue
            mode, dropped, extra = simplify_guard(n.test, n, alias, scope)
            if mode == "keep" and local_consts and (node_names(n.test) & set(local_consts.keys())):
                ok_c, val_c = _eval_const_expr(n.test, local_consts)
                if ok_c:
                    used_c = sorted(node_names(n.test) & set(local_consts.keys()))
                    desc_c = ", ".join(f"{k}={local_consts[k]!r}" for k in used_c)
                    if bool(val_c):
                        mode, dropped, extra = "true", [desc_c], None
                    else:
                        mode, dropped, extra = "false", [], f"{ast.unparse(n.test)} ({desc_c})"
            if mode == "keep":
                continue
            is_stmt = isinstance(n, ast.If)
            fname = fn.name if fn else "<module>"
            test_src = ast.unparse(n.test)
            before = f"if {test_src}: …" if is_stmt else ast.unparse(n)
            if mode == "true":
                title = "Guard provably true — else branch removed" if n.orelse else "Guard provably true — test removed"
                after = _stmts_src(n.body) if is_stmt else ast.unparse(n.body)
                detail = f"Proved from enclosing loop bounds and earlier guards: {', '.join(dropped)}. The else branch can never run."
            elif mode == "false":
                title = "Dead branch removed — guard provably false"
                after = ((_stmts_src(n.orelse) if n.orelse else "# removed") if is_stmt else ast.unparse(n.orelse))
                detail = f"`{extra}` is provably false here (loop bounds / an earlier `if … : return`), so this branch is unreachable."
            else:
                title = "Guard simplified — provably-true conjuncts dropped"
                after = ast.unparse(extra)
                before = test_src
                detail = f"Proved from loop bounds / earlier guards and dropped: {', '.join(dropped)}."
            changes.append(("dead_branch", fname if fn else None, (n, mode, extra if mode == "new" else None),
                            Change(title, detail, fname, before, after, kind="constant")))
        # Empty-range loop elimination: `for j in range(lo, hi): ...` where lo >= hi is provably true
        # (e.g. inside `else:` of `if k >= 0:`, `range(i, i + k)` has i - (i + k) = -k >= 1 >= 0 -> 0 iterations).
        mut = mutated_names(scope)
        for lp in list(ast.walk(scope)):
            if not isinstance(lp, ast.For) or _enclosing_function(lp) is not fn:
                continue
            ra = _range_args(lp.iter)
            if ra is None:
                continue
            lo, hi = ra
            lo_l, hi_l = lin_parse(lo, alias), lin_parse(hi, alias)
            if lo_l is None or hi_l is None:
                continue
            if any(sy.startswith("len:") and sy[4:] in mut for sy in list(lo_l) + list(hi_l)):
                continue
            order, bounds = loop_bounds(lp, alias, scope)
            facts = _stable_facts(collect_facts(lp, alias), scope)
            if prove_nonneg(lin_add(lo_l, hi_l, -1), order, bounds, facts=facts):
                fname = fn.name if fn else "<module>"
                after = _stmts_src(lp.orelse) if lp.orelse else "# empty range loop removed"
                changes.append(("dead_branch", fname if fn else None, (lp, "empty_loop", None),
                                Change("Empty-range loop removed",
                                       f"`{ast.unparse(lp.iter)}` is provably empty here (`{ast.unparse(lo)} >= {ast.unparse(hi)}`), so the loop never executes.",
                                       fname, ast.unparse(lp), after, kind="complexity")))
    return changes


def apply_dead_branch(tree, payload):
    node, mode, new_test = payload
    if mode == "empty_loop":
        _splice_stmts(node, node.orelse)
        return
    if isinstance(node, ast.IfExp):
        if mode == "true":
            _replace_node(tree, node, node.body)
        elif mode == "false":
            _replace_node(tree, node, node.orelse)
        else:
            node.test = new_test
        return
    if mode == "new":
        node.test = new_test
    elif mode == "true":
        _splice_stmts(node, node.body)
    else:
        _splice_stmts(node, node.orelse)


def apply_if_true(tree, payload):
    lst, idx, s = payload
    # guard is provably true: else is unreachable — keep only the body
    new_body = list(s.body)
    lst[idx:idx + 1] = new_body if new_body else [ast.Pass()]


def apply_dead_branch_remove(tree, payload):
    lst, idx, s = payload
    del lst[idx]


def _false_branch_guard(guard, lst, idx, alias, fn):
    """True if the guard is provably false at lst[idx]."""
    earlier = lst[:idx]
    if not (isinstance(guard, ast.Compare) and len(guard.ops) == 1 and isinstance(guard.ops[0], ast.Eq)):
        return False
    L, R = guard.left, guard.comparators[0]
    for q in earlier:
        if not (isinstance(q, ast.If) and not q.orelse and len(q.body) == 1 and isinstance(q.body[0], ast.Return)):
            continue
        test = q.test
        # `if not arr: return`  (arr is a Name)  → afterwards len(arr) >= 1
        if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not) and isinstance(test.operand, ast.Name):
            n = test.operand.id
            if isinstance(L, ast.Call) and is_name(L.func, "len") and len(L.args) == 1 and is_name(L.args[0], n) and isinstance(R, ast.Constant) and R.value == 0:
                return True
            if is_name(L, n) and isinstance(R, ast.Constant) and R.value is False:
                return True
            # `if not len(arr): return`  → afterwards len(arr) >= 1
            if isinstance(L, ast.Call) and is_name(L.func, "len") and len(L.args) == 1 and is_name(L.args[0], n):
                if isinstance(R, ast.Constant) and R.value == 0:
                    return True
        # `if len(arr) == 0: return` → afterwards len(arr) >= 1
        if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq):
            lt, rr = test.left, test.comparators[0]
            if isinstance(lt, ast.Call) and is_name(lt.func, "len") and len(lt.args) == 1 and isinstance(lt.args[0], ast.Name):
                arr2 = lt.args[0].id
                if isinstance(rr, ast.Constant) and rr.value == 0:
                    if isinstance(L, ast.Call) and is_name(L.func, "len") and len(L.args) == 1 and is_name(L.args[0], arr2) and isinstance(R, ast.Constant) and R.value == 0:
                        return True
                    if isinstance(L, ast.Call) and is_name(L.func, "len") and len(L.args) == 1 and is_name(L.args[0], arr2) and isinstance(R, ast.Constant) and R.value == 0:
                        return True
    return False


def _guard_always_true(guard, idx, lst, alias, fn):
    """True if the whole guard expression can be shown to hold at this point in the list."""
    # collect loop bounds for the enclosing loop of the guard
    call = _enclosing_function(lst[idx]) if isinstance(lst[idx], ast.expr_context) else None
    # walk enclosing loops of the statement
    loops = enclosing_loops(lst[idx])
    order, bounds = loop_bounds(lst[idx], alias, fn) if isinstance(lst[idx], ast.AST) else ([], {})
    # guard = sequence of comparisons joined by And
    comparisons = []
    if isinstance(guard, ast.BoolOp) and isinstance(guard.op, ast.And):
        comparisons = [v for v in guard.values if isinstance(v, ast.Compare)]
    elif isinstance(guard, ast.Compare):
        comparisons = [guard]
    else:
        return False
    # split chained comparisons into pairwise leaves
    leaves = []
    for cg in comparisons:
        if isinstance(cg, ast.Compare) and len(cg.ops) > 1:
            parts = [cg.left] + list(cg.comparators)
            for op, a, b in zip(cg.ops, parts, parts[1:]):
                leaves.append((a, op, b))
        else:
            leaves.append((cg.left, cg.ops[0], cg.comparators[0]))
    for a, op, b in leaves:
        # reconstruct a single-op Compare
        leaf = ast.Compare(left=a, ops=[op], comparators=[b])
        if not _cmp_proven(leaf, order, bounds, alias):
            return False
    return True


def _cmp_proven(cg, order, bounds, alias):
    Lt, R = cg.left, cg.comparators[0]
    ops = cg.ops
    form = lin_parse(Lt, alias)
    if form is None or len(cg.ops) != 1:
        return False
    op = ops[0]
    rf = lin_parse(R, alias)
    if rf is None:
        return False
    delta = lin_add(form, rf, -1)
    if isinstance(op, ast.Gt):
        return prove_nonneg(delta, order, bounds, strict=True)
    if isinstance(op, ast.Lt):
        return prove_nonneg({k: -v for k, v in delta.items()}, order, bounds, strict=True)
    if isinstance(op, ast.GtE):
        return prove_nonneg(delta, order, bounds)
    if isinstance(op, ast.LtE):
        return prove_nonneg({k: -v for k, v in delta.items()}, order, bounds)
    if isinstance(op, ast.Eq):
        return all(abs(v) < 1e-12 for v in delta.values())
    return False

# ---- S5: unused pure variable elimination (dead_code rule) -------------------

# ---- cleanup helpers: purity / structure ----
_PURE_CALLS = {"list", "tuple", "set", "dict", "range", "len", "reversed", "sorted", "str", "int", "float", "abs",
               "min", "max", "sum", "enumerate", "zip", "bool", "frozenset"}


def _pure(e):
    """Expression with no side effects and no resolvable handles to user-defined/global functions."""
    for n in ast.walk(e):
        if isinstance(n, ast.Call):
            if isinstance(n.func, ast.Attribute) and n.func.attr == "join" and isinstance(n.func.value, ast.Constant):
                continue
            if not (isinstance(n.func, ast.Name) and n.func.id in _PURE_CALLS):
                return False
        elif isinstance(n, ast.Subscript):
            if not isinstance(n.slice, ast.Slice):
                return False
        elif isinstance(n, ast.Attribute):
            if n.attr == "join" and isinstance(n.value, ast.Constant):
                continue
            return False
        elif isinstance(n, (ast.Await, ast.Yield, ast.YieldFrom, ast.NamedExpr, ast.Lambda)):
            return False
    return True


def _is_boolish(e):
    """True if the expression is already a boolean-ish (given the 'not' handling in the caller)."""
    if isinstance(e, ast.Compare):
        return True
    if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.Not):
        return True
    if isinstance(e, ast.BoolOp):
        return all(_is_boolish(v) for v in e.values)
    if isinstance(e, ast.Constant) and isinstance(e.value, bool):
        return True
    if isinstance(e, ast.Call) and (
        (isinstance(e.func, ast.Attribute) and e.func.attr.startswith("is"))
        or (isinstance(e.func, ast.Name) and e.func.id in ("isinstance", "any", "all", "bool", "callable", "hasattr"))
        or (isinstance(e.func, ast.Attribute) and e.func.attr in ("startswith", "endswith"))):
        return True
    return False


def t_dead_code(tree):
    """Remove pure assignments (and mutation-only statements on them) that are never read."""
    changes = []
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        for node in ast.walk(scope):
            for _, lst in iter_stmt_lists(node):
                for k, s in enumerate(lst):
                    if _enclosing_function(s) is not fn:
                        continue
                    if not (isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name) and _pure(s.value)):
                        continue
                    name = s.targets[0].id
                    if fn is not None and name in {a.arg for a in fn.args.args}:
                        continue
                    if fn is None and name in _all_names(tree) and any(isinstance(n, ast.FunctionDef) and name in node_names(n) for n in ast.walk(tree)):
                        continue
                    if any(isinstance(n, (ast.Global, ast.Nonlocal)) for n in ast.walk(scope)):
                        continue
                    # find all loads of the name — the only acceptable context is inside
                    # a call whose attribute is one of the mutation methods (sort/reverse/append/extend/clear)
                    other = False
                    for n in ast.walk(scope):
                        if not (isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Load)):
                            continue
                        p = getattr(n, "_parent", None)
                        pp = getattr(p, "_parent", None)
                        a = getattr(p, "_parent", None) if False else None
                        if not (isinstance(p, ast.Attribute) and isinstance(pp, ast.Call) and pp.func is p
                                and isinstance(pp._parent, ast.Expr)
                                and p.attr in ("sort", "reverse", "append", "extend", "clear")
                                and all(_pure(aa) for aa in pp.args)):
                            other = True
                            break
                    if other:
                        continue
                    if _load_count(scope, name) == 0:
                        pass  # truly unused
                    extra = []
                    for n in ast.walk(scope):
                        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Attribute):
                            if is_name(n.value.func.value, name) and n.value.func.attr in ("sort", "reverse", "append", "extend", "clear") and all(_pure(a) for a in n.value.args):
                                extra.append(n)
                    changes.append(("remove_stmts", fn.name if fn else None, (scope, [s] + extra), Change(
                        f"Unused variable `{name}` removed",
                        "The value is pure and never read after earlier rewrites.",
                        fn.name if fn else "<module>", _stmts_src([s] + extra), "# removed", kind="constant")))
    return changes


# ---- self-matching protection -------------------------------------------------------
# A rewrite keeps the ORIGINAL code as a runtime fallback (inside `if <guard>: … else: <original>`).
# Finders must never match inside that fallback, or a rule rewrites its own output and nests forever.
_GUARD_CALLS = {"all", "any"}


def _is_guard_test(test):
    """True for the runtime guards this engine generates:
    an `all(...)` type guard, an `isinstance(...)` element guard, a `type(x) is <type>` check,
    `X is (not) None`, or a conjunction containing one of those (e.g. `all(int items) and type(k) is int`)."""
    if isinstance(test, ast.BoolOp):
        if isinstance(test.op, ast.And):
            return any(_is_guard_test(v) for v in test.values)   # one guarded conjunct makes the whole test a guard
        return all(_is_guard_test(v) for v in test.values)
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        return False                                            # our guards are never negated
    if isinstance(test, ast.Call):
        if isinstance(test.func, ast.Name) and test.func.id in _GUARD_CALLS:
            return True
        if isinstance(test.func, ast.Name) and test.func.id == "isinstance":
            return True
        if isinstance(test.func, ast.Name) and test.func.id == "type" and len(test.args) == 1:
            return True
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and len(test.comparators) == 1:
        if isinstance(test.ops[0], (ast.Is, ast.IsNot)):
            if isinstance(test.comparators[0], ast.Constant) and test.comparators[0].value is None:
                return True
            # `type(x) is int` / `type(x) is str` / `type(x) is type(y)`
            if isinstance(test.left, ast.Call) and isinstance(test.left.func, ast.Name) and test.left.func.id == "type":
                comp0 = test.comparators[0]
                if isinstance(comp0, ast.Name) or (isinstance(comp0, ast.Constant) and isinstance(comp0.value, str)) or (
                    isinstance(comp0, ast.Call) and isinstance(comp0.func, ast.Name) and comp0.func.id == "type"
                ):
                    return True
        if isinstance(test.ops[0], ast.Eq):
            # `type(x) == int`
            if isinstance(test.left, ast.Call) and isinstance(test.left.func, ast.Name) and test.left.func.id == "type":
                return True
    return False


def in_generated_fallback(node, _root=None):
    """True if `node` sits inside the `orelse` of an If or IfExp whose test is an engine-generated guard."""
    cur = getattr(node, "_parent", None)
    hops = 0
    while cur is not None and hops < 400:
        hops += 1
        if isinstance(cur, ast.If) and cur.orelse and _is_guard_test(cur.test):
            for st in cur.orelse:
                if any(st is node for node in [st]) or _contains(st, node):
                    return True
        elif isinstance(cur, ast.IfExp) and _is_guard_test(cur.test):
            if cur.orelse is node or _contains(cur.orelse, node):
                return True
        cur = getattr(cur, "_parent", None)
    return False


def _contains(root, node):
    return any(n is node for n in ast.walk(root))


_REWRITE_TREE = {}


def _set_rewrite_tree(tree):
    """the tree finders are currently looking at (for kinds whose payload carries no AST node)"""
    _REWRITE_TREE["tree"] = tree


def _fn_doc_and_stmts(fn):
    if fn.body and isinstance(fn.body[0], ast.Expr) and isinstance(fn.body[0].value, ast.Constant) and isinstance(fn.body[0].value.value, str):
        return [copy.deepcopy(fn.body[0])], fn.body[1:]
    return [], fn.body


def _first_exec_stmt(fn):
    if not fn or not fn.body:
        return None
    _, stmts = _fn_doc_and_stmts(fn)
    return stmts[0] if stmts else None


def _is_1char_const(node):
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) == 1


def _match_ch_eq(test, ch_name):
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq):
        L, R = test.left, test.comparators[0]
        if is_name(L, ch_name) and _is_1char_const(R):
            return R.value
        if is_name(R, ch_name) and _is_1char_const(L):
            return L.value
    return None


def _is_inc1(stmt, var):
    if isinstance(stmt, ast.AugAssign) and is_name(stmt.target, var) and isinstance(stmt.op, ast.Add) and is_const_int(stmt.value) and stmt.value.value == 1:
        return True
    if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and is_name(stmt.targets[0], var) and isinstance(stmt.value, ast.BinOp) and isinstance(stmt.value.op, ast.Add):
        a, b = stmt.value.left, stmt.value.right
        return (is_name(a, var) and is_const_int(b) and b.value == 1) or (is_name(b, var) and is_const_int(a) and a.value == 1)
    return False


def _is_dec1(stmt, var):
    if isinstance(stmt, ast.AugAssign) and is_name(stmt.target, var) and isinstance(stmt.op, ast.Sub) and is_const_int(stmt.value) and stmt.value.value == 1:
        return True
    if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and is_name(stmt.targets[0], var) and isinstance(stmt.value, ast.BinOp) and isinstance(stmt.value.op, ast.Sub):
        return is_name(stmt.value.left, var) and is_const_int(stmt.value.right) and stmt.value.right.value == 1
    return False


def _is_ret_bool(stmt, val):
    return isinstance(stmt, ast.Return) and isinstance(stmt.value, ast.Constant) and stmt.value.value is val


def _is_underflow_guard(stmt, bal):
    """`if bal < 0: return False` | `if bal == -1: return False` | `if 0 > bal: return False`."""
    if not (isinstance(stmt, ast.If) and not stmt.orelse and len(stmt.body) == 1 and _is_ret_bool(stmt.body[0], False)):
        return False
    t = stmt.test
    if not (isinstance(t, ast.Compare) and len(t.ops) == 1):
        return False
    L, op, R = t.left, t.ops[0], t.comparators[0]
    if is_name(L, bal) and isinstance(op, ast.Lt) and is_const_int(R) and R.value == 0:
        return True
    if is_name(R, bal) and isinstance(op, ast.Gt) and is_const_int(L) and L.value == 0:
        return True
    neg1 = (isinstance(R, ast.UnaryOp) and isinstance(R.op, ast.USub) and is_const_int(R.operand) and R.operand.value == 1) or (is_const_int(R) and R.value == -1)
    if is_name(L, bal) and isinstance(op, (ast.Eq, ast.LtE)) and neg1:
        return True
    return False


def _is_pre_dec_guard(stmt, bal):
    """`if bal == 0: return False` | `if bal <= 0: return False` | `if bal < 1: return False` | `if not bal: return False`."""
    if not (isinstance(stmt, ast.If) and not stmt.orelse and len(stmt.body) == 1 and _is_ret_bool(stmt.body[0], False)):
        return False
    t = stmt.test
    if isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.Not) and is_name(t.operand, bal):
        return True
    if isinstance(t, ast.Compare) and len(t.ops) == 1:
        L, op, R = t.left, t.ops[0], t.comparators[0]
        if is_name(L, bal) and isinstance(op, (ast.Eq, ast.LtE)) and is_const_int(R) and R.value == 0:
            return True
        if is_name(L, bal) and isinstance(op, ast.Lt) and is_const_int(R) and R.value == 1:
            return True
    return False


def _matches_zero_return_tail(tail, var, is_stack=False):
    def _is_zero_expr(e):
        if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.Not) and is_name(e.operand, var):
            return True
        if isinstance(e, ast.Compare) and len(e.ops) == 1 and isinstance(e.ops[0], ast.Eq):
            L, R = e.left, e.comparators[0]
            if not is_stack:
                return (is_name(L, var) and is_const_int(R) and R.value == 0) or (is_name(R, var) and is_const_int(L) and L.value == 0)
            if (isinstance(L, ast.List) and not L.elts and is_name(R, var)) or (isinstance(R, ast.List) and not R.elts and is_name(L, var)):
                return True
            if isinstance(L, ast.Call) and is_name(L.func, "len") and len(L.args) == 1 and is_name(L.args[0], var) and is_const_int(R) and R.value == 0:
                return True
            if isinstance(R, ast.Call) and is_name(R.func, "len") and len(R.args) == 1 and is_name(R.args[0], var) and is_const_int(L) and L.value == 0:
                return True
        return False

    def _is_nonzero_expr(e):
        if is_name(e, var):
            return True
        if isinstance(e, ast.Compare) and len(e.ops) == 1 and isinstance(e.ops[0], (ast.NotEq, ast.Gt)):
            L, R = e.left, e.comparators[0]
            if not is_stack and is_name(L, var) and is_const_int(R) and R.value == 0:
                return True
            if is_stack and isinstance(L, ast.Call) and is_name(L.func, "len") and len(L.args) == 1 and is_name(L.args[0], var) and is_const_int(R) and R.value == 0:
                return True
        return False

    if len(tail) == 1 and isinstance(tail[0], ast.Return) and tail[0].value is not None:
        return _is_zero_expr(tail[0].value)
    if len(tail) == 2 and isinstance(tail[0], ast.If) and not tail[0].orelse and len(tail[0].body) == 1:
        if _is_ret_bool(tail[0].body[0], True) and _is_ret_bool(tail[1], False):
            return _is_zero_expr(tail[0].test)
        if _is_ret_bool(tail[0].body[0], False) and _is_ret_bool(tail[1], True):
            return _is_nonzero_expr(tail[0].test)
    return False


def _parse_else_strictness(orelse):
    if not orelse:
        return False
    if len(orelse) == 1 and isinstance(orelse[0], (ast.Pass, ast.Continue)):
        return False
    if len(orelse) == 1 and _is_ret_bool(orelse[0], False):
        return True
    return None


def _match_single_bracket_fn(stmts):
    """Recognize counter-based or stack-based single-pair delimiter validation -> (seq, open_ch, close_ch, strict_chars, mode) or None."""
    if len(stmts) not in (3, 4):
        return None
    init, lp = stmts[0], stmts[1]
    tail = stmts[2:]
    if not (isinstance(init, ast.Assign) and len(init.targets) == 1 and isinstance(init.targets[0], ast.Name)):
        return None
    if not (isinstance(lp, ast.For) and isinstance(lp.target, ast.Name) and isinstance(lp.iter, ast.Name) and not lp.orelse):
        return None
    var = init.targets[0].id
    ch = lp.target.id
    seq = lp.iter.id
    if len({var, ch, seq}) != 3 or seq in names_written(lp):
        return None
    # Mode 1: counter `bal = 0`
    if isinstance(init.value, ast.Constant) and type(init.value.value) is int and init.value.value == 0:
        if not _matches_zero_return_tail(tail, var, is_stack=False):
            return None
        trailing_guard = False
        if len(lp.body) == 2 and _is_underflow_guard(lp.body[1], var):
            trailing_guard = True
            iff = lp.body[0]
        elif len(lp.body) == 1:
            iff = lp.body[0]
        else:
            return None
        if not isinstance(iff, ast.If):
            return None
        # `if b == '(': depth += 1 else: depth -= 1` (`HE/56`, `HE/61`): non-open chars act as close (`else_as_close`)
        _bclose_map = {"(": ")", "[": "]", "{": "}", "<": ">"}
        if len(iff.orelse) >= 1 and not isinstance(iff.orelse[0], ast.If):
            c_open = _match_ch_eq(iff.test, ch)
            if c_open in _bclose_map and len(iff.body) == 1 and _is_inc1(iff.body[0], var):
                close_body = iff.orelse
                ok_close = (
                    (trailing_guard and len(close_body) == 1 and _is_dec1(close_body[0], var))
                    or (not trailing_guard and len(close_body) == 2 and _is_dec1(close_body[0], var) and _is_underflow_guard(close_body[1], var))
                    or (not trailing_guard and len(close_body) == 2 and _is_pre_dec_guard(close_body[0], var) and _is_dec1(close_body[1], var))
                )
                if ok_close:
                    return (seq, c_open, _bclose_map[c_open], "else_as_close", "counter")
            return None
        if len(iff.orelse) != 1 or not isinstance(iff.orelse[0], ast.If):
            return None
        elif_node = iff.orelse[0]
        c1, c2 = _match_ch_eq(iff.test, ch), _match_ch_eq(elif_node.test, ch)
        if not c1 or not c2 or c1 == c2:
            return None
        strict_chars = _parse_else_strictness(elif_node.orelse)
        if strict_chars is None:
            return None
        for open_c, open_body, close_c, close_body in ((c1, iff.body, c2, elif_node.body), (c2, elif_node.body, c1, iff.body)):
            if len(open_body) == 1 and _is_inc1(open_body[0], var):
                ok_close = False
                if trailing_guard and len(close_body) == 1 and _is_dec1(close_body[0], var):
                    ok_close = True
                elif not trailing_guard and len(close_body) == 2 and _is_dec1(close_body[0], var) and _is_underflow_guard(close_body[1], var):
                    ok_close = True
                elif not trailing_guard and len(close_body) == 2 and _is_pre_dec_guard(close_body[0], var) and _is_dec1(close_body[1], var):
                    ok_close = True
                if ok_close:
                    return (seq, open_c, close_c, strict_chars, "counter")
        return None
    # Mode 2: stack `stk = []`
    if isinstance(init.value, ast.List) and not init.value.elts:
        if not _matches_zero_return_tail(tail, var, is_stack=True):
            return None
        if len(lp.body) != 1 or not (isinstance(lp.body[0], ast.If) and len(lp.body[0].orelse) == 1 and isinstance(lp.body[0].orelse[0], ast.If)):
            return None
        iff = lp.body[0]
        elif_node = iff.orelse[0]
        c1, c2 = _match_ch_eq(iff.test, ch), _match_ch_eq(elif_node.test, ch)
        if not c1 or not c2 or c1 == c2:
            return None
        strict_chars = _parse_else_strictness(elif_node.orelse)
        if strict_chars is None:
            return None

        def _is_push(body):
            return (len(body) == 1 and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Call)
                    and call_name(body[0].value) == ".append" and is_name(body[0].value.func.value, var)
                    and len(body[0].value.args) == 1 and _pure(body[0].value.args[0]))

        def _is_pop_stmt(st):
            return (isinstance(st, ast.Expr) and isinstance(st.value, ast.Call)
                    and call_name(st.value) == ".pop" and is_name(st.value.func.value, var) and not st.value.args)

        def _is_empty_stk(test):
            if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not) and is_name(test.operand, var):
                return True
            if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq):
                L, R = test.left, test.comparators[0]
                if isinstance(L, ast.Call) and is_name(L.func, "len") and len(L.args) == 1 and is_name(L.args[0], var) and is_const_int(R) and R.value == 0:
                    return True
                if isinstance(R, ast.List) and not R.elts and is_name(L, var):
                    return True
            return False

        def _is_pop_branch(body):
            if len(body) == 2 and isinstance(body[0], ast.If) and not body[0].orelse and len(body[0].body) == 1 \
                    and _is_ret_bool(body[0].body[0], False) and _is_empty_stk(body[0].test) and _is_pop_stmt(body[1]):
                return True
            if len(body) == 1 and isinstance(body[0], ast.If) and len(body[0].body) == 1 and len(body[0].orelse) == 1 \
                    and _is_ret_bool(body[0].body[0], False) and _is_empty_stk(body[0].test) and _is_pop_stmt(body[0].orelse[0]):
                return True
            return False

        for open_c, open_body, close_c, close_body in ((c1, iff.body, c2, elif_node.body), (c2, elif_node.body, c1, iff.body)):
            if _is_push(open_body) and _is_pop_branch(close_body):
                return (seq, open_c, close_c, strict_chars, "stack")
    return None


def _build_single_bracket_fast_src(seq, open_c, close_c, strict_chars, used):
    vn = _fresh("_n", used)
    vhalf = _fresh("_half", used)
    vs = _fresh("_s", used)
    vns = _fresh("_ns", used)
    vr = _fresh("_r", used)
    vbal = _fresh("_bal", used)
    vpos = _fresh("_pos", used)
    vm = _fresh("_m", used)
    vfind = _fresh("_find", used)
    vcnt = _fresh("_cnt", used)
    vj = _fresh("_j", used)
    vk = _fresh("_k", used)
    vc = _fresh("_c", used)
    o_lit, c_lit, pair_lit = repr(open_c), repr(close_c), repr(open_c + close_c)
    dyck_core = (
        f"{vs} = {seq}\n"
        f"for {vr} in range(8):\n"
        f"    if not {vs}:\n"
        f"        return True\n"
        f"    if {vs}[0] != {o_lit} or {vs}[-1] != {c_lit}:\n"
        f"        return False\n"
        f"    {vns} = {vs}.replace({pair_lit}, '')\n"
        f"    if len({vs}) - len({vns}) <= 32 or len({vns}) * 6 > len({vs}) * 5:\n"
        f"        {vs} = {vns}\n"
        f"        break\n"
        f"    {vs} = {vns}\n"
        f"if not {vs}:\n"
        f"    return True\n"
        f"{vbal} = 0\n"
        f"{vpos} = 0\n"
        f"{vm} = len({vs})\n"
        f"{vfind} = {vs}.find\n"
        f"while {vpos} < {vm}:\n"
        f"    {vj} = {vfind}({c_lit}, {vpos})\n"
        f"    if {vj} == -1:\n"
        f"        return False\n"
        f"    {vbal} += {vj} - {vpos}\n"
        f"    {vk} = {vfind}({o_lit}, {vj})\n"
        f"    if {vk} == -1:\n"
        f"        return {vbal} == {vm} - {vj}\n"
        f"    {vbal} -= {vk} - {vj}\n"
        f"    if {vbal} < 0:\n"
        f"        return False\n"
        f"    {vpos} = {vk}\n"
        f"return {vbal} == 0"
    )
    if strict_chars:
        return (
            f"{vn} = len({seq})\n"
            f"if {vn} & 1:\n"
            f"    return False\n"
            f"if {vn} == 0:\n"
            f"    return True\n"
            f"if {seq}[0] != {o_lit} or {seq}[-1] != {c_lit}:\n"
            f"    return False\n"
            f"{vhalf} = {vn} >> 1\n"
            f"if {seq}.count({o_lit}) != {vhalf} or {seq}.count({c_lit}) != {vhalf}:\n"
            f"    return False\n"
            + dyck_core
        )
    indented_dyck = "\n".join("    " + line for line in dyck_core.splitlines())
    return (
        f"{vc} = {seq}.count({o_lit})\n"
        f"if {vc} != {seq}.count({c_lit}):\n"
        f"    return False\n"
        f"if {vc} == 0:\n"
        f"    return True\n"
        f"if {vc} * 2 == len({seq}):\n"
        + indented_dyck + "\n"
        f"{vbal} = 0\n"
        f"{vpos} = 0\n"
        f"{vfind} = {seq}.find\n"
        f"{vcnt} = {seq}.count\n"
        f"while True:\n"
        f"    {vj} = {vfind}({c_lit}, {vpos})\n"
        f"    if {vj} == -1:\n"
        f"        return True\n"
        f"    {vbal} += {vcnt}({o_lit}, {vpos}, {vj}) - 1\n"
        f"    if {vbal} < 0:\n"
        f"        return False\n"
        f"    {vpos} = {vj} + 1"
    )


def _match_multi_bracket_fn(stmts):
    """Recognize dict+stack multi-pair strict bracket validation (e.g. `()[]{}`) -> (seq, [(open_c, close_c), ...], loop_idx) or None."""
    if len(stmts) not in (4, 5):
        return None
    s0, s1, lp = stmts[0], stmts[1], stmts[2]
    tail = stmts[3:]
    if not (isinstance(lp, ast.For) and isinstance(lp.target, ast.Name) and isinstance(lp.iter, ast.Name) and not lp.orelse):
        return None
    seq = lp.iter.id
    if seq in names_written(lp):
        return None
    dict_stmt = stk_stmt = None
    for st in (s0, s1):
        if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
            if isinstance(st.value, ast.Dict):
                dict_stmt = st
            elif isinstance(st.value, ast.List) and not st.value.elts:
                stk_stmt = st
    if dict_stmt is None or stk_stmt is None:
        return None
    stk = stk_stmt.targets[0].id
    mp = dict_stmt.targets[0].id
    if len({stk, mp, seq, lp.target.id}) != 4 or not _matches_zero_return_tail(tail, stk, is_stack=True):
        return None
    d = dict_stmt.value
    if not (2 <= len(d.keys) <= 6) or any(k is None or v is None for k, v in zip(d.keys, d.values)):
        return None
    if not all(_is_1char_const(k) and _is_1char_const(v) for k, v in zip(d.keys, d.values)):
        return None
    ks = [k.value for k in d.keys]
    vs = [v.value for v in d.values]
    if len(set(ks)) != len(ks) or len(set(vs)) != len(vs) or (set(ks) & set(vs)):
        return None
    # Determine whether dict maps close->open (`if ch in mp: ... pop`) or open->close (`if ch in mp: stk.append(...)`)
    src_lp = ast.unparse(lp)
    if ".append(" not in src_lp or ".pop(" not in src_lp or "return False" not in src_lp:
        return None
    # Require strict invalid-char rejection: an explicit `return False` in an else branch or membership check on the other side
    has_else_false = any(isinstance(n, ast.If) and len(n.orelse) == 1 and _is_ret_bool(n.orelse[0], False) for n in ast.walk(lp))
    if not has_else_false:
        return None
    # Detect orientation by checking whether `ch in mp` guards `.append` (open->close) or `.pop` (close->open)
    pairs = None
    for if_n in ast.walk(lp):
        if isinstance(if_n, ast.If):
            t_src = ast.unparse(if_n.test)
            b_src = _stmts_src(if_n.body)
            if mp in t_src and "not in" not in t_src:
                if f"{stk}.append" in b_src and f"{stk}.pop" not in b_src:
                    pairs = list(zip(ks, vs))
                    break
                if f"{stk}.pop" in b_src and f"{stk}.append" not in b_src:
                    pairs = list(zip(vs, ks))
                    break
    if not pairs:
        return None
    return (seq, pairs)


def t_bracket_balance(tree):
    """Rewrite character-by-character bracket/Dyck validation loops into O(1) parity/endpoint guards + C string scans."""
    changes = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        doc_stmts, stmts = _fn_doc_and_stmts(fn)
        if not stmts or (isinstance(stmts[0], ast.If) and _is_guard_test(stmts[0].test) and stmts[0].orelse):
            continue
        used = _all_names(tree)
        m1 = _match_single_bracket_fn(stmts)
        if m1 is not None:
            seq, open_c, close_c, strict_chars, mode = m1
            strict_bool = (strict_chars is True)
            fast_src = _build_single_bracket_fast_src(seq, open_c, close_c, strict_bool, used)
            fast_body = ast.parse(fast_src).body
            slow_body = copy.deepcopy(stmts)
            guard_br = f"isinstance({seq}, str)"
            if strict_chars == "else_as_close":
                guard_br += f" and ({seq}.count({open_c!r}) + {seq}.count({close_c!r}) == len({seq}))"
            guarded = ast.fix_missing_locations(ast.If(
                test=ast.parse(guard_br, mode="eval").body,
                body=fast_body,
                orelse=slow_body,
            ))
            new_body = doc_stmts + [guarded]
            pair_disp = f"{open_c}{close_c}"
            kind_tag = "complexity" if mode == "stack" else "constant"
            detail = (
                f"Replaces the per-character Python loop for `{pair_disp}` validation with O(1) length/endpoint checks, "
                f"C-level `str.count` frequency validation, bounded geometric `str.replace({pair_disp!r}, '')` reduction, "
                f"and run-by-run `str.find` scanning (keeping the original loop as a non-`str` fallback)."
            )
            changes.append(("fn_body", fn.name, (fn.name, new_body), Change(
                f"Accelerate `{pair_disp}` bracket balance loop with C string primitives (`str` fast path)",
                detail, fn.name, _stmts_src(stmts), _stmts_src([guarded]), kind=kind_tag)))
            continue
        m2 = _match_multi_bracket_fn(stmts)
        if m2 is not None:
            seq, pairs = m2
            vn = _fresh("_n", used)
            vs = _fresh("_s", used)
            vns = _fresh("_ns", used)
            vr = _fresh("_r", used)
            cnt_vars = [_fresh(f"_c{idx}", used) for idx in range(len(pairs))]
            cnt_lines = [f"{cv} = {seq}.count({o!r})" for cv, (o, _) in zip(cnt_vars, pairs)]
            mismatch_terms = [f"{cv} != {seq}.count({c!r})" for cv, (_, c) in zip(cnt_vars, pairs)]
            sum_expr = " + ".join(cnt_vars)
            mismatch_terms.append(f"({sum_expr}) * 2 != {vn}")
            opens_tuple = repr(tuple(o for o, _ in pairs))
            closes_tuple = repr(tuple(c for _, c in pairs))
            rep_chain = f"{vs}"
            for o, c in pairs:
                rep_chain += f".replace({(o + c)!r}, '')"
            residual_stmts = copy.deepcopy(stmts)
            # Redirect the residual `for ch in seq:` loop to iterate over shrunk `vs`
            residual_stmts[2].iter = ast.Name(id=vs, ctx=ast.Load())
            fast_prefix = (
                f"{vn} = len({seq})\n"
                f"if {vn} & 1:\n"
                f"    return False\n"
                f"if {vn} == 0:\n"
                f"    return True\n"
                f"if {seq}[0] not in {opens_tuple} or {seq}[-1] not in {closes_tuple}:\n"
                f"    return False\n"
                + "\n".join(cnt_lines) + "\n"
                + f"if {' or '.join(mismatch_terms)}:\n"
                + "    return False\n"
                + f"{vs} = {seq}\n"
                + f"for {vr} in range(8):\n"
                + f"    if not {vs}:\n"
                + "        return True\n"
                + f"    {vns} = {rep_chain}\n"
                + f"    if len({vs}) - len({vns}) <= 32 or len({vns}) * 6 > len({vs}) * 5:\n"
                + f"        {vs} = {vns}\n"
                + "        break\n"
                + f"    {vs} = {vns}\n"
                + f"if not {vs}:\n"
                + "    return True\n"
            )
            fast_body = ast.parse(fast_prefix).body + residual_stmts
            guarded = ast.fix_missing_locations(ast.If(
                test=ast.parse(f"isinstance({seq}, str)", mode="eval").body,
                body=fast_body,
                orelse=copy.deepcopy(stmts),
            ))
            new_body = doc_stmts + [guarded]
            pairs_disp = "".join(o + c for o, c in pairs)
            changes.append(("fn_body", fn.name, (fn.name, new_body), Change(
                f"Accelerate `{pairs_disp}` multi-bracket stack loop with C `count`/`replace` pre-reduction",
                "Uses O(1) parity/endpoint checks, C `str.count` pair validation, and bounded geometric `str.replace` reduction before running the stack on any remaining characters.",
                fn.name, _stmts_src(stmts), _stmts_src([guarded]), kind="constant")))
    return changes


def _extract_1char_set_from_collection(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value:
        out = []
        for c in node.value:
            if c not in out:
                out.append(c)
        return "".join(out)
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)) and node.elts:
        out = []
        for e in node.elts:
            if not (isinstance(e, ast.Constant) and isinstance(e.value, str)):
                return None
            if len(e.value) == 1 and e.value not in out:
                out.append(e.value)
        return "".join(out) if out else None
    return None


def _match_char_pred(test, ch):
    """Return ('in'|'not_in', chars_str) if `test` is a pure membership predicate on 1-char `ch`."""
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        sub = _match_char_pred(test.operand, ch)
        if sub:
            return ("not_in" if sub[0] == "in" else "in", sub[1])
        return None
    if isinstance(test, ast.Compare) and len(test.ops) == 1:
        op, L, R = test.ops[0], test.left, test.comparators[0]
        if isinstance(op, (ast.In, ast.NotIn)) and is_name(L, ch):
            chars = _extract_1char_set_from_collection(R)
            if chars:
                return ("in" if isinstance(op, ast.In) else "not_in", chars)
        if isinstance(op, (ast.Eq, ast.NotEq)):
            c = _match_ch_eq(ast.Compare(left=L, ops=[ast.Eq()], comparators=[R]), ch)
            if c is not None:
                return ("in" if isinstance(op, ast.Eq) else "not_in", c)
    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or):
        chars = []
        for v in test.values:
            sub = _match_char_pred(v, ch)
            if not sub or sub[0] != "in":
                return None
            for c in sub[1]:
                if c not in chars:
                    chars.append(c)
        return ("in", "".join(chars)) if chars else None
    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
        chars = []
        for v in test.values:
            sub = _match_char_pred(v, ch)
            if not sub or sub[0] != "not_in":
                return None
            for c in sub[1]:
                if c not in chars:
                    chars.append(c)
        return ("not_in", "".join(chars)) if chars else None
    return None


def t_char_validation(tree):
    """Rewrite per-character allowed-set validation loops on strings into C `lstrip` / `in` checks."""
    changes = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        doc_stmts, stmts = _fn_doc_and_stmts(fn)
        if len(stmts) != 2 or not (isinstance(stmts[0], ast.For) and isinstance(stmts[1], ast.Return)):
            continue
        lp, ret_end = stmts[0], stmts[1]
        if not (isinstance(lp.target, ast.Name) and isinstance(lp.iter, ast.Name) and not lp.orelse):
            continue
        if not (isinstance(ret_end.value, ast.Constant) and isinstance(ret_end.value.value, bool)):
            continue
        end_bool = ret_end.value.value
        ch, seq = lp.target.id, lp.iter.id
        if ch == seq or len(lp.body) != 1 or not isinstance(lp.body[0], ast.If):
            continue
        iff = lp.body[0]
        pred = _match_char_pred(iff.test, ch)
        if pred is None:
            continue
        kind_p, chars = pred
        fast_expr = None
        if not iff.orelse and len(iff.body) == 1 and _is_ret_bool(iff.body[0], not end_bool):
            if end_bool is True and kind_p == "not_in":
                fast_expr = f"not {seq}.lstrip({chars!r})"
            elif end_bool is False and kind_p == "not_in":
                fast_expr = f"bool({seq}.lstrip({chars!r}))"
            elif end_bool is False and kind_p == "in" and 1 <= len(chars) <= 4:
                fast_expr = " or ".join(f"({c!r} in {seq})" for c in chars)
        elif end_bool is True and kind_p == "in" and len(iff.body) == 1 and isinstance(iff.body[0], (ast.Pass, ast.Continue)) \
                and len(iff.orelse) == 1 and _is_ret_bool(iff.orelse[0], False):
            fast_expr = f"not {seq}.lstrip({chars!r})"
        if fast_expr is None:
            continue
        fast_stmt = ast.parse(f"return {fast_expr}").body[0]
        guarded = ast.fix_missing_locations(ast.If(
            test=ast.parse(f"isinstance({seq}, str)", mode="eval").body,
            body=[fast_stmt],
            orelse=copy.deepcopy(stmts),
        ))
        new_body = doc_stmts + [guarded]
        changes.append(("fn_body", fn.name, (fn.name, new_body), Change(
            f"Character-set loop → C `{fast_expr}` (`str` fast path)",
            "Replaces character-by-character Python membership checks with CPython's C-level string scanning.",
            fn.name, _stmts_src(stmts), _stmts_src([guarded]), kind="constant")))
    return changes


def _match_minmax_step(stmt, best, val_pred, shadowed):
    """If `stmt` updates `best` to `max(best, val)` or `min(best, val)`, return `('max'|'min', needs_int_guard)` or None."""
    if isinstance(stmt, ast.If) and _is_noop_orelse(stmt.orelse) and len(stmt.body) == 1:
        upd = stmt.body[0]
        t_cmp = stmt.test
        if (isinstance(upd, ast.Assign) and len(upd.targets) == 1 and is_name(upd.targets[0], best)
                and val_pred(upd.value) and isinstance(t_cmp, ast.Compare) and len(t_cmp.ops) == 1):
            op, L, R = t_cmp.ops[0], t_cmp.left, t_cmp.comparators[0]
            if (val_pred(L) and is_name(R, best) and isinstance(op, ast.Gt)) or (is_name(L, best) and val_pred(R) and isinstance(op, ast.Lt)):
                return ("max", False) if "max" not in shadowed else None
            if (val_pred(L) and is_name(R, best) and isinstance(op, ast.Lt)) or (is_name(L, best) and val_pred(R) and isinstance(op, ast.Gt)):
                return ("min", False) if "min" not in shadowed else None
    if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and is_name(stmt.targets[0], best):
        v = stmt.value
        if isinstance(v, ast.Call) and call_name(v) in ("max", "min") and call_name(v) not in shadowed and len(v.args) == 2 and not v.keywords:
            which = call_name(v)
            if is_name(v.args[0], best) and val_pred(v.args[1]):
                return (which, False)
            if val_pred(v.args[0]) and is_name(v.args[1], best):
                return (which, True)
        if isinstance(v, ast.IfExp) and val_pred(v.body) and is_name(v.orelse, best) and isinstance(v.test, ast.Compare) and len(v.test.ops) == 1:
            op, L, R = v.test.ops[0], v.test.left, v.test.comparators[0]
            if (val_pred(L) and is_name(R, best) and isinstance(op, ast.Gt)) or (is_name(L, best) and val_pred(R) and isinstance(op, ast.Lt)):
                return ("max", False) if "max" not in shadowed else None
            if (val_pred(L) and is_name(R, best) and isinstance(op, ast.Lt)) or (is_name(L, best) and val_pred(R) and isinstance(op, ast.Gt)):
                return ("min", False) if "min" not in shadowed else None
    return None


def _match_seq0_loop(lp, seq, alias):
    """Match `for x in seq:`, `for x in seq[1:]:`, `for i in range(len(seq)):`, or `for i in range(1, len(seq)):`.
    Returns `(loop_var, val_pred, from_slice1)` or None."""
    if not (isinstance(lp, ast.For) and isinstance(lp.target, ast.Name) and not lp.orelse):
        return None
    lv = lp.target.id
    if is_name(lp.iter, seq):
        return lv, (lambda e, _x=lv: is_name(e, _x)), False
    if (isinstance(lp.iter, ast.Subscript) and is_name(lp.iter.value, seq)
            and isinstance(lp.iter.slice, ast.Slice) and is_const_int(lp.iter.slice.lower)
            and lp.iter.slice.lower.value == 1 and lp.iter.slice.upper is None and lp.iter.slice.step is None):
        return lv, (lambda e, _x=lv: is_name(e, _x)), True
    if isinstance(lp.iter, ast.Call) and is_name(lp.iter.func, "range") and not lp.iter.keywords:
        rargs = lp.iter.args
        if len(rargs) == 1 and _is_len_of(rargs[0], seq, alias):
            return lv, (lambda e, _s=seq, _i=lv: isinstance(e, ast.Subscript) and is_name(e.value, _s) and is_name(e.slice, _i)), False
        if len(rargs) == 2 and is_const_int(rargs[0]) and rargs[0].value in (0, 1) and _is_len_of(rargs[1], seq, alias):
            from1 = (rargs[0].value == 1)
            return lv, (lambda e, _s=seq, _i=lv: isinstance(e, ast.Subscript) and is_name(e.value, _s) and is_name(e.slice, _i)), from1
    return None


def _is_seq0_expr(node, seq=None):
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and is_const_int(node.slice) and node.slice.value == 0:
        if seq is None or node.value.id == seq:
            return node.value.id
    return None


def t_linear_scan(tree):
    """Rewrite manual linear max/min scans (single & simultaneous min/max), element-equality counts,
    keyed longest/shortest two-pass scans, `sorted(x)[0]`, and first-index search loops into C builtins/methods."""
    changes = []
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        alias = len_aliases(scope)
        shadowed = names_written(scope) & {"min", "max", "sum", "len", "sorted"}

        # Expression rewrite: `sorted(seq)[0]` -> `min(seq)` and `sorted(seq, reverse=True)[0]` -> `max(seq)` (`APPS/8`)
        for sub_n in [n for n in ast.walk(scope) if isinstance(n, ast.Subscript)]:
            if _enclosing_function(sub_n) is not fn or in_generated_fallback(sub_n):
                continue
            par = getattr(sub_n, "_parent", None)
            if isinstance(par, ast.IfExp) and par.orelse is sub_n:
                continue
            if not (is_const_int(sub_n.slice) and sub_n.slice.value == 0 and isinstance(sub_n.value, ast.Call)
                    and is_name(sub_n.value.func, "sorted") and "sorted" not in shadowed and len(sub_n.value.args) == 1
                    and isinstance(sub_n.value.args[0], ast.Name)):
                continue
            kws = sub_n.value.keywords
            rev_flag = False
            if kws:
                if len(kws) == 1 and kws[0].arg == "reverse" and isinstance(kws[0].value, ast.Constant) and isinstance(kws[0].value.value, bool):
                    rev_flag = kws[0].value.value
                else:
                    continue
            which_fn = "max" if rev_flag else "min"
            if which_fn in shadowed:
                continue
            seq_s = sub_n.value.args[0].id
            orig_e = ast.unparse(sub_n)
            new_e_s = f"({which_fn}({seq_s}) if {seq_s} else {seq_s}[0]) if isinstance({seq_s}, (list, tuple, str)) else {orig_e}"
            new_e = ast.parse(new_e_s, mode="eval").body
            changes.append(("replace_expr", fn.name if fn else None, (sub_n, new_e, None), Change(
                f"`{orig_e}` → `{which_fn}({seq_s})` (`O(n log n)` → `O(n)`)",
                f"Sorting `{seq_s}` just to read index `0` takes O(n log n); `{which_fn}({seq_s})` finds the first extremal element in O(n) with identical tie-breaking.",
                fn.name if fn else "<module>", orig_e, f"{which_fn}({seq_s})")))

        for node in ast.walk(scope):
            for _, stmts in iter_stmt_lists(node):
                if _enclosing_function(node) is not fn and node is not scope:
                    continue

                # ---- 0a) Simultaneous `(min, max)` scan (`b1_min_max`, `MBPP/145`)
                if "min" not in shadowed and "max" not in shadowed:
                    for k in range(len(stmts) - 1):
                        if _enclosing_function(stmts[k]) is not fn or in_generated_fallback(stmts[k]):
                            continue
                        mn_var = mx_var = seq_mm = None
                        lp_mm = None
                        reg_len = 0
                        v_pair = None
                        if k + 2 < len(stmts) and isinstance(stmts[k + 2], ast.For):
                            a0, a1, cand_lp = stmts[k], stmts[k + 1], stmts[k + 2]
                            if (isinstance(a0, ast.Assign) and len(a0.targets) == 1 and isinstance(a0.targets[0], ast.Name)
                                    and isinstance(a1, ast.Assign) and len(a1.targets) == 1 and isinstance(a1.targets[0], ast.Name)):
                                sq0 = _is_seq0_expr(a0.value)
                                sq1 = _is_seq0_expr(a1.value, sq0) if sq0 else None
                                if sq1 and a0.targets[0].id != a1.targets[0].id:
                                    v_pair = (a0.targets[0].id, a1.targets[0].id)
                                    seq_mm, lp_mm, reg_len = sq1, cand_lp, 3
                        if lp_mm is None and isinstance(stmts[k + 1], ast.For):
                            a0, cand_lp = stmts[k], stmts[k + 1]
                            if isinstance(a0, ast.Assign):
                                if (len(a0.targets) == 1 and isinstance(a0.targets[0], ast.Tuple) and len(a0.targets[0].elts) == 2
                                        and all(isinstance(e, ast.Name) for e in a0.targets[0].elts)
                                        and isinstance(a0.value, ast.Tuple) and len(a0.value.elts) == 2):
                                    sq0 = _is_seq0_expr(a0.value.elts[0])
                                    sq1 = _is_seq0_expr(a0.value.elts[1], sq0) if sq0 else None
                                    if sq1 and a0.targets[0].elts[0].id != a0.targets[0].elts[1].id:
                                        v_pair = (a0.targets[0].elts[0].id, a0.targets[0].elts[1].id)
                                        seq_mm, lp_mm, reg_len = sq1, cand_lp, 2
                                elif (len(a0.targets) == 2 and all(isinstance(t, ast.Name) for t in a0.targets)
                                      and a0.targets[0].id != a0.targets[1].id):
                                    sq0 = _is_seq0_expr(a0.value)
                                    if sq0:
                                        v_pair = (a0.targets[0].id, a0.targets[1].id)
                                        seq_mm, lp_mm, reg_len = sq0, cand_lp, 2
                        if lp_mm is None or v_pair is None or seq_mm in v_pair:
                            continue
                        lm = _match_seq0_loop(lp_mm, seq_mm, alias)
                        if lm is None:
                            continue
                        lv_mm, vpred_mm, from1_mm = lm
                        if lv_mm in v_pair or lv_mm == seq_mm or (lv_mm in _live_after_in_scope(scope, stmts, k + reg_len, start_idx=k)):
                            continue
                        steps_mm = None
                        if len(lp_mm.body) == 2:
                            steps_mm = (lp_mm.body[0], lp_mm.body[1])
                        elif (len(lp_mm.body) == 1 and isinstance(lp_mm.body[0], ast.If)
                              and len(lp_mm.body[0].orelse) == 1 and isinstance(lp_mm.body[0].orelse[0], ast.If)
                              and _is_noop_orelse(lp_mm.body[0].orelse[0].orelse)):
                            top_if = copy.deepcopy(lp_mm.body[0])
                            sub_if = top_if.orelse[0]
                            top_if.orelse = []
                            steps_mm = (top_if, sub_if)
                        if steps_mm is None:
                            continue
                        found_roles = {}
                        need_int_mm = False
                        for vcand in v_pair:
                            for st_cand in steps_mm:
                                mr = _match_minmax_step(st_cand, vcand, vpred_mm, shadowed)
                                if mr is not None:
                                    found_roles[mr[0]] = vcand
                                    need_int_mm = need_int_mm or mr[1]
                        if set(found_roles.keys()) == {"min", "max"} and len(set(found_roles.values())) == 2:
                            mn_var, mx_var = found_roles["min"], found_roles["max"]
                            guard_mm = f"isinstance({seq_mm}, (list, tuple, str))"
                            if need_int_mm:
                                guard_mm += f" and all(type(_v) is int for _v in {seq_mm})"
                            fast_mm = f"{mn_var}, {mx_var} = (min({seq_mm}), max({seq_mm})) if {seq_mm} else ({seq_mm}[0], {seq_mm}[0])"
                            orig_reg = [copy.deepcopy(x) for x in stmts[k:k + reg_len]]
                            guarded_mm = ast.fix_missing_locations(ast.If(
                                test=ast.parse(guard_mm, mode="eval").body,
                                body=ast.parse(fast_mm).body,
                                orelse=orig_reg,
                            ))
                            changes.append(("replace_region", fn.name if fn else None, (stmts, k, reg_len, [guarded_mm], []), Change(
                                f"Dual linear scan → `min({seq_mm}), max({seq_mm})`",
                                f"Replaces per-element Python branch bytecode with CPython's C `min()` and `max()` tight loops while preserving empty `IndexError` and tie-breaking.",
                                fn.name if fn else "<module>", _stmts_src(stmts[k:k + reg_len]), ast.unparse(guarded_mm), kind="constant")))
                            break

                # ---- 0b) Two-pass keyed longest/shortest scan (`HE/12`)
                if "max" not in shadowed and "min" not in shadowed and "len" not in shadowed:
                    for k in range(len(stmts) - 1):
                        s_mx, s_lp = stmts[k], stmts[k + 1]
                        if _enclosing_function(s_mx) is not fn or in_generated_fallback(s_mx):
                            continue
                        if not (isinstance(s_mx, ast.Assign) and len(s_mx.targets) == 1 and isinstance(s_mx.targets[0], ast.Name)
                                and isinstance(s_mx.value, ast.Call) and call_name(s_mx.value) in ("max", "min")
                                and len(s_mx.value.args) == 1 and not s_mx.value.keywords
                                and isinstance(s_mx.value.args[0], (ast.GeneratorExp, ast.ListComp))
                                and len(s_mx.value.args[0].generators) == 1 and not s_mx.value.args[0].generators[0].ifs):
                            continue
                        which_k = call_name(s_mx.value)
                        mvar = s_mx.targets[0].id
                        comp_k = s_mx.value.args[0]
                        gk = comp_k.generators[0]
                        if not (isinstance(gk.target, ast.Name) and isinstance(gk.iter, ast.Name)
                                and isinstance(comp_k.elt, ast.Call) and is_name(comp_k.elt.func, "len")
                                and len(comp_k.elt.args) == 1 and is_name(comp_k.elt.args[0], gk.target.id)):
                            continue
                        seq_k = gk.iter.id
                        if not (isinstance(s_lp, ast.For) and isinstance(s_lp.target, ast.Name) and is_name(s_lp.iter, seq_k)
                                and not s_lp.orelse and len(s_lp.body) == 1 and isinstance(s_lp.body[0], ast.If)
                                and not s_lp.body[0].orelse and len(s_lp.body[0].body) == 1
                                and isinstance(s_lp.body[0].body[0], ast.Return)
                                and is_name(s_lp.body[0].body[0].value, s_lp.target.id)):
                            continue
                        sv = s_lp.target.id
                        tk = s_lp.body[0].test
                        if (isinstance(tk, ast.Compare) and len(tk.ops) == 1 and isinstance(tk.ops[0], ast.Eq)
                                and ((isinstance(tk.left, ast.Call) and is_name(tk.left.func, "len") and len(tk.left.args) == 1 and is_name(tk.left.args[0], sv) and is_name(tk.comparators[0], mvar))
                                     or (is_name(tk.left, mvar) and isinstance(tk.comparators[0], ast.Call) and is_name(tk.comparators[0].func, "len") and len(tk.comparators[0].args) == 1 and is_name(tk.comparators[0].args[0], sv)))):
                            guarded_k = ast.fix_missing_locations(ast.If(
                                test=ast.parse(f"isinstance({seq_k}, (list, tuple)) and bool({seq_k})", mode="eval").body,
                                body=ast.parse(f"return {which_k}({seq_k}, key=len)").body,
                                orelse=[copy.deepcopy(s_mx), copy.deepcopy(s_lp)],
                            ))
                            changes.append(("replace_region", fn.name if fn else None, (stmts, k, 2, [guarded_k], []), Change(
                                f"Two-pass `{which_k}(len(...))` search → single-pass `{which_k}({seq_k}, key=len)`",
                                f"Collapses the generator pass + linear search loop into a single C `{which_k}(..., key=len)` call.",
                                fn.name if fn else "<module>", _stmts_src([s_mx, s_lp]), ast.unparse(guarded_k), kind="constant")))
                            break

                # ---- 0c) Overlapping substring count (`HE/18`, `MBPP/172`) -> C `str.find` loop
                if "len" not in shadowed:
                    for k in range(len(stmts) - 1):
                        s_c0, s_lp = stmts[k], stmts[k + 1]
                        if _enclosing_function(s_c0) is not fn or in_generated_fallback(s_c0):
                            continue
                        if not (isinstance(s_c0, ast.Assign) and len(s_c0.targets) == 1 and isinstance(s_c0.targets[0], ast.Name)
                                and _is_exact_int_const(s_c0.value, 0)
                                and isinstance(s_lp, ast.For) and isinstance(s_lp.target, ast.Name) and not s_lp.orelse
                                and len(s_lp.body) == 1 and isinstance(s_lp.body[0], ast.If) and _is_noop_orelse(s_lp.body[0].orelse)
                                and len(s_lp.body[0].body) == 1 and _is_inc1(s_lp.body[0].body[0], s_c0.targets[0].id)):
                            continue
                        cnt_v = s_c0.targets[0].id
                        iv = s_lp.target.id
                        if iv in _live_after_in_scope(scope, stmts, k + 2, start_idx=k):
                            continue
                        # Match `if S[i:i + len(P)] == P:` (or `P == S[i:i + len(P)]`) over `range(len(S) - len(P) + 1)`
                        tc = s_lp.body[0].test
                        S_nm = P_nm = None
                        if isinstance(tc, ast.Compare) and len(tc.ops) == 1 and isinstance(tc.ops[0], ast.Eq):
                            for sl_side, pat_side in ((tc.left, tc.comparators[0]), (tc.comparators[0], tc.left)):
                                if (isinstance(pat_side, ast.Name) and isinstance(sl_side, ast.Subscript)
                                        and isinstance(sl_side.value, ast.Name) and isinstance(sl_side.slice, ast.Slice)
                                        and sl_side.slice.step is None and is_name(sl_side.slice.lower, iv)
                                        and isinstance(sl_side.slice.upper, ast.BinOp) and isinstance(sl_side.slice.upper.op, ast.Add)):
                                    up = sl_side.slice.upper
                                    len_side = up.right if is_name(up.left, iv) else (up.left if is_name(up.right, iv) else None)
                                    if len_side is not None and _is_len_of(len_side, pat_side.id, alias):
                                        S_nm, P_nm = sl_side.value.id, pat_side.id
                                        break
                        if S_nm is None or P_nm is None or cnt_v in (S_nm, P_nm):
                            continue
                        # Verify `s_lp.iter` is `range(len(S) - len(P) + 1)` (or `range(0, len(S) - len(P) + 1)`)
                        if not (isinstance(s_lp.iter, ast.Call) and is_name(s_lp.iter.func, "range") and not s_lp.iter.keywords):
                            continue
                        r_hi = None
                        if len(s_lp.iter.args) == 1:
                            r_hi = s_lp.iter.args[0]
                        elif len(s_lp.iter.args) == 2 and is_const_int(s_lp.iter.args[0]) and s_lp.iter.args[0].value == 0:
                            r_hi = s_lp.iter.args[1]
                        ok_bound = False
                        if isinstance(r_hi, ast.BinOp) and isinstance(r_hi.op, ast.Add) and is_const_int(r_hi.right) and r_hi.right.value == 1:
                            sub_b = r_hi.left
                            if isinstance(sub_b, ast.BinOp) and isinstance(sub_b.op, ast.Sub) and _is_len_of(sub_b.left, S_nm, alias) and _is_len_of(sub_b.right, P_nm, alias):
                                ok_bound = True
                        if not ok_bound:
                            continue
                        used = _all_names(tree)
                        pv = _fresh("_pos", used)
                        fast_sub = (
                            f"if not {P_nm}:\n"
                            f"    {cnt_v} = max(0, len({S_nm}) + 1)\n"
                            f"else:\n"
                            f"    {cnt_v} = 0\n"
                            f"    {pv} = {S_nm}.find({P_nm})\n"
                            f"    while {pv} != -1:\n"
                            f"        {cnt_v} += 1\n"
                            f"        {pv} = {S_nm}.find({P_nm}, {pv} + 1)"
                        )
                        guarded_sub = ast.fix_missing_locations(ast.If(
                            test=ast.parse(f"isinstance({S_nm}, str) and isinstance({P_nm}, str)", mode="eval").body,
                            body=ast.parse(fast_sub).body,
                            orelse=[copy.deepcopy(s_c0), copy.deepcopy(s_lp)],
                        ))
                        changes.append(("replace_region", fn.name if fn else None, (stmts, k, 2, [guarded_sub], []), Change(
                            f"Overlapping substring slice loop → C `{S_nm}.find({P_nm}, pos)` scan",
                            f"Avoids allocating `{S_nm}[i:i + len({P_nm})]` at every index and jumps across non-matches inside CPython's C `fastsearch`.",
                            fn.name if fn else "<module>", _stmts_src([s_c0, s_lp]), ast.unparse(guarded_sub), kind="constant")))
                        break

                for k in range(len(stmts) - 1):
                    s0, s1 = stmts[k], stmts[k + 1]
                    if _enclosing_function(s0) is not fn:
                        continue
                    if in_generated_fallback(s0):
                        continue
                    # ---- 1) Linear max / min (including `best = max(best, x)`, indexed `range`, and separated init `a2`)
                    if (isinstance(s0, ast.Assign) and len(s0.targets) == 1 and isinstance(s0.targets[0], ast.Name)
                            and _is_seq0_expr(s0.value) is not None):
                        best = s0.targets[0].id
                        seq = _is_seq0_expr(s0.value)
                        lp_idx = None
                        for cand_i in range(k + 1, len(stmts)):
                            cst = stmts[cand_i]
                            if isinstance(cst, ast.For):
                                lp_idx = cand_i
                                break
                            if (isinstance(cst, ast.Assign) and _pure(cst.value)
                                    and best not in node_names(cst) and seq not in names_written(cst)):
                                continue
                            break
                        if lp_idx is not None and best != seq:
                            s_lp = stmts[lp_idx]
                            lm = _match_seq0_loop(s_lp, seq, alias)
                            if lm is not None and len(s_lp.body) == 1:
                                x, vpred, from_slice1 = lm
                                mr = _match_minmax_step(s_lp.body[0], best, vpred, shadowed)
                                mid_stmts = stmts[k + 1:lp_idx]
                                after_lp = _live_after_in_scope(scope, stmts, lp_idx + 1, start_idx=k)
                                if mr is not None and x != best and x not in after_lp:
                                    which, need_int = mr
                                    cmp_sym = ">" if which == "max" else "<"
                                    if from_slice1:
                                        rhs_expr = f"{which}({seq}) if {seq} else {seq}[0]"
                                    else:
                                        rhs_expr = f"({which}({seq}) if len({seq}) > 1 else ({seq}[0] if not ({seq}[0] {cmp_sym} {seq}[0]) else {seq}[0])) if {seq} else {seq}[0]"
                                    guard_s = f"isinstance({seq}, (list, tuple, str))"
                                    if need_int:
                                        guard_s += f" and all(type(_v) is int for _v in {seq})"
                                    fast_stmts = [copy.deepcopy(ms) for ms in mid_stmts] + ast.parse(f"{best} = {rhs_expr}").body
                                    orig_all = [copy.deepcopy(st_o) for st_o in stmts[k:lp_idx + 1]]
                                    guarded = ast.fix_missing_locations(ast.If(
                                        test=ast.parse(guard_s, mode="eval").body,
                                        body=fast_stmts,
                                        orelse=orig_all,
                                    ))
                                    changes.append(("replace_region", fn.name if fn else None, (stmts, k, lp_idx - k + 1, [guarded], []), Change(
                                        f"Linear scan → `{which}({seq})`",
                                        f"Built-in `{which}()` scans `{seq}` in C while preserving empty-sequence `IndexError` and tie-breaking semantics.",
                                        fn.name if fn else "<module>", _stmts_src(stmts[k:lp_idx + 1]), _stmts_src([guarded]), kind="constant")))
                                    continue
                    # ---- 2) Linear equality count: `cnt = 0; for x in seq: if x == val: cnt += 1`
                    if (isinstance(s0, ast.Assign) and len(s0.targets) == 1 and isinstance(s0.targets[0], ast.Name)
                            and isinstance(s0.value, ast.Constant) and type(s0.value.value) is int and s0.value.value == 0
                            and isinstance(s1, ast.For) and isinstance(s1.target, ast.Name) and isinstance(s1.iter, ast.Name)
                            and not s1.orelse and len(s1.body) == 1 and isinstance(s1.body[0], ast.If) and _is_noop_orelse(s1.body[0].orelse)
                            and len(s1.body[0].body) == 1 and _is_inc1(s1.body[0].body[0], s0.targets[0].id)):
                        cnt = s0.targets[0].id
                        x = s1.target.id
                        seq = s1.iter.id
                        t_cmp = s1.body[0].test
                        if (len({cnt, x, seq}) == 3 and not _names_used_after(scope, [s0, s1], {x})
                                and isinstance(t_cmp, ast.Compare) and len(t_cmp.ops) == 1 and isinstance(t_cmp.ops[0], ast.Eq)):
                            L, R = t_cmp.left, t_cmp.comparators[0]
                            val_node = R if is_name(L, x) else (L if is_name(R, x) else None)
                            if val_node is not None and _pure(val_node) and not (node_names(val_node) & {x, cnt}):
                                vsrc = ast.unparse(val_node)
                                guard_src = (
                                    f"(isinstance({seq}, str) and isinstance({vsrc}, str) and len({vsrc}) == 1) or "
                                    f"(isinstance({seq}, (list, tuple)) and isinstance({vsrc}, (int, float, str, bytes, bool, type(None))) and ({vsrc} == {vsrc}))"
                                )
                                guarded = ast.fix_missing_locations(ast.If(
                                    test=ast.parse(guard_src, mode="eval").body,
                                    body=ast.parse(f"{cnt} = {seq}.count({vsrc})").body,
                                    orelse=[copy.deepcopy(s0), copy.deepcopy(s1)],
                                ))
                                changes.append(("replace_pair", fn.name if fn else None, (stmts, k, guarded), Change(
                                    f"Element-equality count loop → `{seq}.count(...)`",
                                    f"`.count()` scans `{seq}` in C with zero intermediate list allocation (guarding NaN and multi-char string cases).",
                                    fn.name if fn else "<module>", _stmts_src([s0, s1]), _stmts_src([guarded]), kind="constant")))
                                continue
                    # ---- 3) First-index linear search: `for i in range(len(seq)): if seq[i] == val: return i` + `return -1|None`
                    if (isinstance(s0, ast.For) and not s0.orelse and len(s0.body) == 1
                            and isinstance(s0.body[0], ast.If) and not s0.body[0].orelse and len(s0.body[0].body) == 1
                            and isinstance(s0.body[0].body[0], ast.Return)
                            and isinstance(s1, ast.Return) and s1.value is not None):
                        def_ok = (
                            (isinstance(s1.value, ast.Constant) and s1.value.value is None)
                            or (isinstance(s1.value, ast.UnaryOp) and isinstance(s1.value.op, ast.USub) and is_const_int(s1.value.operand) and s1.value.operand.value == 1)
                            or (is_const_int(s1.value) and s1.value.value == -1)
                        )
                        if not def_ok:
                            continue
                        def_is_neg1 = not (isinstance(s1.value, ast.Constant) and s1.value.value is None)
                        seq = idx_var = elem_var = None
                        if isinstance(s0.target, ast.Name) and isinstance(s0.iter, ast.Call) and is_name(s0.iter.func, "range") and len(s0.iter.args) == 1:
                            seq = _len_target(s0.iter.args[0], alias)
                            idx_var = s0.target.id
                        elif (isinstance(s0.target, ast.Tuple) and len(s0.target.elts) == 2
                              and all(isinstance(e, ast.Name) for e in s0.target.elts)
                              and isinstance(s0.iter, ast.Call) and is_name(s0.iter.func, "enumerate")
                              and len(s0.iter.args) == 1 and not s0.iter.keywords and isinstance(s0.iter.args[0], ast.Name)):
                            idx_var, elem_var = s0.target.elts[0].id, s0.target.elts[1].id
                            seq = s0.iter.args[0].id
                        ret_in = s0.body[0].body[0]
                        t_cmp = s0.body[0].test
                        if seq and idx_var and is_name(ret_in.value, idx_var) and isinstance(t_cmp, ast.Compare) and len(t_cmp.ops) == 1 and isinstance(t_cmp.ops[0], ast.Eq):
                            L, R = t_cmp.left, t_cmp.comparators[0]

                            def _is_elem(e):
                                if elem_var and is_name(e, elem_var):
                                    return True
                                return isinstance(e, ast.Subscript) and is_name(e.value, seq) and is_name(e.slice, idx_var)

                            val_node = R if _is_elem(L) else (L if _is_elem(R) else None)
                            forbid = {idx_var, seq} | ({elem_var} if elem_var else set())
                            if val_node is not None and _pure(val_node) and not (node_names(val_node) & forbid):
                                vsrc = ast.unparse(val_node)
                                def_src = "-1" if def_is_neg1 else "None"
                                used = _all_names(tree)
                                vpos = _fresh("_idx", used)
                                str_ret = f"return {seq}.find({vsrc})" if def_is_neg1 else f"{vpos} = {seq}.find({vsrc})\n    return {vpos} if {vpos} != -1 else None"
                                fast_src = (
                                    f"if isinstance({seq}, str):\n"
                                    f"    {str_ret}\n"
                                    f"try:\n"
                                    f"    return {seq}.index({vsrc})\n"
                                    f"except ValueError:\n"
                                    f"    return {def_src}"
                                )
                                guard_src = (
                                    f"(isinstance({seq}, str) and isinstance({vsrc}, str) and len({vsrc}) == 1) or "
                                    f"(isinstance({seq}, (list, tuple)) and isinstance({vsrc}, (int, float, str, bytes, bool, type(None))) and ({vsrc} == {vsrc}))"
                                )
                                guarded = ast.fix_missing_locations(ast.If(
                                    test=ast.parse(guard_src, mode="eval").body,
                                    body=ast.parse(fast_src).body,
                                    orelse=[copy.deepcopy(s0), copy.deepcopy(s1)],
                                ))
                                changes.append(("replace_pair", fn.name if fn else None, (stmts, k, guarded), Change(
                                    f"Linear index search → `{seq}.find()` / `{seq}.index()`",
                                    f"C-level `.find()` (on `str`) and `.index()` (on `list`/`tuple`) scan memory directly without per-element Python loop overhead.",
                                    fn.name if fn else "<module>", _stmts_src([s0, s1]), _stmts_src([guarded]), kind="constant")))
                                continue
                    # ---- 4) Index-based linear max / min: `best = seq[0]; for i in range([1,] len(seq)): if seq[i] > best: best = seq[i]`
                    if (isinstance(s0, ast.Assign) and len(s0.targets) == 1 and isinstance(s0.targets[0], ast.Name)
                            and isinstance(s0.value, ast.Subscript) and isinstance(s0.value.value, ast.Name)
                            and is_const_int(s0.value.slice) and s0.value.slice.value == 0
                            and isinstance(s1, ast.For) and isinstance(s1.target, ast.Name) and not s1.orelse
                            and isinstance(s1.iter, ast.Call) and is_name(s1.iter.func, "range") and 1 <= len(s1.iter.args) <= 2 and not s1.iter.keywords
                            and len(s1.body) == 1 and isinstance(s1.body[0], ast.If) and not s1.body[0].orelse
                            and len(s1.body[0].body) == 1 and isinstance(s1.body[0].body[0], ast.Assign)):
                        best = s0.targets[0].id
                        seq = s0.value.value.id
                        idx_v = s1.target.id
                        r_lo = 0 if len(s1.iter.args) == 1 else (s1.iter.args[0].value if is_const_int(s1.iter.args[0]) else None)
                        r_seq = _len_target(s1.iter.args[-1], alias)
                        upd = s1.body[0].body[0]
                        t_cmp = s1.body[0].test
                        if (r_lo in (0, 1) and r_seq == seq and len({best, seq, idx_v}) == 3
                                and not _names_used_after(scope, [s0, s1], {idx_v})
                                and len(upd.targets) == 1 and is_name(upd.targets[0], best)
                                and isinstance(upd.value, ast.Subscript) and is_name(upd.value.value, seq) and is_name(upd.value.slice, idx_v)
                                and isinstance(t_cmp, ast.Compare) and len(t_cmp.ops) == 1):
                            op, L, R = t_cmp.ops[0], t_cmp.left, t_cmp.comparators[0]
                            l_sub = isinstance(L, ast.Subscript) and is_name(L.value, seq) and is_name(L.slice, idx_v)
                            r_sub = isinstance(R, ast.Subscript) and is_name(R.value, seq) and is_name(R.slice, idx_v)
                            which = None
                            if (l_sub and is_name(R, best) and isinstance(op, ast.Gt)) or (is_name(L, best) and r_sub and isinstance(op, ast.Lt)):
                                which = "max"
                            elif (l_sub and is_name(R, best) and isinstance(op, ast.Lt)) or (is_name(L, best) and r_sub and isinstance(op, ast.Gt)):
                                which = "min"
                            if which is not None:
                                cmp_sym = ">" if which == "max" else "<"
                                rhs_expr = (f"{which}({seq}) if {seq} else {seq}[0]" if r_lo == 1
                                            else f"({which}({seq}) if len({seq}) > 1 else ({seq}[0] if not ({seq}[0] {cmp_sym} {seq}[0]) else {seq}[0])) if {seq} else {seq}[0]")
                                guarded = ast.fix_missing_locations(ast.If(
                                    test=ast.parse(f"isinstance({seq}, (list, tuple, str))", mode="eval").body,
                                    body=ast.parse(f"{best} = {rhs_expr}").body,
                                    orelse=[copy.deepcopy(s0), copy.deepcopy(s1)],
                                ))
                                changes.append(("replace_pair", fn.name if fn else None, (stmts, k, guarded), Change(
                                    f"Index-based scan → `{which}({seq})`",
                                    f"Built-in `{which}()` scans `{seq}` in C without Python index/subscript loop dispatch.",
                                    fn.name if fn else "<module>", _stmts_src([s0, s1]), _stmts_src([guarded]), kind="constant")))
                                continue
                    # ---- 5) Early-return linear membership / predicate scan: `for x in seq: if x == val: return True` + `return False`
                    if (isinstance(s0, ast.For) and isinstance(s0.target, ast.Name) and isinstance(s0.iter, ast.Name) and not s0.orelse
                            and len(s0.body) == 1 and isinstance(s0.body[0], ast.If) and not s0.body[0].orelse
                            and len(s0.body[0].body) == 1 and isinstance(s0.body[0].body[0], ast.Return)
                            and isinstance(s1, ast.Return)
                            and isinstance(s0.body[0].body[0].value, ast.Constant) and isinstance(s1.value, ast.Constant)
                            and type(s0.body[0].body[0].value.value) is bool and type(s1.value.value) is bool
                            and s0.body[0].body[0].value.value != s1.value.value):
                        x = s0.target.id
                        seq = s0.iter.id
                        ret_early = s0.body[0].body[0].value.value
                        t_cmp = s0.body[0].test
                        if x != seq and _pure(t_cmp):
                            # Equality membership `x == val`
                            val_node = None
                            if isinstance(t_cmp, ast.Compare) and len(t_cmp.ops) == 1 and isinstance(t_cmp.ops[0], ast.Eq):
                                L, R = t_cmp.left, t_cmp.comparators[0]
                                val_node = R if is_name(L, x) else (L if is_name(R, x) else None)
                            if val_node is not None and not (node_names(val_node) & {x, seq}):
                                vsrc = ast.unparse(val_node)
                                expr_in = f"{vsrc} in {seq}" if ret_early else f"{vsrc} not in {seq}"
                                guard_src = (
                                    f"(isinstance({seq}, str) and isinstance({vsrc}, str) and len({vsrc}) == 1) or "
                                    f"(isinstance({seq}, (list, tuple, set, frozenset, dict)) and isinstance({vsrc}, (int, float, str, bytes, bool, type(None))) and ({vsrc} == {vsrc}))"
                                )
                                guarded = ast.fix_missing_locations(ast.If(
                                    test=ast.parse(guard_src, mode="eval").body,
                                    body=ast.parse(f"return {expr_in}").body,
                                    orelse=[copy.deepcopy(s0), copy.deepcopy(s1)],
                                ))
                                changes.append(("replace_pair", fn.name if fn else None, (stmts, k, guarded), Change(
                                    f"Linear membership scan → `{expr_in}`",
                                    f"Python's `in` operator scans `{seq}` in C without bytecode loop overhead.",
                                    fn.name if fn else "<module>", _stmts_src([s0, s1]), _stmts_src([guarded]), kind="constant")))
                                continue
    return changes


def _match_divides_zero(cmp_node, d_name):
    """If `cmp_node` is `a % d == 0`, `0 == a % d`, or `not (a % d)` for `Name(a)`, return `a`."""
    if isinstance(cmp_node, ast.UnaryOp) and isinstance(cmp_node.op, ast.Not):
        opnd = cmp_node.operand
        if isinstance(opnd, ast.BinOp) and isinstance(opnd.op, ast.Mod) and isinstance(opnd.left, ast.Name) and is_name(opnd.right, d_name):
            return opnd.left.id
    if not (isinstance(cmp_node, ast.Compare) and len(cmp_node.ops) == 1 and isinstance(cmp_node.ops[0], ast.Eq)):
        return None
    L, R = cmp_node.left, cmp_node.comparators[0]
    mod_node = L if (is_const_int(R) and R.value == 0) else (R if (is_const_int(L) and L.value == 0) else None)
    if isinstance(mod_node, ast.BinOp) and isinstance(mod_node.op, ast.Mod) and isinstance(mod_node.left, ast.Name) and is_name(mod_node.right, d_name):
        return mod_node.left.id
    return None


def _match_both_divide(test_node, d_name):
    """Match `(a % d == 0) and (b % d == 0)` -> `(a, b)`."""
    if not (isinstance(test_node, ast.BoolOp) and isinstance(test_node.op, ast.And) and len(test_node.values) == 2):
        return None
    a = _match_divides_zero(test_node.values[0], d_name)
    b = _match_divides_zero(test_node.values[1], d_name)
    if a and b and a != b and d_name not in (a, b):
        return a, b
    return None


def _is_min_pair_call(node, a, b, plus_one=False):
    target = node
    if plus_one:
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            if is_const_int(node.right) and node.right.value == 1:
                target = node.left
            elif is_const_int(node.left) and node.left.value == 1:
                target = node.right
            else:
                return False
        else:
            return False
    if isinstance(target, ast.Call) and is_name(target.func, "min") and len(target.args) == 2 and not target.keywords:
        if all(isinstance(x, ast.Name) for x in target.args):
            return {target.args[0].id, target.args[1].id} == {a, b}
    return False


def _match_sub_assign(stmt):
    """Match `x -= y` or `x = x - y` -> `(x, y)`."""
    if isinstance(stmt, ast.AugAssign) and isinstance(stmt.op, ast.Sub) and isinstance(stmt.target, ast.Name) and isinstance(stmt.value, ast.Name):
        return stmt.target.id, stmt.value.id
    if (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name)
            and isinstance(stmt.value, ast.BinOp) and isinstance(stmt.value.op, ast.Sub)
            and is_name(stmt.value.left, stmt.targets[0].id) and isinstance(stmt.value.right, ast.Name)):
        return stmt.targets[0].id, stmt.value.right.id
    return None


def t_gcd_reduction(tree):
    """Rewrite brute-force divisor scans (upward/downward) and subtractive/modulo Euclidean loops into C `math.gcd(a, b)`."""
    changes = []
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        for _, stmts in _iter_owned_stmt_lists(scope):
            for k, s0 in enumerate(stmts):
                if in_generated_fallback(s0):
                    continue
                # Form 1: `best = 1; for d in range(1|2, min(a, b) + 1): if a % d == 0 and b % d == 0: best = d`
                if k + 1 < len(stmts):
                    s1 = stmts[k + 1]
                    if (isinstance(s0, ast.Assign) and len(s0.targets) == 1 and isinstance(s0.targets[0], ast.Name)
                            and is_const_int(s0.value) and s0.value.value in (0, 1)
                            and isinstance(s1, ast.For) and isinstance(s1.target, ast.Name) and not s1.orelse
                            and isinstance(s1.iter, ast.Call) and is_name(s1.iter.func, "range") and len(s1.iter.args) == 2 and not s1.iter.keywords
                            and len(s1.body) == 1 and isinstance(s1.body[0], ast.If) and not s1.body[0].orelse
                            and len(s1.body[0].body) == 1 and isinstance(s1.body[0].body[0], ast.Assign)):
                        best = s0.targets[0].id
                        init_v = s0.value.value
                        d = s1.target.id
                        lo_arg, hi_arg = s1.iter.args
                        upd = s1.body[0].body[0]
                        pair = _match_both_divide(s1.body[0].test, d)
                        after_names = _live_after_in_scope(scope, stmts, k + 2)
                        if (pair and is_const_int(lo_arg) and (lo_arg.value == 1 or (lo_arg.value == 2 and init_v == 1))
                                and _is_min_pair_call(hi_arg, pair[0], pair[1], plus_one=True)
                                and len(upd.targets) == 1 and is_name(upd.targets[0], best) and is_name(upd.value, d)
                                and best not in {pair[0], pair[1], d} and d not in after_names):
                            a, b = pair
                            guarded = ast.fix_missing_locations(ast.If(
                                test=ast.parse(f"type({a}) is int and type({b}) is int and {a} > 0 and {b} > 0", mode="eval").body,
                                body=ast.parse(f"{best} = math.gcd({a}, {b})").body,
                                orelse=[copy.deepcopy(s0), copy.deepcopy(s1)],
                            ))
                            changes.append(("replace_region", fn.name if fn else None, (stmts, k, 2, [guarded], ["math"]), Change(
                                f"Brute-force divisor scan → `math.gcd({a}, {b})`",
                                f"Testing every divisor up to `min({a}, {b})` is O(n). CPython's binary/Lehmer `math.gcd` computes the greatest common divisor in O(log(min({a}, {b}))).",
                                fn.name if fn else "<module>", _stmts_src([s0, s1]), ast.unparse(guarded))))
                            break

                # Form 2: `for d in range(min(a, b), 0, -1): if a % d == 0 and b % d == 0: return d`
                if (isinstance(s0, ast.For) and isinstance(s0.target, ast.Name) and not s0.orelse
                        and isinstance(s0.iter, ast.Call) and is_name(s0.iter.func, "range") and len(s0.iter.args) == 3 and not s0.iter.keywords
                        and len(s0.body) == 1 and isinstance(s0.body[0], ast.If) and not s0.body[0].orelse
                        and len(s0.body[0].body) == 1 and isinstance(s0.body[0].body[0], ast.Return)):
                    d = s0.target.id
                    hi_arg, stop_arg, step_arg = s0.iter.args
                    step_neg1 = (isinstance(step_arg, ast.UnaryOp) and isinstance(step_arg.op, ast.USub) and is_const_int(step_arg.operand) and step_arg.operand.value == 1) or (is_const_int(step_arg) and step_arg.value == -1)
                    pair = _match_both_divide(s0.body[0].test, d)
                    if pair and step_neg1 and is_const_int(stop_arg) and stop_arg.value == 0 and _is_min_pair_call(hi_arg, pair[0], pair[1], plus_one=False) and is_name(s0.body[0].body[0].value, d):
                        a, b = pair
                        guarded = ast.fix_missing_locations(ast.If(
                            test=ast.parse(f"type({a}) is int and type({b}) is int and {a} > 0 and {b} > 0", mode="eval").body,
                            body=ast.parse(f"return math.gcd({a}, {b})").body,
                            orelse=[copy.deepcopy(s0)],
                        ))
                        changes.append(("replace_region", fn.name if fn else None, (stmts, k, 1, [guarded], ["math"]), Change(
                            f"Downward divisor scan → `math.gcd({a}, {b})`",
                            f"Scanning downward from `min({a}, {b})` takes O(n) in the coprime case; `math.gcd` runs in O(log(min({a}, {b}))) in C.",
                            fn.name if fn else "<module>", ast.unparse(s0), ast.unparse(guarded))))
                        break

                # Form 3: Subtractive Euclidean `while a != b: if a > b: a -= b else: b -= a`
                if (isinstance(s0, ast.While) and not s0.orelse and len(s0.body) == 1
                        and isinstance(s0.test, ast.Compare) and len(s0.test.ops) == 1 and isinstance(s0.test.ops[0], ast.NotEq)
                        and isinstance(s0.test.left, ast.Name) and isinstance(s0.test.comparators[0], ast.Name)
                        and isinstance(s0.body[0], ast.If) and len(s0.body[0].body) == 1 and len(s0.body[0].orelse) == 1):
                    u, v = s0.test.left.id, s0.test.comparators[0].id
                    iff = s0.body[0]
                    b_sub = _match_sub_assign(iff.body[0])
                    e_sub = _match_sub_assign(iff.orelse[0])
                    if u != v and b_sub and e_sub and isinstance(iff.test, ast.Compare) and len(iff.test.ops) == 1:
                        cL, cOp, cR = iff.test.left, iff.test.ops[0], iff.test.comparators[0]
                        valid_euclid = False
                        if isinstance(cL, ast.Name) and isinstance(cR, ast.Name) and {cL.id, cR.id} == {u, v}:
                            larger = cL.id if isinstance(cOp, ast.Gt) else (cR.id if isinstance(cOp, ast.Lt) else None)
                            if larger is not None:
                                smaller = v if larger == u else u
                                if b_sub == (larger, smaller) and e_sub == (smaller, larger):
                                    valid_euclid = True
                        if valid_euclid:
                            guarded = ast.fix_missing_locations(ast.If(
                                test=ast.parse(f"type({u}) is int and type({v}) is int and {u} > 0 and {v} > 0", mode="eval").body,
                                body=ast.parse(f"{u} = {v} = math.gcd({u}, {v})").body,
                                orelse=[copy.deepcopy(s0)],
                            ))
                            changes.append(("replace_region", fn.name if fn else None, (stmts, k, 1, [guarded], ["math"]), Change(
                                f"Subtractive Euclidean loop → `math.gcd({u}, {v})`",
                                f"Repeated subtraction takes O(max({u}, {v})) steps on skewed inputs; `math.gcd` runs in O(log(min({u}, {v}))) in C.",
                                fn.name if fn else "<module>", ast.unparse(s0), ast.unparse(guarded))))
                            break

                # Form 4: Modulo Euclidean `while b: a, b = b, a % b` (`HE/13`, `APPS/29`)
                if isinstance(s0, ast.While) and not s0.orelse:
                    b_nm, b_mode = _while_pos_or_nonzero(s0.test)
                    a_nm = None
                    if b_nm is not None and len(s0.body) == 1:
                        st_sw = s0.body[0]
                        if (isinstance(st_sw, ast.Assign) and len(st_sw.targets) == 1
                                and isinstance(st_sw.targets[0], ast.Tuple) and len(st_sw.targets[0].elts) == 2
                                and all(isinstance(e, ast.Name) for e in st_sw.targets[0].elts)
                                and isinstance(st_sw.value, ast.Tuple) and len(st_sw.value.elts) == 2):
                            t0, t1 = st_sw.targets[0].elts[0].id, st_sw.targets[0].elts[1].id
                            v0, v1 = st_sw.value.elts
                            if (t1 == b_nm and t0 != b_nm and is_name(v0, b_nm)
                                    and isinstance(v1, ast.BinOp) and isinstance(v1.op, ast.Mod)
                                    and is_name(v1.left, t0) and is_name(v1.right, b_nm)):
                                a_nm = t0
                    if a_nm is not None:
                        guarded = ast.fix_missing_locations(ast.If(
                            test=ast.parse(f"type({a_nm}) is int and type({b_nm}) is int and {a_nm} >= 0 and {b_nm} >= 0", mode="eval").body,
                            body=ast.parse(f"{a_nm}, {b_nm} = math.gcd({a_nm}, {b_nm}), 0").body,
                            orelse=[copy.deepcopy(s0)],
                        ))
                        changes.append(("replace_region", fn.name if fn else None, (stmts, k, 1, [guarded], ["math"]), Change(
                            f"Euclidean modulo loop → `math.gcd({a_nm}, {b_nm})`",
                            f"Delegates Euclidean division steps to CPython's C Lehmer/Stein `math.gcd` implementation (preserving negative-modulus parity via fallback).",
                            fn.name if fn else "<module>", ast.unparse(s0), ast.unparse(guarded), kind="constant")))
                        break
    return changes


def _match_in_or_not_in(node, elem_name):
    """Return ('in'|'not_in', seq_name) if `node` tests `elem_name in seq` or `elem_name not in seq` / `not (elem_name in seq)`."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        sub = _match_in_or_not_in(node.operand, elem_name)
        if sub is not None:
            return ("not_in" if sub[0] == "in" else "in"), sub[1]
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and is_name(node.left, elem_name) and isinstance(node.comparators[0], ast.Name):
        if isinstance(node.ops[0], ast.In):
            return "in", node.comparators[0].id
        if isinstance(node.ops[0], ast.NotIn):
            return "not_in", node.comparators[0].id
    return None


def t_order_dedup(tree):
    """Rewrite O(n²) order-preserving deduplication & deduplicated set intersection into O(n) `dict.fromkeys` + `set`."""
    changes = []
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        for _, stmts in _iter_owned_stmt_lists(scope):
            for k in range(len(stmts) - 1):
                s0, s1 = stmts[k], stmts[k + 1]
                if in_generated_fallback(s0):
                    continue
                if not (isinstance(s0, ast.Assign) and len(s0.targets) == 1 and isinstance(s0.targets[0], ast.Name)
                        and isinstance(s0.value, ast.List) and not s0.value.elts
                        and isinstance(s1, ast.For) and isinstance(s1.target, ast.Name) and isinstance(s1.iter, ast.Name) and not s1.orelse
                        and len(s1.body) == 1 and isinstance(s1.body[0], ast.If) and not s1.body[0].orelse
                        and len(s1.body[0].body) == 1 and isinstance(s1.body[0].body[0], ast.Expr)
                        and isinstance(s1.body[0].body[0].value, ast.Call)):
                    continue
                res = s0.targets[0].id
                x = s1.target.id
                a = s1.iter.id
                call = s1.body[0].body[0].value
                if not (call_name(call) == ".append" and is_name(call.func.value, res) and len(call.args) == 1 and is_name(call.args[0], x)):
                    continue
                after_names = _live_after_in_scope(scope, stmts, k + 2)
                if len({res, x, a}) != 3 or x in after_names:
                    continue
                test = s1.body[0].test
                # Form 1: `if x not in res: res.append(x)` -> `res = list(dict.fromkeys(a))`
                m1 = _match_in_or_not_in(test, x)
                if m1 == ("not_in", res):
                    guard_src = (
                        f"isinstance({a}, (list, tuple, str)) and "
                        f"all(isinstance(_v, (int, str, bytes, bool)) or (isinstance(_v, float) and _v == _v) for _v in {a})"
                    )
                    guarded = ast.fix_missing_locations(ast.If(
                        test=ast.parse(guard_src, mode="eval").body,
                        body=ast.parse(f"{res} = list(dict.fromkeys({a}))").body,
                        orelse=[copy.deepcopy(s0), copy.deepcopy(s1)],
                    ))
                    changes.append(("replace_region", fn.name if fn else None, (stmts, k, 2, [guarded], []), Change(
                        f"Order-preserving deduplication → `list(dict.fromkeys({a}))`",
                        f"`{x} not in {res}` scans `{res}` linearly on every iteration (O(n²)). `dict.fromkeys({a})` deduplicates in O(n) in C while preserving first-seen order.",
                        fn.name if fn else "<module>", _stmts_src([s0, s1]), ast.unparse(guarded))))
                    break
                # Form 2: `if x in b and x not in res: res.append(x)` (intersection)
                #      or `if x not in b and x not in res: res.append(x)` (difference)
                if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And) and len(test.values) == 2:
                    p0 = _match_in_or_not_in(test.values[0], x)
                    p1 = _match_in_or_not_in(test.values[1], x)
                    b = None
                    b_mode = None
                    if p0 and p1:
                        if p1 == ("not_in", res) and p0[1] != res:
                            b_mode, b = p0
                        elif p0 == ("not_in", res) and p1[1] != res:
                            b_mode, b = p1
                    if b and b_mode in ("in", "not_in") and b not in {res, x}:
                        used = _all_names(tree)
                        b_set = _fresh(f"_{b}_set", used)
                        xv = _fresh("_x", used)
                        guard_src = (
                            f"isinstance({a}, (list, tuple, str)) and isinstance({b}, (list, tuple, set, frozenset)) and "
                            f"all(isinstance(_v, (int, str, bytes, bool)) or (isinstance(_v, float) and _v == _v) for _v in {a}) and "
                            f"all(isinstance(_v, (int, str, bytes, bool)) or (isinstance(_v, float) and _v == _v) for _v in {b})"
                        )
                        op_str = "in" if b_mode == "in" else "not in"
                        op_label = "intersection" if b_mode == "in" else "difference"
                        fast_src = f"{b_set} = set({b})\n{res} = [{xv} for {xv} in dict.fromkeys({a}) if {xv} {op_str} {b_set}]"
                        guarded = ast.fix_missing_locations(ast.If(
                            test=ast.parse(guard_src, mode="eval").body,
                            body=ast.parse(fast_src).body,
                            orelse=[copy.deepcopy(s0), copy.deepcopy(s1)],
                        ))
                        changes.append(("replace_region", fn.name if fn else None, (stmts, k, 2, [guarded], []), Change(
                            f"Order-preserving {op_label} → `dict.fromkeys({a})` + `set({b})`",
                            f"Replaces O(n²) linear membership + deduplication scans with O(n) C hash-table deduplication and O(1) set lookup while preserving exact first-seen order.",
                            fn.name if fn else "<module>", _stmts_src([s0, s1]), ast.unparse(guarded))))
                        break
    return changes


def _match_divisor_comp(comp_node):
    """If `comp_node` is `(elt for d in range(1, n [+ 1]) if n % d == 0 [or not n % d])`,
    return `(n_var, d_var, inclusive_bool, elt_node)` or None."""
    if not (isinstance(comp_node, (ast.ListComp, ast.GeneratorExp)) and len(comp_node.generators) == 1):
        return None
    g = comp_node.generators[0]
    if g.is_async or len(g.ifs) != 1 or not isinstance(g.target, ast.Name):
        return None
    d_var = g.target.id
    if not (isinstance(g.iter, ast.Call) and is_name(g.iter.func, "range") and len(g.iter.args) == 2 and not g.iter.keywords):
        return None
    lo_a, hi_a = g.iter.args
    if not (is_const_int(lo_a) and lo_a.value == 1):
        return None
    n_var = _match_divides_zero(g.ifs[0], d_var)
    if not n_var or n_var == d_var:
        return None
    if is_name(hi_a, n_var):
        return n_var, d_var, False, comp_node.elt
    if isinstance(hi_a, ast.BinOp) and isinstance(hi_a.op, ast.Add):
        if (is_name(hi_a.left, n_var) and is_const_int(hi_a.right) and hi_a.right.value == 1) or (
            is_name(hi_a.right, n_var) and is_const_int(hi_a.left) and hi_a.left.value == 1
        ):
            return n_var, d_var, True, comp_node.elt
    return None


def t_divisor_sqrt(tree):
    """Rewrite O(n) single-integer divisor loops & comprehensions (`range(1, n + 1)`, `range(1, n)`, `range(2, n)`,
    and downward largest-proper-divisor scans) into O(√n) paired trial division via `math.isqrt(n)`."""
    changes = []
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        shadowed_div = names_written(scope) & {"sum", "len", "range"}
        for _, stmts in _iter_owned_stmt_lists(scope):
            # A) Downward largest proper divisor (`HE/24`):
            #    `for i in reversed(range(n)): if n % i == 0: return i` or `for i in range(n - 1, 0, -1): ...`
            for k, s_ld in enumerate(stmts):
                if in_generated_fallback(s_ld) or not (isinstance(s_ld, ast.For) and isinstance(s_ld.target, ast.Name) and not s_ld.orelse and len(s_ld.body) == 1):
                    continue
                iv_ld = s_ld.target.id
                iff_ld = s_ld.body[0]
                if not (isinstance(iff_ld, ast.If) and not iff_ld.orelse and len(iff_ld.body) == 1
                        and isinstance(iff_ld.body[0], ast.Return) and is_name(iff_ld.body[0].value, iv_ld)):
                    continue
                n_ld = _match_divides_zero(iff_ld.test, iv_ld)
                if not n_ld or n_ld == iv_ld:
                    continue
                it_ld = s_ld.iter
                ok_down = False
                if (isinstance(it_ld, ast.Call) and is_name(it_ld.func, "reversed") and len(it_ld.args) == 1 and not it_ld.keywords
                        and isinstance(it_ld.args[0], ast.Call) and is_name(it_ld.args[0].func, "range")
                        and not it_ld.args[0].keywords):
                    r_in = it_ld.args[0].args
                    if len(r_in) == 1 and is_name(r_in[0], n_ld):
                        ok_down = True
                    elif len(r_in) == 2 and is_const_int(r_in[0]) and r_in[0].value in (0, 1) and is_name(r_in[1], n_ld):
                        ok_down = True
                elif isinstance(it_ld, ast.Call) and is_name(it_ld.func, "range") and len(it_ld.args) == 3 and not it_ld.keywords:
                    a0, a1, a2 = it_ld.args
                    step_m1 = (is_const_int(a2) and a2.value == -1) or (isinstance(a2, ast.UnaryOp) and isinstance(a2.op, ast.USub) and is_const_int(a2.operand) and a2.operand.value == 1)
                    if (step_m1 and is_const_int(a1) and a1.value == 0
                            and isinstance(a0, ast.BinOp) and isinstance(a0.op, ast.Sub)
                            and is_name(a0.left, n_ld) and is_const_int(a0.right) and a0.right.value == 1):
                        ok_down = True
                if ok_down:
                    used = _all_names(tree)
                    dv = _fresh("_d", used)
                    fast_ld = (
                        f"for {dv} in range(2, math.isqrt({n_ld}) + 1):\n"
                        f"    if {n_ld} % {dv} == 0:\n"
                        f"        return {n_ld} // {dv}\n"
                        f"return 1"
                    )
                    guarded_ld = ast.fix_missing_locations(ast.If(
                        test=ast.parse(f"type({n_ld}) is int and {n_ld} >= 2", mode="eval").body,
                        body=ast.parse(fast_ld).body,
                        orelse=[copy.deepcopy(s_ld)],
                    ))
                    changes.append(("replace_region", fn.name if fn else None, (stmts, k, 1, [guarded_ld], ["math"]), Change(
                        f"Downward largest-divisor scan → O(√n) smallest-factor quotient",
                        f"The largest proper divisor of `{n_ld} >= 2` is `{n_ld} // p` where `p` is the smallest factor ≥ 2 (or `1` if prime), found in O(√n) instead of O(n).",
                        fn.name if fn else "<module>", ast.unparse(s_ld), ast.unparse(guarded_ld))))
                    break

            # B) Statement-level comprehension divisor sum / count / list (`MBPP/96`, `MBPP/123`, `APPS/41`):
            #    `return <div_comp_expr>` or `lhs = <div_comp_expr>`
            if not shadowed_div:
                for k, st_dc in enumerate(stmts):
                    if in_generated_fallback(st_dc):
                        continue
                    val_dc = None
                    lhs_dc = None
                    if isinstance(st_dc, ast.Return) and st_dc.value is not None:
                        val_dc = st_dc.value
                    elif isinstance(st_dc, ast.Assign) and len(st_dc.targets) == 1 and isinstance(st_dc.targets[0], ast.Name):
                        val_dc = st_dc.value
                        lhs_dc = st_dc.targets[0].id
                    if val_dc is None:
                        continue
                    dc_mode = None
                    dc_info = None
                    if isinstance(val_dc, ast.ListComp):
                        m_dc = _match_divisor_comp(val_dc)
                        if m_dc and is_name(m_dc[3], m_dc[1]):
                            dc_mode, dc_info = "list", m_dc
                    elif isinstance(val_dc, ast.Call) and is_name(val_dc.func, "sum") and len(val_dc.args) == 1 and not val_dc.keywords:
                        m_dc = _match_divisor_comp(val_dc.args[0])
                        if m_dc:
                            if is_name(m_dc[3], m_dc[1]):
                                dc_mode, dc_info = "sum", m_dc
                            elif is_const_int(m_dc[3]) and m_dc[3].value == 1:
                                dc_mode, dc_info = "count", m_dc
                    elif isinstance(val_dc, ast.Call) and is_name(val_dc.func, "len") and len(val_dc.args) == 1 and not val_dc.keywords and isinstance(val_dc.args[0], ast.ListComp):
                        m_dc = _match_divisor_comp(val_dc.args[0])
                        if m_dc and (is_name(m_dc[3], m_dc[1]) or isinstance(m_dc[3], ast.Constant)):
                            dc_mode, dc_info = "count", m_dc
                    if dc_mode is not None and dc_info is not None:
                        n_var, _, incl_dc, _ = dc_info
                        if lhs_dc == n_var:
                            continue
                        used = _all_names(tree)
                        dv = _fresh("_d", used); used.add(dv)
                        rv = lhs_dc if lhs_dc is not None else _fresh("_res", used)
                        if dc_mode == "count":
                            if incl_dc:
                                fast_dc = (
                                    f"{rv} = 0\n"
                                    f"if {n_var} >= 1:\n"
                                    f"    for {dv} in range(1, math.isqrt({n_var}) + 1):\n"
                                    f"        if {n_var} % {dv} == 0:\n"
                                    f"            {rv} += 1 if {dv} * {dv} == {n_var} else 2"
                                )
                            else:
                                fast_dc = (
                                    f"{rv} = 0\n"
                                    f"if {n_var} >= 2:\n"
                                    f"    for {dv} in range(1, math.isqrt({n_var}) + 1):\n"
                                    f"        if {n_var} % {dv} == 0:\n"
                                    f"            {rv} += 1 if {dv} * {dv} == {n_var} else 2\n"
                                    f"    {rv} -= 1"
                                )
                        elif dc_mode == "sum":
                            if incl_dc:
                                fast_dc = (
                                    f"{rv} = 0\n"
                                    f"if {n_var} >= 1:\n"
                                    f"    for {dv} in range(1, math.isqrt({n_var}) + 1):\n"
                                    f"        if {n_var} % {dv} == 0:\n"
                                    f"            {rv} += {dv} if {dv} * {dv} == {n_var} else {dv} + {n_var} // {dv}"
                                )
                            else:
                                fast_dc = (
                                    f"{rv} = 0\n"
                                    f"if {n_var} >= 2:\n"
                                    f"    for {dv} in range(1, math.isqrt({n_var}) + 1):\n"
                                    f"        if {n_var} % {dv} == 0:\n"
                                    f"            {rv} += {dv} if {dv} * {dv} == {n_var} else {dv} + {n_var} // {dv}\n"
                                    f"    {rv} -= {n_var}"
                                )
                        else:  # list
                            lo_v = _fresh("_lo", used); used.add(lo_v)
                            hi_v = _fresh("_hi", used)
                            if incl_dc:
                                fast_dc = (
                                    f"if {n_var} <= 0:\n"
                                    f"    {rv} = []\n"
                                    f"else:\n"
                                    f"    {lo_v}, {hi_v} = [], []\n"
                                    f"    for {dv} in range(1, math.isqrt({n_var}) + 1):\n"
                                    f"        if {n_var} % {dv} == 0:\n"
                                    f"            {lo_v}.append({dv})\n"
                                    f"            if {dv} * {dv} != {n_var}:\n"
                                    f"                {hi_v}.append({n_var} // {dv})\n"
                                    f"    {rv} = {lo_v} + {hi_v}[::-1]"
                                )
                            else:
                                fast_dc = (
                                    f"if {n_var} <= 1:\n"
                                    f"    {rv} = []\n"
                                    f"else:\n"
                                    f"    {lo_v}, {hi_v} = [1], []\n"
                                    f"    for {dv} in range(2, math.isqrt({n_var}) + 1):\n"
                                    f"        if {n_var} % {dv} == 0:\n"
                                    f"            {lo_v}.append({dv})\n"
                                    f"            if {dv} * {dv} != {n_var}:\n"
                                    f"                {hi_v}.append({n_var} // {dv})\n"
                                    f"    {rv} = {lo_v} + {hi_v}[::-1]"
                                )
                        if lhs_dc is None:
                            fast_dc += f"\nreturn {rv}"
                        guarded_dc = ast.fix_missing_locations(ast.If(
                            test=ast.parse(f"type({n_var}) is int", mode="eval").body,
                            body=ast.parse(fast_dc).body,
                            orelse=[copy.deepcopy(st_dc)],
                        ))
                        changes.append(("replace_region", fn.name if fn else None, (stmts, k, 1, [guarded_dc], ["math"]), Change(
                            f"Divisor comprehension ({dc_mode}) → O(√n) paired trial division",
                            f"Pairs divisors `(d, {n_var} // d)` up to `math.isqrt({n_var})`, turning O(n) comprehension trial division into O(√n).",
                            fn.name if fn else "<module>", ast.unparse(st_dc), ast.unparse(guarded_dc))))
                        break

            # C) Imperative `init + for d in range(1|2, n [+ 1]): if n % d == 0: ...` (`b10_divisor_list`, `MBPP/295`, etc.)
            for k in range(len(stmts) - 1):
                s0, s1 = stmts[k], stmts[k + 1]
                if in_generated_fallback(s0):
                    continue
                if not (isinstance(s0, ast.Assign) and len(s0.targets) == 1 and isinstance(s0.targets[0], ast.Name)
                        and isinstance(s1, ast.For) and isinstance(s1.target, ast.Name) and not s1.orelse
                        and isinstance(s1.iter, ast.Call) and is_name(s1.iter.func, "range")
                        and len(s1.iter.args) == 2 and not s1.iter.keywords
                        and len(s1.body) == 1 and isinstance(s1.body[0], ast.If) and _is_noop_orelse(s1.body[0].orelse)
                        and len(s1.body[0].body) == 1):
                    continue
                acc = s0.targets[0].id
                d = s1.target.id
                lo_arg, hi_arg = s1.iter.args
                if not (is_const_int(lo_arg) and lo_arg.value in (1, 2)):
                    continue
                lo_v_int = lo_arg.value
                n_var = _match_divides_zero(s1.body[0].test, d)
                if not n_var or len({acc, d, n_var}) != 3:
                    continue
                after_names = _live_after_in_scope(scope, stmts, k + 2)
                if d in after_names:
                    continue
                # Determine inclusive (`n + 1`) vs proper (`n`) divisor bound
                inclusive = False
                proper = False
                if isinstance(hi_arg, ast.BinOp) and isinstance(hi_arg.op, ast.Add):
                    if (is_name(hi_arg.left, n_var) and is_const_int(hi_arg.right) and hi_arg.right.value == 1) or (
                        is_name(hi_arg.right, n_var) and is_const_int(hi_arg.left) and hi_arg.left.value == 1
                    ):
                        inclusive = True
                elif is_name(hi_arg, n_var):
                    proper = True
                if not (inclusive or proper):
                    continue

                leaf = s1.body[0].body[0]
                used = _all_names(tree)
                dv = _fresh("_d", used); used.add(dv)
                fast_src = None
                title = None
                # 1) Numeric accumulation (`cnt = 0|1` / `total = 0|1`)
                if is_const_int(s0.value) and s0.value.value in (0, 1):
                    init_c = s0.value.value
                    _, u_op, u_rhs = _as_acc_update(leaf, expect_acc=acc)
                    if isinstance(u_op, ast.Add) and u_rhs is not None and lo_v_int == 1 and init_c == 0:
                        if is_const_int(u_rhs) and u_rhs.value == 1:
                            if inclusive:
                                fast_src = (
                                    f"{acc} = 0\n"
                                    f"if {n_var} >= 1:\n"
                                    f"    for {dv} in range(1, math.isqrt({n_var}) + 1):\n"
                                    f"        if {n_var} % {dv} == 0:\n"
                                    f"            {acc} += 1 if {dv} * {dv} == {n_var} else 2"
                                )
                            else:
                                fast_src = (
                                    f"{acc} = 0\n"
                                    f"if {n_var} >= 2:\n"
                                    f"    for {dv} in range(1, math.isqrt({n_var}) + 1):\n"
                                    f"        if {n_var} % {dv} == 0:\n"
                                    f"            {acc} += 1 if {dv} * {dv} == {n_var} else 2\n"
                                    f"    {acc} -= 1"
                                )
                            title = "Divisor count loop → O(√n) paired trial division"
                        elif is_name(u_rhs, d):
                            if inclusive:
                                fast_src = (
                                    f"{acc} = 0\n"
                                    f"if {n_var} >= 1:\n"
                                    f"    for {dv} in range(1, math.isqrt({n_var}) + 1):\n"
                                    f"        if {n_var} % {dv} == 0:\n"
                                    f"            {acc} += {dv} if {dv} * {dv} == {n_var} else {dv} + {n_var} // {dv}"
                                )
                                title = "Divisor sum loop → O(√n) paired trial division"
                            else:
                                fast_src = (
                                    f"{acc} = 0\n"
                                    f"if {n_var} >= 2:\n"
                                    f"    for {dv} in range(1, math.isqrt({n_var}) + 1):\n"
                                    f"        if {n_var} % {dv} == 0:\n"
                                    f"            {acc} += {dv} if {dv} * {dv} == {n_var} else {dv} + {n_var} // {dv}\n"
                                    f"    {acc} -= {n_var}"
                                )
                                title = "Proper-divisor sum loop → O(√n) paired trial division"
                    elif isinstance(u_op, ast.Add) and u_rhs is not None and lo_v_int == 2 and proper and is_name(u_rhs, d):
                        # `total = 1; for d in range(2, n): if n % d == 0: total += d` (or `total = 0`)
                        fast_src = (
                            f"{acc} = {init_c}\n"
                            f"if {n_var} >= 4:\n"
                            f"    for {dv} in range(2, math.isqrt({n_var}) + 1):\n"
                            f"        if {n_var} % {dv} == 0:\n"
                            f"            {acc} += {dv} if {dv} * {dv} == {n_var} else {dv} + {n_var} // {dv}"
                        )
                        title = "Proper-divisor sum loop → O(√n) paired trial division"
                # 2) Sorted divisor list (`divs = []` or `divs = [1]` + `divs.append(d)` — `b10_divisor_list`, `MBPP/295`)
                elif (isinstance(s0.value, ast.List)
                      and (not s0.value.elts or (len(s0.value.elts) == 1 and is_const_int(s0.value.elts[0]) and s0.value.elts[0].value == 1))
                      and isinstance(leaf, ast.Expr) and isinstance(leaf.value, ast.Call)
                      and call_name(leaf.value) == ".append" and is_name(leaf.value.func.value, acc)
                      and len(leaf.value.args) == 1 and is_name(leaf.value.args[0], d)):
                    has_init_one = (len(s0.value.elts) == 1)
                    lo_v = _fresh("_lo", used); used.add(lo_v)
                    hi_v = _fresh("_hi", used)
                    if inclusive and lo_v_int == 1 and not has_init_one:
                        fast_src = (
                            f"if {n_var} <= 0:\n"
                            f"    {acc} = []\n"
                            f"else:\n"
                            f"    {lo_v}, {hi_v} = [], []\n"
                            f"    for {dv} in range(1, math.isqrt({n_var}) + 1):\n"
                            f"        if {n_var} % {dv} == 0:\n"
                            f"            {lo_v}.append({dv})\n"
                            f"            if {dv} * {dv} != {n_var}:\n"
                            f"                {hi_v}.append({n_var} // {dv})\n"
                            f"    {acc} = {lo_v} + {hi_v}[::-1]"
                        )
                        title = "Divisor enumeration loop → O(√n) paired trial division"
                    elif proper and lo_v_int == 1 and not has_init_one:
                        # `b10_divisor_list`: `divisors = []; for d in range(1, n): if n % d == 0: divisors.append(d)`
                        fast_src = (
                            f"if {n_var} <= 1:\n"
                            f"    {acc} = []\n"
                            f"else:\n"
                            f"    {lo_v}, {hi_v} = [1], []\n"
                            f"    for {dv} in range(2, math.isqrt({n_var}) + 1):\n"
                            f"        if {n_var} % {dv} == 0:\n"
                            f"            {lo_v}.append({dv})\n"
                            f"            if {dv} * {dv} != {n_var}:\n"
                            f"                {hi_v}.append({n_var} // {dv})\n"
                            f"    {acc} = {lo_v} + {hi_v}[::-1]"
                        )
                        title = "Proper-divisor listing loop → O(√n) paired trial division (`math.isqrt`)"
                    elif proper and lo_v_int == 2:
                        # `divisors = [1] (or []); for d in range(2, n): if n % d == 0: divisors.append(d)` (`MBPP/295`)
                        init_list_s = "[1]" if has_init_one else "[]"
                        fast_src = (
                            f"if {n_var} <= 2:\n"
                            f"    {acc} = {init_list_s}\n"
                            f"else:\n"
                            f"    {lo_v}, {hi_v} = {init_list_s}, []\n"
                            f"    for {dv} in range(2, math.isqrt({n_var}) + 1):\n"
                            f"        if {n_var} % {dv} == 0:\n"
                            f"            {lo_v}.append({dv})\n"
                            f"            if {dv} * {dv} != {n_var}:\n"
                            f"                {hi_v}.append({n_var} // {dv})\n"
                            f"    {acc} = {lo_v} + {hi_v}[::-1]"
                        )
                        title = "Proper-divisor listing loop → O(√n) paired trial division (`math.isqrt`)"

                if fast_src is not None:
                    guarded = ast.fix_missing_locations(ast.If(
                        test=ast.parse(f"type({n_var}) is int", mode="eval").body,
                        body=ast.parse(fast_src).body,
                        orelse=[copy.deepcopy(s0), copy.deepcopy(s1)],
                    ))
                    changes.append(("replace_region", fn.name if fn else None, (stmts, k, 2, [guarded], ["math"]), Change(
                        title,
                        f"Divisors of `{n_var}` occur in complementary pairs `(d, {n_var} // d)` around `√{n_var}`, reducing O(n) trial division to O(√n).",
                        fn.name if fn else "<module>", _stmts_src([s0, s1]), ast.unparse(guarded))))
                    break
    return changes


def _extract_dp_step(expr, dp_name, i_name, var_m1, var_m2):
    """Rewrite `dp[i - 1]`/`dp[-1]` -> `var_m1` and `dp[i - 2]`/`dp[-2]` -> `var_m2`.
    Returns (rewritten_ast, ok_bool)."""
    state = {"ok": True, "used_dp": False}
    s_m1 = {f"{i_name}-1", "-1"}
    s_m2 = {f"{i_name}-2", "-2"}

    class _Sub(ast.NodeTransformer):
        def visit_Subscript(self, node):
            if isinstance(node.value, ast.Name) and node.value.id == dp_name:
                sl = ast.unparse(node.slice).replace(" ", "")
                state["used_dp"] = True
                if sl in s_m1:
                    return ast.Name(id=var_m1, ctx=ast.Load())
                if sl in s_m2:
                    return ast.Name(id=var_m2, ctx=ast.Load())
                state["ok"] = False
                return node
            return self.generic_visit(node)

    out = _Sub().visit(copy.deepcopy(expr))
    if not state["ok"] or not state["used_dp"] or dp_name in node_names(out):
        return None, False
    return out, True


def _linear_recurrence_2term(rewritten_expr, var_m1, var_m2):
    """If `rewritten_expr` is `c1 * var_m1 + c2 * var_m2` (or sum/difference) with integer constants `(c1, c2)`
    and no other free variables, return `(c1, c2)` else None."""
    free = node_names(rewritten_expr)
    if not (free <= {var_m1, var_m2}):
        return None

    def _term_coeff(node):
        if is_name(node, var_m1):
            return (1, 0)
        if is_name(node, var_m2):
            return (0, 1)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            sub = _term_coeff(node.operand)
            return (-sub[0], -sub[1]) if sub else None
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
            for k_node, v_node in ((node.left, node.right), (node.right, node.left)):
                k_val = None
                if isinstance(k_node, ast.Constant) and type(k_node.value) is int:
                    k_val = k_node.value
                elif isinstance(k_node, ast.UnaryOp) and isinstance(k_node.op, ast.USub) and isinstance(k_node.operand, ast.Constant) and type(k_node.operand.value) is int:
                    k_val = -k_node.operand.value
                if k_val is not None:
                    sub = _term_coeff(v_node)
                    if sub:
                        return (k_val * sub[0], k_val * sub[1])
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
            L = _term_coeff(node.left)
            R = _term_coeff(node.right)
            if L and R:
                return (L[0] + R[0], L[1] + R[1]) if isinstance(node.op, ast.Add) else (L[0] - R[0], L[1] - R[1])
        return None

    res = _term_coeff(rewritten_expr)
    if res and (res[0] != 0 or res[1] != 0):
        return res
    return None


def t_dp_rolling(tree):
    """Optimize 2-state 1D dynamic programming list tabulations:
      1) Constant-coefficient 2nd-order linear recurrences (`f[i-1] + f[i-2]`, `c1*f[i-1] + c2*f[i-2]`)
         -> O(log n) fast doubling / binary matrix exponentiation in O(1) space.
      2) General 2-state 1D DP (`f.append(F(f[i-1], f[i-2], i))`)
         -> O(1)-space rolling scalar variables."""
    changes = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        for _, stmts in iter_stmt_lists(fn):
            if stmts and _enclosing_function(stmts[0]) is not fn:
                continue
            for k in range(len(stmts) - 2):
                s0, s1, s2 = stmts[k], stmts[k + 1], stmts[k + 2]
                if in_generated_fallback(s0):
                    continue
                if not (isinstance(s0, ast.Assign) and len(s0.targets) == 1 and isinstance(s0.targets[0], ast.Name)
                        and isinstance(s0.value, ast.List) and len(s0.value.elts) == 2
                        and isinstance(s1, ast.For) and isinstance(s1.target, ast.Name) and not s1.orelse
                        and isinstance(s1.iter, ast.Call) and is_name(s1.iter.func, "range") and len(s1.iter.args) == 2 and not s1.iter.keywords
                        and len(s1.body) == 1 and isinstance(s1.body[0], ast.Expr) and isinstance(s1.body[0].value, ast.Call)
                        and isinstance(s2, ast.Return) and isinstance(s2.value, ast.Subscript) and isinstance(s2.value.value, ast.Name)):
                    continue
                dp = s0.targets[0].id
                e0, e1 = s0.value.elts
                i_var = s1.target.id
                lo_arg, hi_arg = s1.iter.args
                ap_call = s1.body[0].value
                if not (is_const_int(lo_arg) and lo_arg.value == 2
                        and call_name(ap_call) == ".append" and is_name(ap_call.func.value, dp) and len(ap_call.args) == 1
                        and s2.value.value.id == dp
                        and _pure(e0) and _pure(e1) and dp not in node_names(e0) and dp not in node_names(e1) and dp not in node_names(hi_arg)):
                    continue
                # Ensure `dp` is never used outside `[s0, s1, s2]` inside `fn`
                region_dp_refs = sum(1 for st in (s0, s1, s2) for x in ast.walk(st) if isinstance(x, ast.Name) and x.id == dp)
                total_dp_refs = sum(1 for x in ast.walk(fn) if isinstance(x, ast.Name) and x.id == dp)
                if total_dp_refs != region_dp_refs:
                    continue

                used = _all_names(tree)
                v_m2, v_m1 = _fresh("_dp0", used), _fresh("_dp1", used)
                step_ast, ok_step = _extract_dp_step(ap_call.args[0], dp, i_var, v_m1, v_m2)
                if not ok_step or not _pure(step_ast):
                    continue

                ret_sl = s2.value.slice
                ret_is_neg1 = (isinstance(ret_sl, ast.UnaryOp) and isinstance(ret_sl.op, ast.USub) and is_const_int(ret_sl.operand) and ret_sl.operand.value == 1) or (is_const_int(ret_sl) and ret_sl.value == -1)
                n_name = None
                if (isinstance(ret_sl, ast.Name) and isinstance(hi_arg, ast.BinOp) and isinstance(hi_arg.op, ast.Add)
                        and is_name(hi_arg.left, ret_sl.id) and is_const_int(hi_arg.right) and hi_arg.right.value == 1):
                    n_name = ret_sl.id

                e0_src, e1_src = ast.unparse(e0), ast.unparse(e1)
                step_src = ast.unparse(step_ast)

                # Case 1: Constant-coefficient linear recurrence with `range(2, n + 1)` and `return dp[n]` -> O(log n)
                coeffs = _linear_recurrence_2term(step_ast, v_m1, v_m2)
                if (n_name is not None and coeffs is not None
                        and isinstance(e0, ast.Constant) and type(e0.value) is int
                        and isinstance(e1, ast.Constant) and type(e1.value) is int):
                    v0_i, v1_i = e0.value, e1.value
                    c1, c2 = coeffs
                    if (c1, c2) == (1, 1):
                        fa, fb, fc, fd, fbit = _fresh("_a", used), _fresh("_b", used), _fresh("_c", used), _fresh("_d", used), _fresh("_bit", used)
                        tail_ret = f"return {fa}" if (v0_i == 0 and v1_i == 1) else f"return {v0_i} * ({fb} - {fa}) + {v1_i} * {fa}"
                        fast_src = (
                            f"if {n_name} < 2:\n"
                            f"    return [{v0_i}, {v1_i}][{n_name}]\n"
                            f"{fa}, {fb} = 0, 1\n"
                            f"for {fbit} in range({n_name}.bit_length() - 1, -1, -1):\n"
                            f"    {fc} = {fa} * (({fb} << 1) - {fa})\n"
                            f"    {fd} = {fa} * {fa} + {fb} * {fb}\n"
                            f"    if ({n_name} >> {fbit}) & 1:\n"
                            f"        {fa}, {fb} = {fd}, {fc} + {fd}\n"
                            f"    else:\n"
                            f"        {fa}, {fb} = {fc}, {fd}\n"
                            f"{tail_ret}"
                        )
                        title = "Iterative Fibonacci list tabulation → O(log n) fast doubling (O(1) space)"
                        detail = f"Eliminates the O(n) `{dp}` list and reduces O(n) additions to O(log n) fast-doubling steps in O(1) space."
                    else:
                        m00, m01, m10, m11 = _fresh("_m00", used), _fresh("_m01", used), _fresh("_m10", used), _fresh("_m11", used)
                        r00, r01, r10, r11 = _fresh("_r00", used), _fresh("_r01", used), _fresh("_r10", used), _fresh("_r11", used)
                        ve = _fresh("_e", used)
                        fast_src = (
                            f"if {n_name} < 2:\n"
                            f"    return [{v0_i}, {v1_i}][{n_name}]\n"
                            f"{m00}, {m01}, {m10}, {m11} = {c1}, {c2}, 1, 0\n"
                            f"{r00}, {r01}, {r10}, {r11} = 1, 0, 0, 1\n"
                            f"{ve} = {n_name} - 1\n"
                            f"while {ve} > 0:\n"
                            f"    if {ve} & 1:\n"
                            f"        {r00}, {r01}, {r10}, {r11} = {r00} * {m00} + {r01} * {m10}, {r00} * {m01} + {r01} * {m11}, {r10} * {m00} + {r11} * {m10}, {r10} * {m01} + {r11} * {m11}\n"
                            f"    {m00}, {m01}, {m10}, {m11} = {m00} * {m00} + {m01} * {m10}, {m00} * {m01} + {m01} * {m11}, {m10} * {m00} + {m11} * {m10}, {m10} * {m01} + {m11} * {m11}\n"
                            f"    {ve} >>= 1\n"
                            f"return {r00} * {v1_i} + {r01} * {v0_i}"
                        )
                        title = "2nd-order linear recurrence list → O(log n) binary matrix exponentiation"
                        detail = f"Replaces O(n) list tabulation `{dp}` with O(log n) 2×2 matrix exponentiation in O(1) space."
                    guarded = ast.fix_missing_locations(ast.If(
                        test=ast.parse(f"isinstance({n_name}, int)", mode="eval").body,
                        body=ast.parse(fast_src).body,
                        orelse=[copy.deepcopy(s0), copy.deepcopy(s1), copy.deepcopy(s2)],
                    ))
                    changes.append(("replace_region", fn.name, (stmts, k, 3, [guarded], []), Change(
                        title, detail, fn.name, _stmts_src([s0, s1, s2]), ast.unparse(guarded))))
                    break

                # Case 2: General 2-state 1D DP rolling scalar variables -> O(1) space, zero list overhead
                if n_name is not None:
                    fast_src = (
                        f"if {n_name} < 2:\n"
                        f"    return [{e0_src}, {e1_src}][{n_name}]\n"
                        f"{v_m2}, {v_m1} = {e0_src}, {e1_src}\n"
                        f"for {i_var} in range(2, {n_name} + 1):\n"
                        f"    {v_m2}, {v_m1} = {v_m1}, {step_src}\n"
                        f"return {v_m1}"
                    )
                    guarded = ast.fix_missing_locations(ast.If(
                        test=ast.parse(f"isinstance({n_name}, int)", mode="eval").body,
                        body=ast.parse(fast_src).body,
                        orelse=[copy.deepcopy(s0), copy.deepcopy(s1), copy.deepcopy(s2)],
                    ))
                    changes.append(("replace_region", fn.name, (stmts, k, 3, [guarded], []), Change(
                        f"1D DP list `{dp}` → O(1)-space rolling scalar variables",
                        f"`{dp}` only ever reads its last two entries (`{dp}[{i_var}-1]`, `{dp}[{i_var}-2]`); scalar tuple rolling eliminates O(n) list growth and subscripting.",
                        fn.name, _stmts_src([s0, s1, s2]), ast.unparse(guarded))))
                    break
                elif ret_is_neg1:
                    hi_src = ast.unparse(hi_arg)
                    new_stmts = ast.parse(
                        f"{v_m2}, {v_m1} = {e0_src}, {e1_src}\n"
                        f"for {i_var} in range(2, {hi_src}):\n"
                        f"    {v_m2}, {v_m1} = {v_m1}, {step_src}\n"
                        f"return {v_m1}"
                    ).body
                    changes.append(("replace_region", fn.name, (stmts, k, 3, new_stmts, []), Change(
                        f"1D DP list `{dp}` → O(1)-space rolling scalar variables",
                        f"`{dp}` only ever reads its last two entries; scalar tuple rolling eliminates O(n) list allocation and `.append()` overhead.",
                        fn.name, _stmts_src([s0, s1, s2]), _stmts_src(new_stmts))))
                    break
    return changes


_SAFE_INLINE_BUILTINS = {
    "len", "abs", "min", "max", "int", "float", "bool", "str", "bytes",
    "ord", "chr", "sum", "round", "pow", "divmod", "True", "False", "None",
}


class _NameSubst(ast.NodeTransformer):
    def __init__(self, mapping):
        self.mapping = mapping
        self._shadow = []

    def _with_bound(self, bound_ids, fn):
        self._shadow.append(bound_ids)
        try:
            return fn()
        finally:
            self._shadow.pop()

    def _is_shadowed(self, name):
        return any(name in s for s in self._shadow)

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Load) and node.id in self.mapping and not self._is_shadowed(node.id):
            return copy.deepcopy(self.mapping[node.id])
        return node

    def visit_Lambda(self, node):
        bound = {a.arg for a in node.args.args + node.args.posonlyargs + node.args.kwonlyargs}
        if node.args.vararg:
            bound.add(node.args.vararg.arg)
        if node.args.kwarg:
            bound.add(node.args.kwarg.arg)
        node.args.defaults = [self.visit(d) for d in node.args.defaults]
        node.args.kw_defaults = [self.visit(d) if d is not None else None for d in node.args.kw_defaults]
        node.body = self._with_bound(bound, lambda: self.visit(node.body))
        return node

    def _visit_comp(self, node):
        acc_bound = set()
        new_gens = []
        for gen in node.generators:
            gen.iter = self._with_bound(set(acc_bound), lambda g=gen: self.visit(g.iter))
            acc_bound |= node_names(gen.target)
            gen.ifs = [self._with_bound(set(acc_bound), lambda c=cnd: self.visit(c)) for cnd in gen.ifs]
            new_gens.append(gen)
        node.generators = new_gens
        if isinstance(node, ast.DictComp):
            node.key = self._with_bound(acc_bound, lambda: self.visit(node.key))
            node.value = self._with_bound(acc_bound, lambda: self.visit(node.value))
        else:
            node.elt = self._with_bound(acc_bound, lambda: self.visit(node.elt))
        return node

    def visit_ListComp(self, node):
        return self._visit_comp(node)

    def visit_SetComp(self, node):
        return self._visit_comp(node)

    def visit_GeneratorExp(self, node):
        return self._visit_comp(node)

    def visit_DictComp(self, node):
        return self._visit_comp(node)


def _side_effect_free_expr(node):
    """True when evaluating `node` cannot mutate state or perform I/O (may still raise LookupError/ZeroDivisionError)."""
    for sub in ast.walk(node):
        if isinstance(sub, (ast.Yield, ast.YieldFrom, ast.Await, ast.NamedExpr)):
            return False
        if isinstance(sub, ast.Call):
            if not (isinstance(sub.func, ast.Name) and sub.func.id in _SAFE_INLINE_BUILTINS):
                return False
    return True


def _is_cheap_inline_arg(node):
    if isinstance(node, (ast.Name, ast.Constant)):
        return True
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd, ast.Not)) and isinstance(node.operand, (ast.Name, ast.Constant)):
        return True
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and isinstance(node.slice, (ast.Name, ast.Constant)):
        return True
    return False


def _collect_inlineable_helpers(tree, mod_consts):
    """Find small pure single-return top-level helper functions safe to inline at loop call sites."""
    fn_defs = [n for n in getattr(tree, "body", []) if isinstance(n, ast.FunctionDef)]
    if not fn_defs:
        return {}
    all_fn_counts = collections.Counter(
        n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    )
    mut = mutated_names(tree)
    written_top = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            written_top.add(n.id)
    helpers = {}
    for h in fn_defs:
        if all_fn_counts[h.name] != 1 or h.name in mut or h.name in written_top:
            continue
        if h.decorator_list or h.args.vararg or h.args.kwarg or h.args.kwonlyargs or h.args.posonlyargs or h.args.defaults:
            continue
        params = [a.arg for a in h.args.args]
        if len(params) > 5:
            continue
        _, stmts = _fn_doc_and_stmts(h)
        if len(stmts) != 1 or not isinstance(stmts[0], ast.Return) or stmts[0].value is None:
            continue
        ret_expr = stmts[0].value
        if contains_node_type(ret_expr, (ast.Yield, ast.YieldFrom, ast.Await, ast.NamedExpr, ast.Lambda)):
            continue
        if len(list(ast.walk(ret_expr))) > 40:
            continue
        if not _side_effect_free_expr(ret_expr) or static_nondeterminism(h) is not None or purity_problem(h, memo=False) is not None:
            continue
        # Disallow calling user/external functions inside the helper (keeps inlining 1-step and cycle-free)
        bad_call = False
        for sub in ast.walk(ret_expr):
            if isinstance(sub, ast.Call):
                if isinstance(sub.func, ast.Name) and sub.func.id in _SAFE_INLINE_BUILTINS:
                    continue
                bad_call = True
                break
        if bad_call:
            continue
        comp_bound = set()
        for sub in ast.walk(ret_expr):
            if isinstance(sub, ast.comprehension):
                comp_bound |= node_names(sub.target)
        param_set = set(params)
        free_refs = set()
        use_counts = collections.Counter()
        in_comp = set()
        for sub in ast.walk(ret_expr):
            if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
                if sub.id in param_set:
                    use_counts[sub.id] += 1
                elif sub.id not in comp_bound:
                    free_refs.add(sub.id)
            if isinstance(sub, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
                for inner in ast.walk(sub):
                    if isinstance(inner, ast.Name) and inner.id in param_set:
                        in_comp.add(inner.id)
        allowed_globals = _SAFE_INLINE_BUILTINS | set(mod_consts.keys())
        if not free_refs.issubset(allowed_globals):
            continue
        helpers[h.name] = {
            "params": params,
            "expr": ret_expr,
            "uses": use_counts,
            "in_comp": in_comp,
            "globals": free_refs,
        }
    return helpers


def t_inline_helper(tree):
    """Inline calls to small pure single-return helper functions inside loops."""
    mod_consts = _immutable_module_consts(tree)
    helpers = _collect_inlineable_helpers(tree, mod_consts)
    if not helpers:
        return []
    changes = []
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        if fn is not None and fn.name in helpers and len(fn.body) <= 2:
            # A helper itself has no loops, skip fast
            pass
        caller_bound = ({a.arg for a in fn.args.args} | names_written(fn)) if fn is not None else set()
        for node in ast.walk(scope):
            for _, stmts in iter_stmt_lists(node):
                for idx, stmt in enumerate(stmts):
                    if _enclosing_function(stmt) is not fn or in_generated_fallback(stmt):
                        continue
                    in_loop = bool(enclosing_loops(stmt)) or isinstance(stmt, (ast.For, ast.While))
                    if not in_loop:
                        continue
                    # Restrict compound statements to their header expression so we never rewrite whole loop blocks at once
                    if isinstance(stmt, (ast.If, ast.While)):
                        if not enclosing_loops(stmt):
                            continue
                        target_attr = "test"
                        expr_root = stmt.test
                    elif isinstance(stmt, ast.For):
                        if not enclosing_loops(stmt):
                            continue
                        target_attr = "iter"
                        expr_root = stmt.iter
                    elif isinstance(stmt, (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Return, ast.Expr)):
                        target_attr = None
                        expr_root = stmt
                    else:
                        continue

                    inlined_names = []

                    class _CallInliner(ast.NodeTransformer):
                        def visit_Call(self, cnode):
                            self.generic_visit(cnode)
                            if not (isinstance(cnode.func, ast.Name) and cnode.func.id in helpers and not cnode.keywords):
                                return cnode
                            info = helpers[cnode.func.id]
                            if fn is not None and cnode.func.id == fn.name:
                                return cnode
                            if len(cnode.args) != len(info["params"]):
                                return cnode
                            if info["globals"] & caller_bound:
                                return cnode
                            for p_nm, arg_n in zip(info["params"], cnode.args):
                                if not _side_effect_free_expr(arg_n):
                                    return cnode
                                u = info["uses"][p_nm]
                                if u == 0 and not isinstance(arg_n, (ast.Name, ast.Constant)):
                                    return cnode
                                if (u > 1 or p_nm in info["in_comp"]) and not _is_cheap_inline_arg(arg_n):
                                    return cnode
                            mapping = {p_nm: copy.deepcopy(arg_n) for p_nm, arg_n in zip(info["params"], cnode.args)}
                            inlined_names.append(cnode.func.id)
                            return _NameSubst(mapping).visit(copy.deepcopy(info["expr"]))

                    stmt_copy = copy.deepcopy(stmt)
                    if target_attr is not None:
                        setattr(stmt_copy, target_attr, _CallInliner().visit(getattr(stmt_copy, target_attr)))
                    else:
                        stmt_copy = _CallInliner().visit(stmt_copy)
                    if not inlined_names:
                        continue
                    ast.fix_missing_locations(stmt_copy)
                    before_s = _stmts_src([stmt])
                    after_s = _stmts_src([stmt_copy])
                    if before_s == after_s:
                        continue
                    fn_disp = ", ".join(dict.fromkeys(f"{nm}()" for nm in inlined_names))
                    changes.append(("replace_stmt", fn.name if fn else None, (stmts, idx, [stmt_copy]), Change(
                        f"Inline pure helper {fn_disp} inside loop",
                        "Eliminates per-iteration Python frame setup and exposes the underlying expression to downstream algorithmic and C-pushdown rules.",
                        fn.name if fn else "<module>", before_s, after_s, kind="constant")))
    return changes


def t_sliding_extrema(tree):
    """Rewrite O(n·k) sliding-window max/min loops into an O(n) monotonic `collections.deque`."""
    changes = []
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        alias = len_aliases(scope)
        mut = mutated_names(scope)
        for node in ast.walk(scope):
            for _, stmts in iter_stmt_lists(node):
                for idx in range(len(stmts) - 1):
                    s0, s1 = stmts[idx], stmts[idx + 1]
                    if _enclosing_function(s0) is not fn or in_generated_fallback(s0):
                        continue
                    if not (isinstance(s0, ast.Assign) and len(s0.targets) == 1 and isinstance(s0.targets[0], ast.Name)
                            and isinstance(s0.value, ast.List) and not s0.value.elts):
                        continue
                    if not (isinstance(s1, ast.For) and isinstance(s1.target, ast.Name) and not s1.orelse):
                        continue
                    out_var = s0.targets[0].id
                    i_var = s1.target.id
                    ra = _range_args(s1.iter)
                    if ra is None:
                        continue
                    r_lo, r_hi = ra
                    if not (is_const_int(r_lo) and r_lo.value == 0):
                        continue
                    hi_lin = lin_parse(r_hi, alias)
                    if hi_lin is None or hi_lin.get("#", 0) != 1:
                        continue
                    # Expect `1 * len:seq + (-1) * k + 1`
                    seq_keys = [sy[4:] for sy, c in hi_lin.items() if sy.startswith("len:") and c == 1]
                    k_keys = [sy for sy, c in hi_lin.items() if sy != "#" and not sy.startswith("len:") and c == -1]
                    if len(seq_keys) != 1 or len(k_keys) != 1 or len(hi_lin) != 3:
                        continue
                    seq, k_var = seq_keys[0], k_keys[0]
                    if seq in mut or len({out_var, i_var, seq, k_var}) != 4:
                        continue
                    if k_var in names_written(s1) or seq in names_written(s1):
                        continue

                    which = None
                    dead_temps = {i_var}
                    # Shape S1: `out.append(max(seq[i:i+k]))` or `w = max(seq[i:i+k]); out.append(w)`
                    ext_call = None
                    if len(s1.body) == 1 and isinstance(s1.body[0], ast.Expr) and isinstance(s1.body[0].value, ast.Call):
                        ap = s1.body[0].value
                        if call_name(ap) == ".append" and is_name(ap.func.value, out_var) and len(ap.args) == 1 and not ap.keywords:
                            ext_call = ap.args[0]
                    elif (len(s1.body) == 2 and isinstance(s1.body[0], ast.Assign) and len(s1.body[0].targets) == 1
                          and isinstance(s1.body[0].targets[0], ast.Name) and isinstance(s1.body[1], ast.Expr)
                          and isinstance(s1.body[1].value, ast.Call)):
                        w_var = s1.body[0].targets[0].id
                        ap = s1.body[1].value
                        if w_var not in {out_var, seq, k_var} and call_name(ap) == ".append" and is_name(ap.func.value, out_var) \
                                and len(ap.args) == 1 and is_name(ap.args[0], w_var):
                            ext_call = s1.body[0].value
                            dead_temps.add(w_var)
                    if (isinstance(ext_call, ast.Call) and isinstance(ext_call.func, ast.Name)
                            and ext_call.func.id in ("max", "min") and len(ext_call.args) == 1 and not ext_call.keywords):
                        sl_arg = ext_call.args[0]
                        if (isinstance(sl_arg, ast.Subscript) and is_name(sl_arg.value, seq)
                                and isinstance(sl_arg.slice, ast.Slice) and sl_arg.slice.step is None
                                and sl_arg.slice.lower is not None and sl_arg.slice.upper is not None):
                            lo_s = lin_parse(sl_arg.slice.lower, alias)
                            hi_s = lin_parse(sl_arg.slice.upper, alias)
                            if lo_s == {i_var: 1} and hi_s == {i_var: 1, k_var: 1}:
                                which = ext_call.func.id

                    # Shape S2: `m = seq[i]; for j in range(i [+ 1], i + k): if seq[j] > m: m = seq[j]; out.append(m)`
                    if which is None and len(s1.body) == 3:
                        st_init, st_in, st_ap = s1.body
                        if (isinstance(st_init, ast.Assign) and len(st_init.targets) == 1 and isinstance(st_init.targets[0], ast.Name)
                                and isinstance(st_init.value, ast.Subscript) and is_name(st_init.value.value, seq) and is_name(st_init.value.slice, i_var)
                                and isinstance(st_in, ast.For) and isinstance(st_in.target, ast.Name) and not st_in.orelse
                                and len(st_in.body) == 1 and isinstance(st_in.body[0], ast.If) and not st_in.body[0].orelse
                                and len(st_in.body[0].body) == 1 and isinstance(st_in.body[0].body[0], ast.Assign)
                                and isinstance(st_ap, ast.Expr) and isinstance(st_ap.value, ast.Call)
                                and call_name(st_ap.value) == ".append" and is_name(st_ap.value.func.value, out_var)
                                and len(st_ap.value.args) == 1):
                            m_var = st_init.targets[0].id
                            j_var = st_in.target.id
                            ira = _range_args(st_in.iter)
                            upd = st_in.body[0].body[0]
                            icmp = st_in.body[0].test
                            if (ira and is_name(st_ap.value.args[0], m_var)
                                    and len({m_var, j_var, out_var, seq, k_var, i_var}) == 6
                                    and len(upd.targets) == 1 and is_name(upd.targets[0], m_var)
                                    and isinstance(upd.value, ast.Subscript) and is_name(upd.value.value, seq) and is_name(upd.value.slice, j_var)
                                    and isinstance(icmp, ast.Compare) and len(icmp.ops) == 1):
                                ilo_l, ihi_l = lin_parse(ira[0], alias), lin_parse(ira[1], alias)
                                if ilo_l in ({i_var: 1}, {i_var: 1, "#": 1}) and ihi_l == {i_var: 1, k_var: 1}:
                                    L, op, R = icmp.left, icmp.ops[0], icmp.comparators[0]
                                    is_sj = lambda e: isinstance(e, ast.Subscript) and is_name(e.value, seq) and is_name(e.slice, j_var)
                                    if (is_sj(L) and is_name(R, m_var) and isinstance(op, ast.Gt)) or (is_name(L, m_var) and is_sj(R) and isinstance(op, ast.Lt)):
                                        which = "max"
                                        dead_temps |= {m_var, j_var}
                                    elif (is_sj(L) and is_name(R, m_var) and isinstance(op, ast.Lt)) or (is_name(L, m_var) and is_sj(R) and isinstance(op, ast.Gt)):
                                        which = "min"
                                        dead_temps |= {m_var, j_var}

                    if which is None or _names_used_after(scope, [s0, s1], dead_temps):
                        continue
                    used = _all_names(tree)
                    vn = _fresh("_n", used)
                    vdq = _fresh("_dq", used)
                    vap = _fresh("_dq_ap", used)
                    vpop = _fresh("_dq_pop", used)
                    vpopl = _fresh("_dq_popl", used)
                    voap = _fresh("_out_ap", used)
                    vi = _fresh("_wi", used)
                    vx = _fresh("_wx", used)
                    pop_cmp = "<=" if which == "max" else ">="
                    fast_src = (
                        f"{vn} = len({seq})\n"
                        f"if {vn} < {k_var}:\n"
                        f"    {out_var} = []\n"
                        f"elif {k_var} == 1:\n"
                        f"    {out_var} = list({seq})\n"
                        f"else:\n"
                        f"    {vdq} = collections.deque()\n"
                        f"    {out_var} = []\n"
                        f"    {vap} = {vdq}.append\n"
                        f"    {vpop} = {vdq}.pop\n"
                        f"    {vpopl} = {vdq}.popleft\n"
                        f"    {voap} = {out_var}.append\n"
                        f"    for {vi}, {vx} in enumerate({seq}):\n"
                        f"        while {vdq} and {seq}[{vdq}[-1]] {pop_cmp} {vx}:\n"
                        f"            {vpop}()\n"
                        f"        {vap}({vi})\n"
                        f"        if {vdq}[0] <= {vi} - {k_var}:\n"
                        f"            {vpopl}()\n"
                        f"        if {vi} >= {k_var} - 1:\n"
                        f"            {voap}({seq}[{vdq}[0]])"
                    )
                    guard_src = f"isinstance({seq}, (list, tuple)) and type({k_var}) is int and {k_var} >= 1 and all(type(v) is int for v in {seq})"
                    guarded = ast.fix_missing_locations(ast.If(
                        test=ast.parse(guard_src, mode="eval").body,
                        body=ast.parse(fast_src).body,
                        orelse=[copy.deepcopy(s0), copy.deepcopy(s1)],
                    ))
                    changes.append(("replace_region", fn.name if fn else None, (stmts, idx, 2, [guarded], ["collections"]), Change(
                        f"Sliding-window `{which}` → O(n) monotonic `deque`",
                        f"Each index enters and leaves the monotonic deque at most once (O(n) amortized vs O(n·k) slice/loop scans), guarded for exact `int` inputs and `k >= 1`.",
                        fn.name if fn else "<module>", _stmts_src([s0, s1]), _stmts_src([guarded]), kind="complexity")))
    return changes


def t_loop_fusion(tree):
    """Fuse adjacent single-use producer -> consumer list comprehensions without duplicating element work."""
    changes = []
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        fn = scope if isinstance(scope, ast.FunctionDef) else None
        for node in ast.walk(scope):
            for _, stmts in iter_stmt_lists(node):
                for idx in range(len(stmts) - 1):
                    s0, s1 = stmts[idx], stmts[idx + 1]
                    if _enclosing_function(s0) is not fn or in_generated_fallback(s0):
                        continue
                    if not (isinstance(s0, ast.Assign) and len(s0.targets) == 1 and isinstance(s0.targets[0], ast.Name)
                            and isinstance(s0.value, ast.ListComp) and len(s0.value.generators) == 1):
                        continue
                    b_var = s0.targets[0].id
                    lc0 = s0.value
                    g0 = lc0.generators[0]
                    if g0.is_async or not isinstance(g0.target, ast.Name) or contains_node_type(lc0, (ast.NamedExpr,)):
                        continue
                    x_var = g0.target.id
                    if b_var == x_var or b_var in node_names(g0.iter):
                        continue
                    # Consumer s1: either `c = [g_expr for y in b if ...]` or `return [g_expr for y in b if ...]`
                    c_target = None
                    lc1 = None
                    if isinstance(s1, ast.Assign) and len(s1.targets) == 1 and isinstance(s1.targets[0], ast.Name) and isinstance(s1.value, ast.ListComp):
                        c_target = s1.targets[0].id
                        lc1 = s1.value
                    elif isinstance(s1, ast.Return) and isinstance(s1.value, ast.ListComp):
                        lc1 = s1.value
                    if lc1 is None or len(lc1.generators) != 1 or contains_node_type(lc1, (ast.NamedExpr,)):
                        continue
                    g1 = lc1.generators[0]
                    if g1.is_async or not isinstance(g1.target, ast.Name) or not is_name(g1.iter, b_var):
                        continue
                    y_var = g1.target.id
                    # Ensure intermediate list `b_var` is dead after s1 (unless s1 overwrites `b_var` or returns)
                    if c_target is not None and c_target != b_var and _names_used_after(scope, [s0, s1], {b_var}):
                        continue
                    # Ensure `b_var` is not referenced inside lc1's elt or ifs (unless shadowed by `y_var == b_var`)
                    if y_var != b_var:
                        if any(isinstance(sub, ast.Name) and sub.id == b_var for sub in ast.walk(lc1.elt)):
                            continue
                        if any(isinstance(sub, ast.Name) and sub.id == b_var for cnd in g1.ifs for sub in ast.walk(cnd)):
                            continue
                    # Purity check
                    if not (_pure(lc0.elt) and all(_pure(cnd) for cnd in g0.ifs) and _pure(lc1.elt) and all(_pure(cnd) for cnd in g1.ifs)):
                        continue
                    # Variable capture check: `x_var` must not capture free variables in lc1
                    if x_var != y_var:
                        free_lc1 = (node_names(lc1.elt) | set().union(*(node_names(cnd) for cnd in g1.ifs))) - {y_var}
                        if x_var in free_lc1:
                            continue
                    # Zero-recomputation rule: either lc0.elt is trivial (`Name`/`Constant`) OR (`y_var` used <= 1 time and no g1.ifs)
                    y_uses = sum(
                        1 for root_e in ([lc1.elt] + list(g1.ifs))
                        for sub in ast.walk(root_e)
                        if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load) and sub.id == y_var
                    )
                    if not (isinstance(lc0.elt, (ast.Name, ast.Constant)) or (y_uses <= 1 and not g1.ifs)):
                        continue
                    subst = _NameSubst({y_var: copy.deepcopy(lc0.elt)})
                    new_elt = subst.visit(copy.deepcopy(lc1.elt))
                    new_ifs = [copy.deepcopy(cnd) for cnd in g0.ifs] + [subst.visit(copy.deepcopy(cnd)) for cnd in g1.ifs]
                    fused_lc = ast.ListComp(
                        elt=new_elt,
                        generators=[ast.comprehension(
                            target=copy.deepcopy(g0.target),
                            iter=copy.deepcopy(g0.iter),
                            ifs=new_ifs,
                            is_async=0,
                        )],
                    )
                    if c_target is not None:
                        new_stmt = ast.Assign(targets=[ast.Name(id=c_target, ctx=ast.Store())], value=fused_lc)
                    else:
                        new_stmt = ast.Return(value=fused_lc)
                    ast.fix_missing_locations(new_stmt)
                    changes.append(("replace_region", fn.name if fn else None, (stmts, idx, 2, [new_stmt], []), Change(
                        f"Fuse single-use comprehension `{b_var}` into consumer",
                        f"Eliminates the intermediate list `{b_var}` and second loop pass without recomputing element expressions.",
                        fn.name if fn else "<module>", _stmts_src([s0, s1]), _stmts_src([new_stmt]), kind="constant")))
    return changes


def _already_guarded_fn(fn_name):
    tree = _REWRITE_TREE.get("tree")
    if tree is None or not fn_name:
        return False
    fn = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == fn_name), None)
    s0 = _first_exec_stmt(fn)
    return bool(s0 is not None and isinstance(s0, ast.If) and _is_guard_test(s0.test) and s0.orelse)


def _filter_generated(cands):
    """Drop candidates whose payload statements are inside a generated fallback, and drop whole-function
    rewrites of a function that is already wrapped in a generated guard (it would wrap itself again)."""
    out = []
    for kind, fn_name, payload, change in cands:
        nodes = []
        for p in (payload if isinstance(payload, tuple) else (payload,)):
            if isinstance(p, ast.AST):
                nodes.append(p)
            elif isinstance(p, (list, tuple)):
                nodes += [x for x in p if isinstance(x, ast.AST)]
        if any(in_generated_fallback(n) for n in nodes):
            continue
        if kind == "fn_body" and _already_guarded_fn(fn_name):
            continue
        out.append((kind, fn_name, payload, change))
    return out


def apply_change(tree, kind, payload, analyzer):
    if kind == "fn_body":
        fn_name, new_body = payload
        for n in ast.walk(tree):
            if isinstance(n, ast.FunctionDef) and n.name == fn_name:
                n.body = new_body
    elif kind == "replace_stmt":
        stmts, k, new = payload
        stmts[k:k + 1] = new
    elif kind == "replace_stmt_import":
        stmts, k, new, imp = payload
        stmts[k:k + 1] = new
        _ensure_import(tree, *imp)
    elif kind == "list_as_set":
        apply_list_as_set(tree, payload)
    elif kind == "shadow_set":
        apply_shadow_set(tree, payload)
    elif kind == "insert_top":
        t, nodes = payload
        t.body = nodes + t.body
    elif kind == "replace_pair":
        stmts, k, new = payload
        stmts[k:k + 2] = [new]
    elif kind == "replace_pair_import":
        stmts, k, new, imp = payload
        stmts[k:k + 2] = [new]
        _ensure_import(tree, *imp)
    elif kind == "replace_iter":
        lp, new_iter, imp = payload
        lp.iter = new_iter
        _ensure_import(tree, *imp)
    elif kind == "decorate":
        fn, deco, imp = payload
        fn.decorator_list.insert(0, deco)
        _ensure_import(tree, *imp)
    elif kind == "memo_guard":
        apply_memo_guard(tree, payload)
    elif kind == "membership":
        apply_membership(tree, payload)
    elif kind == "counter":
        apply_counter(tree, payload)
    elif kind == "nested_eq":
        apply_nested_eq(tree, payload)
    elif kind == "hoist":
        apply_hoist(tree, payload)
    elif kind == "strjoin":
        apply_strjoin(tree, payload)
    elif kind == "deque":
        apply_deque(tree, payload)
    elif kind == "replace_region":
        lst, st, L, new_stmts, imports = payload
        lst[st:st + L] = new_stmts
        for imp in imports:
            _ensure_import(tree, imp)
    elif kind == "replace_multi":
        lst, min_idx, k, removable_idx, new_stmts, imports = payload
        del_positions = set(removable_idx)
        for idx in sorted(del_positions, reverse=True):
            del lst[idx]
        deleted_before_k = sum(1 for i in del_positions if i < k)
        new_k = k - deleted_before_k
        assert isinstance(lst[new_k], ast.Return)
        lst[new_k:new_k + 1] = new_stmts
        for imp in imports:
            _ensure_import(tree, imp)
    elif kind == "prefix":
        apply_prefix(tree, payload)
    elif kind == "canon":
        apply_canon(tree, payload)
    elif kind == "remove_stmts":
        apply_remove_stmts(tree, payload)
    elif kind == "dead_branch":
        apply_dead_branch(tree, payload)
    elif kind == "if_true":
        apply_if_true(tree, payload)
    elif kind == "dead_branch_remove":
        apply_dead_branch_remove(tree, payload)
    elif kind == "keys":
        cmp_node, d = payload
        cmp_node.comparators[0] = d
    elif kind == "literal_set":
        cmp_node, rhs = payload
        cmp_node.comparators[0] = ast.Set(elts=rhs.elts)
    elif kind == "replace_expr":
        old_expr, new_expr, imp_mod = payload
        _replace_node(tree, old_expr, ast.fix_missing_locations(new_expr))
        if imp_mod:
            _ensure_import(tree, imp_mod)


_CURRENT_FN_TYPES = {}
_STDIN_CONTEXT = {"stdin": ""}
PORTABLE_RULES = {"direct_join", "strjoin"}
_LAST_GATE = {}

_FINDERS = {
    "inline_helper": lambda t, a: t_inline_helper(t),
    "algo": lambda t, a: t_algo_templates(t),
    "pairs": lambda t, a: t_pair_patterns(t),
    "memo": lambda t, a: t_memoize(t, a),
    "dp_rolling": lambda t, a: t_dp_rolling(t),
    "prime": lambda t, a: t_prime_sqrt(t),
    "divisor": lambda t, a: t_divisor_sqrt(t),
    "gcd": lambda t, a: t_gcd_reduction(t),
    "sort": lambda t, a: t_sort_detection(t),
    "order_dedup": lambda t, a: t_order_dedup(t),
    "membership": lambda t, a: t_membership_set(t, a),
    "shadow_set": lambda t, a: t_shadow_set(t),
    "counter": lambda t, a: t_count_counter(t),
    "nested_eq": lambda t, a: t_nested_equality(t),
    "deque": lambda t, a: t_deque(t),
    "closed_form": lambda t, a: t_closed_form(t),
    "direct_join": lambda t, a: t_direct_join(t),
    "strjoin": lambda t, a: t_string_join(t),
    "prefix_sum": lambda t, a: t_prefix_sum(t),
    "count_diff": lambda t, a: t_count_diff_pairs(t),
    "reverse_build": lambda t, a: t_reverse_build(t),
    "sliding_window_loop": lambda t, a: t_sliding_window_loop(t),
    "sliding_window": lambda t, a: t_sliding_window(t),
    "sliding_extrema": lambda t, a: t_sliding_extrema(t),
    "linear_scan": lambda t, a: t_linear_scan(t),
    "idioms": lambda t, a: t_idioms(t),
    "canon_reverse": lambda t, a: t_canon_reverse(t),
    "canon_revrange": lambda t, a: t_canon_revrange(t),
    "canon_diagonal": lambda t, a: t_canon_diagonal(t),
    "palindrome_general": lambda t, a: t_palindrome_general(t, _CURRENT_FN_TYPES),
    "bracket_balance": lambda t, a: t_bracket_balance(t),
    "char_check": lambda t, a: t_char_validation(t),
    "loop_fusion": lambda t, a: t_loop_fusion(t),
    "manual_seq_eq": lambda t, a: t_manual_seq_eq(t),
    "dead_len": lambda t, a: t_dead_len_check(t),
    "hoist": lambda t, a: t_hoist(t),
    "dead_branch": lambda t, a: t_dead_branch(t),
    "dead_code": lambda t, a: t_dead_code(t),
    "cleanup": lambda t, a: t_cleanup(t),
    "fast_io": lambda t, a: t_fast_io(t),
}

_CONSTANT_FACTOR_MULTI_PASS = {
    "inline_helper", "sliding_extrema", "loop_fusion",
    "nested_eq", "direct_join", "dead_len", "manual_seq_eq", "algo", "prefix_sum",
    "canon_reverse", "canon_revrange", "canon_diagonal", "palindrome_general", "cleanup",
    "idioms", "linear_scan", "bracket_balance", "char_check",
    "dead_branch", "dead_code", "subarray_sum_k", "sliding_window", "strjoin", "pairs", "membership",
    "sort", "closed_form", "counter", "shadow_set", "gcd", "divisor", "order_dedup", "dp_rolling",
}

# Phased pipeline (do NOT interleave; complete one phase before the next):
#   1. algorithmic — helper inlining + asymptotic wins (Kadane/LIS/hashmap/prefix-sum/Counter/memoize/sort/queues/monotonic-deque)
#   2. canonicalization — normalize code into forms Phase 3 can recognize
#   3. idiom — recognize palindrome / seq-eq / loop fusion / dead length / hoisting / bracket & char C pushdowns
#   4. dead-code — reachability + module-constant elimination + unused variables
#   5. cleanup — booleans, temps, single-expression collapse
PHASES = [
    "algorithmic",
    "canonicalization",
    "idiom",
    "dead_code",
    "cleanup",
]
PHASE_ORDER = {
    "algorithmic": ["inline_helper", "algo", "count_diff", "reverse_build", "pairs", "memo", "dp_rolling",
                    "prime", "divisor", "gcd", "sort", "order_dedup", "membership",
                    "shadow_set", "counter", "nested_eq", "deque", "closed_form", "direct_join", "strjoin",
                    "sliding_window_loop", "sliding_window", "sliding_extrema", "prefix_sum", "hoist", "linear_scan", "idioms"],
    "canonicalization": ["canon_reverse", "canon_revrange", "canon_diagonal"],
    "idiom": ["loop_fusion", "manual_seq_eq", "palindrome_general", "bracket_balance", "char_check", "dead_len"],
    "dead_code": ["dead_branch", "dead_code"],
    "cleanup": ["cleanup", "fast_io"],
}
_ALGO_PHASES = {"algorithmic"}
_MULTI_PASS = _CONSTANT_FACTOR_MULTI_PASS


class _quiet:
    def __enter__(self):
        self.old = sys.stdout
        sys.stdout = io.StringIO()

    def __exit__(self, *a):
        sys.stdout = self.old


# Explicit differential-verification input-size cap table by static complexity class.
# Super-exponential functions MUST be capped so verification finishes in milliseconds:
#   fib(10) = 55 (~0.1 ms) vs fib(28) = 317,811 (~780 ms; 100 cases = 78 s).
VERIFICATION_CAPS = {
    "O(n!)":  7,      # range(1, 8)
    "O(2^n)": 10,     # range(1, 11)
    "O(n^3)": 50,     # n <= 50
    "O(n^2)": 200,    # n <= 200
    "O(n)":   None,   # no cap
}


def _fn_int_cap(analyzer, fn_name):
    """Return the integer input cap for differential testing from VERIFICATION_CAPS,
    computed on the ORIGINAL (unmutated) AST.  Any recursive function is capped hard:
    a bad argument can turn a 0.1 ms call into minutes."""
    try:
        if fn_name in analyzer.functions:
            fn = analyzer.functions[fn_name]
            if analyzer.recursion_info(fn) and not analyzer.is_memoized(fn):
                return min(VERIFICATION_CAPS["O(2^n)"], 12)
            c = analyzer.function_cost(fn_name)
            if c.fact:
                return VERIFICATION_CAPS["O(n!)"]
            if c.e:
                return VERIFICATION_CAPS["O(2^n)"]
            if c.p >= 3:
                return VERIFICATION_CAPS["O(n^3)"]
            if c.p >= 2:
                return VERIFICATION_CAPS["O(n^2)"]
            return VERIFICATION_CAPS["O(n)"]
    except Exception:
        pass
    return None


def _fn_is_exp(analyzer, fn_name):
    """True iff static analysis classifies fn_name as O(2^n) or worse (O(n!))."""
    try:
        if fn_name in analyzer.functions:
            c = analyzer.function_cost(fn_name)
            return bool(c.fact or c.e)
    except Exception:
        pass
    return False


def _run_finder(tname, tree, analyzer):
    """Every finder goes through here: generated fallbacks are invisible to it."""
    _set_rewrite_tree(tree)
    return _filter_generated(_FINDERS[tname](tree, analyzer))


WHOLE_FUNCTION_KINDS = {"fn_body", "decorate", "memo_guard"}


def _only_stdio_impurity(fn_node):
    """True iff `fn_node` is deterministic modulo stdin/stdout (`input`, `print`, `sys.stdin`, `sys.stdout`)."""
    for n in ast.walk(fn_node):
        if isinstance(n, (ast.Global, ast.Nonlocal)):
            return False
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name.split(".")[0] in NONDET_MODULES:
                    return False
        if isinstance(n, ast.ImportFrom) and n.module and n.module.split(".")[0] in NONDET_MODULES:
            return False
        if isinstance(n, ast.Call):
            f = n.func
            if isinstance(f, ast.Name):
                if f.id in ("open", "exec", "eval", "compile", "id", "random"):
                    return False
                if f.id in NONDET_CALLS and f.id != "input":
                    return False
            elif isinstance(f, ast.Attribute):
                if isinstance(f.value, ast.Name) and f.value.id in NONDET_MODULES:
                    return False
                if f.attr in NONDET_CALLS and f.attr not in ("read", "readline", "readlines"):
                    return False
    return True


def gate_candidate(tname, fn_name, tree, analyzer, fn_types, change):
    """The single decision point for skip-vs-attempt. Returns a reason string, or None to proceed.
    Used by the main loop and, identically, by the convergence check."""
    if change.kind == "advice":
        return None
    has_stdin = bool((_STDIN_CONTEXT.get("stdin") or "").strip())
    targets = [fn_name] if fn_name else [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and change.before in ast.unparse(n)]
    for tgt in (targets or [None]):
        node = analyzer.functions.get(tgt) if tgt else tree
        if node is None:
            continue
        # For 0-arg driver functions (`def solve(): ...`) whose only side effects are stdin/stdout I/O,
        # allow pure inner-region rewrites (verified either on explicit `stdin` or auto-synthesized `stdin` streams).
        check_scope = node
        if (tname != "memo" and isinstance(node, ast.FunctionDef) and len(_effective_fn_args(node)) == 0
                and change.before and (has_stdin or _only_stdio_impurity(node))):
            try:
                reg_scope = ast.parse(change.before)
                if static_nondeterminism(reg_scope) is None and purity_problem(reg_scope, memo=False) is None:
                    check_scope = reg_scope
            except SyntaxError:
                pass
        nd = static_nondeterminism(check_scope)
        if nd:
            return f"non-deterministic ({nd})"
        pp = purity_problem(check_scope, memo=(tname == "memo"), tags=fn_types.get(tgt) if tgt else None)
        if pp:
            return pp
    tags_here = fn_types.get(fn_name) if fn_name else None
    if tname == "closed_form" or (tname == "idioms" and "sum(" in (change.after or "")):
        tgt_node = analyzer.functions.get(fn_name) if fn_name else tree
        if isinstance(tgt_node, ast.FunctionDef):
            ftags = dict(zip([a.arg for a in _effective_fn_args(tgt_node)], tags_here or []))
            try:
                region = ast.parse(change.before) if change.before else None
            except SyntaxError:
                region = None
            call_has_float = bool(fn_name and any(
                isinstance(x, ast.Constant) and isinstance(x.value, float)
                for call in _collect_calls(tree).get(fn_name, [])
                for x in ast.walk(call)
            ))
            accumulates_float = bool(
                (region and any(isinstance(x, ast.Constant) and isinstance(x.value, float) for x in ast.walk(region)))
                or any(v in ("float", "floatlist") for v in ftags.values())
                or call_has_float)
            if accumulates_float:
                return "may accumulate floats (sum()/closed forms change rounding)"
    if tname == "closed_form" and any(x in change.before for x in ("random", "time.", "input(", "open(")):
        return "loop term is not loop-invariant"
    return None



class _Phases:
    """Wall-clock phase log: every phase reports its own delta, so no part of a run is silent."""

    def __init__(self):
        self.marks = [time.perf_counter()]
        self.rows = []

    def done(self, name):
        now = time.perf_counter()
        dt = now - self.marks[0]
        self.marks[0] = now
        self.rows.append((name, dt))
        _progress("phase", f"{name}: {dt:.2f}s")


