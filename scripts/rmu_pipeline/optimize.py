"""Genetic Algorithm: mencari kombinasi faktor yang dapat diubah dengan prediksi efisiensi tertinggi.

Setiap faktor yang dapat diubah menjadi satu gen. Konteks yang tidak dapat diubah dipertahankan dari
RMU yang dianalisis. Fitness = prediksi efisiensi (dipotong pada 1) dikurangi penalti biaya perubahan.
Jumlah gen yang berubah dibatasi (K) agar rekomendasi realistis, dan hasil dipangkas agar setiap
perubahan yang tersisa memberi manfaat bersih.
"""
from __future__ import annotations

import numpy as np

BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]


def id_num(v: float, d: int = 0) -> str:
    return f"{v:,.{d}f}".replace(",", "\0").replace(".", ",").replace("\0", ".")


def fmt_value(f, v) -> str:
    if v is None or not np.isfinite(v):
        return "tidak diketahui"
    if f.fmt == "frac":
        return f"{id_num(v * 100)}%"
    if f.fmt == "pct":
        return f"{id_num(v, 1)}%"
    if f.fmt == "bulan":
        return BULAN[int(round(v)) - 1]
    if "Rp" in f.unit:
        return f"Rp {id_num(v)} juta"
    return f"{id_num(v, 0 if f.fmt == 'int' else 1)} {f.unit}".strip()


def _same(a, b):
    return (a == b) | (np.isnan(a) & np.isnan(b))


class Gene:
    def __init__(self, f, j):
        self.f, self.j, self.kind, self.cost, self.direction, self.key = f, j, f.kind, f.cost, f.direction, f.key
        if f.kind in ("binary", "numeric"):
            self.col = f.col_idx[0]
        if f.kind == "numeric":
            self.lo, self.hi = f.lo, f.hi
            self.dec = 0 if ("Rp" in f.unit or f.fmt == "int") else (2 if f.fmt == "frac" else 1)
        if f.kind == "category":
            self.cols, self.k = f.col_idx, len(f.col_idx)
        if f.kind == "tech":
            self.use, self.age = f.use_idx, f.age_idx


def base_value(g, x0):
    if g.kind in ("binary", "numeric"):
        return float(x0[g.col])
    if g.kind == "category":
        b = x0[g.cols]
        return -1.0 if (np.isnan(b).any() or b.max() < 1) else float(np.argmax(b))
    return 0.0


def num_range(g, b, ignore_dir, max_step=None):
    lo, hi = g.lo, g.hi
    if np.isfinite(b):
        lo, hi = min(lo, b), max(hi, b)
        if not ignore_dir and max_step is not None:
            step = max_step * (g.hi - g.lo)
            lo, hi = max(lo, b - step), min(hi, b + step)
        if not ignore_dir and g.direction == "up":
            lo = b
        elif not ignore_dir and g.direction == "down":
            hi = b
    return lo, hi


def is_active(g, x0, b, cfg, ignore_dir):
    if g.kind == "binary":
        if ignore_dir or not np.isfinite(b):
            return True
        return not ((g.direction == "up" and b == 1) or (g.direction == "down" and b == 0))
    if g.kind == "numeric":
        lo, hi = num_range(g, b, ignore_dir, cfg.ga_max_step)
        return bool(hi - lo > 1e-9)
    if g.kind == "category":
        return g.k >= 2
    use = x0[g.use] if g.use >= 0 else 1.0
    if np.isnan(use):
        return False
    if use == 0:
        return g.use >= 0
    age = x0[g.age] if g.age >= 0 else np.nan
    return bool(g.age >= 0 and (ignore_dir or (np.isfinite(age) and age >= cfg.ga_renew_min_age)))


def describe(g, x0, v, side):
    f = g.f
    if g.kind == "binary":
        return "Ya" if v == 1 else "Tidak" if v == 0 else "Tidak diketahui"
    if g.kind == "category":
        return f.categories[int(v)] if v >= 0 else "Tidak diketahui"
    if g.kind == "tech":
        use = x0[g.use] if g.use >= 0 else 1.0
        if side == "from":
            if use == 1:
                age = x0[g.age] if g.age >= 0 else np.nan
                return f"Ada, umur {id_num(age)} tahun" if np.isfinite(age) else "Ada, umur tidak diketahui"
            return "Tidak ada"
        return "Pasang baru" if use == 0 else "Peremajaan (mesin baru)"
    return fmt_value(f, v)


def prototype(fs):
    """RMU prototipe: median untuk numerik, modus untuk biner dan kategori."""
    X = fs.X
    x = np.full(X.shape[1], np.nan)
    med = lambda c: float(np.nanmedian(c)) if np.isfinite(c).any() else np.nan
    for f in fs.factors:
        if f.kind == "numeric":
            x[f.col_idx[0]] = med(X[:, f.col_idx[0]])
        elif f.kind == "binary":
            x[f.col_idx[0]] = float(np.nanmean(X[:, f.col_idx[0]]) >= 0.5)
        elif f.kind == "category":
            x[f.col_idx] = 0.0
            x[f.col_idx[int(np.argmax(np.nanmean(X[:, f.col_idx], axis=0)))]] = 1.0
        else:
            use = float(np.nanmean(X[:, f.use_idx]) >= 0.5) if f.use_idx >= 0 else 1.0
            if f.use_idx >= 0:
                x[f.use_idx] = use
            if f.age_idx >= 0 and use == 1:
                x[f.age_idx] = med(X[:, f.age_idx])
    return x


class Optimizer:
    def __init__(self, model, fs, cfg, boot=None):
        self.model, self.fs, self.cfg = model, fs, cfg
        self.boot = list(boot or [])      # model bootstrap untuk mengukur ketidakpastian kenaikan prediksi
        self.genes = [Gene(f, j) for j, f in enumerate([f for f in fs.factors if f.controllable]) if f.kind != "numeric" or np.isfinite(f.lo)]
        self.costs = np.array([g.cost for g in self.genes], dtype=float)
        self.rule = self._make_rule()

    def _make_rule(self):
        cols = self.fs.columns
        need = [i for i, c in enumerate(cols) if c in ("metode_pengeringan=Dryer mekanis", "metode_pengeringan=Kombinasi")]
        use = cols.index("ada_dryer") if "ada_dryer" in cols else -1
        if not need or use < 0:
            return None
        return lambda X: (np.nan_to_num(X[:, need], nan=0.0).max(axis=1) == 1) & (X[:, use] == 0)

    def predict(self, X):
        return np.clip(self.model.predict(X), 0.0, 1.0)

    def decode(self, G, x0):
        X = np.repeat(x0[None, :], G.shape[0], axis=0)
        for j, g in enumerate(self.genes):
            v = G[:, j]
            if g.kind in ("binary", "numeric"):
                X[:, g.col] = v
            elif g.kind == "category":
                ok = v >= 0
                for ci, col in enumerate(g.cols):
                    X[ok, col] = (v[ok] == ci).astype(float)
            else:
                sel = v == 1
                if g.use >= 0:
                    X[sel, g.use] = 1.0
                if g.age >= 0:
                    X[sel, g.age] = 0.0
        return X

    def _mutate(self, g, cur, lo, hi, rng, ignore_dir):
        m = len(cur)
        if g.kind in ("binary", "tech"):
            new = 1.0 - cur
            nan = np.isnan(cur)
            if nan.any():
                new[nan] = (1.0 if g.direction == "up" else 0.0) if (g.direction != "both" and not ignore_dir) else rng.integers(0, 2, int(nan.sum()))
            return new
        if g.kind == "category":
            ci = np.nan_to_num(cur, nan=-1.0).astype(int)
            r = rng.integers(0, g.k - 1, size=m)
            return np.where(ci >= 0, r + (r >= ci), rng.integers(0, g.k, size=m)).astype(float)
        uni = rng.uniform(lo, hi, m)
        step = np.where(np.isnan(cur), uni, cur + rng.normal(0.0, 0.15 * (hi - lo), m))
        return np.clip(np.where(rng.random(m) < 0.5, uni, step), lo, hi)

    def _candidates(self, g, b, lo, hi):
        if g.kind in ("binary", "tech"):
            return [1.0 - b] if np.isfinite(b) else [0.0, 1.0]
        if g.kind == "category":
            return [float(c) for c in range(g.k) if c != int(b)]
        vals = np.unique(np.round(np.linspace(lo, hi, 5), g.dec))
        return [float(v) for v in vals if not (np.isfinite(b) and v == b)]

    def run(self, x0, K, pop, gens, patience, rng, ignore_dir=False, history=False):
        cfg, genes, lam = self.cfg, self.genes, self.cfg.ga_change_penalty
        ng = len(genes)
        base = np.array([base_value(g, x0) for g in genes])
        lo = np.zeros(ng)
        hi = np.zeros(ng)
        active = np.zeros(ng, dtype=bool)
        for j, g in enumerate(genes):
            active[j] = is_active(g, x0, base[j], cfg, ignore_dir)
            if g.kind == "numeric":
                lo[j], hi[j] = num_range(g, base[j], ignore_dir, cfg.ga_max_step)
        base_viol = bool(self.rule(x0[None, :])[0]) if self.rule else False
        base_pred = float(self.predict(x0[None, :])[0])
        act = np.where(active)[0]
        out = {"base": base, "base_pred": base_pred, "best": base.copy(), "best_pred": base_pred, "gain": {}, "se": {}, "delta_se": 0.0, "history": None, "evals": 1}
        if len(act) == 0:
            return out
        K = max(1, min(K, len(act)))

        def changed_of(G):
            return ~_same(G, base[None, :])

        def evaluate(G):
            X = self.decode(G, x0)
            pred = self.predict(X)
            fit = pred - lam * (changed_of(G) * self.costs[None, :]).sum(axis=1)
            if self.rule is not None and not base_viol:
                fit = fit - 1.0 * self.rule(X)
            out["evals"] += len(G)
            return fit, pred

        def repair(G):
            G = G.copy()
            for j in range(ng):
                if not active[j]:
                    G[:, j] = base[j]
                    continue
                g = genes[j]
                if g.kind == "numeric":
                    moved = ~_same(G[:, j], base[j])
                    v = np.clip(G[:, j], lo[j], hi[j])
                    G[:, j] = np.where(moved, np.round(v, g.dec), v)
                elif g.kind == "binary" and not ignore_dir and np.isfinite(base[j]):
                    if g.direction == "up":
                        G[:, j] = np.maximum(G[:, j], base[j])
                    elif g.direction == "down":
                        G[:, j] = np.minimum(G[:, j], base[j])
            ch = changed_of(G)
            for i in np.where(ch.sum(axis=1) > K)[0]:
                idx = np.where(ch[i])[0]
                drop = np.setdiff1d(idx, rng.choice(idx, size=K, replace=False))
                G[i, drop] = base[drop]
            return G

        # benih: perubahan tunggal terbaik per gen dan kombinasinya
        rows, owner = [], []
        for j in act:
            for v in self._candidates(genes[j], base[j], lo[j], hi[j]):
                g = base.copy()
                g[j] = v
                rows.append(g)
                owner.append(j)
        seeds = [base.copy()]
        if rows:
            S = repair(np.array(rows))
            fit_s, _ = evaluate(S)
            best_for = {}
            for r, j in enumerate(owner):
                if j not in best_for or fit_s[r] > fit_s[best_for[j]]:
                    best_for[j] = r
            ranked = sorted(best_for, key=lambda j: -fit_s[best_for[j]])
            seeds += [S[best_for[j]] for j in ranked]
            pos = [j for j in ranked if fit_s[best_for[j]] > base_pred]
            for t in range(2, min(K, len(pos)) + 1):
                g = base.copy()
                for j in pos[:t]:
                    g[j] = S[best_for[j]][j]
                seeds.append(g)
        P = np.array(seeds[:pop])
        while len(P) < pop:
            g = base.copy()
            for j in rng.choice(act, size=min(int(rng.integers(1, K + 1)), len(act)), replace=False):
                g[j] = self._mutate(genes[j], np.array([base[j]]), lo[j], hi[j], rng, ignore_dir)[0]
            P = np.vstack([P, g])
        P = repair(P)

        pm = min(0.5, 2.0 / len(act))
        best_fit, best_g, stall = -np.inf, base.copy(), 0
        hist = {"best": [], "mean": []}
        for _ in range(gens):
            fit, pred = evaluate(P)
            i = int(np.argmax(fit))
            if fit[i] > best_fit + 1e-12:
                best_fit, best_g, stall = float(fit[i]), P[i].copy(), 0
            else:
                stall += 1
            if history:
                hist["best"].append(float(pred[int(np.argmax(fit))]))
                hist["mean"].append(float(np.mean(pred)))
            if stall >= patience:
                break
            order = np.argsort(-fit)
            elite = P[order[:cfg.ga_elite]]
            nc = pop - len(elite)
            pick = lambda: rng.integers(0, len(P), size=(nc, cfg.ga_tournament))
            ia, ib = pick(), pick()
            A = P[ia[np.arange(nc), np.argmax(fit[ia], axis=1)]]
            B = P[ib[np.arange(nc), np.argmax(fit[ib], axis=1)]]
            mask = (rng.random((nc, ng)) < 0.5) & (rng.random(nc) < cfg.ga_crossover)[:, None]
            C = np.where(mask, B, A)
            for j in act:
                sel = rng.random(nc) < pm
                if sel.any():
                    C[sel, j] = self._mutate(genes[j], C[sel, j], lo[j], hi[j], rng, ignore_dir)
            P = np.vstack([elite, repair(C)])

        # pangkas: buang perubahan yang manfaat bersihnya tidak positif; bila model bootstrap tersedia,
        # manfaat dinilai dari batas bawah (rata-rata dikurangi kappa kali simpangan baku antar model)
        boot, kappa = self.boot, cfg.ga_kappa
        g = best_g.copy()
        while True:
            idx = np.where(changed_of(g[None, :])[0])[0]
            if len(idx) == 0:
                break
            cand = np.repeat(g[None, :], len(idx), axis=0)
            for r, j in enumerate(idx):
                cand[r, j] = base[j]
            if boot:
                Xb = self.decode(np.vstack([g[None, :], cand]), x0)
                P = np.array([np.clip(m.predict(Xb), 0.0, 1.0) for m in boot])
                gains = P[:, [0]] - P[:, 1:]
                net = gains.mean(axis=0) - kappa * gains.std(axis=0) - lam * self.costs[idx]
                if self.rule is not None and not base_viol:
                    net = np.where(self.rule(Xb[1:]), np.inf, net)
            else:
                fc, _ = evaluate(cand)
                f0, _ = evaluate(g[None, :])
                net = f0[0] - fc
            r = int(np.argmin(net))
            if net[r] <= 1e-12:
                g = cand[r]
            else:
                break
        idx = np.where(changed_of(g[None, :])[0])[0]
        _, p_best = evaluate(g[None, :])
        out["best"], out["best_pred"] = g, float(p_best[0])
        if len(idx):
            cand = np.repeat(g[None, :], len(idx), axis=0)
            for r, j in enumerate(idx):
                cand[r, j] = base[j]
            _, pc = evaluate(cand)
            out["gain"] = {int(j): float(out["best_pred"] - pc[r]) for r, j in enumerate(idx)}
            if boot:
                Xb = self.decode(np.vstack([g[None, :], base[None, :], cand]), x0)
                P = np.array([np.clip(m.predict(Xb), 0.0, 1.0) for m in boot])
                gains = P[:, [0]] - P[:, 2:]
                out["se"] = {int(j): float(gains[:, r].std()) for r, j in enumerate(idx)}
                out["delta_se"] = float((P[:, 0] - P[:, 1]).std())
        out["history"] = hist if history else None
        return out

    def changes(self, res, x0, phi_row, rank_of):
        rows = []
        for j, gain in sorted(res["gain"].items(), key=lambda t: -t[1]):
            g = self.genes[j]
            f = g.f
            fi = self.fs.factor_index[g.key]
            rows.append({"key": g.key, "label": f.label, "group": f.group, "from": describe(g, x0, res["base"][j], "from"),
                         "to": describe(g, x0, res["best"][j], "to"), "gain": gain, "se": res["se"].get(j), "cost": int(g.cost),
                         "shap": None if phi_row is None else float(phi_row[fi]), "rank": rank_of.get(g.key)})
        return rows


def recommend_all(opt, phi, rank_of, cfg, log=print):
    n = opt.fs.X.shape[0]
    results = []
    for i in range(n):
        x0 = opt.fs.X[i]
        rng = np.random.default_rng(cfg.seed + 1000 + i)
        res = opt.run(x0, cfg.ga_max_changes, cfg.ga_pop, cfg.ga_generations, cfg.ga_patience, rng)
        results.append({"base": res["base_pred"], "best": res["best_pred"], "delta": res["best_pred"] - res["base_pred"], "delta_se": res["delta_se"],
                        "changes": opt.changes(res, x0, phi[i], rank_of)})
        if (i + 1) % 25 == 0 or i + 1 == n:
            log(f"    GA per RMU: {i + 1}/{n}")
    return results


def global_profile(opt, cfg, rank_of):
    fs = opt.fs
    x0 = prototype(fs)
    rng = np.random.default_rng(cfg.seed + 7)
    res = opt.run(x0, len(opt.genes), cfg.ga_global_pop, cfg.ga_global_generations, 40, rng, ignore_dir=True, history=True)
    prof = []
    for j, g in enumerate(opt.genes):
        f = g.f
        changed = j in res["gain"]
        col = fs.display[:, fs.factor_index[g.key]]
        to_v = res["best"][j]
        if g.kind == "binary":
            now = float(np.nanmean(col == to_v))
        elif g.kind == "category":
            now = float(np.nanmean(col == to_v))
        elif g.kind == "tech":
            has = bool(x0[g.use] == 1) if g.use >= 0 else True
            now = float(np.nanmean(col >= 0)) if (changed or has) else float(np.nanmean(col < 0))
        else:
            fin = col[np.isfinite(col)]
            if not changed or not np.isfinite(to_v) or not len(fin):
                now = None
            else:
                now = float(np.mean(fin >= to_v)) if to_v >= res["base"][j] else float(np.mean(fin <= to_v))
        if g.kind == "tech":
            has = bool(x0[g.use] == 1) if g.use >= 0 else True
            age = x0[g.age] if g.age >= 0 else np.nan
            from_t = f"Ada (umur median {id_num(age)} tahun)" if (has and np.isfinite(age)) else ("Ada" if has else "Tidak ada")
            to_t = describe(g, x0, to_v, "to") if changed else ("Ada" if has else "Tidak ada")
        else:
            from_t = describe(g, x0, res["base"][j], "from")
            to_t = describe(g, x0, to_v, "to") if changed else from_t
        prof.append({"key": g.key, "label": f.label, "group": f.group, "kind": g.kind, "cost": int(g.cost), "from": from_t, "to": to_t,
                     "changed": changed, "gain": res["gain"].get(j), "se": res["se"].get(j), "rank": rank_of.get(g.key), "share_now": now})
    prof.sort(key=lambda r: (not r["changed"], -(r["gain"] or 0.0), r["rank"] or 999))
    return {"base_pred": res["base_pred"], "best_pred": res["best_pred"], "delta": res["best_pred"] - res["base_pred"],
            "delta_se": res["delta_se"], "n_changes": len(res["gain"]), "history": res["history"], "profile": prof, "evals": res["evals"]}


def priority_table(opt, results, n, rank_of):
    rows = []
    for g in opt.genes:
        gains = [c["gain"] for r in results for c in r["changes"] if c["key"] == g.key]
        rows.append({"key": g.key, "label": g.f.label, "group": g.f.group, "n_rmu": len(gains), "pct_rmu": len(gains) / n,
                     "mean_gain": float(np.mean(gains)) if gains else 0.0, "total_gain": float(np.sum(gains)) if gains else 0.0,
                     "rank": rank_of.get(g.key)})
    rows.sort(key=lambda r: -r["total_gain"])
    return rows
