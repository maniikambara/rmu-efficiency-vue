"""Analisis SHAP (TreeSHAP bawaan XGBoost) pada tingkat faktor."""
from __future__ import annotations

import numpy as np
import xgboost as xgb
from scipy.stats import spearmanr


def contributions(model, X):
    """Kontribusi SHAP per kolom model, nilai dasar, dan prediksi margin (untuk uji aditivitas)."""
    booster = model.get_booster()
    dm = xgb.DMatrix(X)
    c = booster.predict(dm, pred_contribs=True)
    return c[:, :-1], c[:, -1], booster.predict(dm, output_margin=True)


def _factor_matrix(contrib, factors):
    return np.column_stack([contrib[:, f.col_idx].sum(axis=1) for f in factors])


def _direction(f, code, phi):
    if f.kind == "category":
        return None
    x = (code >= 0).astype(float) if f.kind == "tech" else code
    ok = np.isfinite(x) & np.isfinite(phi)
    if ok.sum() < 5 or np.ptp(x[ok]) == 0 or np.ptp(phi[ok]) < 1e-12:
        return None
    rho = spearmanr(x[ok], phi[ok])[0]
    return float(rho) if np.isfinite(rho) else None


def explain(model, fs, fold_models, groups_meta) -> dict:
    contrib, base, margin = contributions(model, fs.X)
    err = float(np.max(np.abs(contrib.sum(axis=1) + base - margin)))
    phi = _factor_matrix(contrib, fs.factors)
    imp = np.abs(phi).mean(axis=0)
    fold_imp = []
    for m in fold_models:
        c, _, _ = contributions(m, fs.X)
        fold_imp.append(np.abs(_factor_matrix(c, fs.factors)).mean(axis=0))
    fold_imp = np.array(fold_imp)
    std = fold_imp.std(axis=0)
    stab = []
    for a in range(len(fold_imp)):
        for b in range(a + 1, len(fold_imp)):
            if np.ptp(fold_imp[a]) > 0 and np.ptp(fold_imp[b]) > 0:
                stab.append(spearmanr(fold_imp[a], fold_imp[b])[0])
    total = float(imp.sum()) or 1.0
    rows = []
    for j, f in enumerate(fs.factors):
        rows.append({**f.meta(), "importance": float(imp[j]), "share": float(imp[j] / total), "std": float(std[j]),
                     "direction": _direction(f, fs.display[:, j], phi[:, j])})
    order = np.argsort(-imp)
    rank_of = {fs.factors[j].key: int(r + 1) for r, j in enumerate(order)}
    grp = []
    for key, label, color in groups_meta:
        v = float(sum(imp[j] for j, f in enumerate(fs.factors) if f.group == key))
        grp.append({"key": key, "label": label, "color": color, "importance": v, "share": v / total,
                    "n_factors": int(sum(f.group == key for f in fs.factors))})
    return {"phi": phi, "base": float(np.mean(base)), "importance": imp, "rank_of": rank_of, "order": order,
            "factors": rows, "groups": grp, "additivity_error": err,
            "rank_stability": float(np.mean(stab)) if stab else None}
