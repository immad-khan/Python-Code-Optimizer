"""Export trained weights from `ml/cost_model_weights.json` into a compact,
zero-dependency base64 IEEE-754 float32 module block for `src/engine/engine_04_optimize.py`."""
import base64
import json
import struct
import textwrap
import zlib
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
WEIGHTS_PATH = ROOT / "ml" / "cost_model_weights.json"
REPORT_PATH = ROOT / "ml" / "eval_report.json"

TENSOR_LAYOUT = [
    ("mean", (44,)),
    ("std", (44,)),
    ("W1", (44, 64)),
    ("b1", (64,)),
    ("W2", (64, 32)),
    ("b2", (32,)),
    ("Ws", (44, 32)),
    ("W3", (32, 2)),
    ("b3", (2,)),
]


def build_embedded_block() -> str:
    w = json.loads(WEIGHTS_PATH.read_text())
    rep = json.loads(REPORT_PATH.read_text())
    flat = []
    for k, shape in TENSOR_LAYOUT:
        src = w["mean"] if k == "mean" else (w["std"] if k == "std" else w["params"][k])
        arr = np.array(src, dtype=np.float32)
        assert arr.shape == shape, (k, arr.shape, shape)
        # Transpose 2D weight matrices to (out_dim, in_dim) so pure-Python inner dot product iterates contiguously!
        if len(shape) == 2:
            arr = arr.T
        flat.extend(arr.reshape(-1).tolist())

    raw = struct.pack(f"<{len(flat)}f", *flat)
    b64 = base64.b64encode(zlib.compress(raw, level=9)).decode("ascii")
    wrapped = "\n".join(f'    "{line}"' for line in textwrap.wrap(b64, width=96))
    te = rep["held_out_test"]

    return f'''# --------------------------------------------------------------------------
# Trained Neural Rewrite Cost & Beam-Search Model (44 -> 64 -> 32 -> 2)
# Trained on {rep["train"]["samples"] + rep["validation"]["samples"] + te["samples"]} live-benchmarked CPython AST pairs (0 LLMs)
# Held-out test R² = {te["r2_log2_speedup"]}, Spearman rho = {te["spearman_rho"]}, Ranking acc = {te["pairwise_ranking_accuracy"]}
# --------------------------------------------------------------------------
import base64 as _b64
import struct as _struct
import zlib as _zlib

_NEURAL_META = {{
    "architecture": {w["architecture"]!r},
    "parameters": {rep["parameter_count"]},
    "feature_dim": {w["feature_dim"]},
    "held_out_r2": {te["r2_log2_speedup"]},
    "held_out_spearman": {te["spearman_rho"]},
    "held_out_ranking_acc": {te["pairwise_ranking_accuracy"]},
    "held_out_auroc": {te["beneficial_auroc"]},
}}

_NEURAL_WEIGHTS_B64 = (
{wrapped}
)

_C_KERNELS_NN = frozenset({{
    "sum", "max", "min", "any", "all", "sorted", "set", "frozenset",
    "Counter", "deque", "lru_cache", "bisect_left", "bisect_right",
}})
_C_METHODS_NN = frozenset({{
    "count", "find", "rfind", "index", "lstrip", "rstrip", "strip", "replace", "join",
}})
_RULE_FAMILIES_NN = (
    frozenset({{"algo"}}),
    frozenset({{"pairs", "count_diff"}}),
    frozenset({{"prefix_sum", "sliding_window", "sliding_window_loop", "sliding_extrema"}}),
    frozenset({{"sort"}}),
    frozenset({{"memo"}}),
    frozenset({{"closed_form", "prime"}}),
    frozenset({{"membership", "shadow_set", "nested_eq", "counter"}}),
    frozenset({{"deque", "reverse_build"}}),
    frozenset({{"hoist"}}),
    frozenset({{"inline_helper"}}),
    frozenset({{"loop_fusion"}}),
    frozenset({{"bracket_balance", "char_check", "strjoin", "direct_join", "palindrome_general"}}),
    frozenset({{"linear_scan", "manual_seq_eq"}}),
    frozenset({{"idioms"}}),
    frozenset({{"canon_reverse", "canon_revrange", "canon_diagonal"}}),
    frozenset({{"dead_branch", "dead_code", "dead_len", "cleanup"}}),
)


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
        vals = _struct.unpack("<{len(flat)}f", raw)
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
        return {{
            "log2_speedup": log2_sp,
            "pred_ratio": pred_ratio,
            "win_prob": win_prob,
            "beam_score": beam_score,
        }}

    def score_trees(self, before_tree, after_tree, fn_name, rule_id, before_an=None, after_an=None):
        feats = extract_rewrite_features(before_tree, after_tree, fn_name, rule_id, before_an, after_an)
        return self.predict_features(feats)


COST_MODEL = _NeuralCostEvaluator(_NEURAL_WEIGHTS_B64)
_LAST_NEURAL = {{}}
'''


if __name__ == "__main__":
    block = build_embedded_block()
    out_file = ROOT / "ml" / "_generated_engine_block.py"
    out_file.write_text(block)
    print(f"Generated embedded pure-Python cost model block ({len(block)} chars) -> {out_file}")
