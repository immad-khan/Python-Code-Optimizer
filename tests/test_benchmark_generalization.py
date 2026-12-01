"""Regression and benchmark-generalization tests across HumanEval+, MBPP+, and APPS+ idioms.

Verifies:
1. IEEE-754 float exactness (`a9_pow_loop(1.1, 50)` == `117.39085287969573` != `1.1 ** 50`) while keeping integer O(log n) `x ** n` speedup and convergence.
2. Nested `IfExp` AST precedence preservation (`MBPP/397` 5-branch ternary chain).
3. Exponential / combinatorial input-size bounding (`x ** n`, `range(10**(n-1), 10**n)`, `itertools.combinations_with_replacement(l, n)`).
4. Algorithmic passes generalized from HumanEval+ / MBPP+ / APPS+:
   - 1D pairwise distance threshold `O(n^2) -> O(n log n)` (`has_close_elements`) + `NaN` / negative-threshold safety, while preserving index-tie order on argmin (`find_closest_elements`).
   - 3-SUM decision `O(n^3) -> O(n^2)` sorted two-pointer scan (`triples_sum_to_zero`).
   - `enumerate`-based pair-sum `O(n^2) -> O(n)` hash lookup (`pairs_sum_to_zero`).
   - Idempotent `set.add` nested equality `O(n*m) -> O(n+m)` (`common`) including mixed unhashable lists.
   - General `range(2, X)` trial division with monotone flag (`words_in_sentence`), while never mis-rewriting `range(2, n // 2)` at `n = 4`.
   - Allocation-free comprehension count `return sum(1 for ...)` (`get_max_triples`).
   - `class Solution:` instance methods with unimported `List[int]` annotations & 0-arg `input()` competitive-programming solvers verified via synthesized `stdin` streams.
"""
import io
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "engine"))
import engine  # noqa: E402


def _exec_fn(src: str, fn_name: str):
    ns = engine.load_namespace(src, "__test_ns__")
    fn = engine._resolve_fn_callable(ns, fn_name)
    assert callable(fn), f"Could not resolve callable {fn_name!r}"
    return fn


def _assert_same(fn_a, fn_b, *args):
    import copy
    a1 = copy.deepcopy(args)
    a2 = copy.deepcopy(args)
    try:
        ra = fn_a(*a1)
        ea = None
    except Exception as e:
        ra, ea = None, type(e)
    try:
        rb = fn_b(*a2)
        eb = None
    except Exception as e:
        rb, eb = None, type(e)
    assert ea == eb, f"Exception mismatch on {args!r}: {ea} vs {eb}"
    if ea is None:
        assert engine.strict_equal(ra, rb), f"Return mismatch on {args!r}: {ra!r} vs {rb!r}"


def test_a9_pow_loop_float_exactness_and_int_speedup():
    src = """def a9_pow_loop(x, n):
    res = 1
    for _ in range(n):
        res *= x
    return res
"""
    res = json.loads(engine.run_pipeline(src))
    assert res["ok"] and res["changed"], f"Expected a9_pow_loop to optimize: {res}"
    assert res["gate"]["converged"] is True, f"Expected convergence: {res['gate']}"

    orig_fn = _exec_fn(src, "a9_pow_loop")
    opt_fn = _exec_fn(res["optimized"]["code"], "a9_pow_loop")

    # Crucial IEEE-754 rounding boundary: sequential `*= 1.1` != `1.1 ** 50`
    expected_float = orig_fn(1.1, 50)
    actual_float = opt_fn(1.1, 50)
    assert expected_float != (1.1 ** 50)
    assert engine.strict_equal(expected_float, actual_float), f"{expected_float!r} vs {actual_float!r}"

    for args in [(3, 50), (2, 0), (-3, 17), (0, 5), (1.1, 0), (-1.25, 13), (True, 10)]:
        assert engine.strict_equal(orig_fn(*args), opt_fn(*args)), f"Mismatch on {args}"
    print("PASS: test_a9_pow_loop_float_exactness_and_int_speedup")


def test_nested_ifexp_ast_precedence_mbpp397():
    src = """def median_numbers(a, b, c):
    if a > b:
        if a < c:
            median = a
        elif b > c:
            median = b
        else:
            median = c
    else:
        if a > c:
            median = a
        elif b < c:
            median = b
        else:
            median = c
    return median
"""
    res = json.loads(engine.run_pipeline(src))
    assert res["ok"]
    orig_fn = _exec_fn(src, "median_numbers")
    opt_fn = _exec_fn(res["optimized"]["code"], "median_numbers")
    for a in (-5, 0, 10, 20, 25):
        for b in (-5, 0, 10, 20, 25):
            for c in (-5, 0, 10, 20, 25):
                assert engine.strict_equal(orig_fn(a, b, c), opt_fn(a, b, c)), f"Mismatch on {(a, b, c)}"
    print("PASS: test_nested_ifexp_ast_precedence_mbpp397")


def test_exponential_and_combinatorial_input_caps():
    snippets = [
        ("nth_nums", "def nth_nums(nums, n):\n    return [x ** n for x in nums]\n"),
        ("starts_one_ends", "def starts_one_ends(n):\n    c = 0\n    for i in range(10**(n-1), 10**n):\n        if str(i)[0] == '1':\n            c += 1\n    return c\n"),
        ("combinations_colors", "from itertools import combinations_with_replacement\ndef combinations_colors(l, n):\n    return list(combinations_with_replacement(l, n))\n"),
    ]
    for name, src in snippets:
        t0 = time.perf_counter()
        res = json.loads(engine.run_pipeline(src))
        dt = time.perf_counter() - t0
        assert res["ok"], f"{name} failed: {res}"
        assert dt < 7.0, f"{name} took too long ({dt:.2f}s)"
    print("PASS: test_exponential_and_combinatorial_input_caps")


def test_pairwise_close_elements_and_argmin_tie_safety():
    # 1. Boolean close-elements -> O(n log n) sorted adjacent scan
    src_close = """from typing import List
def has_close_elements(numbers: List[float], threshold: float) -> bool:
    for idx, elem in enumerate(numbers):
        for idx2, elem2 in enumerate(numbers):
            if idx != idx2:
                distance = abs(elem - elem2)
                if distance < threshold:
                    return True
    return False
"""
    res = json.loads(engine.run_pipeline(src_close))
    assert res["ok"] and res["changed"], f"Expected has_close_elements to optimize: {res}"
    f_orig = _exec_fn(src_close, "has_close_elements")
    f_opt = _exec_fn(res["optimized"]["code"], "has_close_elements")
    cases = [
        ([1.0, 2.0, 3.9, 4.0, 5.0, 2.2], 0.3),
        ([1.0, 2.0, 3.9, 4.0, 5.0, 2.2], 0.05),
        ([1.0, 2.0, 5.9, 4.0, 5.0], 0.95),
        ([1.0, 2.0, 3.0], 0.0),
        ([1.0, 1.0], 0.0),
        ([1.0, 1.0], -0.5),
        ([float("nan"), 1.0, 1.05], 0.1),
        ([1.0, 2.0], float("nan")),
        ([], 5.0),
    ]
    for nums, thr in cases:
        assert engine.strict_equal(f_orig(nums, thr), f_opt(nums, thr)), f"Mismatch on {(nums, thr)}"

    # 2. Argmin closest pair with ties MUST preserve original index-pair tie-breaking
    src_argmin = """from typing import List, Tuple
def find_closest_elements(numbers: List[float]) -> Tuple[float, float]:
    closest_pair = None
    distance = None
    for idx, elem in enumerate(numbers):
        for idx2, elem2 in enumerate(numbers):
            if idx != idx2:
                if distance is None:
                    distance = abs(elem - elem2)
                    closest_pair = tuple(sorted([elem, elem2]))
                else:
                    new_distance = abs(elem - elem2)
                    if new_distance < distance:
                        distance = new_distance
                        closest_pair = tuple(sorted([elem, elem2]))
    return closest_pair
"""
    res_arg = json.loads(engine.run_pipeline(src_argmin))
    f_arg_orig = _exec_fn(src_argmin, "find_closest_elements")
    f_arg_opt = _exec_fn(res_arg["optimized"]["code"], "find_closest_elements")
    assert f_arg_orig([3.0, 2.0, 1.0]) == (2.0, 3.0)
    assert engine.strict_equal(f_arg_orig([3.0, 2.0, 1.0]), f_arg_opt([3.0, 2.0, 1.0]))
    print("PASS: test_pairwise_close_elements_and_argmin_tie_safety")


def test_three_sum_enumerate_pairs_and_nested_set_add():
    src = """def triples_sum_to_zero(l: list):
    for i in range(len(l)):
        for j in range(i + 1, len(l)):
            for k in range(j + 1, len(l)):
                if l[i] + l[j] + l[k] == 0:
                    return True
    return False

def pairs_sum_to_zero(l):
    for i, l1 in enumerate(l):
        for j in range(i + 1, len(l)):
            if l1 + l[j] == 0:
                return True
    return False

def common(l1: list, l2: list):
    ret = set()
    for e1 in l1:
        for e2 in l2:
            if e1 == e2:
                ret.add(e1)
    return sorted(list(ret))
"""
    res = json.loads(engine.run_pipeline(src))
    assert res["ok"] and res["changed"]
    applied_fns = {c["function"] for c in res["changes"] if c["status"] == "applied"}
    assert {"triples_sum_to_zero", "pairs_sum_to_zero", "common"} <= applied_fns, f"Got {applied_fns}"

    for fn_nm, cases in [
        ("triples_sum_to_zero", [[[1, 3, 5, 0]], [[1, 3, -2, 1]], [[0, 0, 0]], [[0, 0]], [[]], [[0.5, 0.5, -1.0]]]),
        ("pairs_sum_to_zero", [[[2, 4, -5, 3, 5, 7]], [[1, 3, 5, 0]], [[0, 0]], [[0]], [[1.5, -1.5]]]),
        ("common", [[[1, 4, 3, 34, 653, 2, 5], [5, 7, 1, 5, 9, 653, 121]], [[[1], 2, 3], [2, 4]], [[], [1, 2]]]),
    ]:
        fa = _exec_fn(src, fn_nm)
        fb = _exec_fn(res["optimized"]["code"], fn_nm)
        for args in cases:
            assert engine.strict_equal(fa(*args), fb(*args)), f"Mismatch in {fn_nm} on {args}"
    print("PASS: test_three_sum_enumerate_pairs_and_nested_set_add")


def test_prime_trial_division_and_half_range_trap():
    # 1. Monotone flag trial-division loop -> isqrt + break
    src_words = """def prime_length_words(sentence):
    out = []
    for word in sentence.split():
        flg = 0
        if len(word) == 1:
            flg = 1
        for i in range(2, len(word)):
            if len(word) % i == 0:
                flg = 1
        if flg == 0 or len(word) == 2:
            out.append(word)
    return " ".join(out)
"""
    res = json.loads(engine.run_pipeline(src_words))
    assert res["ok"] and res["changed"], f"Expected prime_length_words to optimize: {res}"
    fa = _exec_fn(src_words, "prime_length_words")
    fb = _exec_fn(res["optimized"]["code"], "prime_length_words")
    for s in ["This is a test", "lets go for swimming", "a bb ccc dddd eeeee ffffff ggggggg", ""]:
        assert engine.strict_equal(fa(s), fb(s))

    # 2. Buggy `range(2, n // 2)` MUST NOT be rewritten to `isqrt(n) + 1` (differs at n = 4!)
    src_trap = """def buggy_prime_half(n):
    for d in range(2, n // 2):
        if n % d == 0:
            return False
    return True
"""
    res_trap = json.loads(engine.run_pipeline(src_trap))
    ft_a = _exec_fn(src_trap, "buggy_prime_half")
    ft_b = _exec_fn(res_trap["optimized"]["code"], "buggy_prime_half")
    assert ft_a(4) is True and ft_b(4) is True, "n=4 semantics must be preserved"
    print("PASS: test_prime_trial_division_and_half_range_trap")


def test_solution_class_and_zero_arg_stdin_solver():
    # 1. LeetCode / APPS+ `class Solution:` without explicit `from typing import List`
    src_cls = """class Solution:
    def twoSum(self, nums: List[int], target: int) -> List[int]:
        for i in range(len(nums)):
            for j in range(i + 1, len(nums)):
                if nums[i] + nums[j] == target:
                    return [i, j]
        return []
"""
    res_cls = json.loads(engine.run_pipeline(src_cls))
    assert res_cls["ok"] and res_cls["changed"], f"Expected Solution.twoSum to optimize: {res_cls}"
    fa = _exec_fn(src_cls, "twoSum")
    fb = _exec_fn(res_cls["optimized"]["code"], "twoSum")
    for nums, tgt in [([2, 7, 11, 15], 9), ([3, 2, 4], 6), ([3, 3], 6), ([1, 2, 3], 99)]:
        assert engine.strict_equal(fa(nums, tgt), fb(nums, tgt))

    # 2. 0-arg competitive-programming `solve()` verified via synthesized `stdin` streams
    src_stdio = """def solve():
    n, k = map(int, input().split())
    a = list(map(int, input().split()))
    cnt = 0
    for i in range(len(a)):
        for j in range(i + 1, len(a)):
            if a[i] + a[j] == k:
                cnt += 1
    print(cnt)
"""
    res_stdio = json.loads(engine.run_pipeline(src_stdio))
    assert res_stdio["ok"] and res_stdio["changed"], f"Expected 0-arg solve() to optimize: {res_stdio}"

    def _run_io(code_s, payload):
        ns = engine.load_namespace(code_s, "__io__")
        fn = engine._resolve_fn_callable(ns, "solve")
        old_in, old_out = sys.stdin, sys.stdout
        buf = io.StringIO()
        sys.stdin, sys.stdout = io.StringIO(payload), buf
        try:
            fn()
            return buf.getvalue()
        finally:
            sys.stdin, sys.stdout = old_in, old_out

    for payload in ["5 6\n1 5 3 3 3\n", "4 0\n-2 2 -2 2\n", "1 5\n5\n"]:
        assert _run_io(src_stdio, payload) == _run_io(res_stdio["optimized"]["code"], payload)
    print("PASS: test_solution_class_and_zero_arg_stdin_solver")


B_SUITE_SOURCE = """
def b1_min_max(arr):
    mn = arr[0]
    mx = arr[0]
    for x in arr[1:]:
        if x < mn:
            mn = x
        if x > mx:
            mx = x
    return mn, mx

def b2_digit_sum(n):
    total = 0
    while n > 0:
        total += n % 10
        n //= 10
    return total

def b3_is_palindrome(s):
    l, r = 0, len(s) - 1
    while l < r:
        if s[l] != s[r]:
            return False
        l += 1
        r -= 1
    return True

def b4_count_freq(words):
    freq = {}
    for w in words:
        if w in freq:
            freq[w] += 1
        else:
            freq[w] = 1
    return freq

def b5_dedup_order(items):
    out = []
    for x in items:
        if x not in out:
            out.append(x)
    return out

def b6_transpose(m):
    rows = len(m)
    cols = len(m[0])
    out = []
    for c in range(cols):
        row = []
        for r in range(rows):
            row.append(m[r][c])
        out.append(row)
    return out

def b7_running_sum(arr):
    out = []
    cur = 0
    for x in arr:
        cur += x
        out.append(cur)
    return out

def b8_equal_pairs(arr):
    cnt = 0
    n = len(arr)
    for i in range(n):
        for j in range(i + 1, n):
            if arr[i] == arr[j]:
                cnt += 1
    return cnt

def b9_first_unique(s):
    for i in range(len(s)):
        if s.count(s[i]) == 1:
            return i
    return -1

def b10_divisor_list(n):
    divs = []
    for d in range(1, n + 1):
        if n % d == 0:
            divs.append(d)
    return divs

def b11_bubble_sort(arr):
    a = list(arr)
    n = len(a)
    for i in range(n):
        for j in range(0, n - i - 1):
            if a[j] > a[j + 1]:
                a[j], a[j + 1] = a[j + 1], a[j]
    return a

def b12_range_sum_queries(arr, queries):
    out = []
    for l, r in queries:
        s = 0
        for i in range(l, r + 1):
            s += arr[i]
        out.append(s)
    return out
"""


def test_b_suite_all_twelve_and_adversarial_parity():
    import copy
    res = json.loads(engine.run_pipeline(B_SUITE_SOURCE))
    assert res["ok"] and res["changed"], res
    assert res["changed_count"] == 12, (res["changed_count"], [(r["function"], r.get("verdict")) for r in res["report"]])
    assert res["gate"]["converged"] is True, res["gate"]
    for row in res["report"]:
        assert row.get("ratio") is not None and row["ratio"] >= 1.35, row
        assert "faster" in str(row.get("verdict")), row

    na, nb = {}, {}
    exec(B_SUITE_SOURCE, na)
    exec(res["optimized"]["code"], nb)

    def _check_all(fn_name, cases):
        fa, fb = na[fn_name], nb[fn_name]
        for args in cases:
            _assert_same(fa, fb, *copy.deepcopy(args))

    _check_all("b1_min_max", [([],), ([42],), ([3, 1, 4, 1, 5],), ([1, 1.0, True],), ([float("nan"), 1.0],), ([-0.0, 0.0],), ("azby",)])
    _check_all("b2_digit_sum", [(0,), (-5,), (-123,), (9,), (10**50 + 7,), (True,), (False,), (12.5,)])
    _check_all("b3_is_palindrome", [("",), ("a",), ("aba",), ("abc",), ([],), ([float("nan")],), ([1, float("nan"), 1],), ([1, 1.0],)])
    _check_all("b4_count_freq", [([],), (["a", "b", "a"],), ([1, 1.0, True],), ({1: 99, 2: 88},)])
    _check_all("b5_dedup_order", [([],), ([3, 1, 3, 2, 1],), ([1, 1.0, True],), ([[1], [2], [1]],), ([float("nan"), float("nan"), 1.0],)])
    _check_all("b6_transpose", [([],), ([[]],), ([[1, 2, 3], [4, 5, 6]],), ([[1, 2], [3]],), ([(1, 2), (3, 4)],)])
    _check_all("b7_running_sum", [([],), ([5],), ([1, -2, 3, 4],), ([True, False, True],), ([-0.0, 1.0],), ([0.1] * 15,)])
    _check_all("b8_equal_pairs", [([],), ([1],), ([1, 1, 1, 2, 2],), ([1, 1.0, True],), ([float("nan"), float("nan")],)])
    _check_all("b9_first_unique", [("",), ("a",), ("aabb",), ("leetcode",), ([1, 2, 1, 3],), ([float("nan"), 1],), ([[1], [1], [2]],)])
    _check_all("b10_divisor_list", [(0,), (-6,), (1,), (2,), (16,), (36,), (97,)])
    _check_all("b11_bubble_sort", [([],), ([1],), ([5, 3, 1, 4, 2],), ([1, 1.0, True, 0, False],), ([float("nan"), 1.0, -1.0],), ([-0.0, 0.0],)])
    _check_all("b12_range_sum_queries", [([1, 2, 3, 4], [(0, 3), (1, 2), (2, 1)]), ([0.1] * 10, [(0, 9)]), ([True, True], [(0, 1)]), ([1, 2], [(0, 5)])])
    print("PASS: test_b_suite_all_twelve_and_adversarial_parity")


def test_modular_pow_palindrome_bracket_substring_and_doc_seeds():
    src = """
def mod_pow_loop(n, p):
    ret = 1
    for i in range(n):
        ret = (2 * ret) % p
    return ret

def mirror_pal(text):
    for i in range(len(text)):
        if text[i] != text[len(text) - 1 - i]:
            return False
    return True

def angle_brackets(brackets):
    depth = 0
    for b in brackets:
        if b == "<":
            depth += 1
        else:
            depth -= 1
        if depth < 0:
            return False
    return depth == 0

def count_overlapping(string, substring):
    times = 0
    for i in range(len(string) - len(substring) + 1):
        if string[i:i + len(substring)] == substring:
            times += 1
    return times

def whole_fraction_prod(x, n):
    \"\"\"Check if x * n is an integer.
    whole_fraction_prod("1/5", "5/1") = True
    whole_fraction_prod("1/6", "2/1") = False
    whole_fraction_prod("7/10", "10/2") = False
    \"\"\"
    a, b = x.split("/")
    c, d = n.split("/")
    num = int(a) * int(c)
    den = int(b) * int(d)
    if num / den == int(num / den):
        return True
    return False
"""
    res = json.loads(engine.run_pipeline(src))
    assert res["ok"] and res["changed_count"] == 5, (res["changed_count"], res["report"])
    na, nb = {}, {}
    exec(src, na)
    exec(res["optimized"]["code"], nb)
    for n, p in [(0, 1), (0, 0), (3, 5), (100, 101), (-2, 1), (4, 0)]:
        _assert_same(na["mod_pow_loop"], nb["mod_pow_loop"], n, p)
    for s in ["", "a", "abba", "abc", [float("nan")], [1, float("nan"), 1]]:
        _assert_same(na["mirror_pal"], nb["mirror_pal"], s)
    for br in ["", "<>", "<<>>", "><", "<a", "<a>>"]:
        _assert_same(na["angle_brackets"], nb["angle_brackets"], br)
    for s, sub in [("", "a"), ("", ""), ("abc", ""), ("aaaa", "aa"), ("ababa", "aba")]:
        _assert_same(na["count_overlapping"], nb["count_overlapping"], s, sub)
    for x, y in [("1/5", "5/1"), ("1/6", "2/1"), ("bad", "1/2")]:
        _assert_same(na["whole_fraction_prod"], nb["whole_fraction_prod"], x, y)
    print("PASS: test_modular_pow_palindrome_bracket_substring_and_doc_seeds")


if __name__ == "__main__":
    test_a9_pow_loop_float_exactness_and_int_speedup()
    test_nested_ifexp_ast_precedence_mbpp397()
    test_exponential_and_combinatorial_input_caps()
    test_pairwise_close_elements_and_argmin_tie_safety()
    test_three_sum_enumerate_pairs_and_nested_set_add()
    test_prime_trial_division_and_half_range_trap()
    test_solution_class_and_zero_arg_stdin_solver()
    test_b_suite_all_twelve_and_adversarial_parity()
    test_modular_pow_palindrome_bracket_substring_and_doc_seeds()
    print("\nALL BENCHMARK GENERALIZATION & REGRESSION TESTS PASSED!")
