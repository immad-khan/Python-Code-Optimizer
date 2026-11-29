"""Exhaustive verification suite for domain-aware input generation and C-pushdown rules."""
import ast
import itertools
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "engine"))
import engine


def run_pipe(code, stdin="", hints=""):
    return json.loads(engine.run_pipeline(code, stdin=stdin, hints=hints))


def call_outcome(fn, arg):
    try:
        return ("ok", fn(arg))
    except Exception as e:
        return ("exc", type(e).__name__)


def assert_exhaustive_1arg(orig_code, opt_code, fn_name, inputs):
    ns_a, ns_b = {}, {}
    exec(compile(orig_code, "<orig>", "exec"), ns_a)
    exec(compile(opt_code, "<opt>", "exec"), ns_b)
    fa, fb = ns_a[fn_name], ns_b[fn_name]
    for x in inputs:
        ra = call_outcome(fa, x)
        rb = call_outcome(fb, x)
        assert ra[0] == rb[0], f"{fn_name} outcome mismatch on {x!r}: {ra} vs {rb}"
        if ra[0] == "exc":
            assert ra[1] == rb[1], f"{fn_name} exception mismatch on {x!r}: {ra} vs {rb}"
        else:
            assert engine.strict_equal(ra[1], rb[1]), f"{fn_name} return mismatch on {x!r}: {ra[1]!r} vs {rb[1]!r}"


def assert_exhaustive_2arg(orig_code, opt_code, fn_name, pairs):
    ns_a, ns_b = {}, {}
    exec(compile(orig_code, "<orig>", "exec"), ns_a)
    exec(compile(opt_code, "<opt>", "exec"), ns_b)
    fa, fb = ns_a[fn_name], ns_b[fn_name]
    for a, b in pairs:
        try:
            ra = ("ok", fa(a, b))
        except Exception as e:
            ra = ("exc", type(e).__name__)
        try:
            rb = ("ok", fb(a, b))
        except Exception as e:
            rb = ("exc", type(e).__name__)
        assert ra[0] == rb[0], f"{fn_name} outcome mismatch on {(a, b)!r}: {ra} vs {rb}"
        if ra[0] == "exc":
            assert ra[1] == rb[1], f"{fn_name} exception mismatch on {(a, b)!r}: {ra} vs {rb}"
        else:
            assert engine.strict_equal(ra[1], rb[1]), f"{fn_name} return mismatch on {(a, b)!r}: {ra[1]!r} vs {rb[1]!r}"


def all_strings(alphabet, max_len=7):
    out = []
    for k in range(max_len + 1):
        for tup in itertools.product(alphabet, repeat=k):
            out.append("".join(tup))
    return out


def test_domain_awareness_and_soundness():
    correct_bracketing_src = '''def correct_bracketing(brackets: str) -> bool:
    """Return True if every opening bracket has a corresponding closing bracket.

    >>> correct_bracketing("<")
    False
    >>> correct_bracketing("<>")
    True
    >>> correct_bracketing("<<><>>")
    True
    >>> correct_bracketing("><<>")
    False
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
'''
    tree = engine.set_parents(ast.parse(correct_bracketing_src))
    fn = tree.body[0]
    shapes = engine.shape_map(fn, ["str"], source_tree=tree)
    assert shapes.get("_alpha0") == "<>", f"Expected '<>', got {shapes}"
    assert ["<>"] in shapes.get("_seeds", []), f"Doctest seeds not extracted: {shapes}"

    # Subtle buggy rewrites MUST all fail differential_test now!
    buggy_candidates = [
        # Bug 1: rejects every non-empty string
        "def correct_bracketing(brackets: str) -> bool:\n    return len(brackets) == 0\n",
        # Bug 2: checks counts only (fails on '><')
        "def correct_bracketing(brackets: str) -> bool:\n    return len(brackets) % 2 == 0 and brackets.count('<') == len(brackets) // 2 and brackets.count('>') == len(brackets) // 2\n",
        # Bug 3: checks counts + endpoints only (fails on '<>><<>')
        "def correct_bracketing(brackets: str) -> bool:\n    if not brackets: return True\n    h = len(brackets) // 2\n    return len(brackets) % 2 == 0 and brackets[0] == '<' and brackets[-1] == '>' and brackets.count('<') == h and brackets.count('>') == h\n",
        # Bug 4: allows balance <= -2 before failing (fails on '<>><')
        "def correct_bracketing(brackets: str) -> bool:\n    b = 0\n    for c in brackets:\n        if c == '<': b += 1\n        elif c == '>':\n            b -= 1\n            if b < -1: return False\n        else: return False\n    return b == 0\n",
    ]
    for idx, bad in enumerate(buggy_candidates):
        dt = engine.differential_test(correct_bracketing_src, bad, "correct_bracketing", ["str"])
        assert not dt["ok"], f"Buggy candidate #{idx + 1} was NOT caught by differential_test: {dt}"

    # Full pipeline on correct_bracketing
    res = run_pipe(correct_bracketing_src)
    assert res["changed"] and not res["identical"]
    assert res["gate"]["converged"], f"Did not converge: {res['gate']}"
    assert res["original"]["bench"]["fit"]["label"] == "O(n)", f"Expected O(n) empirical fit, got {res['original']['bench']['fit']}"
    assert res["per_function"][0]["claimed"] and res["per_function"][0]["ratio"] > 1.25, res["per_function"]
    # Docstring preserved
    opt_ns = {}
    exec(res["optimized"]["code"], opt_ns)
    assert ">>> correct_bracketing" in (opt_ns["correct_bracketing"].__doc__ or "")
    # Exhaustive 3,280 strings over "<>x" + non-str fallbacks
    test_inputs = all_strings("<>x", 7) + [["<", ">"], [">", "<"], ("<", ">"), [], 123, None, "<>" * 500, "<" * 500 + ">" * 500]
    assert_exhaustive_1arg(correct_bracketing_src, res["optimized"]["code"], "correct_bracketing", test_inputs)
    # Idempotency pass 2
    res2 = run_pipe(res["optimized"]["code"])
    assert res2["identical"] and res2["gate"]["converged"]
    print("PASS: domain awareness, soundness against 4 subtle bracket bugs, and correct_bracketing pipeline")


def test_bracket_variants():
    variants = [
        # Variant A: stack-based strict single-pair
        (
            "stack_strict",
            '''def is_balanced(s: str) -> bool:
    stk = []
    for ch in s:
        if ch == "(":
            stk.append(ch)
        elif ch == ")":
            if not stk:
                return False
            stk.pop()
        else:
            return False
    return not stk
''',
            all_strings("()a", 7) + [["(", ")"], [")", "("], None, 42, "()" * 400],
        ),
        # Variant B: reversed branch order + pre-decrement guard + permissive mode
        (
            "counter_permissive",
            '''def check_expr(s: str) -> bool:
    bal = 0
    for ch in s:
        if ch == ")":
            if bal == 0:
                return False
            bal -= 1
        elif ch == "(":
            bal += 1
    return bal == 0
''',
            all_strings("()a", 7) + [["(", "x", ")"], [")", "("], None, 42, "(a+b)*(c+(d-e))" * 100],
        ),
        # Variant C: multi-pair strict stack `()[]{}`
        (
            "multi_pair_strict",
            '''def valid_parens(s: str) -> bool:
    pairs = {")": "(", "]": "[", "}": "{"}
    stack = []
    for ch in s:
        if ch in "([{":
            stack.append(ch)
        elif ch in pairs:
            if not stack or stack[-1] != pairs[ch]:
                return False
            stack.pop()
        else:
            return False
    return len(stack) == 0
''',
            all_strings("()[]", 5) + ["", "{}", "{[]}", "([{}])", "([)]", "{[}]", "(((", ")))", "a", "()[]{}" * 200, ["(", ")"], None],
        ),
    ]
    for label, src, inputs in variants:
        fn_name = ast.parse(src).body[0].name
        res = run_pipe(src)
        assert res["changed"] and not res["identical"], f"{label} did not optimize: {res}"
        assert res["gate"]["converged"], f"{label} did not converge: {res['gate']}"
        assert_exhaustive_1arg(src, res["optimized"]["code"], fn_name, inputs)
        res2 = run_pipe(res["optimized"]["code"])
        assert res2["identical"] and res2["gate"]["converged"], f"{label} not idempotent on pass 2"
        print(f"PASS: bracket variant `{label}` ({len(inputs)} exhaustive inputs + convergence)")


def test_char_validation():
    cases = [
        (
            "all_binary",
            '''def is_binary(s: str) -> bool:
    for ch in s:
        if ch not in "01":
            return False
    return True
''',
            all_strings("01x", 6) + [["0", "1"], ["0", "2"], None, 99, "01" * 500],
        ),
        (
            "any_invalid",
            '''def has_non_dna(s: str) -> bool:
    for ch in s:
        if ch not in ("A", "C", "G", "T"):
            return True
    return False
''',
            all_strings("ACX", 6) + [["A", "C"], ["A", "Z"], None, "ACGT" * 300],
        ),
        (
            "any_target_char",
            '''def has_sep(s: str) -> bool:
    for ch in s:
        if ch == ":" or ch == ";":
            return True
    return False
''',
            all_strings("a:;", 6) + [["a", ":"], ["a", "b"], None, "a" * 1000 + ":"],
        ),
    ]
    for label, src, inputs in cases:
        fn_name = ast.parse(src).body[0].name
        res = run_pipe(src)
        assert res["changed"] and not res["identical"], f"{label} did not optimize"
        assert res["gate"]["converged"], f"{label} did not converge"
        assert_exhaustive_1arg(src, res["optimized"]["code"], fn_name, inputs)
        res2 = run_pipe(res["optimized"]["code"])
        assert res2["identical"] and res2["gate"]["converged"]
        print(f"PASS: char_check `{label}` ({len(inputs)} exhaustive inputs + convergence)")


def test_linear_scan_idioms():
    # 1. max scan (from index 0 and from slice [1:])
    max0_src = '''def my_max(a):
    best = a[0]
    for x in a:
        if x > best:
            best = x
    return best
'''
    max1_src = '''def my_min(a):
    best = a[0]
    for x in a[1:]:
        if x < best:
            best = x
    return best
'''
    tricky_seqs = [
        [], [0], [None], [1, "a"], [0.0, 0], [0, 0.0], [-0.0, 0.0], [0.0, -0.0],
        [True, 1], [1, True], [float("nan"), 1], [1, float("nan")], [1, float("nan"), 2],
        [5, -3, 12, 12, 0], (9, 2, 7), "azyb", "",
    ]
    for src, fn_name in ((max0_src, "my_max"), (max1_src, "my_min")):
        res = run_pipe(src)
        assert res["changed"] and res["gate"]["converged"]
        assert_exhaustive_1arg(src, res["optimized"]["code"], fn_name, tricky_seqs)
        assert run_pipe(res["optimized"]["code"])["identical"]

    # 2. count loop
    cnt_src = '''def count_eq(a, v):
    c = 0
    for x in a:
        if x == v:
            c += 1
    return c
'''
    cnt_pairs = [
        ("banana", "a"), ("abab", "ab"), ("", "a"), ("aaaa", ""),
        ([1, True, 1.0, 2], 1), ([float("nan"), 1.0], float("nan")),
        ([[1], [2], [1]], [1]), ((1, 2, 1, None), None), (123, 1),
    ]
    res_cnt = run_pipe(cnt_src)
    assert res_cnt["changed"] and res_cnt["gate"]["converged"]
    assert ".count(" in res_cnt["optimized"]["code"]
    assert_exhaustive_2arg(cnt_src, res_cnt["optimized"]["code"], "count_eq", cnt_pairs)
    assert run_pipe(res_cnt["optimized"]["code"])["identical"]

    # 3. find / index loop
    find_src = '''def find_first(a, target):
    for i in range(len(a)):
        if a[i] == target:
            return i
    return -1
'''
    res_find = run_pipe(find_src)
    assert res_find["changed"] and res_find["gate"]["converged"]
    assert ".find(" in res_find["optimized"]["code"] and ".index(" in res_find["optimized"]["code"]
    assert_exhaustive_2arg(find_src, res_find["optimized"]["code"], "find_first", cnt_pairs)
    assert run_pipe(res_find["optimized"]["code"])["identical"]
    print("PASS: linear_scan (max/min, .count, .find/.index) across NaN, -0.0, bool/int, 2-char str, unhashables, and empty inputs")


if __name__ == "__main__":
    test_domain_awareness_and_soundness()
    test_bracket_variants()
    test_char_validation()
    test_linear_scan_idioms()
    print("\nALL DOMAIN & C-IDIOM TESTS PASSED!")
