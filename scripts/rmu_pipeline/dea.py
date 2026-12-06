"""Data Envelopment Analysis (bentuk envelopment) dengan program linear HiGHS."""
from __future__ import annotations

import numpy as np
from scipy.optimize import linprog
from scipy.stats import spearmanr


def _solve(X, Y, o, rts, orient, exclude_self=False):
    n, m = X.shape
    s = Y.shape[1]
    idx = np.arange(n)
    if exclude_self:
        idx = idx[idx != o]
    k = len(idx)
    Xr, Yr = X[idx], Y[idx]
    if orient == "input":
        c = np.r_[1.0, np.zeros(k)]
        A = np.vstack([np.hstack([-X[o][:, None], Xr.T]), np.hstack([np.zeros((s, 1)), -Yr.T])])
        b = np.r_[np.zeros(m), -Y[o]]
    else:
        c = np.r_[-1.0, np.zeros(k)]
        A = np.vstack([np.hstack([np.zeros((m, 1)), Xr.T]), np.hstack([Y[o][:, None], -Yr.T])])
        b = np.r_[X[o], np.zeros(s)]
    A_eq = b_eq = None
    if rts == "vrs":
        A_eq, b_eq = np.r_[0.0, np.ones(k)][None, :], [1.0]
    elif rts == "nirs":
        A, b = np.vstack([A, np.r_[0.0, np.ones(k)][None, :]]), np.r_[b, 1.0]
    res = linprog(c, A_ub=A, b_ub=b, A_eq=A_eq, b_eq=b_eq, bounds=[(0, None)] * (k + 1), method="highs")
    if res.status != 0:
        return np.nan, None
    lam = np.zeros(n)
    lam[idx] = res.x[1:]
    return (res.x[0] if orient == "input" else 1.0 / res.x[0]), lam


def _scores(X, Y, rts, orient, exclude_self=False, keep_lambda=False):
    n = len(X)
    th = np.full(n, np.nan)
    lam = np.zeros((n, n), dtype=np.float32) if keep_lambda else None
    for o in range(n):
        t, l = _solve(X, Y, o, rts, orient, exclude_self)
        th[o] = t
        if keep_lambda and l is not None:
            lam[o] = l
    return th, lam


def classify(score: float, cfg) -> str:
    if score >= 1 - cfg.dea_tol:
        return "efisien"
    if score >= cfg.class_high:
        return "cukup"
    if score >= cfg.class_mid:
        return "kurang"
    return "tidak"


def run_dea(dea_df, ids, cfg) -> dict:
    X = dea_df[["gkp", "tenaga_kerja", "energi", "kapasitas_mesin", "aset"]].to_numpy(float)
    Y = dea_df[["beras", "beras_kepala", "penerimaan"]].to_numpy(float)
    Xs, Ys = X / X.mean(0), Y / Y.mean(0)           # penskalaan kolom tidak mengubah skor, hanya menstabilkan LP
    n, tol = len(Xs), cfg.dea_tol
    ori, main = cfg.dea_orientation, cfg.dea_rts
    vrs, lam_vrs = _scores(Xs, Ys, "vrs", ori, keep_lambda=(main == "vrs"))
    crs, lam_crs = _scores(Xs, Ys, "crs", ori, keep_lambda=(main == "crs"))
    nirs, _ = _scores(Xs, Ys, "nirs", ori)
    sup, _ = _scores(Xs, Ys, "crs", "input", exclude_self=True)
    if np.isnan(vrs).any() or np.isnan(crs).any():
        raise RuntimeError("Program linear DEA gagal pada sebagian RMU; periksa data input dan output DEA")
    vrs, crs, nirs = (np.minimum(a, 1.0) for a in (vrs, crs, nirs))
    score = vrs if main == "vrs" else crs
    lam = lam_vrs if main == "vrs" else lam_crs
    se = np.where(vrs > 0, crs / vrs, np.nan)
    rts = np.where(se >= 1 - tol, "CRS", np.where(np.abs(nirs - vrs) <= tol, "DRS", "IRS"))
    # peringkat unik: skor utama, lalu super-efisiensi CRS untuk memecah seri RMU efisien
    order = sorted(range(n), key=lambda i: (-round(score[i], 9), -(sup[i] if np.isfinite(sup[i]) else 0.0), ids[i]))
    rank = np.zeros(n, dtype=int)
    for r, i in enumerate(order, 1):
        rank[i] = r
    peers, bench = [], np.zeros(n, dtype=int)
    for i in range(n):
        w = lam[i].astype(float).copy()
        w[i] = 0.0 if score[i] < 1 - tol else w[i]
        top = [j for j in np.argsort(-w)[:4] if w[j] > 1e-6]
        peers.append([[ids[j], float(w[j])] for j in top] if score[i] < 1 - tol else [])
        if score[i] < 1 - tol:
            for j in np.where(w > 1e-6)[0]:
                bench[j] += 1
    # sensitivitas terhadap spesifikasi DEA
    specs = [("vrs", "input"), ("crs", "input"), ("vrs", "output"), ("crs", "output")]
    sens = []
    for rts_s, ori_s in specs:
        if rts_s == main and ori_s == ori:
            sc = score
        else:
            sc = np.minimum(_scores(Xs, Ys, rts_s, ori_s)[0], 1.0)
        rho = spearmanr(sc, score)[0] if np.ptp(sc) > 0 else np.nan
        sens.append({"rts": rts_s, "orientation": ori_s, "n_efficient": int((sc >= 1 - tol).sum()), "mean": float(np.mean(sc)),
                     "min": float(np.min(sc)), "spearman": None if not np.isfinite(rho) else float(rho),
                     "main": bool(rts_s == main and ori_s == ori)})
    return {"score": score, "vrs": vrs, "crs": crs, "nirs": nirs, "scale_eff": se, "rts": rts, "super": sup, "rank": rank,
            "peers": peers, "bench": bench, "sens": sens, "X": X, "Y": Y,
            "cls": [classify(s, cfg) for s in score]}


def verify_duality(Xs, Ys, crs, k=8) -> float:
    """Periksa skor CRS berorientasi input terhadap bentuk pengali (dualitas kuat). Mengembalikan selisih maksimum."""
    n, m = Xs.shape
    s = Ys.shape[1]
    worst = 0.0
    for o in np.linspace(0, n - 1, min(k, n)).astype(int):
        c = np.r_[-Ys[o], np.zeros(m)]
        A = np.hstack([Ys, -Xs])
        res = linprog(c, A_ub=A, b_ub=np.zeros(n), A_eq=np.r_[np.zeros(s), Xs[o]][None, :], b_eq=[1.0],
                      bounds=[(0, None)] * (s + m), method="highs")
        worst = max(worst, abs(-res.fun - min(crs[o], 1.0)))
    return float(worst)
