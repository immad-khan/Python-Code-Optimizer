"""End-to-end tests for deterministic compiler passes (`inline_helper`, `loop_fusion`,
`sliding_extrema`, module-constant `dead_branch`) and the Neuro-Symbolic CEGIS Referee."""
import ast
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "engine"))
import engine  # noqa: E402


def test_inline_helper_unlocks_two_sum():
    src = """def is_pair(x, y, target):
    return x + y == target

def two_sum(nums, target):
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            if is_pair(nums[i], nums[j], target):
                return [i, j]
    return None
"""
    res = json.loads(engine.run_pipeline(src))
    assert res["ok"] and res["changed"]
    applied_rules = [c["rule"] for c in res["changes"] if c["status"] == "applied"]
    assert "inline_helper" in applied_rules, applied_rules
    assert "pairs" in applied_rules, applied_rules
    row = next(r for r in res["report"] if r["function"] == "two_sum")
    assert row["static_before"] == "O(n²)"
    assert "O(n)" in row["static_after"], row
    assert row["ratio"] and row["ratio"] > 3.0, row
    assert res["gate"]["converged"] is True


def test_inline_helper_skips_impure_or_mutated():
    src = """LOG = []

def noisy_eq(x, y):
    LOG.append(x)
    return x == y

def scan(nums):
    c = 0
    for x in nums:
        if noisy_eq(x, 0):
            c += 1
    return c
"""
    tree = engine.set_parents(ast.parse(src))
    assert engine.t_inline_helper(tree) == []


def test_module_constant_dead_branch_unlocks_sum():
    src = """DEBUG = False
MODE = "prod"

def sum_clean(a):
    s = 0
    for x in a:
        if DEBUG or MODE == "trace":
            s += 999
        s += x
    return s
"""
    res = json.loads(engine.run_pipeline(src))
    assert res["ok"] and res["changed"]
    applied_rules = [c["rule"] for c in res["changes"] if c["status"] == "applied"]
    assert "dead_branch" in applied_rules, applied_rules
    assert "idioms" in applied_rules, applied_rules
    assert "return sum(a)" in res["optimized"]["code"], res["optimized"]["code"]

    # Mutated global must NEVER be folded as a constant
    mutated_src = """FLAG = False

def toggle():
    global FLAG
    FLAG = True

def total(a):
    s = 0
    for x in a:
        if FLAG:
            s += 100
        s += x
    return s
"""
    t_mut = engine.set_parents(ast.parse(mutated_src))
    assert "FLAG" not in engine._immutable_module_consts(t_mut)


def test_loop_fusion_and_multi_pass_chaining():
    # Two sequential append loops lift via `idioms` to ListComps, then fuse via `loop_fusion` into 1 pass!
    src = """def filter_and_scale(a):
    pos = []
    for x in a:
        if x > 0:
            pos.append(x)
    out = []
    for y in pos:
        out.append(y * 3 + 1)
    return out
"""
    res = json.loads(engine.run_pipeline(src))
    assert res["ok"] and res["changed"]
    applied_rules = [c["rule"] for c in res["changes"] if c["status"] == "applied"]
    assert "loop_fusion" in applied_rules, applied_rules
    opt_code = res["optimized"]["code"]
    assert "[x * 3 + 1 for x in a if x > 0]" in opt_code, opt_code

    # Must NOT fuse if intermediate list `pos` is still used afterwards!
    live_src = """def keep_both(a):
    pos = [x for x in a if x > 0]
    out = [y * 2 for y in pos]
    return len(pos) + len(out)
"""
    t_live = engine.set_parents(ast.parse(live_src))
    assert engine.t_loop_fusion(t_live) == []


def test_sliding_extrema_max_and_min():
    # Shape S1: slice max(nums[i:i+k])
    s1 = """def max_sliding_window(nums, k):
    out = []
    for i in range(len(nums) - k + 1):
        out.append(max(nums[i:i + k]))
    return out
"""
    r1 = json.loads(engine.run_pipeline(s1))
    assert r1["ok"] and r1["changed"]
    assert any(c["rule"] == "sliding_extrema" and c["status"] == "applied" for c in r1["changes"])
    assert "O(n) when" in r1["report"][0]["static_after"], r1["report"][0]

    # Shape S2: explicit nested inner loop min
    s2 = """def min_sliding_window(nums, k):
    out = []
    for i in range(len(nums) - k + 1):
        m = nums[i]
        for j in range(i + 1, i + k):
            if nums[j] < m:
                m = nums[j]
        out.append(m)
    return out
"""
    r2 = json.loads(engine.run_pipeline(s2))
    assert r2["ok"] and r2["changed"]
    assert any(c["rule"] == "sliding_extrema" and c["status"] == "applied" for c in r2["changes"])

    # Direct semantic + type parity check across tricky edge cases
    ns_orig, ns_opt = {}, {}
    exec(s1, ns_orig)
    exec(r1["optimized"]["code"], ns_opt)
    for arr, k in [
        ([1, 3, -1, -3, 5, 3, 6, 7], 3),
        ([4, 2, 12, 3], 1),
        ([4, 2], 5),
        ([], 3),
        ([5, 5, 5, 5], 2),
        ([0.0, 0, -0.0], 2),
        ([float("nan"), 1.0, 2.0], 2),
    ]:
        expected = ns_orig["max_sliding_window"](arr, k)
        actual = ns_opt["max_sliding_window"](arr, k)
        if any(isinstance(v, float) and math.isnan(v) for v in expected):
            assert len(expected) == len(actual)
        else:
            assert engine.strict_equal(expected, actual), (arr, k, expected, actual)


def test_ai_ast_security_sandbox():
    orig = engine.set_parents(ast.parse("def solve(nums, k):\n    return 0\n"))

    # 1. Dangerous imports blocked
    ok, _, msg = engine.validate_ai_candidate_ast(orig, "solve", "import subprocess\ndef solve(nums, k):\n    return 0\n")
    assert not ok and "subprocess" in msg, msg

    # 2. Dangerous builtins (`eval`, `open`, `__import__`) blocked
    ok, _, msg = engine.validate_ai_candidate_ast(orig, "solve", "def solve(nums, k):\n    return eval('1')\n")
    assert not ok and "eval" in msg, msg

    # 3. Dunder attribute traversal blocked
    ok, _, msg = engine.validate_ai_candidate_ast(orig, "solve", "def solve(nums, k):\n    return nums.__class__\n")
    assert not ok and "__class__" in msg, msg

    # 4. Parameter rename / signature mismatch blocked
    ok, _, msg = engine.validate_ai_candidate_ast(orig, "solve", "def solve(arr, k):\n    return 0\n")
    assert not ok and "signature mismatch" in msg, msg

    # 5. In-place parameter mutation blocked when original was pure
    ok, _, msg = engine.validate_ai_candidate_ast(orig, "solve", "def solve(nums, k):\n    nums.sort()\n    return 0\n")
    assert not ok and "purity" in msg, msg

    # 6. Safe stdlib import (`collections`, `bisect`) + helper auto-nesting allowed!
    ok, spliced, _ = engine.validate_ai_candidate_ast(
        orig,
        "solve",
        "from collections import deque\ndef _helper(v):\n    return v + 1\ndef solve(nums, k):\n    return _helper(len(deque(nums)))\n",
    )
    assert ok and "from collections import deque" in spliced, spliced


def test_cegis_counterexample_repair_and_slowdown_rejection():
    # O(n^2) longest subarray with sum == 0 (not in deterministic template library -> ideal CEGIS target!)
    src = """def longest_zero_sum_subarray(nums):
    best = 0
    for i in range(len(nums)):
        cur = 0
        for j in range(i, len(nums)):
            cur += nums[j]
            if cur == 0 and j - i + 1 > best:
                best = j - i + 1
    return best
"""
    # Part A: Round 1 has an off-by-one bug (forgets `first_seen = {0: -1}`); Round 2 repairs from counterexample!
    prompts_seen = []

    def repair_llm(messages):
        prompts_seen.append(messages)
        if len(prompts_seen) == 1:
            return """```python
def longest_zero_sum_subarray(nums):
    first = {}
    cur = 0
    best = 0
    for i, x in enumerate(nums):
        cur += x
        if cur in first:
            if i - first[cur] > best:
                best = i - first[cur]
        else:
            first[cur] = i
    return best
```"""
        last_prompt = messages[-1]["content"]
        assert "REFEREE VERDICT (Round 1): REJECTED" in last_prompt
        assert "Failing input args:" in last_prompt
        return """```python
def longest_zero_sum_subarray(nums):
    if not all(type(v) is int for v in nums):
        best = 0
        for i in range(len(nums)):
            cur = 0
            for j in range(i, len(nums)):
                cur += nums[j]
                if cur == 0 and j - i + 1 > best:
                    best = j - i + 1
        return best
    first = {0: -1}
    cur = 0
    best = 0
    for i, x in enumerate(nums):
        cur += x
        j = first.get(cur)
        if j is not None:
            if i - j > best:
                best = i - j
        else:
            first[cur] = i
    return best
```"""

    r_ok = json.loads(engine.run_cegis_pipeline(src, llm_fn=repair_llm, max_rounds=2, model_label="test-cegis"))
    assert r_ok["ok"] and r_ok["changed"], r_ok
    assert r_ok["ai_synthesis"]["accepted_count"] == 1, r_ok["ai_synthesis"]
    assert r_ok["ai_synthesis"]["repaired_via_cegis"] == 1, r_ok["ai_synthesis"]
    assert r_ok["report"][0]["ratio"] > 5.0, r_ok["report"][0]

    # Part B: Semantically identical but SLOWER AI candidate must be REJECTED by the benchmark referee!
    tight_src = """def sum_mod(nums):
    total = 0
    for x in nums:
        total = (total + x) % 1000000007
    return total
"""

    def slow_llm(_messages):
        return """```python
def sum_mod(nums):
    total = 0
    for i in range(len(nums)):
        total = (total + int(nums[i]) + 0) % 1000000007
    return total
```"""

    r_slow = json.loads(engine.run_cegis_pipeline(tight_src, llm_fn=slow_llm, mode="always", max_rounds=1, model_label="slow-ai"))
    assert r_slow["ok"]
    assert r_slow["changed"] is False and r_slow["identical"] is True
    assert r_slow["ai_synthesis"]["accepted_count"] == 0
    assert r_slow["ai_synthesis"]["rejected_count"] >= 1


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS: {name}")
    print("ALL COMPILER & CEGIS TESTS PASSED!")
