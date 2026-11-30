"""End-to-end verification of `tests2.py` (`a1`..`a12`), adversarial semantic edge cases,
and unseen Python generalization benchmarks (`u1`..`u15`)."""
import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "engine"))
import engine  # noqa: E402


TESTS2_SOURCE = """def a1_selection_sort(arr):
    a = list(arr)
    n = len(a)
    for i in range(n):
        min_idx = i
        for j in range(i + 1, n):
            if a[j] < a[min_idx]:
                min_idx = j
        a[i], a[min_idx] = a[min_idx], a[i]
    return a


def a2_max_value(arr):
    m = arr[0]
    for i in range(1, len(arr)):
        if arr[i] > m:
            m = arr[i]
    return m


def a3_contains_dup(arr):
    n = len(arr)
    for i in range(n):
        for j in range(i + 1, n):
            if arr[i] == arr[j]:
                return True
    return False


def a4_factorial(n):
    res = 1
    for i in range(1, n + 1):
        res = res * i
    return res


def a5_reverse_string(s):
    out = ""
    for ch in s:
        out = ch + out
    return out


def a6_gcd(a, b):
    best = 1
    for d in range(1, min(a, b) + 1):
        if a % d == 0 and b % d == 0:
            best = d
    return best


def a7_binary_search_linear(arr, target):
    for i in range(len(arr)):
        if arr[i] == target:
            return i
    return -1


def a8_flatten(lists):
    out = []
    for sub in lists:
        for x in sub:
            out.append(x)
    return out


def a9_pow_loop(x, n):
    res = 1
    for _ in range(n):
        res = res * x
    return res


def a10_common_items(a, b):
    res = []
    for x in a:
        if x in b and x not in res:
            res.append(x)
    return res


def a11_fib_iter_list(n):
    dp = [0, 1]
    for i in range(2, n + 1):
        dp.append(dp[i - 1] + dp[i - 2])
    return dp[n]


def a12_word_freq_sorted(words):
    counts = {}
    for w in words:
        if w in counts:
            counts[w] += 1
        else:
            counts[w] = 1
    items = list(counts.items())
    for i in range(len(items)):
        for j in range(len(items) - 1):
            if items[j][1] < items[j + 1][1]:
                items[j], items[j + 1] = items[j + 1], items[j]
    return items
"""


def _assert_same_outcome(fn_a, fn_b, *args):
    try:
        ra = fn_a(*args)
        ok_a = True
    except Exception as ea:
        ra = type(ea)
        ok_a = False
    try:
        rb = fn_b(*args)
        ok_b = True
    except Exception as eb:
        rb = type(eb)
        ok_b = False
    assert ok_a == ok_b, f"Exception mismatch on {args!r}: {ra!r} vs {rb!r}"
    if ok_a:
        assert engine.strict_equal(ra, rb), f"Return mismatch on {args!r}: {ra!r} vs {rb!r}"
    else:
        assert ra is rb, f"Exception type mismatch on {args!r}: {ra} vs {rb}"


def test_tests2_all_twelve_functions():
    res = json.loads(engine.run_pipeline(TESTS2_SOURCE))
    assert res["ok"] and res["changed"]
    assert res["changed_count"] == 12, (res["changed_count"], [(r["function"], r["verdict"]) for r in res["report"]])
    assert res["gate"]["converged"] is True, res["gate"]
    assert res.get("infos", []) == [], res.get("infos")

    by_fn = {r["function"]: r for r in res["report"]}
    for fn_name in (
        "a1_selection_sort", "a2_max_value", "a3_contains_dup", "a4_factorial",
        "a5_reverse_string", "a6_gcd", "a7_binary_search_linear", "a8_flatten",
        "a9_pow_loop", "a10_common_items", "a11_fib_iter_list", "a12_word_freq_sorted",
    ):
        row = by_fn[fn_name]
        assert row["ratio"] is not None and row["ratio"] > 1.15, (fn_name, row)
        assert "faster" in row["verdict"], (fn_name, row)

    # Never rewrite `a7_binary_search_linear` into bisect/binary-search (input is NOT guaranteed sorted!)
    opt_code = res["optimized"]["code"]
    assert "bisect" not in opt_code

    ns_o, ns_n = {}, {}
    exec(TESTS2_SOURCE, ns_o)
    exec(opt_code, ns_n)

    # Adversarial semantic edge cases across all 12 functions
    for xs in ([], [5], [3, 1, 2, 1], [1, True, 0, False], [0.0, -0.0, 1.0], [float("nan"), 1.0, 0.0], ["b", "a", "b"]):
        _assert_same_outcome(ns_o["a1_selection_sort"], ns_n["a1_selection_sort"], list(xs))
        _assert_same_outcome(ns_o["a2_max_value"], ns_n["a2_max_value"], list(xs))
        _assert_same_outcome(ns_o["a3_contains_dup"], ns_n["a3_contains_dup"], list(xs))
    _assert_same_outcome(ns_o["a3_contains_dup"], ns_n["a3_contains_dup"], [[1], [2], [1]])

    for k in (-5, -1, 0, 1, 2, 5, 12, 30):
        _assert_same_outcome(ns_o["a4_factorial"], ns_n["a4_factorial"], k)

    for s in ("", "a", "abcdef", "racecar", ("x", "y", "z"), ["hi", "there"]):
        _assert_same_outcome(ns_o["a5_reverse_string"], ns_n["a5_reverse_string"], s)

    for a, b in ((48, 18), (17, 31), (1, 1), (0, 5), (5, 0), (-6, 9), (100, 75)):
        _assert_same_outcome(ns_o["a6_gcd"], ns_n["a6_gcd"], a, b)

    # Unsorted inputs, duplicates, NaNs, multi-char strings on `a7_binary_search_linear`
    for arr, tgt in (
        ([9, 1, 5, 3, 5], 5),
        ([9, 1, 5, 3], 99),
        ([], 1),
        ([float("nan"), 1.0], float("nan")),
        ([1, True], True),
        ("hello world", "w"),
        ("hello world", "lo"),
    ):
        _assert_same_outcome(ns_o["a7_binary_search_linear"], ns_n["a7_binary_search_linear"], arr, tgt)

    for mat in ([], [[], []], [[1, 2], [3], [4, 5, 6]], [("a", "b"), ("c",)]):
        _assert_same_outcome(ns_o["a8_flatten"], ns_n["a8_flatten"], mat)

    for x, n in ((2, 10), (3, 0), (5, -2), (0, 0), (-2, 7), ("ab", 3), ("ab", 0), ("ab", -1)):
        _assert_same_outcome(ns_o["a9_pow_loop"], ns_n["a9_pow_loop"], x, n)

    for a, b in (
        ([3, 1, 2, 3, 1], [2, 3, 4]),
        (["bc", "a", "bc"], "abcd"),  # substring vs set-membership trap!
        ([[1], [2], [1]], [[1], [3]]),
        ([1, True, 0, False], [True, 0]),
    ):
        _assert_same_outcome(ns_o["a10_common_items"], ns_n["a10_common_items"], a, b)

    for n in (-4, -3, -2, -1, 0, 1, 2, 3, 10, 50):
        _assert_same_outcome(ns_o["a11_fib_iter_list"], ns_n["a11_fib_iter_list"], n)

    for words in ([], ["a"], ["b", "a", "b", "c", "a", "d", "c", "b"], ("x", "y", "x", "z", "y")):
        _assert_same_outcome(ns_o["a12_word_freq_sorted"], ns_n["a12_word_freq_sorted"], words)


def test_unseen_generalization_suite():
    src = """def u1_list_concat_loop(arr):
    res = []
    for x in arr:
        if x > 0:
            res = res + [x * 2]
    return res

def u2_order_diff(a, b):
    res = []
    for x in a:
        if x not in b and x not in res:
            res.append(x)
    return res

def u3_comp_membership(a, banned):
    return [x for x in a if x not in banned]

def u4_anagram_count(s, t):
    if len(s) != len(t):
        return False
    for ch in s:
        if s.count(ch) != t.count(ch):
            return False
    return True

def u5_divisor_sum(n):
    total = 0
    for d in range(1, n + 1):
        if n % d == 0:
            total += d
    return total

def u6_divisor_count(n):
    cnt = 0
    for d in range(1, n + 1):
        if n % d == 0:
            cnt += 1
    return cnt

def u7_proper_divisor_sum(n):
    s = 0
    for d in range(1, n):
        if n % d == 0:
            s += d
    return s

def u8_sorted_divisors(n):
    divs = []
    for d in range(1, n + 1):
        if n % d == 0:
            divs.append(d)
    return divs

def u9_insertion_sort(arr):
    a = list(arr)
    for i in range(1, len(a)):
        key = a[i]
        j = i - 1
        while j >= 0 and a[j] > key:
            a[j + 1] = a[j]
            j -= 1
        a[j + 1] = key
    return a

def u10_pell_dp(n):
    dp = [0, 1]
    for i in range(2, n + 1):
        dp.append(2 * dp[i - 1] + dp[i - 2])
    return dp[n]

def u11_nonlinear_rolling_dp(n):
    dp = [0, 1]
    for i in range(2, n + 1):
        dp.append(max(dp[i - 1], dp[i - 2] + i))
    return dp[n]

def u12_euclid_sub(a, b):
    while a != b:
        if a > b:
            a = a - b
        else:
            b = b - a
    return a

def u13_list_prepend_loop(arr):
    res = []
    for x in arr:
        res = [x + 1] + res
    return res

def u14_lis_dp_not_a_sort(arr):
    dp = list(arr)
    for i in range(1, len(dp)):
        for j in range(i):
            if dp[j] < dp[i]:
                dp[i] = dp[j] + 1
    return dp
"""
    t = engine.set_parents(ast.parse(src))
    assert [c for c in engine.t_sort_detection(t) if c[1] == "u14_lis_dp_not_a_sort"] == []

    res = json.loads(engine.run_pipeline(src))
    assert res["ok"] and res["changed"]
    assert res["gate"]["converged"] is True, res["gate"]
    assert res.get("infos", []) == [], res.get("infos")

    by_fn = {r["function"]: r for r in res["report"]}
    for fn_name in (
        "u1_list_concat_loop", "u2_order_diff", "u3_comp_membership", "u4_anagram_count",
        "u5_divisor_sum", "u6_divisor_count", "u7_proper_divisor_sum", "u8_sorted_divisors",
        "u9_insertion_sort", "u10_pell_dp", "u12_euclid_sub", "u13_list_prepend_loop",
    ):
        assert by_fn[fn_name]["ratio"] and by_fn[fn_name]["ratio"] > 1.5, (fn_name, by_fn[fn_name])

    assert "O(√n)" in by_fn["u5_divisor_sum"]["static_after"]
    assert "O(√n)" in by_fn["u6_divisor_count"]["static_after"]
    assert "O(√n)" in by_fn["u7_proper_divisor_sum"]["static_after"]
    assert "O(log n)" in by_fn["u10_pell_dp"]["static_after"]
    assert "O(log n)" in by_fn["u12_euclid_sub"]["static_after"]

    ns_o, ns_n = {}, {}
    exec(src, ns_o)
    exec(res["optimized"]["code"], ns_n)

    for n in (-2, -1, 0, 1, 2, 4, 6, 9, 12, 16, 28, 37, 100):
        for fn_nm in ("u5_divisor_sum", "u6_divisor_count", "u7_proper_divisor_sum", "u8_sorted_divisors"):
            _assert_same_outcome(ns_o[fn_nm], ns_n[fn_nm], n)
    for n in (-3, -2, -1, 0, 1, 2, 5, 25):
        _assert_same_outcome(ns_o["u10_pell_dp"], ns_n["u10_pell_dp"], n)
        _assert_same_outcome(ns_o["u11_nonlinear_rolling_dp"], ns_n["u11_nonlinear_rolling_dp"], n)
    # Substring trap on u3_comp_membership (`banned = "abcd"`, `a = ["bc", "x"]`)
    _assert_same_outcome(ns_o["u3_comp_membership"], ns_n["u3_comp_membership"], ["bc", "x", "a"], "abcd")


if __name__ == "__main__":
    test_tests2_all_twelve_functions()
    print("PASS: test_tests2_all_twelve_functions (12/12 optimized + strict_equal edge cases)")
    test_unseen_generalization_suite()
    print("PASS: test_unseen_generalization_suite (unseen algorithms + strict_equal edge cases)")
    print("ALL TESTS2 & GENERALIZATION TESTS PASSED!")
