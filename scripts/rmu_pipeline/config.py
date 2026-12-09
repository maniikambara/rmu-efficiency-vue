"""Konfigurasi default pipeline efisiensi dan optimasi RMU."""
from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = ROOT / "data" / "data_simulasi_kuesioner_RMU_.xlsx"
DEFAULT_SHEET = "Data_100_RMU"
DEFAULT_OUTPUT = ROOT / "public" / "data.json"


@dataclass
class Config:
    # Berkas
    input_path: str = str(DEFAULT_INPUT)
    sheet: str = DEFAULT_SHEET
    output_path: str = str(DEFAULT_OUTPUT)
    reference_year: int = 2026      # tahun acuan untuk menghitung umur RMU dan umur mesin
    seed: int = 42

    # Penyamaan satuan dan definisi variabel DEA
    musim_per_tahun: float = 1.0    # faktor pengali GKP (ton/musim) menjadi ton/tahun
    labor_source: str = "gender_kinship"   # gender_kinship | payment | time | max
    head_rice_as: str = "percent"   # percent (persentase beras kepala) | volume (ton beras kepala)
    labor_features: str = "share"   # fitur kualifikasi tenaga kerja: share (rasio terhadap total) | count (jumlah orang)

    # DEA
    dea_rts: str = "vrs"            # vrs (BCC) | crs (CCR)
    dea_orientation: str = "input"  # input | output
    dea_tol: float = 1e-6
    class_high: float = 0.90        # batas "cukup efisien"
    class_mid: float = 0.80         # batas "kurang efisien"

    # Model dan validasi
    model_family: str = "blend"    # blend (XGBoost + Elastic Net) | xgboost | enet
    cv_repeats: int = 3             # pengulangan validasi silang bersarang
    cv_outer: int = 5
    cv_inner: int = 3
    search_iter: int = 30
    permutations: int = 50
    n_jobs: int = 1

    # Genetic Algorithm (per RMU)
    ga_pop: int = 80
    ga_generations: int = 60
    ga_patience: int = 20
    ga_max_changes: int = 5
    ga_change_penalty: float = 0.005   # pengurangan fitness per satuan biaya perubahan
    ga_tournament: int = 3
    ga_crossover: float = 0.85
    ga_elite: int = 3
    ga_renew_min_age: int = 5          # mesin berumur kurang dari ini tidak disarankan diganti
    ga_bound_lo: float = 5.0           # persentil batas bawah gen numerik
    ga_bound_hi: float = 95.0          # persentil batas atas gen numerik
    ga_boot: int = 15                  # jumlah model bootstrap untuk ketidakpastian rekomendasi
    ga_kappa: float = 0.5              # pengali simpangan baku pada batas bawah kenaikan (0 menonaktifkan)
    ga_max_step: float = 0.5           # perubahan numerik maksimum, sebagai pecahan rentang persentil data
    # Genetic Algorithm (kombinasi optimal global, tanpa batas jumlah perubahan)
    ga_global_pop: int = 200
    ga_global_generations: int = 150

    def to_dict(self) -> dict:
        d = asdict(self)
        d["input_path"] = Path(self.input_path).name
        d["output_path"] = Path(self.output_path).name
        return d

    def quick(self) -> "Config":
        """Versi cepat untuk uji coba: pencarian dan GA diperkecil."""
        self.search_iter = 8
        self.cv_repeats = 1
        self.ga_boot = 6
        self.permutations = 10
        self.ga_pop = 40
        self.ga_generations = 25
        self.ga_patience = 8
        self.ga_global_pop = 80
        self.ga_global_generations = 40
        return self
