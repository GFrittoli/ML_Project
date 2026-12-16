"""Scores, baselines and error bars shared by every model (CNN or simple).

Each model is run with a few seeds; for each seed we have a predicted class
and a predicted length per test ship. `summarise` gives, per score, the mean
over seeds, the spread between seeds (training noise) and a 95% bootstrap
interval over test ships (test-set noise). See docs/math.md section 25.
"""

from __future__ import annotations

import numpy as np


def scores_of(y, pred, true_len, pred_len) -> dict[str, float]:
    """Accuracy, balanced accuracy (mean per-class recall), median length error (m)."""
    per_class = [(pred[y == c] == c).mean() for c in np.unique(y)]
    return {"accuracy": float((pred == y).mean()),
            "balanced_accuracy": float(np.mean(per_class)),
            "length_mae_median": float(np.median(np.abs(pred_len - true_len)))}


def summarise(y, true_len, preds, lens, n_boot: int = 2000, seed: int = 0):
    """Per-seed scores and their summary (mean, seed sd, 95% bootstrap interval)."""
    per_seed = [scores_of(y, p, true_len, ln) for p, ln in zip(preds, lens)]
    names = list(per_seed[0])
    rng = np.random.default_rng(seed)
    boot = {k: [] for k in names}
    for _ in range(n_boot):
        i = rng.integers(0, len(y), len(y))
        s = [scores_of(y[i], p[i], true_len[i], ln[i]) for p, ln in zip(preds, lens)]
        for k in names:
            boot[k].append(np.mean([x[k] for x in s]))
    summary = {k: {"mean": float(np.mean([s[k] for s in per_seed])),
                   "seed_sd": float(np.std([s[k] for s in per_seed], ddof=1))
                   if len(per_seed) > 1 else 0.0,
                   "ci95": [float(np.percentile(boot[k], 2.5)),
                            float(np.percentile(boot[k], 97.5))]} for k in names}
    return per_seed, summary


def baselines(y_train, y_test, len_train, len_test, n_classes: int) -> dict[str, float]:
    """The simple rules that need no learning."""
    majority = int(np.bincount(y_train, minlength=n_classes).argmax())
    return {"always_majority_accuracy": float((y_test == majority).mean()),
            "chance_balanced_accuracy": 1.0 / n_classes,
            "always_median_length_mae": float(np.median(np.abs(np.median(len_train) - len_test))),
            "majority_class": majority}


def confusion(y, preds, n_classes: int) -> np.ndarray:
    """Confusion counts summed over seeds (rows = true, columns = predicted)."""
    conf = np.zeros((n_classes, n_classes), int)
    for p in preds:
        np.add.at(conf, (y, p), 1)
    return conf
