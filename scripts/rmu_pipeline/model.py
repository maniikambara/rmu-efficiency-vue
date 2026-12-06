"""Pemodelan XGBoost: pencarian hiperparameter, validasi silang bersarang, pembanding, dan uji permutasi."""
from __future__ import annotations

import numpy as np
from scipy.stats import spearmanr
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import RidgeCV
from sklearn.model_selection import ParameterSampler
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

PARAM_SPACE = {
    "n_estimators": [100, 200, 300, 500],
    "learning_rate": [0.02, 0.05, 0.1],
    "max_depth": [1, 2, 3, 4],
    "min_child_weight": [1, 3, 5, 8],
    "subsample": [0.6, 0.8, 1.0],
    "colsample_bytree": [0.5, 0.7, 1.0],
    "reg_lambda": [1.0, 5.0, 10.0, 20.0],
    "reg_alpha": [0.0, 0.1, 1.0],
    "gamma": [0.0, 0.01, 0.05],
}
DEFAULT_PARAMS = {"n_estimators": 200, "learning_rate": 0.05, "max_depth": 3, "min_child_weight": 3, "subsample": 0.8,
                  "colsample_bytree": 0.7, "reg_lambda": 5.0, "reg_alpha": 0.0, "gamma": 0.0}
MODEL_LABELS = {"xgboost": "XGBoost", "rata_rata": "Rata-rata (tanpa model)", "ridge": "Regresi Ridge", "random_forest": "Random Forest"}


def make_xgb(params: dict, seed: int, n_jobs: int = 1) -> XGBRegressor:
    return XGBRegressor(objective="reg:squarederror", tree_method="hist", n_jobs=n_jobs, random_state=seed, verbosity=0, **params)


def make_folds(n: int, k: int, groups, seed: int) -> list:
    """Lipatan acak yang deterministik; RMU dengan ID sama selalu berada pada lipatan yang sama."""
    rng = np.random.default_rng(seed)
    k = max(2, min(k, n))
    if groups is None or len(set(groups)) == n:
        perm = rng.permutation(n)
        return [(np.setdiff1d(perm, c), np.sort(c)) for c in np.array_split(perm, k)]
    ug = np.array(sorted(set(groups)))
    rng.shuffle(ug)
    fold_of = {g: i % k for i, g in enumerate(ug)}
    f = np.array([fold_of[g] for g in groups])
    return [(np.where(f != i)[0], np.where(f == i)[0]) for i in range(k) if (f == i).any()]


def metrics(y, p) -> dict:
    res = y - p
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r2 = 1.0 - float(np.sum(res ** 2)) / ss_tot if ss_tot > 0 else float("nan")
    rho = spearmanr(y, p)[0] if np.ptp(p) > 1e-12 and np.ptp(y) > 0 else float("nan")
    return {"r2": r2, "rmse": float(np.sqrt(np.mean(res ** 2))), "mae": float(np.mean(np.abs(res))), "spearman": float(rho)}


def _clean(params: dict) -> dict:
    return {k: (int(v) if isinstance(v, (int, np.integer)) else float(v)) for k, v in params.items()}


def search_params(X, y, groups, cfg, seed: int, k: int):
    cands = [dict(p) for p in ParameterSampler(PARAM_SPACE, n_iter=cfg.search_iter, random_state=seed)] + [dict(DEFAULT_PARAMS)]
    folds = make_folds(len(y), k, groups, seed)
    best, best_rmse = None, np.inf
    for pr in cands:
        mse = []
        for tr, te in folds:
            m = make_xgb(pr, seed, cfg.n_jobs).fit(X[tr], y[tr])
            mse.append(np.mean((y[te] - m.predict(X[te])) ** 2))
        rm = float(np.sqrt(np.mean(mse)))
        if rm < best_rmse:
            best, best_rmse = pr, rm
    return _clean(best), best_rmse


def nested_cv(X, y, groups, cfg) -> dict:
    """Validasi silang bersarang: pencarian hiperparameter di dalam tiap lipatan latih, evaluasi di lipatan uji."""
    n = len(y)
    outer = make_folds(n, cfg.cv_outer, groups, cfg.seed)
    names = list(MODEL_LABELS)
    oof = {k: np.full(n, np.nan) for k in names}
    folds, fold_models = [], []
    for f, (tr, te) in enumerate(outer):
        g_tr = groups[tr] if groups is not None else None
        params, _ = search_params(X[tr], y[tr], g_tr, cfg, cfg.seed + f, cfg.cv_inner)
        m = make_xgb(params, cfg.seed + f, cfg.n_jobs).fit(X[tr], y[tr])
        oof["xgboost"][te] = np.clip(m.predict(X[te]), 0, 1)
        oof["rata_rata"][te] = y[tr].mean()
        ridge = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), RidgeCV(alphas=np.logspace(-2, 3, 12))).fit(X[tr], y[tr])
        oof["ridge"][te] = np.clip(ridge.predict(X[te]), 0, 1)
        rf = make_pipeline(SimpleImputer(strategy="median"),
                           RandomForestRegressor(n_estimators=300, min_samples_leaf=2, max_features=0.5,
                                                 random_state=cfg.seed + f, n_jobs=cfg.n_jobs)).fit(X[tr], y[tr])
        oof["random_forest"][te] = np.clip(rf.predict(X[te]), 0, 1)
        fold_models.append(m)
        folds.append({"fold": f + 1, "n_train": int(len(tr)), "n_test": int(len(te)), "params": params,
                      "metrics": {k: metrics(y[te], oof[k][te]) for k in names}})
    table = []
    for k in names:
        row = {"key": k, "label": MODEL_LABELS[k], **metrics(y, oof[k])}
        for mt in ("r2", "rmse"):
            vals = np.array([fd["metrics"][k][mt] for fd in folds], dtype=float)
            row[f"{mt}_fold_mean"], row[f"{mt}_fold_std"] = float(np.nanmean(vals)), float(np.nanstd(vals))
        table.append(row)
    return {"oof": oof, "table": table, "folds": folds, "fold_models": fold_models}


def permutation_test(X, y, groups, cfg) -> dict:
    """Uji permutasi: apakah R2 validasi silang lebih tinggi daripada yang diperoleh dari target yang diacak."""
    n = len(y)
    folds = make_folds(n, cfg.cv_outer, groups, cfg.seed + 777)

    def cv_r2(yv, seed):
        p = np.empty(n)
        for f, (tr, te) in enumerate(folds):
            p[te] = np.clip(make_xgb(DEFAULT_PARAMS, seed + f, cfg.n_jobs).fit(X[tr], yv[tr]).predict(X[te]), 0, 1)
        return metrics(yv, p)["r2"]

    observed = cv_r2(y, cfg.seed)
    rng = np.random.default_rng(cfg.seed + 99)
    null = [cv_r2(rng.permutation(y), cfg.seed + 1000 + b) for b in range(cfg.permutations)]
    p_value = (1 + sum(v >= observed for v in null)) / (len(null) + 1) if null else float("nan")
    return {"observed": float(observed), "null": [float(v) for v in null], "p_value": float(p_value), "n_perm": len(null)}


def fit_final(X, y, groups, cfg):
    params, cv_rmse = search_params(X, y, groups, cfg, cfg.seed + 500, cfg.cv_outer)
    model = make_xgb(params, cfg.seed, cfg.n_jobs).fit(X, y)
    return model, params, cv_rmse, metrics(y, np.clip(model.predict(X), 0, 1))


def verdict(r2: float, p_value: float) -> dict:
    ok = np.isfinite(r2) and np.isfinite(p_value)
    if not ok or p_value >= 0.05 or r2 <= 0.05:
        return {"grade": "tidak_valid", "label": "Belum valid",
                "text": "Model belum terbukti lebih baik daripada menebak rata-rata skor efisiensi. Hasil SHAP dan rekomendasi GA hanya bersifat ilustratif dan belum dapat dijadikan dasar keputusan."}
    if r2 < 0.30:
        return {"grade": "lemah", "label": "Lemah",
                "text": "Model menangkap sebagian pola, tetapi daya prediksinya lemah. Gunakan SHAP dan rekomendasi GA sebagai petunjuk awal dan verifikasi dengan data tambahan."}
    if r2 < 0.60:
        return {"grade": "cukup", "label": "Cukup",
                "text": "Model memiliki daya prediksi yang cukup pada data uji. Rekomendasi masih perlu ditelaah pakar karena bersifat asosiasi, bukan sebab akibat."}
    return {"grade": "baik", "label": "Baik",
            "text": "Model memiliki daya prediksi yang baik pada data uji. Rekomendasi tetap bersifat asosiasi dan perlu ditelaah pakar sebelum diterapkan."}
