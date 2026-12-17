"""Olay (nöbet) düzeyinde değerlendirme: epok kararlarından alarm üretimi, nöbet yakalama, gecikme, yanlış alarm.

03_siniflandirma.py, 11_derin_ogrenme.py ve web paneli aynı tanımı kullanır.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import istatistik_araclari as ia
from ortak import EPOK_SN

K_ARDISIK = 2  # alarm için ardışık pozitif epok sayısı (2 x 4 sn = 8 sn)


def alarmlar(d: pd.DataFrame, tahmin: np.ndarray, k: int = K_ARDISIK):
    """Her dosyada ardışık >= k pozitif epok -> alarm olayı. (baslangic_sn, alarm_ani_sn, bitis_sn)"""
    sonuc = {}
    d = d.assign(p=tahmin)
    for dosya, g in d.groupby("dosya"):
        g = g.sort_values("epok")
        ep = g["epok"].to_numpy()
        p = g["p"].to_numpy()
        olaylar, i = [], 0
        while i < len(ep):
            if p[i] == 1:
                j = i
                while j + 1 < len(ep) and p[j + 1] == 1 and ep[j + 1] - ep[j] <= 2:  # tek epokluk boşluğa (geçiş) tolerans
                    j += 1
                if j - i + 1 >= k:
                    olaylar.append((ep[i] * EPOK_SN, ep[i + k - 1] * EPOK_SN + EPOK_SN, ep[j] * EPOK_SN + EPOK_SN))
                i = j + 1
            else:
                i += 1
        sonuc[dosya] = olaylar
    return sonuc


def olay_degerlendir(d: pd.DataFrame, tahmin: np.ndarray, nb: pd.DataFrame, k: int = K_ARDISIK):
    """d: epok tablosu (hasta, dosya, epok, y), tahmin: 0/1, nb: nöbet tablosu (dosya, baslangic_sn, bitis_sn)."""
    al = alarmlar(d, tahmin, k)
    nb = nb[nb.dosya.isin(d["dosya"].unique())]
    tespit, gecikme, yanlis = 0, [], 0
    for dosya, olaylar in al.items():
        nobetler = nb[nb.dosya == dosya][["baslangic_sn", "bitis_sn"]].to_numpy()
        kullanilan = set()
        for (sb, se) in nobetler:
            ust = [o for o in olaylar if o[0] < se and o[2] > sb]
            if ust:
                tespit += 1
                gecikme.append(max(0.0, min(o[1] for o in ust) - sb))
                kullanilan.update(ust)
        yanlis += sum(1 for o in olaylar if o not in kullanilan)
    nonik_saat = (d["y"] == 0).sum() * EPOK_SN / 3600
    n_nobet = len(nb)
    return {"tespit_edilen": tespit, "nobet_sayisi": n_nobet, "olay_duyarliligi": tespit / max(n_nobet, 1),
            "olay_duyarliligi_ga": ia.wilson(tespit, n_nobet) if n_nobet else (np.nan, np.nan),
            "medyan_gecikme_sn": float(np.median(gecikme)) if gecikme else np.nan,
            "gecikme_q1": float(np.percentile(gecikme, 25)) if gecikme else np.nan,
            "gecikme_q3": float(np.percentile(gecikme, 75)) if gecikme else np.nan,
            "yanlis_alarm": yanlis, "yanlis_alarm_saat": yanlis / nonik_saat,
            "yanlis_alarm_24s": 24 * yanlis / nonik_saat}
