"""Pemodelan skor efisiensi: XGBoost, Elastic Net, dan gabungannya.

Validasi silang bersarang berulang, pembanding model sederhana, uji permutasi, dan model bootstrap
untuk mengukur ketidakpastian rekomendasi. Semua model menyediakan kontribusi SHAP yang eksak:
TreeSHAP bawaan XGBoost, bentuk tertutup untuk model linier, dan jumlah berbobot untuk gabungan.
"""
from __future__ import annotations

import numpy as np
import xgboost as xgb
from scipy.stats import spearmanr
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import ElasticNet, ElasticNetCV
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
FAMILY_LABELS = {"blend": "Gabungan XGBoost dan Elastic Net", "xgboost": "XGBoost", "enet": "Elastic Net"}
MODEL_LABELS = {**FAMILY_LABELS, "random_forest": "Random Forest", "rata_rata": "Rata-rata (tanpa model)"}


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


# ------------------------------------------------------------------ keluarga model

class XgbModel:
    family = "xgboost"

    def __init__(self, params: dict, seed: int, n_jobs: int = 1):
        self.params = params
        self.est = make_xgb(params, seed, n_jobs)

    def fit(self, X, y):
        self.est.fit(X, y)
        return self

    def predict(self, X):
        return self.est.predict(X)

    def contributions(self, X):
        booster = self.est.get_booster()
        dm = xgb.DMatrix(X)
        c = booster.predict(dm, pred_contribs=True)
        return c[:, :-1], c[:, -1], booster.predict(dm, output_margin=True)

    def enet_params(self):
        return None


class EnetModel:
    family = "enet"

    def __init__(self, seed: int, alpha=None, l1_ratio=None):
        self.seed, self.alpha, self.l1_ratio = seed, alpha, l1_ratio

    def fit(self, X, y, groups=None):
        steps = [SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler()]
        if self.alpha is None:
            cv = make_folds(len(y), 3, groups, self.seed)
            reg = ElasticNetCV(l1_ratio=[0.1, 0.5, 0.9], alphas=np.logspace(-5, -0.5, 25), cv=cv, max_iter=5000, random_state=self.seed)
        else:
            reg = ElasticNet(alpha=self.alpha, l1_ratio=self.l1_ratio, max_iter=5000, random_state=self.seed)
        self.pipe = make_pipeline(*steps, reg).fit(X, y)
        last = self.pipe[-1]
        self.alpha, self.l1_ratio = float(getattr(last, "alpha_", self.alpha)), float(getattr(last, "l1_ratio_", self.l1_ratio))
        return self

    def predict(self, X):
        return self.pipe.predict(X)

    def contributions(self, X):
        Z = self.pipe[1].transform(self.pipe[0].transform(X))
        reg = self.pipe[2]
        return Z * reg.coef_[None, :], np.full(len(X), float(reg.intercept_)), self.pipe.predict(X)

    def enet_params(self):
        return (self.alpha, self.l1_ratio)


class BlendModel:
    family = "blend"

    def __init__(self, parts, weights=(0.5, 0.5)):
        self.parts, self.w = list(parts), list(weights)

    def predict(self, X):
        return sum(w * p.predict(X) for w, p in zip(self.w, self.parts))

    def contributions(self, X):
        phi, base, margin = 0.0, 0.0, 0.0
        for w, p in zip(self.w, self.parts):
            a, b, m = p.contributions(X)
            phi, base, margin = phi + w * a, base + w * b, margin + w * m
        return phi, base, margin

    def enet_params(self):
        return next(p.enet_params() for p in self.parts if p.family == "enet")


def fit_family(family: str, X, y, params: dict, seed: int, n_jobs: int = 1, groups=None, enet=None):
    """Latih satu keluarga model dengan hiperparameter XGBoost yang sudah dipilih."""
    def make_enet():
        return EnetModel(seed, *(enet or (None, None))).fit(X, y, groups)
    if family == "xgboost":
        return XgbModel(params, seed, n_jobs).fit(X, y)
    if family == "enet":
        return make_enet()
    return BlendModel([XgbModel(params, seed, n_jobs).fit(X, y), make_enet()])


# ------------------------------------------------------------------ pencarian dan validasi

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
    """Validasi silang bersarang berulang. Hiperparameter dipilih hanya dari lipatan latih tiap lipatan luar."""
    n = len(y)
    names = list(MODEL_LABELS)
    reps = max(1, cfg.cv_repeats)
    oof_reps, folds, fold_models = [], [], []
    for rep in range(reps):
        seed0 = cfg.seed + 10007 * rep
        oof = {k: np.full(n, np.nan) for k in names}
        for f, (tr, te) in enumerate(make_folds(n, cfg.cv_outer, groups, seed0)):
            s = seed0 + f
            g_tr = groups[tr] if groups is not None else None
            params, _ = search_params(X[tr], y[tr], g_tr, cfg, s, cfg.cv_inner)
            xg = XgbModel(params, s, cfg.n_jobs).fit(X[tr], y[tr])
            en = EnetModel(s).fit(X[tr], y[tr], g_tr)
            fam = {"xgboost": xg, "enet": en, "blend": BlendModel([xg, en])}
            for k, m in fam.items():
                oof[k][te] = np.clip(m.predict(X[te]), 0, 1)
            oof["rata_rata"][te] = y[tr].mean()
            rf = make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
                               RandomForestRegressor(n_estimators=300, min_samples_leaf=2, max_features=0.5,
                                                     random_state=s, n_jobs=cfg.n_jobs)).fit(X[tr], y[tr])
            oof["random_forest"][te] = np.clip(rf.predict(X[te]), 0, 1)
            fold_models.append(fam[cfg.model_family])
            folds.append({"rep": rep + 1, "fold": f + 1, "n_train": int(len(tr)), "n_test": int(len(te)), "params": params,
                          "enet": {"alpha": en.alpha, "l1_ratio": en.l1_ratio},
                          "metrics": {k: metrics(y[te], oof[k][te]) for k in names}})
        oof_reps.append(oof)
    table = []
    for k in names:
        per = [metrics(y, o[k]) for o in oof_reps]
        row = {"key": k, "label": MODEL_LABELS[k], "selected": k == cfg.model_family}
        for mt in ("r2", "rmse", "mae", "spearman"):
            row[mt] = float(np.nanmean([p[mt] for p in per]))
        row["r2_rep_std"] = float(np.nanstd([p["r2"] for p in per]))
        for mt in ("r2", "rmse"):
            vals = np.array([fd["metrics"][k][mt] for fd in folds], dtype=float)
            row[f"{mt}_fold_mean"], row[f"{mt}_fold_std"] = float(np.nanmean(vals)), float(np.nanstd(vals))
        table.append(row)
    oof_avg = {k: np.mean([o[k] for o in oof_reps], axis=0) for k in names}
    return {"oof": oof_avg, "table": table, "folds": folds, "fold_models": fold_models, "repeats": reps}


def permutation_test(X, y, groups, cfg) -> dict:
    """Uji permutasi: apakah R2 validasi silang lebih tinggi daripada yang diperoleh dari target yang diacak."""
    n = len(y)
    folds = make_folds(n, cfg.cv_outer, groups, cfg.seed + 777)

    def cv_r2(yv, seed):
        p = np.empty(n)
        for f, (tr, te) in enumerate(folds):
            m = fit_family(cfg.model_family, X[tr], yv[tr], DEFAULT_PARAMS, seed + f, cfg.n_jobs)
            p[te] = np.clip(m.predict(X[te]), 0, 1)
        return metrics(yv, p)["r2"]

    observed = cv_r2(y, cfg.seed)
    rng = np.random.default_rng(cfg.seed + 99)
    null = [cv_r2(rng.permutation(y), cfg.seed + 1000 + b) for b in range(cfg.permutations)]
    p_value = (1 + sum(v >= observed for v in null)) / (len(null) + 1) if null else float("nan")
    return {"observed": float(observed), "null": [float(v) for v in null], "p_value": float(p_value), "n_perm": len(null)}


def fit_final(X, y, groups, cfg):
    params, cv_rmse = search_params(X, y, groups, cfg, cfg.seed + 500, cfg.cv_outer)
    model = fit_family(cfg.model_family, X, y, params, cfg.seed, cfg.n_jobs, groups)
    return model, params, cv_rmse, metrics(y, np.clip(model.predict(X), 0, 1))


def bootstrap_models(model, params: dict, X, y, groups, cfg) -> list:
    """Model bootstrap dengan hiperparameter tetap, untuk mengukur ketidakpastian kenaikan prediksi."""
    n = len(y)
    rng = np.random.default_rng(cfg.seed + 4242)
    by_group = groups is not None and len(set(groups)) < n
    ug = np.array(sorted(set(groups))) if by_group else None
    out = []
    for b in range(cfg.ga_boot):
        if by_group:
            idx = np.concatenate([np.where(groups == g)[0] for g in rng.choice(ug, size=len(ug), replace=True)])
        else:
            idx = rng.integers(0, n, n)
        out.append(fit_family(model.family, X[idx], y[idx], params, cfg.seed + 100 + b, cfg.n_jobs, None, model.enet_params()))
    return out


def advice(table: list, family: str):
    cur = next(t for t in table if t["key"] == family)
    best = max((t for t in table if t["key"] in FAMILY_LABELS), key=lambda t: t["r2"])
    if best["key"] != family and best["r2"] - cur["r2"] >= 0.03:
        return (f"Pada validasi silang, {best['label']} memberi R² {best['r2']:.3f}, lebih tinggi daripada model yang dipakai "
                f"({cur['r2']:.3f}). Pertimbangkan menjalankan pipeline dengan opsi --model {best['key']}.")
    return None


def verdict(r2: float, p_value: float, n_perm: int = 0) -> dict:
    """Status validitas. Signifikansi hanya dinilai bila permutasi cukup banyak (p terkecil yang mungkin di bawah 0,05)."""
    testable = n_perm >= 19 and bool(np.isfinite(p_value))
    if not np.isfinite(r2) or r2 <= 0.05 or (testable and p_value >= 0.05):
        out = {"grade": "tidak_valid", "label": "Belum valid",
               "text": "Model belum terbukti lebih baik daripada menebak rata-rata skor efisiensi. Hasil SHAP dan rekomendasi GA hanya bersifat ilustratif dan belum dapat dijadikan dasar keputusan."}
    elif r2 < 0.30:
        out = {"grade": "lemah", "label": "Lemah",
               "text": "Model menangkap sebagian pola, tetapi daya prediksinya lemah. Gunakan SHAP dan rekomendasi GA sebagai petunjuk awal dan verifikasi dengan data tambahan."}
    elif r2 < 0.60:
        out = {"grade": "cukup", "label": "Cukup",
               "text": "Model memiliki daya prediksi yang cukup pada data uji. Rekomendasi masih perlu ditelaah pakar karena bersifat asosiasi, bukan sebab akibat."}
    else:
        out = {"grade": "baik", "label": "Baik",
               "text": "Model memiliki daya prediksi yang baik pada data uji. Rekomendasi tetap bersifat asosiasi dan perlu ditelaah pakar sebelum diterapkan."}
    out["provisional"] = not testable
    if not testable and out["grade"] != "tidak_valid":
        out["label"] += " (sementara)"
        out["text"] += " Uji permutasi dilewati atau terlalu sedikit (kurang dari 19) untuk menilai signifikansi, sehingga status ini sementara; jalankan tanpa --quick untuk status final."
    return out
