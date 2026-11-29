"""Train and evaluate the VeriFlow Neural Rewrite Cost & Beam-Search Model.

Architecture:
  44-dim standardized AST delta features
    -> Dense(44, 64) + GELU
    -> Dense(64, 32) + SkipProj(44, 32) + GELU
    -> Dual Head Dense(32, 2):
         head 0: log2(speedup) regression (Huber + Pairwise Ranking loss)
         head 1: P(speedup >= 1.12x) logit (BCEWithLogits loss)

Optimized from scratch with mini-batch AdamW + cosine learning-rate annealing.
Evaluated on a strictly function-disjoint held-out test split.
"""
import collections
import json
import math
import random
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "ml" / "data" / "rewrite_cost_dataset.jsonl"
WEIGHTS_PATH = ROOT / "ml" / "cost_model_weights.json"
REPORT_PATH = ROOT / "ml" / "eval_report.json"


def gelu(x: np.ndarray) -> np.ndarray:
    return 0.5 * x * (1.0 + np.tanh(0.7978845608028654 * (x + 0.044715 * (x ** 3))))


def gelu_grad(x: np.ndarray) -> np.ndarray:
    c = 0.7978845608028654
    inner = c * (x + 0.044715 * (x ** 3))
    th = np.tanh(inner)
    sech2 = 1.0 - th * th
    d_inner = c * (1.0 + 3.0 * 0.044715 * (x ** 2))
    return 0.5 * (1.0 + th) + 0.5 * x * sech2 * d_inner


def sigmoid(x: np.ndarray) -> np.ndarray:
    x_clip = np.clip(x, -30.0, 30.0)
    return 1.0 / (1.0 + np.exp(-x_clip))


def load_disjoint_splits(path: Path, seed: int = 42):
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    by_family_fns = collections.defaultdict(list)
    fn_rows = collections.defaultdict(list)
    for r in rows:
        key = (r["family"], r["fn"])
        if key not in fn_rows:
            by_family_fns[r["family"]].append(key)
        fn_rows[key].append(r)

    rng = random.Random(seed)
    train_r, val_r, test_r = [], [], []
    for fam in sorted(by_family_fns):
        keys = list(by_family_fns[fam])
        rng.shuffle(keys)
        n = len(keys)
        n_test = max(2, int(round(n * 0.15)))
        n_val = max(2, int(round(n * 0.15)))
        test_keys = set(keys[:n_test])
        val_keys = set(keys[n_test:n_test + n_val])
        for k in keys:
            target = test_r if k in test_keys else (val_r if k in val_keys else train_r)
            target.extend(fn_rows[k])

    def _to_arrays(split_rows):
        X = np.array([r["features"] for r in split_rows], dtype=np.float64)
        y_reg = np.array([r["log2_speedup"] for r in split_rows], dtype=np.float64)
        y_cls = np.array([r["beneficial"] for r in split_rows], dtype=np.float64)
        return X, y_reg, y_cls, split_rows

    return _to_arrays(train_r), _to_arrays(val_r), _to_arrays(test_r)


class NeuralCostMLP:
    def __init__(self, d_in=44, d_h1=64, d_h2=32, seed=2026):
        rng = np.random.default_rng(seed)
        self.params = {
            "W1": rng.normal(0.0, math.sqrt(2.0 / d_in), size=(d_in, d_h1)),
            "b1": np.zeros(d_h1, dtype=np.float64),
            "W2": rng.normal(0.0, math.sqrt(2.0 / d_h1), size=(d_h1, d_h2)),
            "b2": np.zeros(d_h2, dtype=np.float64),
            "Ws": rng.normal(0.0, math.sqrt(1.0 / d_in), size=(d_in, d_h2)),
            "W3": rng.normal(0.0, math.sqrt(1.0 / d_h2), size=(d_h2, 2)),
            "b3": np.zeros(2, dtype=np.float64),
        }
        self.m = {k: np.zeros_like(v) for k, v in self.params.items()}
        self.v = {k: np.zeros_like(v) for k, v in self.params.items()}
        self.step_t = 0

    def forward(self, Z: np.ndarray):
        p = self.params
        pre1 = Z @ p["W1"] + p["b1"]
        h1 = gelu(pre1)
        pre2 = h1 @ p["W2"] + p["b2"] + (Z @ p["Ws"])
        h2 = gelu(pre2)
        out = h2 @ p["W3"] + p["b3"]
        cache = (Z, pre1, h1, pre2, h2)
        return out, cache

    def loss_and_grads(self, Z: np.ndarray, y_reg: np.ndarray, y_cls: np.ndarray, huber_delta: float = 0.6):
        B = Z.shape[0]
        out, (Z_in, pre1, h1, pre2, h2) = self.forward(Z)
        pred_reg = out[:, 0]
        logit_cls = out[:, 1]

        # 1. Huber regression loss on log2(speedup)
        diff = pred_reg - y_reg
        abs_d = np.abs(diff)
        quad = np.minimum(abs_d, huber_delta)
        lin = abs_d - quad
        loss_huber = np.mean(0.5 * quad * quad + huber_delta * lin)
        d_pred_reg = np.where(abs_d <= huber_delta, diff, huber_delta * np.sign(diff)) / B

        # 2. Pairwise margin ranking loss on random in-batch pairs with |y_i - y_j| >= 0.35
        idx_a = np.arange(B)
        idx_b = np.roll(idx_a, shift=max(1, B // 3))
        gap = y_reg[idx_a] - y_reg[idx_b]
        valid_pairs = np.abs(gap) >= 0.35
        loss_rank = 0.0
        if np.any(valid_pairs):
            sign = np.sign(gap[valid_pairs])
            pred_gap = pred_reg[idx_a[valid_pairs]] - pred_reg[idx_b[valid_pairs]]
            margin = np.maximum(0.0, 0.25 - sign * pred_gap)
            loss_rank = float(np.mean(margin))
            active = margin > 0.0
            n_vp = max(1, int(np.sum(valid_pairs)))
            g_pair = np.zeros(B, dtype=np.float64)
            va = idx_a[valid_pairs][active]
            vb = idx_b[valid_pairs][active]
            s_act = sign[active]
            np.add.at(g_pair, va, -0.5 * s_act / n_vp)
            np.add.at(g_pair, vb, 0.5 * s_act / n_vp)
            d_pred_reg = d_pred_reg + g_pair

        # 3. Binary cross-entropy with logits for beneficial rewrite classification
        prob = sigmoid(logit_cls)
        loss_bce = float(np.mean(np.maximum(logit_cls, 0.0) - logit_cls * y_cls + np.log1p(np.exp(-np.abs(logit_cls)))))
        d_logit_cls = (prob - y_cls) * (0.6 / B)

        d_out = np.stack([d_pred_reg, d_logit_cls], axis=1)
        p = self.params
        grads = {}
        grads["W3"] = h2.T @ d_out
        grads["b3"] = np.sum(d_out, axis=0)

        d_h2 = d_out @ p["W3"].T
        d_pre2 = d_h2 * gelu_grad(pre2)
        grads["W2"] = h1.T @ d_pre2
        grads["b2"] = np.sum(d_pre2, axis=0)
        grads["Ws"] = Z_in.T @ d_pre2

        d_h1 = d_pre2 @ p["W2"].T
        d_pre1 = d_h1 * gelu_grad(pre1)
        grads["W1"] = Z_in.T @ d_pre1
        grads["b1"] = np.sum(d_pre1, axis=0)

        total_loss = float(loss_huber + 0.5 * loss_rank + 0.6 * loss_bce)
        return total_loss, grads

    def step_adamw(self, grads, lr: float, weight_decay: float = 1e-3, beta1=0.9, beta2=0.999, eps=1e-8):
        self.step_t += 1
        t = self.step_t
        for k, p in self.params.items():
            g = grads[k]
            self.m[k] = beta1 * self.m[k] + (1.0 - beta1) * g
            self.v[k] = beta2 * self.v[k] + (1.0 - beta2) * (g * g)
            m_hat = self.m[k] / (1.0 - beta1 ** t)
            v_hat = self.v[k] / (1.0 - beta2 ** t)
            if k.startswith("W"):
                p *= (1.0 - lr * weight_decay)
            p -= lr * m_hat / (np.sqrt(v_hat) + eps)


def _rankdata(a: np.ndarray) -> np.ndarray:
    order = np.argsort(a)
    ranks = np.empty_like(order, dtype=np.float64)
    ranks[order] = np.arange(len(a), dtype=np.float64)
    return ranks


def evaluate_split(model: NeuralCostMLP, X: np.ndarray, y_reg: np.ndarray, y_cls: np.ndarray, mean: np.ndarray, std: np.ndarray):
    Z = (X - mean) / std
    out, _ = model.forward(Z)
    pred_reg = out[:, 0]
    prob_cls = sigmoid(out[:, 1])
    beam_score = pred_reg + 0.6 * np.log(prob_cls + 1e-6)

    mae = float(np.mean(np.abs(pred_reg - y_reg)))
    rmse = float(np.sqrt(np.mean((pred_reg - y_reg) ** 2)))
    ss_res = float(np.sum((y_reg - pred_reg) ** 2))
    ss_tot = float(np.sum((y_reg - np.mean(y_reg)) ** 2))
    r2 = 1.0 - ss_res / max(ss_tot, 1e-9)

    # Spearman rank correlation
    rx, ry = _rankdata(pred_reg), _rankdata(y_reg)
    rx_c, ry_c = rx - rx.mean(), ry - ry.mean()
    spearman = float(np.sum(rx_c * ry_c) / max(math.sqrt(float(np.sum(rx_c ** 2) * np.sum(ry_c ** 2))), 1e-9))

    # Pairwise ranking accuracy for pairs differing by >= 0.35 log2 octaves (~1.27x speedup gap)
    n = len(y_reg)
    correct_pairs = 0
    total_pairs = 0
    rng = np.random.default_rng(123)
    for _ in range(min(8000, n * 25)):
        i, j = int(rng.integers(0, n)), int(rng.integers(0, n))
        if abs(y_reg[i] - y_reg[j]) < 0.35:
            continue
        total_pairs += 1
        if (beam_score[i] - beam_score[j]) * (y_reg[i] - y_reg[j]) > 0:
            correct_pairs += 1
    pairwise_acc = correct_pairs / max(total_pairs, 1)

    # Binary classification accuracy & AUROC
    cls_acc = float(np.mean((prob_cls >= 0.5) == (y_cls >= 0.5)))
    pos_scores = prob_cls[y_cls == 1]
    neg_scores = prob_cls[y_cls == 0]
    if len(pos_scores) > 0 and len(neg_scores) > 0:
        comp = pos_scores[:, None] > neg_scores[None, :]
        ties = pos_scores[:, None] == neg_scores[None, :]
        auroc = float(np.mean(comp + 0.5 * ties))
    else:
        auroc = 1.0

    return {
        "samples": int(n),
        "r2_log2_speedup": round(r2, 4),
        "mae_octaves": round(mae, 4),
        "rmse_octaves": round(rmse, 4),
        "spearman_rho": round(spearman, 4),
        "pairwise_ranking_accuracy": round(pairwise_acc, 4),
        "beneficial_accuracy": round(cls_acc, 4),
        "beneficial_auroc": round(auroc, 4),
    }


def train():
    (X_tr, y_tr, c_tr, _), (X_va, y_va, c_va, _), (X_te, y_te, c_te, te_rows) = load_disjoint_splits(DATA_PATH)

    mean = X_tr.mean(axis=0)
    std = np.where(X_tr.std(axis=0) > 1e-6, X_tr.std(axis=0), 1.0)
    Z_tr = (X_tr - mean) / std
    Z_va = (X_va - mean) / std

    model = NeuralCostMLP(d_in=X_tr.shape[1], d_h1=64, d_h2=32, seed=2026)
    epochs = 360
    batch_size = 64
    lr_max, lr_min = 3.5e-3, 1.0e-4
    rng = np.random.default_rng(2026)

    best_val_loss = float("inf")
    best_params = None

    for ep in range(1, epochs + 1):
        cos_t = 0.5 * (1.0 + math.cos(math.pi * (ep - 1) / epochs))
        lr = lr_min + (lr_max - lr_min) * cos_t
        perm = rng.permutation(len(Z_tr))
        for start in range(0, len(Z_tr), batch_size):
            idx = perm[start:start + batch_size]
            _, grads = model.loss_and_grads(Z_tr[idx], y_tr[idx], c_tr[idx])
            model.step_adamw(grads, lr=lr, weight_decay=1.5e-3)

        val_loss, _ = model.loss_and_grads(Z_va, y_va, c_va)
        if val_loss < best_val_loss:
            best_val_loss = val_loss
            best_params = {k: v.copy() for k, v in model.params.items()}

    model.params = best_params

    tr_metrics = evaluate_split(model, X_tr, y_tr, c_tr, mean, std)
    va_metrics = evaluate_split(model, X_va, y_va, c_va, mean, std)
    te_metrics = evaluate_split(model, X_te, y_te, c_te, mean, std)

    # Sample held-out predictions vs ground-truth ratios
    Z_te = (X_te - mean) / std
    out_te, _ = model.forward(Z_te)
    sample_preds = []
    for i in np.linspace(0, len(te_rows) - 1, num=min(12, len(te_rows)), dtype=int):
        r = te_rows[int(i)]
        pred_ratio = float(2.0 ** out_te[int(i), 0])
        prob_win = float(sigmoid(out_te[int(i), 1]))
        sample_preds.append({
            "family": r["family"],
            "rule": r["rule"],
            "measured_ratio": r["ratio"],
            "predicted_ratio": round(pred_ratio, 2),
            "win_prob": round(prob_win, 3),
        })

    weights_payload = {
        "architecture": "Residual-GELU-MLP (44 -> 64 -> 32 -> 2)",
        "feature_dim": int(X_tr.shape[1]),
        "mean": [round(float(x), 6) for x in mean],
        "std": [round(float(x), 6) for x in std],
        "params": {
            k: np.round(v, 5).tolist()
            for k, v in model.params.items()
        },
    }
    WEIGHTS_PATH.write_text(json.dumps(weights_payload))

    report = {
        "model": weights_payload["architecture"],
        "parameter_count": int(sum(v.size for v in model.params.values())),
        "split_protocol": "function-disjoint stratified by structural family (70% train / 15% val / 15% held-out test)",
        "train": tr_metrics,
        "validation": va_metrics,
        "held_out_test": te_metrics,
        "held_out_examples": sample_preds,
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    print(f"Saved weights ({WEIGHTS_PATH.stat().st_size / 1024:.1f} KB) -> {WEIGHTS_PATH}")


if __name__ == "__main__":
    train()
