"""Rekayasa fitur: faktor menjadi kolom model, pengodean kategori, dan metadata untuk SHAP dan GA."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .variables import factor_defs


@dataclass
class Factor:
    key: str
    label: str
    group: str
    kind: str                       # numeric | binary | category | tech
    unit: str
    fmt: str
    controllable: bool
    direction: str
    cost: int
    columns: list = field(default_factory=list)
    col_idx: list = field(default_factory=list)
    categories: list = field(default_factory=list)
    use_idx: int = -1               # kolom "ada" pada faktor tech
    age_idx: int = -1               # kolom "umur" pada faktor tech
    lo: float = float("nan")        # batas bawah dan atas gen numerik (persentil)
    hi: float = float("nan")

    def meta(self) -> dict:
        return {"key": self.key, "label": self.label, "group": self.group, "kind": self.kind, "unit": self.unit,
                "fmt": self.fmt, "controllable": self.controllable, "direction": self.direction, "cost": self.cost,
                "categories": self.categories, "columns": self.columns}


@dataclass
class FeatureSet:
    X: np.ndarray
    columns: list
    factors: list
    display: np.ndarray             # kode tampilan per faktor untuk plot dependensi
    dropped: list

    @property
    def factor_index(self) -> dict:
        return {f.key: i for i, f in enumerate(self.factors)}


def build_features(d: pd.DataFrame, cfg) -> FeatureSet:
    cols, names, factors, dropped, display = [], [], [], [], []
    for fd in factor_defs():
        raw = fd.build(d, cfg)
        fac = Factor(fd.key, fd.label, fd.group, fd.kind, fd.unit, fd.fmt, fd.controllable, fd.direction, fd.cost)
        new = []
        if fd.kind == "tech":
            use, age = (s.astype(float) for s in raw)
            tn = fd.key[4:]
            new = [("use", f"ada_{tn}", use), ("age", f"umur_{tn}", age)]
        elif fd.kind == "category":
            s = raw
            obs = list(s.dropna().unique())
            order = [c for c in fd.categories if c in obs] + sorted(c for c in obs if c not in fd.categories)
            if len(order) < 2:
                dropped.append({"key": fd.key, "label": fd.label, "alasan": "Hanya satu kategori atau kosong"})
                continue
            fac.categories = order
            new = [("cat", f"{fd.key}={c}", (s == c).astype(float).where(s.notna())) for c in order]
        else:
            new = [("val", fd.key, raw.astype(float))]
        keep = [(role, nm, sr) for role, nm, sr in new if sr.nunique(dropna=True) > 1]
        if not keep:
            dropped.append({"key": fd.key, "label": fd.label, "alasan": "Konstan atau kosong pada seluruh RMU"})
            continue
        for role, nm, sr in keep:
            idx = len(names)
            names.append(nm)
            cols.append(sr.to_numpy(dtype=float))
            fac.columns.append(nm)
            fac.col_idx.append(idx)
            if role == "use":
                fac.use_idx = idx
            elif role == "age":
                fac.age_idx = idx
        # kode tampilan: nilai (numerik, biner), indeks kategori, atau umur mesin (-1 bila tidak ada)
        if fd.kind == "category":
            block = np.column_stack([cols[i] for i in fac.col_idx])
            code = np.where(np.isnan(block).any(axis=1), np.nan, block.argmax(axis=1)).astype(float)
        elif fd.kind == "tech":
            use = new[0][2].to_numpy(dtype=float)
            age = new[1][2].to_numpy(dtype=float)
            code = np.where(use == 1, age, np.where(use == 0, -1.0, np.nan))
        else:
            code = cols[fac.col_idx[0]].copy()
        display.append(code)
        if fd.kind == "numeric":
            v = cols[fac.col_idx[0]]
            fac.lo, fac.hi = (float(x) for x in np.nanpercentile(v, [cfg.ga_bound_lo, cfg.ga_bound_hi]))
        factors.append(fac)
    X = np.column_stack(cols) if cols else np.empty((len(d), 0))
    return FeatureSet(X=X, columns=names, factors=factors, display=np.column_stack(display), dropped=dropped)
