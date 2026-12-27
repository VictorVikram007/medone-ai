"""Research experiments for the screening-classifier paper.

Run from `backend/`:

    python -m ai.ml.experiments              # all experiments
    python -m ai.ml.experiments e1 e5        # a subset

Reuses the training pipeline (`ai/ml/train.py`) and the tuned hyperparameters
recorded in `ai/ml/reports/<disease>.json` (no re-search), with the SAME
train/test split (seed 42, 80/20 stratified) the deployed models were evaluated
on. Writes `ai/ml/experiments/results.json` and figures to
`ai/ml/experiments/figures/`.

Experiments
-----------
E1  Model family: tuned logistic regression vs the selected (best) model,
    held-out ROC-AUC with paired-bootstrap 95% CI of the difference.
E2  Operating-point policy: 0.5 / Youden / max-F2 / recall>=0.90 / recall>=0.95,
    thresholds chosen on out-of-fold calibrated training predictions, scored
    once on the held-out split (bootstrap CIs).
E3  Calibration: uncalibrated vs calibrated held-out Brier and ECE, plus
    reliability diagrams.
E4  Label definition: same feature concepts, same pipeline, self-reported /
    clinic-referral labels (BRFSS 2015, ILPD) vs objective measured labels
    (NHANES HbA1c/FPG, NHANES FibroScan CAP).
E5  External validation: heart model trained on Cleveland, evaluated unchanged
    (same threshold) on Hungary, Switzerland and VA Long Beach.
E6  Leakage: effect of duplicated rows (the 1,025-row "heart.csv" pattern)
    on a naive random split, simulated on Cleveland.
"""
from __future__ import annotations

import csv
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
from sklearn.base import clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import VotingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    fbeta_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from . import train as T

OUT = T.HERE / "experiments"
FIG = OUT / "figures"
B = 2000  # bootstrap resamples
rng_global = np.random.default_rng(T.SEED)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def report(key: str) -> dict:
    return json.loads((T.REPORTS / f"{key}.json").read_text(encoding="utf-8"))


def tuned_pipelines(task: T.Task, X: np.ndarray, y: np.ndarray) -> dict:
    """Rebuild every tuned family from the hyperparameters in the report."""
    rep = report(task.key)
    n_pos, n_neg = int(y.sum()), int((y == 0).sum())
    spaces = T.search_spaces(task, len(y), n_pos, n_neg)
    pipes = {}
    for row in rep["leaderboard"]:
        name = row["model"]
        if name == "soft_voting":
            continue
        pipe = clone(spaces[name][0])
        pipe.set_params(**{f"clf__{k}": v for k, v in row["best_params"].items()})
        pipes[name] = pipe
    for row in rep["leaderboard"]:
        if row["model"] == "soft_voting":
            members = row["best_params"]["members"]
            pipes["soft_voting"] = VotingClassifier(
                [(m, clone(pipes[m])) for m in members], voting="soft", n_jobs=-1
            )
    return pipes, rep["model"]


def calibrated(est, n_train: int) -> CalibratedClassifierCV:
    method = "isotonic" if n_train >= 2_000 else "sigmoid"
    return CalibratedClassifierCV(estimator=clone(est), method=method, cv=5)


def load_task(key: str):
    task = T.TASKS_BY_KEY[key]
    X_raw, y_raw = task.loader()
    X, y, _ = T.dedupe(X_raw, y_raw) if task.dedupe_rows else (X_raw, y_raw, 0)
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, stratify=y, random_state=T.SEED)
    return task, X, y, X_tr, X_te, y_tr, y_te


def ece(y: np.ndarray, p: np.ndarray, bins: int = 10) -> float:
    """Expected calibration error, equal-width bins."""
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    total = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            total += m.mean() * abs(p[m].mean() - y[m].mean())
    return float(total)


def op_metrics(y: np.ndarray, p: np.ndarray, t: float) -> dict:
    pred = p >= t
    tp = int((pred & (y == 1)).sum()); fn = int((~pred & (y == 1)).sum())
    tn = int((~pred & (y == 0)).sum()); fp = int((pred & (y == 0)).sum())
    return {
        "recall": tp / (tp + fn) if tp + fn else 0.0,
        "specificity": tn / (tn + fp) if tn + fp else 0.0,
        "ppv": tp / (tp + fp) if tp + fp else 0.0,
        "npv": tn / (tn + fn) if tn + fn else 0.0,
        "referral_rate": float(pred.mean()),
        "fn": fn, "fp": fp, "tp": tp, "tn": tn,
    }


def boot_ci(y, p, fn, b=B, seed=T.SEED):
    """Percentile bootstrap 95% CI of fn(y, p); stratified to keep both classes."""
    r = np.random.default_rng(seed)
    pos, neg = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
    vals = []
    for _ in range(b):
        idx = np.concatenate([r.choice(pos, len(pos)), r.choice(neg, len(neg))])
        vals.append(fn(y[idx], p[idx]))
    lo, hi = np.percentile(vals, [2.5, 97.5])
    return [float(lo), float(hi)]


def paired_auc_diff(y, p_a, p_b, b=B, seed=T.SEED):
    r = np.random.default_rng(seed)
    pos, neg = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
    diffs = []
    for _ in range(b):
        idx = np.concatenate([r.choice(pos, len(pos)), r.choice(neg, len(neg))])
        diffs.append(roc_auc_score(y[idx], p_a[idx]) - roc_auc_score(y[idx], p_b[idx]))
    diffs = np.array(diffs)
    return {
        "diff": float(roc_auc_score(y, p_a) - roc_auc_score(y, p_b)),
        "ci": [float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))],
        "p_two_sided": float(min(1.0, 2 * min((diffs <= 0).mean(), (diffs >= 0).mean()))),
    }


def max_f2_threshold(y, p):
    best_t, best = 0.5, -1.0
    for t in np.unique(np.round(p, 4)):
        s = fbeta_score(y, (p >= t).astype(int), beta=2, zero_division=0)
        if s > best:
            best, best_t = s, float(t)
    return best_t


def r3(d):
    if isinstance(d, dict):
        return {k: r3(v) for k, v in d.items()}
    if isinstance(d, list):
        return [r3(v) for v in d]
    if isinstance(d, float):
        return round(d, 4)
    return d


# cache of fitted held-out probabilities shared by E1-E3
_cache: dict = {}


def holdout_probs(key: str):
    if key in _cache:
        return _cache[key]
    task, X, y, X_tr, X_te, y_tr, y_te = load_task(key)
    pipes, best = tuned_pipelines(task, X, y)
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=T.SEED)
    out = {"task": task, "y_tr": y_tr, "y_te": y_te, "best": best, "n": len(y),
           "pos_rate": float(y.mean()), "n_test": len(y_te)}
    for name in {best, "logistic_regression"}:
        cal = calibrated(pipes[name], len(y_tr))
        oof = cross_val_predict(clone(cal), X_tr, y_tr, cv=cv, method="predict_proba", n_jobs=1)[:, 1]
        cal.fit(X_tr, y_tr)
        raw = clone(pipes[name]).fit(X_tr, y_tr)
        out[name] = {
            "oof_cal": oof,
            "te_cal": cal.predict_proba(X_te)[:, 1],
            "te_raw": raw.predict_proba(X_te)[:, 1],
        }
    _cache[key] = out
    return out


KEYS = ["heart", "diabetes", "liver", "kidney", "lungs"]


# ---------------------------------------------------------------------------
# E1 — model family
# ---------------------------------------------------------------------------


def e1():
    res = {}
    for k in KEYS:
        h = holdout_probs(k)
        y = h["y_te"]; best = h["best"]
        pb, pl = h[best]["te_cal"], h["logistic_regression"]["te_cal"]
        auc = lambda yy, pp: roc_auc_score(yy, pp)
        res[k] = {
            "best_model": best,
            "n_test": h["n_test"],
            "best_auc": roc_auc_score(y, pb), "best_auc_ci": boot_ci(y, pb, auc),
            "lr_auc": roc_auc_score(y, pl), "lr_auc_ci": boot_ci(y, pl, auc),
            "best_pr_auc": average_precision_score(y, pb),
            "lr_pr_auc": average_precision_score(y, pl),
            "best_minus_lr": paired_auc_diff(y, pb, pl) if best != "logistic_regression" else None,
        }
        print(f"E1 {k:<9} {best:<22} AUC {res[k]['best_auc']:.3f}  LR {res[k]['lr_auc']:.3f}")
    return res


# ---------------------------------------------------------------------------
# E2 — operating-point policy
# ---------------------------------------------------------------------------


def e2():
    res = {}
    for k in KEYS:
        h = holdout_probs(k)
        best = h["best"]
        y_tr, y_te = h["y_tr"], h["y_te"]
        oof, te = h[best]["oof_cal"], h[best]["te_cal"]
        policies = {
            "default_0.5": 0.5,
            "youden": T.youden_threshold(y_tr, oof),
            "max_f2": max_f2_threshold(y_tr, oof),
            "recall>=0.90": T.screening_threshold(y_tr, oof, 0.90),
            "recall>=0.95": T.screening_threshold(y_tr, oof, 0.95),
        }
        res[k] = {}
        for name, t in policies.items():
            m = op_metrics(y_te, te, t)
            m["threshold"] = t
            m["recall_ci"] = boot_ci(y_te, te, lambda yy, pp: op_metrics(yy, pp, t)["recall"])
            m["specificity_ci"] = boot_ci(y_te, te, lambda yy, pp: op_metrics(yy, pp, t)["specificity"])
            res[k][name] = m
        print(f"E2 {k:<9} " + "  ".join(
            f"{n}: R{v['recall']:.2f}/S{v['specificity']:.2f}" for n, v in res[k].items()))
    return res


# ---------------------------------------------------------------------------
# E3 — calibration
# ---------------------------------------------------------------------------


def e3():
    res = {}
    for k in KEYS:
        h = holdout_probs(k)
        best = h["best"]; y = h["y_te"]
        raw, cal = h[best]["te_raw"], h[best]["te_cal"]
        res[k] = {
            "method": "isotonic" if len(h["y_tr"]) >= 2000 else "sigmoid",
            "brier_raw": brier_score_loss(y, raw), "brier_cal": brier_score_loss(y, cal),
            "ece_raw": ece(y, raw), "ece_cal": ece(y, cal),
            "auc_raw": roc_auc_score(y, raw), "auc_cal": roc_auc_score(y, cal),
        }
        print(f"E3 {k:<9} Brier {res[k]['brier_raw']:.3f}->{res[k]['brier_cal']:.3f}  "
              f"ECE {res[k]['ece_raw']:.3f}->{res[k]['ece_cal']:.3f}")
    return res


# ---------------------------------------------------------------------------
# E4 — label definition
# ---------------------------------------------------------------------------


def load_brfss():
    """BRFSS 2015 (UCI #891): self-reported 'ever told you have diabetes'."""
    cols, rows = T._rows(T.DATA / "diabetes_brfss2015.csv", header=True)
    i = {c: n for n, c in enumerate(cols)}
    order = ["Sex", "Age", "BMI", "HighBP", "HeartDiseaseorAttack", "Smoker",
             "HighChol", "PhysActivity", "GenHlth"]
    X = np.array([[float(r[i[c]]) for c in order] for r in rows])
    y = np.array([int(float(r[i["Diabetes_binary"]])) for r in rows])
    return X, y


def load_ilpd():
    """ILPD (UCI #225): 'liver patient' as referred to a clinic. Direct bilirubin
    dropped to match the NHANES contract (NHANES has no direct bilirubin)."""
    _, rows = T._rows(T.DATA / "uci_225" / "Indian Liver Patient Dataset (ILPD).csv", header=False)
    X, y = [], []
    for r in rows:
        if len(r) < 11:
            continue
        g = T._cat(r[1], T._GENDER)
        v = [T._num(r[0]), g] + [T._num(r[j]) for j in (2, 4, 5, 6, 7, 8, 9)]
        X.append(v)
        y.append(1 if r[10].strip() == "1" else 0)
    return np.array(X, dtype=float), np.array(y, dtype=int)


def _fixed_models(n_pos, n_neg):
    w = max(n_neg / max(n_pos, 1), 1.0)
    return {
        "logistic_regression": Pipeline([
            ("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler()),
            ("clf", LogisticRegression(max_iter=5000, class_weight="balanced", C=1.0)),
        ]),
        "xgboost": XGBClassifier(
            n_estimators=400, max_depth=4, learning_rate=0.05, subsample=0.8,
            colsample_bytree=0.8, reg_lambda=5.0, min_child_weight=5,
            scale_pos_weight=w, eval_metric="logloss", tree_method="hist",
            n_jobs=-1, random_state=T.SEED,
        ),
    }


def e4():
    sets = {
        "diabetes_brfss_selfreport": load_brfss(),
        "diabetes_nhanes_biochemical": T.load_diabetes(),
        "liver_ilpd_referral": load_ilpd(),
        "liver_nhanes_fibroscan": T.load_liver(),
    }
    res = {}
    for name, (X, y) in sets.items():
        if "ilpd" in name:
            X, y, _ = T.dedupe(X, y)
        X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, stratify=y, random_state=T.SEED)
        cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=T.SEED)
        res[name] = {"n": int(len(y)), "positive_rate": float(y.mean())}
        for mname, model in _fixed_models(int(y_tr.sum()), int((y_tr == 0).sum())).items():
            cal = calibrated(model, len(y_tr))
            oof = cross_val_predict(clone(cal), X_tr, y_tr, cv=cv, method="predict_proba", n_jobs=1)[:, 1]
            t = T.screening_threshold(y_tr, oof, 0.90)
            cal.fit(X_tr, y_tr)
            p = cal.predict_proba(X_te)[:, 1]
            m = op_metrics(y_te, p, t)
            res[name][mname] = {
                "auc": roc_auc_score(y_te, p),
                "auc_ci": boot_ci(y_te, p, roc_auc_score, b=500),
                "pr_auc": average_precision_score(y_te, p),
                "pr_auc_lift": average_precision_score(y_te, p) / float(y_te.mean()),
                **{kk: m[kk] for kk in ("recall", "specificity", "ppv", "referral_rate")},
            }
        print(f"E4 {name:<30} n={len(y):>6} pos={y.mean():.3f}  "
              f"XGB AUC {res[name]['xgboost']['auc']:.3f} spec@R90 {res[name]['xgboost']['specificity']:.3f}")
    return res


# ---------------------------------------------------------------------------
# E5 — external validation (heart)
# ---------------------------------------------------------------------------


def load_heart_site(fname: str):
    _, rows = T._rows(T.DATA / "uci_45" / fname, header=False)
    X, y = [], []
    for r in rows:
        if len(r) < 14:
            continue
        target = T._num(r[13])
        if math.isnan(target):
            continue
        v = [T._num(c) for c in r[:13]]
        v[2] -= 1.0
        v[10] -= 1.0
        v[12] = T._HEART_THAL.get(v[12], T.NAN)
        if v[4] == 0:          # Switzerland/VA code missing cholesterol as 0
            v[4] = T.NAN
        if v[3] == 0:          # resting BP 0 is missing, not physiology
            v[3] = T.NAN
        X.append(v)
        y.append(1 if target > 0 else 0)
    return np.array(X, dtype=float), np.array(y, dtype=int)


def e5():
    task = T.TASKS_BY_KEY["heart"]
    X, y = task.loader()
    X, y, _ = T.dedupe(X, y)
    pipes, best = tuned_pipelines(task, X, y)
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=T.SEED)
    res = {}
    for name in (best, "logistic_regression"):
        cal = calibrated(pipes[name], len(y))
        oof = cross_val_predict(clone(cal), X, y, cv=cv, method="predict_proba", n_jobs=1)[:, 1]
        t = T.screening_threshold(y, oof, 0.90)
        cal.fit(X, y)
        res[name] = {"threshold": t, "internal_oof_auc": roc_auc_score(y, oof)}
        for site, f in [("hungary", "processed.hungarian.data"),
                        ("switzerland", "processed.switzerland.data"),
                        ("va_long_beach", "processed.va.data")]:
            Xs, ys = load_heart_site(f)
            p = cal.predict_proba(Xs)[:, 1]
            m = op_metrics(ys, p, t)
            miss = {fn: float(np.isnan(Xs[:, i]).mean()) for i, fn in enumerate(task.features)
                    if np.isnan(Xs[:, i]).mean() > 0.2}
            res[name][site] = {
                "n": int(len(ys)), "positive_rate": float(ys.mean()),
                "auc": roc_auc_score(ys, p), "auc_ci": boot_ci(ys, p, roc_auc_score, b=1000),
                "brier": brier_score_loss(ys, p), "ece": ece(ys, p),
                "mean_predicted": float(p.mean()),
                **{kk: m[kk] for kk in ("recall", "specificity", "ppv", "npv")},
                "features_over_20pct_missing": miss,
            }
            print(f"E5 {name:<20} {site:<14} n={len(ys)} AUC {res[name][site]['auc']:.3f} "
                  f"R {m['recall']:.2f} S {m['specificity']:.2f}")
    return res


# ---------------------------------------------------------------------------
# E6 — duplicate-row leakage
# ---------------------------------------------------------------------------


def e6():
    """Recreate the 1,025-row 'heart.csv' failure: duplicate Cleveland ~3.4x,
    random-split it, and compare against the deduplicated honest split."""
    task = T.TASKS_BY_KEY["heart"]
    X, y = task.loader()
    r = np.random.default_rng(T.SEED)
    idx = r.choice(len(y), 1025, replace=True)
    idx[: len(y)] = np.arange(len(y))           # every patient appears >= once
    Xd, yd = X[idx], y[idx]
    res = {}
    model = Pipeline([("impute", SimpleImputer(strategy="median")),
                      ("clf", __import__("sklearn.ensemble", fromlist=["RandomForestClassifier"])
                       .RandomForestClassifier(n_estimators=500, random_state=T.SEED))])
    for label, (XX, yy) in {"duplicated_naive_split": (Xd, yd), "deduplicated_split": (X, y)}.items():
        aucs, accs = [], []
        for s in range(10):
            a, b_, c, d = train_test_split(XX, yy, test_size=0.2, stratify=yy, random_state=s)
            m = clone(model).fit(a, c)
            p = m.predict_proba(b_)[:, 1]
            aucs.append(roc_auc_score(d, p)); accs.append(((p >= 0.5) == d).mean())
        res[label] = {"auc_mean": float(np.mean(aucs)), "auc_sd": float(np.std(aucs)),
                      "accuracy_mean": float(np.mean(accs)), "accuracy_sd": float(np.std(accs))}
        print(f"E6 {label:<24} AUC {np.mean(aucs):.3f}±{np.std(aucs):.3f}  acc {np.mean(accs):.3f}")
    # share of test rows that also appear in train under the naive split
    a, b_, _, _ = train_test_split(Xd, yd, test_size=0.2, stratify=yd, random_state=0)
    tr = {tuple(np.nan_to_num(row, nan=-9)) for row in a}
    res["test_rows_seen_in_train"] = float(np.mean([tuple(np.nan_to_num(row, nan=-9)) in tr for row in b_]))
    return res


# ---------------------------------------------------------------------------
# figures
# ---------------------------------------------------------------------------


def figures(results):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    FIG.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 8, "font.family": "serif"})
    names = {"heart": "Heart", "diabetes": "Diabetes", "liver": "Liver",
             "kidney": "Kidney", "lungs": "Lung (survey)"}

    # Fig: reliability diagrams (raw vs calibrated), selected model
    fig, axes = plt.subplots(1, 5, figsize=(7.16, 1.7), sharey=True)
    for ax, k in zip(axes, KEYS):
        h = holdout_probs(k); y = h["y_te"]; best = h["best"]
        for key, style, lab in (("te_raw", "--", "raw"), ("te_cal", "-", "calibrated")):
            p = h[best][key]
            q = np.quantile(p, np.linspace(0, 1, 9))
            q = np.unique(q)
            idx = np.clip(np.digitize(p, q[1:-1]), 0, len(q) - 2)
            xs = [p[idx == b].mean() for b in range(len(q) - 1) if (idx == b).any()]
            ys = [y[idx == b].mean() for b in range(len(q) - 1) if (idx == b).any()]
            ax.plot(xs, ys, style, marker="o", ms=2.5, lw=1, label=lab)
        ax.plot([0, 1], [0, 1], ":", color="grey", lw=0.8)
        ax.set_title(names[k]); ax.set_xlim(0, 1); ax.set_ylim(0, 1)
        ax.set_xlabel("Predicted")
    axes[0].set_ylabel("Observed"); axes[0].legend(frameon=False, fontsize=6)
    fig.tight_layout(); fig.savefig(FIG / "fig_calibration.png", dpi=300); plt.close(fig)

    # Fig: threshold policy trade-off (recall vs specificity per policy)
    pol = ["default_0.5", "youden", "max_f2", "recall>=0.90", "recall>=0.95"]
    plab = ["0.5", "Youden", "max-F2", "R≥0.90", "R≥0.95"]
    fig, axes = plt.subplots(1, 5, figsize=(7.16, 1.8), sharey=True)
    for ax, k in zip(axes, KEYS):
        e = results["e2"][k]
        x = np.arange(len(pol))
        ax.bar(x - 0.18, [e[p]["recall"] for p in pol], 0.36, label="Recall")
        ax.bar(x + 0.18, [e[p]["specificity"] for p in pol], 0.36, label="Specificity")
        ax.axhline(0.9, ls=":", color="grey", lw=0.8)
        ax.set_xticks(x); ax.set_xticklabels(plab, rotation=60, fontsize=6)
        ax.set_title(names[k]); ax.set_ylim(0, 1.05)
    h_, l_ = axes[0].get_legend_handles_labels()
    fig.legend(h_, l_, loc="upper center", ncol=2, frameon=False, fontsize=7)
    fig.tight_layout(rect=(0, 0, 1, 0.9)); fig.savefig(FIG / "fig_thresholds.png", dpi=300); plt.close(fig)

    # Fig: ROC curves, selected vs LR
    fig, axes = plt.subplots(1, 5, figsize=(7.16, 1.7), sharey=True)
    for ax, k in zip(axes, KEYS):
        h = holdout_probs(k); y = h["y_te"]
        for name, lab in ((h["best"], "selected"), ("logistic_regression", "LR")):
            fpr, tpr, _ = roc_curve(y, h[name]["te_cal"])
            ax.plot(fpr, tpr, lw=1, label=f"{lab} {roc_auc_score(y, h[name]['te_cal']):.3f}")
        ax.plot([0, 1], [0, 1], ":", color="grey", lw=0.8)
        ax.set_title(names[k]); ax.set_xlabel("1 − Specificity")
        ax.legend(frameon=False, fontsize=5.5, loc="lower right")
    axes[0].set_ylabel("Sensitivity")
    fig.tight_layout(); fig.savefig(FIG / "fig_roc.png", dpi=300); plt.close(fig)


# ---------------------------------------------------------------------------


EXPERIMENTS = {"e1": e1, "e2": e2, "e3": e3, "e4": e4, "e5": e5, "e6": e6}


def main(argv):
    keys = argv or list(EXPERIMENTS)
    if keys == ["figures"]:
        figures(json.loads((OUT / "results.json").read_text()))
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "results.json"
    results = json.loads(path.read_text()) if path.exists() else {}
    for k in keys:
        t0 = time.time()
        results[k] = r3(EXPERIMENTS[k]())
        print(f"   ({k} {time.time() - t0:.0f}s)")
        path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    if {"e2"} <= set(results) and any(k in keys for k in ("e1", "e2", "e3", "figures")):
        figures(results)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
