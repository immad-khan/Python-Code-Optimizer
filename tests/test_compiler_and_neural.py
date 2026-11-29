"""End-to-end tests for deterministic compiler passes (`inline_helper`, `loop_fusion`,
`sliding_extrema`, module-constant `dead_branch`), the trained Neural Cost Model + Beam Search,
and zero-LLM / zero-preset-example invariants."""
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

    live_src = """def keep_both(a):
    pos = [x for x in a if x > 0]
    out = [y * 2 for y in pos]
    return len(pos) + len(out)
"""
    t_live = engine.set_parents(ast.parse(live_src))
    assert engine.t_loop_fusion(t_live) == []


def test_sliding_extrema_max_and_min():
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


def test_neural_cost_model_ranking_and_calibration():
    # 1. High-impact O(n^2) -> O(n) hash-map rewrite materialized by the real `pairs` pass
    twosum_src = """def two_sum(nums, target):
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            if nums[i] + nums[j] == target:
                return [i, j]
    return None
"""
    before_twosum = engine.set_parents(ast.parse(twosum_src))
    cand_tree = engine.set_parents(ast.parse(twosum_src))
    cand_an = engine.StaticAnalyzer(cand_tree)
    kind, fn_name, payload, _ = engine._run_finder("pairs", cand_tree, cand_an)[0]
    engine.apply_change(cand_tree, kind, payload, cand_an)
    after_twosum = engine.set_parents(ast.parse(engine.dump_src(cand_tree)))

    pred_good = engine.COST_MODEL.score_trees(before_twosum, after_twosum, fn_name, "pairs")
    assert pred_good["pred_ratio"] > 20.0, pred_good
    assert pred_good["win_prob"] > 0.99, pred_good

    # 2. Regressive transformation on an already-tight O(n) loop
    before_tight = engine.set_parents(ast.parse("""def sum_mod(nums):
    total = 0
    for x in nums:
        total = (total + x) % 1000000007
    return total
"""))
    after_bloat = engine.set_parents(ast.parse("""def sum_mod(nums):
    total = 0
    for i in range(len(nums)):
        _tmp = list(nums[i:i + 1])
        total = (total + _tmp[0]) % 1000000007
    return total
"""))
    pred_bad = engine.COST_MODEL.score_trees(before_tight, after_bloat, "sum_mod", "idioms")
    assert pred_bad["pred_ratio"] < 1.05, pred_bad
    assert pred_bad["win_prob"] < 0.2, pred_bad
    assert pred_good["beam_score"] > pred_bad["beam_score"] + 3.0


def test_neural_beam_search_telemetry_and_competing_passes():
    # Function where BOTH `sliding_extrema` and `idioms` (For-append -> ListComp) match on the SAME function!
    # Without neural ranking, `idioms` turns `for i ... out.append(max(nums[i:i+k]))` into `[max(nums[i:i+k]) ...]`,
    # whereas neural beam search prioritizes `sliding_extrema` (O(nk) -> O(n) monotonic deque, ~6x faster) AND
    # explores competing branches cleanly!
    src = """def sliding_max_competing(nums, k):
    out = []
    for i in range(len(nums) - k + 1):
        out.append(max(nums[i:i + k]))
    return out
"""
    res = json.loads(engine.run_pipeline(src))
    assert res["ok"] and res["changed"]
    nn = res.get("neural_model")
    assert nn is not None, res.keys()
    assert nn["parameters"] == 6434, nn
    assert nn["beam_width"] == 2, nn
    assert nn["candidates_scored"] >= 2, nn
    assert nn["held_out_r2"] > 0.95, nn

    applied = [c for c in res["changes"] if c["status"] == "applied"]
    assert any(c["rule"] == "sliding_extrema" for c in applied), applied
    for c in applied:
        assert c.get("neural") is not None, c
        assert c["neural"]["pred_ratio"] > 0, c["neural"]


def test_zero_llm_and_zero_preset_examples_in_codebase():
    banned_llm_tokens = (
        "openrouter",
        "api.openai.com",
        "api.groq.com",
        "localhost:11434",
        "/chat/completions",
        "AIConfig",
        "AISynthesisSummary",
        "callOpenAICompat",
        "run_cegis_pipeline",
        "ai_cegis",
    )
    for folder in ("src", "ml"):
        for p in (ROOT / folder).rglob("*"):
            if p.is_file() and p.suffix in (".py", ".ts", ".tsx"):
                txt = p.read_text()
                for tok in banned_llm_tokens:
                    assert tok not in txt, f"Found banned LLM token {tok!r} in {p}"

    app_tsx = (ROOT / "src" / "App.tsx").read_text()
    assert "Load example" not in app_tsx
    assert "EXAMPLES" not in app_tsx


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS: {name}")
    print("ALL COMPILER & NEURAL BEAM-SEARCH TESTS PASSED!")
