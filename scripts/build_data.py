"""Pipeline efisiensi dan optimasi RMU: DEA, XGBoost, SHAP, dan Genetic Algorithm.

Membaca data kuesioner Excel dan menulis public/data.json untuk dashboard Vue.

Contoh:
    python scripts/build_data.py
    python scripts/build_data.py --input data/data_asli.xlsx --sheet Data --ref-year 2026
    python scripts/build_data.py --quick
"""
from __future__ import annotations

import argparse
import platform
import sys
import time
import warnings
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))

from rmu_pipeline.cleaning import prepare                                   # noqa: E402
from rmu_pipeline.config import Config                                      # noqa: E402
from rmu_pipeline.dea import run_dea, verify_duality                        # noqa: E402
from rmu_pipeline.explain import explain                                    # noqa: E402
from rmu_pipeline.export import build_payload, write_json                   # noqa: E402
from rmu_pipeline.features import build_features, dea_dependence          # noqa: E402
from rmu_pipeline.model import FAMILY_LABELS, advice, bootstrap_models, fit_final, nested_cv, permutation_test, verdict  # noqa: E402
from rmu_pipeline.optimize import Optimizer, global_profile, priority_table, recommend_all  # noqa: E402
from rmu_pipeline.variables import DEA_IN_RAW, DEA_OUT_RAW, GROUPS, dea_spec, factor_defs  # noqa: E402


def parse_args(argv=None) -> argparse.Namespace:
    d = Config()
    ap = argparse.ArgumentParser(description="Pipeline efisiensi dan optimasi RMU (DEA, XGBoost, SHAP, Genetic Algorithm)")
    ap.add_argument("--input", default=d.input_path, help="berkas Excel atau CSV kuesioner")
    ap.add_argument("--sheet", default=d.sheet, help="nama sheet data pada berkas Excel")
    ap.add_argument("--output", default=d.output_path, help="berkas JSON keluaran untuk dashboard")
    ap.add_argument("--ref-year", type=int, default=d.reference_year, help="tahun acuan untuk umur RMU dan umur mesin")
    ap.add_argument("--seed", type=int, default=d.seed)
    ap.add_argument("--rts", choices=["vrs", "crs"], default=d.dea_rts, help="skala hasil DEA untuk target model")
    ap.add_argument("--orientation", choices=["input", "output"], default=d.dea_orientation)
    ap.add_argument("--labor-source", choices=["gender_kinship", "payment", "time", "max"], default=d.labor_source,
                    help="pengelompokan tenaga kerja yang dijumlahkan menjadi input DEA")
    ap.add_argument("--head-rice", choices=["percent", "volume"], default=d.head_rice_as, help="bentuk output beras kepala")
    ap.add_argument("--labor-features", choices=["share", "count"], default=d.labor_features,
                    help="fitur kualifikasi tenaga kerja: share (rasio terhadap total) atau count (jumlah orang)")
    ap.add_argument("--musim", type=float, default=d.musim_per_tahun, help="jumlah musim per tahun untuk mengubah GKP ton/musim menjadi ton/tahun")
    ap.add_argument("--model", choices=sorted(FAMILY_LABELS), default=d.model_family,
                    help="keluarga model: blend (XGBoost + Elastic Net), xgboost, atau enet")
    ap.add_argument("--cv-repeats", type=int, default=None, help="jumlah pengulangan validasi silang bersarang (bawaan 3)")
    ap.add_argument("--kappa", type=float, default=d.ga_kappa, help="pengali simpangan baku bootstrap pada batas bawah kenaikan GA (0 menonaktifkan)")
    ap.add_argument("--max-changes", type=int, default=d.ga_max_changes, help="batas jumlah perubahan per RMU pada GA")
    ap.add_argument("--permutations", type=int, default=None, help="jumlah permutasi uji validitas (0 untuk melewati)")
    ap.add_argument("--quick", action="store_true", help="mode cepat untuk uji coba (pencarian dan GA diperkecil)")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    warnings.filterwarnings("ignore", category=UserWarning)
    warnings.filterwarnings("ignore", category=FutureWarning)
    warnings.filterwarnings("ignore", category=RuntimeWarning)
    a = parse_args(argv)
    cfg = Config(input_path=a.input, sheet=a.sheet, output_path=a.output, reference_year=a.ref_year, seed=a.seed,
                 dea_rts=a.rts, dea_orientation=a.orientation, labor_source=a.labor_source, head_rice_as=a.head_rice,
                 musim_per_tahun=a.musim, ga_max_changes=a.max_changes, model_family=a.model, ga_kappa=a.kappa, labor_features=a.labor_features)
    if a.quick:
        cfg.quick()
    if a.permutations is not None:
        cfg.permutations = a.permutations
    if a.cv_repeats is not None:
        cfg.cv_repeats = max(1, a.cv_repeats)
    t0 = time.time()
    log = lambda s: print(s, flush=True)
    checks = []

    def check(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        log(f"    [{'OK' if ok else 'GAGAL'}] {name}" + (f": {detail}" if detail else ""))

    try:
        log("1/7 Membaca data, pembersihan, dan penyamaan satuan")
        prep = prepare(cfg)
        q = prep.quality["summary"]
        log(f"    {q['n_rows']} baris terbaca, {q['n_dea_valid']} valid untuk DEA, sel kosong {q['missing_cells']}")
        if q["n_dea_valid"] < 10:
            raise ValueError("Jumlah RMU valid untuk DEA kurang dari 10; periksa data dan nama kolom")
        ids = prep.d["id"].tolist()

        log("2/7 Menentukan input dan output DEA serta fitur XGBoost")
        inputs, outputs = dea_spec(cfg)
        fs = build_features(prep.d, cfg)
        log(f"    {len(fs.factors)} faktor menjadi {len(fs.columns)} kolom fitur; {len(fs.dropped)} faktor dibuang (konstan atau kosong)")
        used = {u for fd in factor_defs(cfg.labor_features) if fd.key in {f.key for f in fs.factors} for u in fd.uses}
        overlap = sorted(used & (set(DEA_IN_RAW) | set(DEA_OUT_RAW)))
        check("Variabel DEA tidak dipakai ulang sebagai fitur", not overlap, ", ".join(overlap))

        log(f"3/7 DEA ({cfg.dea_rts.upper()}, orientasi {cfg.dea_orientation})")
        dea = run_dea(prep.dea, ids, cfg)
        dep = dea_dependence(fs, prep.dea)
        labels = {k: l for k, l, _ in inputs + outputs}
        prep.quality["checks"].append({
            "key": "dea_dependence", "label": "Fitur berkorelasi kuat dengan variabel DEA (indikasi ketergantungan mekanis)",
            "severity": "warning" if dep else "ok", "count": len(dep), "total": len(fs.factors),
            "detail": ("; ".join(f"{r['factor']} dengan {labels[r['dea']]} (rho {r['rho']:+.2f})" for r in dep[:4]) +
                       ". Tinjau apakah asosiasi ini mekanis, misalnya rasio dengan variabel DEA pada penyebut, sebelum menafsirkan SHAP dan rekomendasi."
                       if dep else "")})
        for r in dep:
            log(f"    peringatan: {r['factor']} berkorelasi {r['rho']:+.2f} dengan {labels[r['dea']]} (variabel DEA)")
        y = dea["score"]
        Xs, Ys = dea["X"] / dea["X"].mean(0), dea["Y"] / dea["Y"].mean(0)
        dual = verify_duality(Xs, Ys, dea["crs"])
        n_eff = int((y >= 1 - cfg.dea_tol).sum())
        log(f"    rata-rata skor {y.mean():.4f}, efisien {n_eff} dari {len(y)} RMU")
        check("Skor DEA berada pada rentang (0, 1]", bool(((y > 0) & (y <= 1 + 1e-9)).all()))
        check("Minimal satu RMU efisien", n_eff >= 1)
        check("Skor CRS cocok dengan bentuk pengali (dualitas)", dual < 1e-6, f"selisih maksimum {dual:.1e}")

        log(f"4/7 Model {FAMILY_LABELS[cfg.model_family]}: validasi silang bersarang berulang, pembanding, uji permutasi, dan model akhir")
        cv = nested_cv(fs.X, y, prep.groups, cfg)
        t = next(r for r in cv["table"] if r["selected"])
        log(f"    CV bersarang ({cv['repeats']} pengulangan): R2 {t['r2']:.3f}, RMSE {t['rmse']:.4f}, Spearman {t['spearman']:.3f}")
        for r in cv["table"]:
            log(f"      {r['label']:34s} R2 {r['r2']:7.3f}  RMSE {r['rmse']:.4f}")
        perm = permutation_test(fs.X, y, prep.groups, cfg) if cfg.permutations > 0 else None
        if perm:
            log(f"    uji permutasi: p = {perm['p_value']:.3f} dari {perm['n_perm']} permutasi")
        mdl, params, cv_rmse, train = fit_final(fs.X, y, prep.groups, cfg)
        boot = bootstrap_models(mdl, params, fs.X, y, prep.groups, cfg)
        vd = verdict(t["r2"], perm["p_value"] if perm else float("nan"), perm["n_perm"] if perm else 0)
        saran = advice(cv["table"], cfg.model_family)
        log(f"    status validitas model: {vd['label']}" + (f"\n    saran: {saran}" if saran else ""))
        final = {"model": mdl, "params": params, "cv_rmse": cv_rmse, "train": train, "enet": mdl.enet_params()}

        log("5/7 SHAP: faktor yang berpengaruh terhadap efisiensi")
        ex = explain(mdl, fs, cv["fold_models"], GROUPS)
        top = ", ".join(fs.factors[j].label for j in ex["order"][:3])
        log(f"    tiga faktor teratas: {top}")
        check("Aditivitas SHAP (jumlah kontribusi sama dengan prediksi)", ex["additivity_error"] < 1e-4, f"selisih maksimum {ex['additivity_error']:.1e}")

        log("6/7 Genetic Algorithm: rekomendasi per RMU dan kombinasi optimal global")
        opt = Optimizer(mdl, fs, cfg, boot)
        per = recommend_all(opt, ex["phi"], ex["rank_of"], cfg, log)
        gp = global_profile(opt, cfg, ex["rank_of"])
        prio = priority_table(opt, per, len(per), ex["rank_of"])
        deltas = np.array([r["delta"] for r in per])
        check("GA tidak menurunkan prediksi efisiensi", bool((deltas >= -1e-9).all()), f"rata-rata kenaikan {deltas.mean():.4f}")
        check("Jumlah perubahan GA dalam batas", max(len(r["changes"]) for r in per) <= cfg.ga_max_changes)

        log("7/7 Menyusun keluaran")
        versions = {"python": platform.python_version(), "numpy": np.__version__}
        for mod in ("pandas", "scipy", "sklearn", "xgboost"):
            versions[mod] = __import__(mod).__version__
        payload = build_payload(cfg=cfg, prep=prep, fs=fs, dea=dea, dea_inputs=inputs, dea_outputs=outputs, cv=cv, perm=perm,
                                final=final, verdict=vd, advice=saran, ex=ex, gp=gp, per=per, prio=prio, opt=opt, factor_defs=factor_defs(cfg.labor_features),
                                checks=checks, versions=versions, runtime=time.time() - t0,
                                generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        size = write_json(payload, cfg.output_path)
        log(f"    ditulis: {cfg.output_path} ({size / 1024:.0f} KB) dalam {time.time() - t0:.0f} detik")
    except (FileNotFoundError, ValueError) as e:
        log(f"\nGagal: {e}")
        return 1
    return 0 if all(c["ok"] for c in checks) else 2


if __name__ == "__main__":
    sys.exit(main())
