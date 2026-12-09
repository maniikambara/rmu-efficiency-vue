"""Penyusunan dan penulisan data.json untuk dashboard Vue."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from .model import FAMILY_LABELS, PARAM_SPACE
from .variables import GROUPS, raw_roles


def clean(o, nd: int = 4):
    if isinstance(o, dict):
        return {str(k): clean(v, nd) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v, nd) for v in o]
    if isinstance(o, np.ndarray):
        return clean(o.tolist(), nd)
    if isinstance(o, (bool, np.bool_)):
        return bool(o)
    if isinstance(o, (int, np.integer)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        v = float(o)
        return round(v, nd) if math.isfinite(v) else None
    return o


def build_payload(*, cfg, prep, fs, dea, dea_inputs, dea_outputs, cv, perm, final, verdict, advice, ex, gp, per, prio, opt,
                  factor_defs, checks, versions, runtime, generated_at) -> dict:
    ids = prep.d["id"].tolist()
    n = len(ids)
    A = prep.dea
    sc = dea["score"]
    order = ex["order"]
    pred_final = np.clip(final["model"].predict(fs.X), 0, 1)
    oof = cv["oof"][cfg.model_family]
    rmus = []
    for i in range(n):
        s = float(sc[i])
        g = per[i]
        rmus.append({
            "id": ids[i],
            "x": {k: float(A.loc[i, k]) for k in A.columns},
            "dea": {"score": s, "vrs": float(dea["vrs"][i]), "crs": float(dea["crs"][i]), "se": float(dea["scale_eff"][i]),
                    "rts": str(dea["rts"][i]), "super": float(dea["super"][i]), "rank": int(dea["rank"][i]), "cls": dea["cls"][i],
                    "bench": int(dea["bench"][i]), "peers": dea["peers"][i]},
            "pred": float(pred_final[i]), "oof": float(oof[i]),
            "ga": {"base": g["base"], "best": g["best"], "delta": g["delta"], "delta_se": g["delta_se"], "est": min(1.0, s + g["delta"]), "changes": g["changes"]},
        })
    classes = {k: int(sum(c == k for c in dea["cls"])) for k in ("efisien", "cukup", "kurang", "tidak")}
    deltas = np.array([r["delta"] for r in per])
    kept = {f.key for f in fs.factors}
    kept_defs = [fd for fd in factor_defs if fd.key in kept]
    payload = {
        "meta": {"generated_at": generated_at, "source_file": Path(cfg.input_path).name, "sheet": cfg.sheet, "n_rmu": n,
                 "n_features": len(fs.columns), "n_factors": len(fs.factors), "n_controllable": len(opt.genes),
                 "reference_year": cfg.reference_year, "seed": cfg.seed, "synthetic": bool(prep.synthetic),
                 "versions": versions, "runtime_seconds": round(runtime, 1), "checks": checks},
        "config": cfg.to_dict(),
        "groups": [{"key": k, "label": l, "color": c} for k, l, c in GROUPS],
        "variables": {"raw": raw_roles(kept_defs), "dropped": fs.dropped,
                      "factors": [f.meta() for f in fs.factors]},
        "quality": prep.quality,
        "dea": {"inputs": [{"key": k, "label": l, "unit": u} for k, l, u in dea_inputs],
                "outputs": [{"key": k, "label": l, "unit": u} for k, l, u in dea_outputs],
                "rts": cfg.dea_rts, "orientation": cfg.dea_orientation, "head_rice_as": cfg.head_rice_as,
                "thresholds": {"high": cfg.class_high, "mid": cfg.class_mid},
                "summary": {"n": n, "n_efficient": classes["efisien"], "mean": float(np.mean(sc)), "median": float(np.median(sc)),
                            "min": float(np.min(sc)), "std": float(np.std(sc)), "classes": classes,
                            "rts_counts": {k: int(sum(r == k for r in dea["rts"])) for k in ("CRS", "IRS", "DRS")}},
                "sensitivity": dea["sens"]},
        "rmus": rmus,
        "model": {"n": n, "n_features": len(fs.columns), "n_factors": len(fs.factors), "params": final["params"],
                  "family": cfg.model_family, "family_label": FAMILY_LABELS[cfg.model_family], "advice": advice,
                  "enet": None if final["enet"] is None else {"alpha": final["enet"][0], "l1_ratio": final["enet"][1]},
                  "inner_cv_rmse": final["cv_rmse"], "train": final["train"], "verdict": verdict,
                  "target_mean": float(np.mean(sc)),
                  "cv": {"outer_folds": cfg.cv_outer, "inner_folds": cfg.cv_inner, "repeats": cv["repeats"], "search_iter": cfg.search_iter,
                         "table": cv["table"], "folds": cv["folds"], "param_space": PARAM_SPACE},
                  "permutation": perm},
        "shap": {"base": ex["base"], "factors": [{**ex["factors"][j], "rank": r + 1} for r, j in enumerate(order)],
                 "groups": sorted(ex["groups"], key=lambda g: -g["importance"]),
                 "values": ex["phi"][:, order], "x": fs.display[:, order],
                 "additivity_error": ex["additivity_error"], "rank_stability": ex["rank_stability"]},
        "ga": {"params": {"pop": cfg.ga_pop, "generations": cfg.ga_generations, "patience": cfg.ga_patience,
                          "max_changes": cfg.ga_max_changes, "change_penalty": cfg.ga_change_penalty,
                          "tournament": cfg.ga_tournament, "crossover": cfg.ga_crossover, "elite": cfg.ga_elite,
                          "renew_min_age": cfg.ga_renew_min_age, "bound_lo": cfg.ga_bound_lo, "bound_hi": cfg.ga_bound_hi,
                          "max_step": cfg.ga_max_step, "kappa": cfg.ga_kappa, "boot": cfg.ga_boot, "global_pop": cfg.ga_global_pop, "global_generations": cfg.ga_global_generations},
               "genes": [{"key": g.key, "label": g.f.label, "group": g.f.group, "kind": g.kind, "direction": g.direction,
                          "cost": int(g.cost)} for g in opt.genes],
               "global": gp, "priority": prio,
               "summary": {"n_with_changes": int(sum(len(r["changes"]) > 0 for r in per)), "mean_delta": float(deltas.mean()),
                           "median_delta": float(np.median(deltas)), "max_delta": float(deltas.max()),
                           "mean_changes": float(np.mean([len(r["changes"]) for r in per]))}},
    }
    return clean(payload)


def write_json(payload: dict, path: str) -> int:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return p.stat().st_size
