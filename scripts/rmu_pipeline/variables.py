"""Registri variabel: peran kolom (DEA, fitur XGBoost, dikecualikan) dan definisi faktor.

Satu "faktor" adalah satuan interpretasi SHAP dan satuan keputusan GA. Faktor numerik dan biner
memiliki satu kolom model, faktor kategorik di-one-hot, dan faktor teknologi memiliki dua kolom
(ada/tidak dan umur mesin).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np
import pandas as pd

from .raw_columns import RAW_COLUMNS

# ---------------------------------------------------------------- utilitas teks

def norm_text(s) -> str:
    s = str(s).lower().replace("\u00b2", "2")
    s = re.sub(r"[^0-9a-z]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


MONTH3 = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "mei": 5, "may": 5, "jun": 6, "jul": 7,
          "agu": 8, "agt": 8, "aug": 8, "sep": 9, "okt": 10, "oct": 10, "nov": 11, "des": 12, "dec": 12}


def match_labels(s: pd.Series, categories) -> pd.Series:
    """Samakan teks kategori dengan label baku; label tak dikenal dipertahankan apa adanya."""
    canon = {norm_text(c): c for c in categories}

    def one(v):
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return np.nan
        t = norm_text(v)
        if not t:
            return np.nan
        if t in canon:
            return canon[t]
        for nt, c in canon.items():
            if len(t) >= 4 and (nt in t or t in nt):
                return c
        return str(v).strip()

    return s.map(one)


# ---------------------------------------------------------------- kelompok dan DEA

GROUPS = [
    ("profil", "Profil RMU", "#888780"),
    ("sdm", "Kualifikasi tenaga kerja", "#1D9E75"),
    ("penanganan_gabah", "Penanganan gabah", "#BA7517"),
    ("teknologi", "Teknologi dan umur mesin", "#378ADD"),
    ("pergudangan", "Pergudangan", "#9966CC"),
    ("rantai_pasok", "Rantai pasok", "#D85A30"),
    ("kerja_sama", "Kerja sama", "#E91E63"),
    ("modal", "Modal pinjaman", "#00A3B4"),
]
GROUP_LABEL = {k: v for k, v, _ in GROUPS}


def dea_spec(cfg):
    kepala_unit = "ton/tahun" if cfg.head_rice_as == "volume" else "%"
    inputs = [("gkp", "GKP", "ton/tahun"), ("tenaga_kerja", "Tenaga kerja", "orang"),
              ("energi", "Energi dan bahan bakar", "Rp juta"),
              ("kapasitas_mesin", "Kapasitas mesin giling", "ton beras/jam"),
              ("aset", "Aset tetap", "Rp juta")]
    outputs = [("beras", "Produksi beras", "ton/tahun"), ("beras_kepala", "Beras kepala", kepala_unit),
               ("penerimaan", "Penerimaan usaha", "Rp juta/tahun")]
    return inputs, outputs


DEA_IN_RAW = {"gkp_ton": "GKP", "tk_pria_dalam": "Tenaga kerja", "tk_pria_luar": "Tenaga kerja",
              "tk_wanita_luar": "Tenaga kerja", "tk_wanita_dalam": "Tenaga kerja",
              "energi_rp": "Energi dan bahan bakar", "kap_giling": "Kapasitas mesin giling",
              "aset_tetap": "Aset tetap"}
DEA_OUT_RAW = {"beras_bahan_ton": "Produksi beras", "beras_medium_ton": "Produksi beras",
               "beras_premium_ton": "Produksi beras", "pct_beras_kepala": "Beras kepala",
               "penerimaan_rp": "Penerimaan usaha"}
DEA_REQUIRED_RAW = ["id"] + list(DEA_IN_RAW) + list(DEA_OUT_RAW)

# ---------------------------------------------------------------- definisi faktor

@dataclass
class FactorDef:
    key: str
    label: str
    group: str
    kind: str                      # numeric | binary | category | tech
    unit: str = ""
    fmt: str = "num"               # num | int | pct | frac | rp | bulan
    controllable: bool = False
    direction: str = "both"        # both | up | down (arah perubahan yang diizinkan pada GA)
    cost: int = 1                  # bobot biaya perubahan: 1 rendah, 2 sedang, 3 tinggi
    uses: tuple = ()               # kunci kolom mentah yang dipakai
    categories: tuple = ()
    build: Optional[Callable] = None


CAT_PEMBAYARAN = ("Tunai", "Transfer", "Tempo", "Kombinasi")
CAT_GUDANG = ("Gudang tertutup", "Semi-terbuka", "Terbuka", "Lainnya")
CAT_KONSUMEN = ("Rumah tangga", "Pedagang, hotel/restoran", "Industri", "Lembaga pemerintah")
CAT_PENGERINGAN = ("Tidak mengeringkan", "Penjemuran", "Dryer mekanis", "Kombinasi")

BELI = ["beli_petani", "beli_pengepul_dalam", "beli_pengepul_luar", "beli_rmu_dalam", "beli_rmu_luar", "beli_penebas"]
JUAL = ["jual_distributor", "jual_rmu", "jual_pedagang_besar", "jual_pedagang_kecil", "jual_konsumen"]


def _raw(k):
    return lambda d, c: d[k]


def _age(k):
    return lambda d, c: (c.reference_year - d[k]).where(d[k] > 0).clip(lower=0)


def _share(num, den):
    def f(d, c):
        n = d[list(num)].sum(axis=1, min_count=1)
        m = d[list(den)].sum(axis=1, min_count=1)
        return (n / m.where(m > 0)).clip(0, 1)
    return f


def channel_volume(d, ch):
    """Volume saluran; dianggap 0 bila RMU menjawab Tidak pada saluran tersebut."""
    return d[f"{ch}_t"].where(~(d[f"{ch}_f"] == 0), 0.0)


def _chan_share(chs, ch):
    def f(d, c):
        tot = pd.concat([channel_volume(d, x) for x in chs], axis=1).sum(axis=1, min_count=1)
        return (channel_volume(d, ch) / tot.where(tot > 0)).clip(0, 1)
    return f


def _chan_count(chs):
    def f(d, c):
        v = pd.concat([channel_volume(d, x) for x in chs], axis=1)
        return (v > 0).sum(axis=1).astype(float).where(v.notna().any(axis=1))
    return f


def _tech(flag_key, year_key):
    def f(d, c):
        year = d[year_key]
        use = d[flag_key] if flag_key else (year > 0).astype(float).where(year.notna())
        age = (c.reference_year - year).clip(lower=0).where((use == 1) & (year > 0))
        return use, age
    return f


def _metode_pengeringan(d, c):
    m = match_labels(d["metode_pengeringan"], CAT_PENGERINGAN[1:])
    return m.where(~(d["pengeringan_ya"] == 0), "Tidak mengeringkan")


def _nilai_pinjaman(d, c):
    amt = d["pinjaman_rp"] / 1e6
    flag = d["pinjaman_f"]
    out = amt.where(flag != 0, 0.0)
    return out.where(~((flag == 1) & (amt.fillna(0) <= 0)), np.nan)


def _nilai_jaminan(d, c):
    return (d["jaminan_rp"] / 1e6).where(d["pinjaman_f"] != 0, 0.0)


def _silo_cap(cap_key, year_key):
    return lambda d, c: d[cap_key].where(~(d[year_key] == 0), 0.0)


def factor_defs(labor: str = "share") -> list:
    F = FactorDef
    f = []
    # --- Profil RMU
    f += [F("umur_rmu", "Umur RMU", "profil", "numeric", "tahun", "int", uses=("tahun_berdiri",), build=_age("tahun_berdiri")),
          F("luas_lahan", "Luas lahan RMU", "profil", "numeric", "m\u00b2", "int", uses=("luas_lahan",), build=_raw("luas_lahan"))]
    # --- Kualifikasi tenaga kerja (rasio, agar tidak mengulang total tenaga kerja pada DEA)
    if labor == "count":
        f += [F("jml_terampil", "Jumlah tenaga kerja terampil", "sdm", "numeric", "orang", "int", True, "up", 2,
                ("tk_terampil",), build=_raw("tk_terampil")),
              F("jml_tersertifikasi", "Jumlah tenaga kerja tersertifikasi", "sdm", "numeric", "orang", "int", True, "up", 2,
                ("tk_tersertifikasi",), build=_raw("tk_tersertifikasi"))]
    else:
        f += [F("pangsa_terampil", "Pangsa tenaga kerja terampil", "sdm", "numeric", "", "frac", True, "up", 2,
                ("tk_terampil",), build=_share(["tk_terampil"], ["tk_total"])),
              F("pangsa_tersertifikasi", "Pangsa tenaga kerja tersertifikasi", "sdm", "numeric", "", "frac", True, "up", 2,
                ("tk_tersertifikasi",), build=_share(["tk_tersertifikasi"], ["tk_total"]))]
    f += [F("pangsa_bulanan", "Pangsa tenaga kerja dibayar bulanan", "sdm", "numeric", "", "frac", True, "both", 2,
            ("tk_bulanan", "tk_borongan"), build=_share(["tk_bulanan"], ["tk_bulanan", "tk_borongan"])),
          F("pangsa_paruh_waktu", "Pangsa tenaga kerja paruh waktu", "sdm", "numeric", "", "frac", True, "both", 2,
            ("tk_paruh_waktu", "tk_penuh_waktu"), build=_share(["tk_paruh_waktu"], ["tk_paruh_waktu", "tk_penuh_waktu"]))]
    # --- Penanganan gabah
    f += [F("ukur_kadar_air", "Pengukuran kadar air gabah", "penanganan_gabah", "binary", controllable=True, direction="up",
            uses=("ukur_kadar_air",), build=_raw("ukur_kadar_air")),
          F("kadar_air_gabah", "Kadar air gabah", "penanganan_gabah", "numeric", "%", "num", uses=("kadar_air_gabah",), build=_raw("kadar_air_gabah")),
          F("ukur_gabah_hampa", "Pengukuran gabah hampa", "penanganan_gabah", "binary", controllable=True, direction="up",
            uses=("ukur_gabah_hampa",), build=_raw("ukur_gabah_hampa")),
          F("gabah_hampa", "Gabah hampa", "penanganan_gabah", "numeric", "%", "num", uses=("gabah_hampa",), build=_raw("gabah_hampa")),
          F("catat_waktu_panen", "Pencatatan waktu panen", "penanganan_gabah", "binary", controllable=True, direction="up",
            uses=("catat_waktu_panen",), build=_raw("catat_waktu_panen")),
          F("bulan_panen_tinggi", "Bulan panen tertinggi", "penanganan_gabah", "numeric", "", "bulan",
            uses=("bulan_panen_tinggi",), build=_raw("bulan_panen_tinggi")),
          F("bulan_panen_rendah", "Bulan panen terendah", "penanganan_gabah", "numeric", "", "bulan",
            uses=("bulan_panen_rendah",), build=_raw("bulan_panen_rendah")),
          F("metode_pengeringan", "Metode pengeringan", "penanganan_gabah", "category", controllable=True, cost=2,
            uses=("pengeringan_ya", "metode_pengeringan"), categories=CAT_PENGERINGAN, build=_metode_pengeringan),
          F("kap_terima_hari", "Kapasitas penerimaan gabah", "penanganan_gabah", "numeric", "ton/hari", "num",
            uses=("kap_terima_hari",), build=_raw("kap_terima_hari"))]
    # --- Teknologi dan umur mesin (gen GA: pasang baru atau peremajaan)
    tech = [("dryer", "Dryer", "dryer_f", "dryer_th", 3), ("husker", "Husker hidrolis", "husker_f", "husker_th", 3),
            ("poles1", "Poles batu 1", "poles1_f", "poles1_th", 2), ("poles2", "Poles batu 2", "poles2_f", "poles2_th", 2),
            ("keby", "Poles keby", "keby_f", "keby_th", 2), ("separator", "Separator", "separator_f", "separator_th", 2),
            ("grader", "Grader", "grader_f", "grader_th", 2), ("mixer", "Mixer", "mixer_f", "mixer_th", 2),
            ("colorsorter", "Color sorter", "colorsorter_f", "colorsorter_th", 3), ("kemas", "Mesin kemas", "kemas_f", "kemas_th", 2),
            ("timbang", "Jembatan timbang", "timbang_f", "timbang_th", 2),
            ("silo_beras", "Silo beras", None, "silo_beras_th", 3), ("silo_gabah", "Silo gabah", None, "silo_gabah_th", 3)]
    for k, label, fk, yk, cost in tech:
        uses = (fk, yk) if fk else (yk,)
        f.append(F(f"tek_{k}", label, "teknologi", "tech", "tahun", "int", True, "up", cost, uses, build=_tech(fk, yk)))
    # --- Pergudangan
    f += [F("kap_gudang_gkp", "Kapasitas gudang GKP", "pergudangan", "numeric", "ton", "num", uses=("kap_gudang_gkp",), build=_raw("kap_gudang_gkp")),
          F("jenis_gudang", "Jenis gudang penyimpanan gabah", "pergudangan", "category", controllable=True, cost=3,
            uses=("jenis_gudang",), categories=CAT_GUDANG, build=lambda d, c: match_labels(d["jenis_gudang"], CAT_GUDANG)),
          F("kap_gudang_beras", "Kapasitas gudang beras", "pergudangan", "numeric", "ton", "num", uses=("kap_gudang_beras",), build=_raw("kap_gudang_beras")),
          F("luas_gudang_gkp", "Luas gudang GKP", "pergudangan", "numeric", "m\u00b2", "int", uses=("luas_gudang_gkp",), build=_raw("luas_gudang_gkp")),
          F("luas_gudang_beras", "Luas gudang beras", "pergudangan", "numeric", "m\u00b2", "int", uses=("luas_gudang_beras",), build=_raw("luas_gudang_beras")),
          F("umur_simpan_beras", "Umur simpan beras maksimal", "pergudangan", "numeric", "hari", "int", uses=("umur_simpan_beras",), build=_raw("umur_simpan_beras")),
          F("umur_simpan_gkp", "Umur simpan GKP maksimal", "pergudangan", "numeric", "hari", "int", uses=("umur_simpan_gkp",), build=_raw("umur_simpan_gkp")),
          F("umur_simpan_gkg", "Umur simpan GKG maksimal", "pergudangan", "numeric", "hari", "int", uses=("umur_simpan_gkg",), build=_raw("umur_simpan_gkg")),
          F("kap_silo_beras", "Kapasitas silo beras", "pergudangan", "numeric", "ton", "num", uses=("kap_silo_beras", "silo_beras_th"),
            build=_silo_cap("kap_silo_beras", "silo_beras_th")),
          F("kap_silo_gabah", "Kapasitas silo gabah", "pergudangan", "numeric", "ton GKG", "num", uses=("kap_silo_gabah", "silo_gabah_th"),
            build=_silo_cap("kap_silo_gabah", "silo_gabah_th"))]
    # --- Rantai pasok
    beli_lbl = {"beli_petani": "petani", "beli_pengepul_dalam": "pengepul dalam pulau", "beli_pengepul_luar": "pengepul luar pulau",
                "beli_rmu_dalam": "RMU dalam pulau", "beli_rmu_luar": "RMU luar pulau", "beli_penebas": "penebas"}
    for ch in BELI:
        f.append(F(f"ps_{ch[5:]}", f"Pangsa pembelian gabah dari {beli_lbl[ch]}", "rantai_pasok", "numeric", "", "frac",
                   uses=(f"{ch}_f", f"{ch}_t"), build=_chan_share(BELI, ch)))
    f.append(F("saluran_beli", "Jumlah saluran pembelian gabah", "rantai_pasok", "numeric", "saluran", "int",
               uses=tuple(x for ch in BELI for x in (f"{ch}_f", f"{ch}_t")), build=_chan_count(BELI)))
    jual_lbl = {"jual_distributor": "distributor", "jual_rmu": "sesama RMU", "jual_pedagang_besar": "pedagang besar",
                "jual_pedagang_kecil": "pedagang kecil", "jual_konsumen": "konsumen"}
    for ch in JUAL:
        f.append(F(f"pj_{ch[5:]}", f"Pangsa penjualan beras ke {jual_lbl[ch]}", "rantai_pasok", "numeric", "", "frac",
                   uses=(f"{ch}_f", f"{ch}_t"), build=_chan_share(JUAL, ch)))
    f.append(F("saluran_jual", "Jumlah saluran penjualan beras", "rantai_pasok", "numeric", "saluran", "int",
               uses=tuple(x for ch in JUAL for x in (f"{ch}_f", f"{ch}_t")), build=_chan_count(JUAL)))
    f += [F("beli_beras_rmu", "Membeli beras dari RMU lain untuk dijual kembali", "rantai_pasok", "binary", uses=("beli_beras_rmu_f",), build=_raw("beli_beras_rmu_f")),
          F("jenis_konsumen", "Jenis konsumen beras tertinggi", "rantai_pasok", "category", uses=("jenis_konsumen",), categories=CAT_KONSUMEN,
            build=lambda d, c: match_labels(d["jenis_konsumen"], CAT_KONSUMEN)),
          F("truk_gabah", "Jumlah truk pengangkut gabah", "rantai_pasok", "numeric", "unit", "int", uses=("truk_gabah",), build=_raw("truk_gabah")),
          F("pickup_gabah", "Jumlah pick-up pengangkut gabah", "rantai_pasok", "numeric", "unit", "int", uses=("pickup_gabah",), build=_raw("pickup_gabah")),
          F("kap_transport_gabah", "Kapasitas transportasi gabah", "rantai_pasok", "numeric", "ton", "num", uses=("kap_transport_gabah",), build=_raw("kap_transport_gabah")),
          F("truk_beras", "Jumlah truk pengangkut beras", "rantai_pasok", "numeric", "unit", "int", uses=("truk_beras",), build=_raw("truk_beras")),
          F("pickup_beras", "Jumlah pick-up pengangkut beras", "rantai_pasok", "numeric", "unit", "int", uses=("pickup_beras",), build=_raw("pickup_beras")),
          F("kap_transport_beras", "Kapasitas transportasi beras", "rantai_pasok", "numeric", "ton", "num", uses=("kap_transport_beras",), build=_raw("kap_transport_beras")),
          F("bayar_beli_gabah", "Sistem pembayaran pembelian gabah", "rantai_pasok", "category", controllable=True, cost=1,
            uses=("bayar_beli_gabah",), categories=CAT_PEMBAYARAN, build=lambda d, c: match_labels(d["bayar_beli_gabah"], CAT_PEMBAYARAN)),
          F("bayar_jual_beras", "Sistem pembayaran penjualan beras", "rantai_pasok", "category", controllable=True, cost=1,
            uses=("bayar_jual_beras",), categories=CAT_PEMBAYARAN, build=lambda d, c: match_labels(d["bayar_jual_beras"], CAT_PEMBAYARAN))]
    # --- Kerja sama
    kerja = [("petani", "individu petani"), ("poktan", "kelompok tani"), ("bumn", "BUMN"), ("bumd", "BUMD"),
             ("rmu", "sesama RMU"), ("koperasi", "koperasi")]
    for k, lbl in kerja:
        f.append(F(f"kerjasama_{k}", f"Kerja sama dengan {lbl}", "kerja_sama", "binary", controllable=True, direction="up", cost=2,
                   uses=(f"kerjasama_{k}",), build=_raw(f"kerjasama_{k}")))
    # --- Modal pinjaman
    f += [F("nilai_pinjaman", "Nilai pinjaman atau kredit usaha", "modal", "numeric", "Rp juta", "num", True, "both", 3,
            ("pinjaman_f", "pinjaman_rp"), build=_nilai_pinjaman),
          F("nilai_jaminan", "Nilai jaminan pinjaman", "modal", "numeric", "Rp juta", "num", uses=("pinjaman_f", "jaminan_rp"), build=_nilai_jaminan)]
    return f


# ---------------------------------------------------------------- peran kolom mentah

_R_MESIN = "Kapasitas mesin sudah diwakili KAPASITAS_MESIN pada DEA"
_R_DUP = "Duplikat konstruk; versi kelompok Pergudangan yang dipakai"
_R_HARGA = "Harga pasar dan komponen penerimaan, bukan faktor operasional yang dapat diubah RMU"
_R_BIAYA = "Agregat biaya produksi yang memuat energi (input DEA), berpotensi bocor ke target"
_R_MODAL = "Di luar fitur modal pinjaman yang diusulkan; arus kas dan aset lancar bersifat endogen terhadap kinerja"
_R_OPT = "Kelompok Optimasi (mutu dan hasil produksi) merupakan keluaran, bukan faktor penjelas"
_R_PEND = "Duplikat Total penerimaan usaha (output DEA)"
_EXCLUDED = {}
for _k in ["dryer", "husker", "poles1", "poles2", "keby", "separator", "grader", "mixer", "colorsorter", "kemas", "timbang"]:
    _EXCLUDED[f"kap_{_k}"] = _R_MESIN
_EXCLUDED["kap_dryer_input"] = _R_MESIN
_EXCLUDED["kap_gudang_gkp_input"] = _R_DUP
for _k in ["harga_beras_bahan", "harga_beras_medium", "harga_beras_premium", "harga_dedak", "harga_sekam_segar", "harga_sekam_bakar", "harga_beli_gkp"]:
    _EXCLUDED[_k] = _R_HARGA
_EXCLUDED["biaya_produksi_rp"] = _R_BIAYA
for _k in ["arus_kas", "aset_lancar", "piutang_rp"]:
    _EXCLUDED[_k] = _R_MODAL
for _k in ["varietas", "derajat_sosoh", "whiteness", "kadar_air_beras", "pct_menir", "pct_patah", "dedak_ton", "dedak_pct",
           "sekam_ton", "sekam_pct", "sekam_bakar_ton", "sekam_bakar_pct"]:
    _EXCLUDED[_k] = _R_OPT
_EXCLUDED["pendapatan_rp"] = _R_PEND


def raw_roles(factors: list) -> list:
    uses_map = {}
    for fd in factors:
        for k in fd.uses:
            uses_map.setdefault(k, []).append(fd)
    out = []
    for key, kind, header in RAW_COLUMNS:
        if key == "id":
            role, group, note = "id", "id", "Pengenal RMU"
        elif key in DEA_IN_RAW:
            role, group, note = "dea_input", "dea", f"Input DEA: {DEA_IN_RAW[key]}"
        elif key in DEA_OUT_RAW:
            role, group, note = "dea_output", "dea", f"Output DEA: {DEA_OUT_RAW[key]}"
        elif key in uses_map:
            role, group = "fitur", uses_map[key][0].group
            note = "; ".join(fd.label for fd in uses_map[key])
        else:
            role, group = "dikecualikan", "dikecualikan"
            note = _EXCLUDED.get(key, "Tidak termasuk kelompok fitur yang diusulkan")
        out.append({"key": key, "header": header, "kind": kind, "role": role, "group": group, "note": note})
    return out
