"""Pembacaan, pembersihan data, dan penyamaan satuan kuesioner RMU."""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .raw_columns import RAW_COLUMNS
from .variables import (BELI, DEA_IN_RAW, DEA_REQUIRED_RAW, JUAL, MONTH3, channel_volume,
                        dea_spec, norm_text)

TRUE_TOKENS = {"1", "ya", "y", "yes", "true", "benar", "ada"}
FALSE_TOKENS = {"0", "tidak", "t", "no", "false", "salah", "tidak ada"}
NA_TOKENS = {"", "-", "na", "n/a", "nan", "null", "none", "tidak tahu"}
MACHINES = ["dryer", "husker", "poles1", "poles2", "keby", "separator", "grader", "mixer", "colorsorter", "kemas", "timbang"]


# ------------------------------------------------------------------ konversi nilai

def to_number(v):
    if v is None:
        return np.nan
    if isinstance(v, (bool, np.bool_)):
        return float(v)
    if isinstance(v, (int, float, np.integer, np.floating)):
        return float(v)
    s = str(v).strip().lower()
    if s in NA_TOKENS:
        return np.nan
    s = re.sub(r"(rp|%|\s)", "", s)
    if re.fullmatch(r"[-+]?\d{1,3}(\.\d{3})+(,\d+)?", s):        # 1.234.567 atau 1.234,5
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"[-+]?\d{1,3}(,\d{3})+(\.\d+)?", s):      # 1,234,567 atau 1,234.5
        s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return np.nan


def to_flag(v):
    if v is None:
        return np.nan
    if isinstance(v, (bool, np.bool_)):
        return float(v)
    if isinstance(v, (int, float, np.integer, np.floating)):
        if np.isnan(v):
            return np.nan
        return 1.0 if v > 0 else 0.0 if v == 0 else np.nan
    s = str(v).strip().lower()
    if s in TRUE_TOKENS:
        return 1.0
    if s in FALSE_TOKENS:
        return 0.0
    return np.nan


def to_month(v):
    x = to_number(v)
    if not np.isnan(x):
        return float(x) if 1 <= x <= 12 else np.nan
    return float(MONTH3.get(norm_text(v)[:3], np.nan))


def parse_series(s: pd.Series, kind: str, key: str, notes: list) -> pd.Series:
    if kind in ("text", "id"):
        return s.map(lambda v: np.nan if v is None or (isinstance(v, float) and np.isnan(v)) or str(v).strip() == "" else str(v).strip())
    fn = {"flag": to_flag, "month": to_month}.get(kind, to_number)
    out = s.map(fn).astype(float)
    if kind == "num":
        bad = int((out < 0).sum())
        if bad:
            notes.append(f"{bad} nilai negatif pada '{key}' dianggap tidak valid (kosong)")
        out = out.where(~(out < 0))
    elif kind == "year":
        out = out.where((out == 0) | ((out >= 1900) & (out <= 2100)))
    elif kind == "pct":
        vals = out.dropna()
        if len(vals) >= 5 and vals.max() > 0 and vals.quantile(0.95) <= 1.0:
            out = out * 100
            notes.append(f"Skala persen pada '{key}' disesuaikan dari pecahan 0-1 menjadi 0-100")
        out = out.where((out >= 0) & (out <= 100))
    return out


# ------------------------------------------------------------------ pembacaan berkas

def read_csv_auto(p: Path) -> pd.DataFrame:
    """Baca CSV dengan pemisah yang paling banyak cocok dengan header kuesioner (header memuat koma, jadi sniffing biasa keliru)."""
    expected = {norm_text(h) for _, _, h in RAW_COLUMNS}
    best_sep, best_hits = ",", -1
    for sep in (";", ",", "\t", "|"):
        try:
            cols = pd.read_csv(p, sep=sep, encoding="utf-8-sig", nrows=0).columns
        except Exception:
            continue
        hits = sum(norm_text(c) in expected for c in cols)
        if hits > best_hits:
            best_sep, best_hits = sep, hits
    return pd.read_csv(p, sep=best_sep, encoding="utf-8-sig")


def load_table(path: str, sheet: str):
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Berkas data tidak ditemukan: {p}")
    synthetic = "simulasi" in p.name.lower() or "sintetis" in p.name.lower()
    if p.suffix.lower() == ".csv":
        df = read_csv_auto(p)
    else:
        xl = pd.ExcelFile(p)
        if sheet not in xl.sheet_names:
            raise ValueError(f"Sheet '{sheet}' tidak ditemukan. Sheet tersedia: {xl.sheet_names}")
        df = xl.parse(sheet)
        for name in xl.sheet_names:
            if name != sheet:
                txt = " ".join(xl.parse(name, header=None).astype(str).to_numpy().ravel().tolist()).lower()
                synthetic = synthetic or "simulasi" in txt or "sintetis" in txt
    df = df.dropna(how="all").dropna(axis=1, how="all").reset_index(drop=True)
    df.columns = [str(c).strip() for c in df.columns]
    return df, synthetic


def map_columns(df: pd.DataFrame):
    actual = {norm_text(c): c for c in df.columns}
    used, mapping, fuzzy, missing = set(), {}, [], []
    for key, _, header in RAW_COLUMNS:
        n = norm_text(header)
        if n in actual and actual[n] not in used:
            mapping[key] = actual[n]
            used.add(actual[n])
    for key, _, header in RAW_COLUMNS:
        if key in mapping:
            continue
        cand = [n for n in actual if actual[n] not in used]
        close = difflib.get_close_matches(norm_text(header), cand, n=1, cutoff=0.90)
        if close:
            mapping[key] = actual[close[0]]
            used.add(actual[close[0]])
            fuzzy.append({"harapan": header, "ditemukan": actual[close[0]]})
        else:
            missing.append(key)
    req = [k for k in missing if k in DEA_REQUIRED_RAW]
    if req:
        hdr = {k: h for k, _, h in RAW_COLUMNS}
        lines = []
        for k in req:
            sug = difflib.get_close_matches(norm_text(hdr[k]), list(actual), n=2, cutoff=0.5)
            lines.append(f"  - '{hdr[k]}'" + (f" (mirip: {[actual[s] for s in sug]})" if sug else ""))
        raise ValueError("Kolom wajib tidak ditemukan pada berkas:\n" + "\n".join(lines) +
                         "\nPeriksa teks header atau ubah scripts/rmu_pipeline/raw_columns.py.")
    return mapping, fuzzy, missing


# ------------------------------------------------------------------ penyamaan satuan

def derive(d: pd.DataFrame, cfg) -> None:
    gk = d[["tk_pria_dalam", "tk_pria_luar", "tk_wanita_luar", "tk_wanita_dalam"]].sum(axis=1, min_count=1)
    pay = d[["tk_bulanan", "tk_borongan"]].sum(axis=1, min_count=1)
    tim = d[["tk_paruh_waktu", "tk_penuh_waktu"]].sum(axis=1, min_count=1)
    d["_tk_gk"], d["_tk_pay"], d["_tk_time"] = gk, pay, tim
    if cfg.labor_source == "payment":
        d["tk_total"] = pay
    elif cfg.labor_source == "time":
        d["tk_total"] = tim
    elif cfg.labor_source == "max":
        d["tk_total"] = pd.concat([gk, pay, tim], axis=1).max(axis=1)
    else:
        d["tk_total"] = gk
    d["gkp_tahun"] = d["gkp_ton"] * cfg.musim_per_tahun                      # ton/musim -> ton/tahun
    d["beras_total"] = d[["beras_bahan_ton", "beras_medium_ton", "beras_premium_ton"]].sum(axis=1, min_count=1)
    d["kepala_ton"] = d["beras_total"] * d["pct_beras_kepala"] / 100
    d["energi_juta"] = d["energi_rp"] / 1e6                                    # Rp -> Rp juta
    d["aset_juta"] = d["aset_tetap"] / 1e6
    d["penerimaan_juta"] = d["penerimaan_rp"] / 1e6


def build_dea(d: pd.DataFrame, cfg):
    X = pd.DataFrame({"gkp": d["gkp_tahun"], "tenaga_kerja": d["tk_total"], "energi": d["energi_juta"],
                      "kapasitas_mesin": d["kap_giling"], "aset": d["aset_juta"]})
    kepala = d["kepala_ton"] if cfg.head_rice_as == "volume" else d["pct_beras_kepala"]
    Y = pd.DataFrame({"beras": d["beras_total"], "beras_kepala": kepala, "penerimaan": d["penerimaan_juta"]})
    A = pd.concat([X, Y], axis=1)
    bad = A.isna() | (A <= 0)
    valid = ~bad.any(axis=1)
    reasons = {int(i): [c for c in A.columns if bad.loc[i, c]] for i in A.index[~valid]}
    return A, valid, reasons


# ------------------------------------------------------------------ laporan kualitas

def quality_report(d, mapping, fuzzy, missing, cfg, A, valid, reasons, notes) -> dict:
    n = len(d)
    hdr = {k: h for k, _, h in RAW_COLUMNS}
    checks = []

    def add(key, label, count, total, detail="", info=False):
        sev = "ok" if count == 0 else ("info" if info else "warning")
        checks.append({"key": key, "label": label, "severity": sev, "count": int(count), "total": int(total), "detail": detail})

    mapped = [k for k in mapping if k != "id"]
    miss = d[mapped].isna()
    cols_missing = miss.sum().sort_values(ascending=False)
    top = [f"{hdr[k]} ({int(v)})" for k, v in cols_missing.head(5).items() if v > 0]
    add("missing", "Sel kosong pada kolom kuesioner", int(miss.to_numpy().sum()), miss.size,
        "Kolom terbanyak: " + "; ".join(top) if top else "")
    if missing:
        add("absent", "Kolom opsional tidak ada pada berkas", len(missing), len(RAW_COLUMNS),
            "Diisi kosong: " + "; ".join(hdr[k] for k in missing[:8]) + (" ..." if len(missing) > 8 else ""))
    if fuzzy:
        add("fuzzy", "Header dipetakan berdasarkan kemiripan teks", len(fuzzy), len(RAW_COLUMNS),
            "; ".join(f"'{x['harapan']}' -> '{x['ditemukan']}'" for x in fuzzy[:5]))
    const = [k for k in mapped if d[k].nunique(dropna=True) <= 1]
    add("constant", "Kolom konstan (tidak informatif, tidak dipakai sebagai fitur)", len(const), len(mapped),
        "; ".join(hdr[k] for k in const[:8]) + (" ..." if len(const) > 8 else ""), info=True)

    ok3 = d[["_tk_gk", "_tk_pay", "_tk_time"]].notna().all(axis=1)
    mism = ok3 & ~((d["_tk_gk"] == d["_tk_pay"]) & (d["_tk_pay"] == d["_tk_time"]))
    add("labor_partition", "Total tenaga kerja berbeda antar pengelompokan (gender dan keluarga, pembayaran, waktu kerja)",
        mism.sum(), ok3.sum(),
        f"Rata-rata total: gender dan keluarga {d['_tk_gk'].mean():.1f}, pembayaran {d['_tk_pay'].mean():.1f}, "
        f"waktu kerja {d['_tk_time'].mean():.1f}. DEA memakai sumber '{cfg.labor_source}'.")
    add("skilled_gt_total", "Tenaga kerja terampil melebihi total tenaga kerja", (d["tk_terampil"] > d["tk_total"]).sum(), n,
        "Pangsa dipotong pada 100 persen")
    add("cert_gt_skilled", "Tenaga kerja tersertifikasi melebihi tenaga kerja terampil", (d["tk_tersertifikasi"] > d["tk_terampil"]).sum(), n)

    purch = pd.concat([channel_volume(d, c) for c in BELI], axis=1).sum(axis=1, min_count=1)
    r = (purch - d["gkp_tahun"]).abs() / d["gkp_tahun"].where(d["gkp_tahun"] > 0)
    add("gkp_vs_purchase", "GKP berbeda lebih dari 5 persen dari jumlah pembelian per saluran", (r > 0.05).sum(), r.notna().sum(),
        f"GKP dikalikan {cfg.musim_per_tahun:g} musim per tahun untuk disamakan ke ton/tahun")
    sales = pd.concat([channel_volume(d, c) for c in JUAL], axis=1).sum(axis=1, min_count=1)
    r = (sales - d["beras_total"]).abs() / d["beras_total"].where(d["beras_total"] > 0)
    add("production_vs_sales", "Produksi beras berbeda lebih dari 10 persen dari jumlah penjualan per saluran", (r > 0.10).sum(), r.notna().sum(),
        "Penjualan tidak dipakai langsung pada model; hanya komposisi salurannya", info=True)
    yld = d["beras_total"] / d["gkp_tahun"].where(d["gkp_tahun"] > 0)
    add("yield", "Rendemen beras terhadap GKP di luar rentang 40 sampai 75 persen", ((yld < 0.40) | (yld > 0.75)).sum(), yld.notna().sum(),
        f"Rendemen rata-rata {yld.mean() * 100:.1f} persen" if yld.notna().any() else "")
    comp = d["pct_beras_kepala"] + d["pct_menir"] + d["pct_patah"]
    add("head_menir_patah", "Beras kepala, menir, dan patah tidak berjumlah 100 persen (toleransi 2 poin)", ((comp < 98) | (comp > 102)).sum(), comp.notna().sum(), info=True)
    same = (d["penerimaan_rp"] == d["pendapatan_rp"]) & d["penerimaan_rp"].notna()
    add("income_equals_revenue", "Total pendapatan identik dengan total penerimaan usaha", same.sum(), n,
        "Pendapatan tidak dipakai; penerimaan menjadi output DEA", info=True)
    add("cost_gt_revenue", "Biaya produksi melebihi penerimaan", (d["biaya_produksi_rp"] > d["penerimaan_rp"]).sum(), n, info=True)
    loan = ((d["pinjaman_f"] == 0) & (d["pinjaman_rp"] > 0)) | ((d["pinjaman_f"] == 1) & ~(d["pinjaman_rp"] > 0))
    add("loan_inconsistent", "Status pinjaman tidak sesuai nominal pinjaman", loan.sum(), n,
        "Status Tidak diutamakan (nominal 0); status Ya tanpa nominal dianggap tidak diketahui")
    dry = (d["pengeringan_ya"] == 0) & d["metode_pengeringan"].notna()
    add("drying_inconsistent", "Pengeringan Tidak tetapi metode pengeringan terisi", dry.sum(), n, "Dikodekan sebagai Tidak mengeringkan")
    silo = ((d["silo_beras_th"] == 0) & (d["kap_silo_beras"] > 0)) | ((d["silo_gabah_th"] == 0) & (d["kap_silo_gabah"] > 0))
    add("silo_capacity", "Kapasitas silo terisi padahal tidak ada silo (tahun pasang 0)", silo.sum(), n, "Kapasitas dianggap 0")
    for a, b, lbl in [("kap_gudang_gkp_input", "kap_gudang_gkp", "kapasitas gudang GKP"), ("kap_dryer_input", "kap_dryer", "kapasitas dryer")]:
        rel = (d[a] - d[b]).abs() / pd.concat([d[a], d[b]], axis=1).max(axis=1).where(lambda x: x > 0)
        add(f"dup_{b}", f"Dua isian {lbl} pada kuesioner berbeda lebih dari 20 persen", (rel > 0.2).sum(), rel.notna().sum(),
            "Hanya isian kelompok Pergudangan yang dipakai" if "gudang" in b else "Kapasitas mesin tidak dipakai sebagai fitur", info=True)
    yrs = [f"{m}_th" for m in MACHINES] + ["silo_beras_th", "silo_gabah_th"]
    before = sum(((d[y] > 0) & (d[y] < d["tahun_berdiri"])).astype(int) for y in yrs) > 0
    add("install_before_founded", "Tahun pemasangan mesin lebih awal dari tahun berdiri RMU", before.sum(), n, "Dapat berupa mesin bekas", info=True)
    after = sum((d[y] > cfg.reference_year).astype(int) for y in yrs) > 0
    add("install_after_reference", f"Tahun pemasangan melebihi tahun acuan {cfg.reference_year}", after.sum(), n)
    add("dea_invalid", "Baris dikeluarkan dari DEA karena variabel DEA kosong atau tidak positif", (~valid).sum(), n,
        "; ".join(f"{d.loc[i, 'id']}: {', '.join(v)}" for i, v in list(reasons.items())[:5]))
    flagged, per = np.zeros(n, dtype=bool), []
    for c in A.columns:
        q1, q3 = A[c].quantile(0.25), A[c].quantile(0.75)
        m = (A[c] > q3 + 3 * (q3 - q1)) | (A[c] < q1 - 3 * (q3 - q1))
        if m.sum():
            per.append(f"{c} ({int(m.sum())})")
        flagged |= m.to_numpy()
    add("dea_outliers", "Pencilan ekstrem pada variabel DEA (aturan IQR 3 kali)", flagged.sum(), n,
        "; ".join(per) + ". DEA peka terhadap pencilan; tinjau sebelum dipakai." if per else "", info=True)

    return {"summary": {"n_rows": int(n), "n_columns_mapped": len(mapped), "n_dea_valid": int(valid.sum()),
                        "n_dea_excluded": int((~valid).sum()), "missing_cells": int(miss.to_numpy().sum())},
            "checks": checks, "notes": notes}


# ------------------------------------------------------------------ titik masuk

@dataclass
class Prepared:
    d: pd.DataFrame        # data bersih untuk baris valid DEA (indeks 0..n-1)
    dea: pd.DataFrame      # variabel DEA untuk baris valid
    groups: np.ndarray     # ID asli, dipakai agar validasi silang tidak membocorkan RMU yang sama
    quality: dict
    synthetic: bool


def prepare(cfg) -> Prepared:
    df, synthetic = load_table(cfg.input_path, cfg.sheet)
    mapping, fuzzy, missing = map_columns(df)
    notes = []
    cols = {}
    for key, kind, _ in RAW_COLUMNS:
        s = df[mapping[key]] if key in mapping else pd.Series([np.nan] * len(df), index=df.index)
        cols[key] = parse_series(s, kind, key, notes)
    d = pd.DataFrame(cols).reset_index(drop=True)
    ids = d["id"].copy()
    ids = ids.where(ids.notna(), pd.Series([f"RMU_baris{i + 2}" for i in range(len(d))]))
    dup = int(ids.duplicated().sum())
    d["id_asli"] = ids
    if dup:
        notes.append(f"{dup} ID RMU berulang; kunci dibuat unik dengan akhiran urutan, dan validasi silang dikelompokkan per ID")
        ids = ids + ids.groupby(ids).cumcount().map(lambda i: "" if i == 0 else f"_{i + 1}")
    d["id"] = ids
    derive(d, cfg)
    A, valid, reasons = build_dea(d, cfg)
    quality = quality_report(d, mapping, fuzzy, missing, cfg, A, valid, reasons, notes)
    if dup:
        quality["checks"].insert(0, {"key": "duplicate_id", "label": "ID RMU berulang", "severity": "warning", "count": dup,
                                     "total": len(d), "detail": "Setiap baris diperlakukan sebagai satu DMU"})
    keep = valid.to_numpy()
    dv = d.loc[keep].reset_index(drop=True)
    quality["dea_excluded"] = [{"id": d.loc[i, "id"], "variabel": v} for i, v in reasons.items()]
    return Prepared(d=dv, dea=A.loc[keep].reset_index(drop=True), groups=dv["id_asli"].to_numpy(), quality=quality, synthetic=synthetic)
