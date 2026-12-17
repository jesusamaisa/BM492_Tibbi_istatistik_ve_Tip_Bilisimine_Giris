"""Projede kullanılan istatistiksel yardımcı fonksiyonlar.

- Wilson güven aralığı (oranlar için)
- 2x2 tanı testi tablosu ölçütleri (duyarlılık, özgüllük, PKD, NKD, PBO, NBO, DOR, RR, AR ...)
- DeLong yöntemi ile AUC varyansı / iki korelasyonlu AUC karşılaştırması
- Dunn post-hoc testi (Kruskal-Wallis sonrası)
- Cliff's delta (Mann-Whitney U'dan), Cohen's d
- Hosmer-Lemeshow uyum iyiliği testi
- Youden J ile optimal kesim noktası
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

Z95 = stats.norm.ppf(0.975)


# ---------------------------------------------------------------------------
# Oranlar
# ---------------------------------------------------------------------------
def wilson(k: float, n: float, alfa: float = 0.05) -> tuple[float, float]:
    """Wilson skor güven aralığı."""
    if n == 0:
        return (np.nan, np.nan)
    z = stats.norm.ppf(1 - alfa / 2)
    p = k / n
    payda = 1 + z**2 / n
    merkez = (p + z**2 / (2 * n)) / payda
    yari = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / payda
    return (max(0.0, merkez - yari), min(1.0, merkez + yari))


def tani_olcutleri(y_gercek: np.ndarray, y_test: np.ndarray) -> dict:
    """Ders notundaki 2x2 tablo düzeni:

                    Gerçek H+   Gerçek H-
        Test (+)      a (GP)      b (YP)
        Test (-)      c (YN)      d (GN)
    """
    y_gercek = np.asarray(y_gercek).astype(bool)
    y_test = np.asarray(y_test).astype(bool)
    a = int((y_test & y_gercek).sum())
    b = int((y_test & ~y_gercek).sum())
    c = int((~y_test & y_gercek).sum())
    d = int((~y_test & ~y_gercek).sum())
    n = a + b + c + d
    r = {"a_GP": a, "b_YP": b, "c_YN": c, "d_GN": d, "n": n}

    def oran(k, m, ad):
        r[ad] = k / m if m else np.nan
        r[ad + "_ga"] = wilson(k, m)

    oran(a, a + c, "duyarlilik")          # P(D)
    oran(d, b + d, "ozgulluk")            # P(Ö)
    oran(a, a + b, "pkd")                 # pozitif kestirim değeri (PPV)
    oran(d, c + d, "nkd")                 # negatif kestirim değeri (NPV)
    oran(a + d, n, "dogruluk")
    oran(a + c, n, "prevalans")
    # Ders notu tanımları: P(YP) = b/(a+b), P(YN) = c/(c+d)
    r["yp_orani_ders"] = b / (a + b) if (a + b) else np.nan
    r["yn_orani_ders"] = c / (c + d) if (c + d) else np.nan
    # Uluslararası literatür tanımları: FPR = 1-özgüllük, FNR = 1-duyarlılık
    r["fpr"] = 1 - r["ozgulluk"]
    r["fnr"] = 1 - r["duyarlilik"]
    se, sp = r["duyarlilik"], r["ozgulluk"]
    r["youden_j"] = se + sp - 1
    r["dengeli_dogruluk"] = (se + sp) / 2
    r["f1"] = 2 * a / (2 * a + b + c) if (2 * a + b + c) else np.nan
    # Benzerlik oranları (PBO / NBO) ve log-yöntemi ile GA
    aa, bb, cc, dd = [v + 0.5 if 0 in (a, b, c, d) else v for v in (a, b, c, d)]
    se_, sp_ = aa / (aa + cc), dd / (bb + dd)
    pbo = se_ / (1 - sp_)
    nbo = (1 - se_) / sp_
    s_pbo = np.sqrt(1 / aa - 1 / (aa + cc) + 1 / bb - 1 / (bb + dd))
    s_nbo = np.sqrt(1 / cc - 1 / (aa + cc) + 1 / dd - 1 / (bb + dd))
    r["pbo"], r["pbo_ga"] = pbo, (pbo * np.exp(-Z95 * s_pbo), pbo * np.exp(Z95 * s_pbo))
    r["nbo"], r["nbo_ga"] = nbo, (nbo * np.exp(-Z95 * s_nbo), nbo * np.exp(Z95 * s_nbo))
    # Tanısal odds oranı (DOR)
    dor = (aa * dd) / (bb * cc)
    s_dor = np.sqrt(1 / aa + 1 / bb + 1 / cc + 1 / dd)
    r["dor"], r["dor_ga"] = dor, (dor * np.exp(-Z95 * s_dor), dor * np.exp(Z95 * s_dor))
    # Göreli risk (test+ iken iktal olma riski / test- iken) ve atfedilen risk
    r1, r0 = aa / (aa + bb), cc / (cc + dd)
    s_rr = np.sqrt(1 / aa - 1 / (aa + bb) + 1 / cc - 1 / (cc + dd))
    rr = r1 / r0
    r["goreli_risk"], r["goreli_risk_ga"] = rr, (rr * np.exp(-Z95 * s_rr), rr * np.exp(Z95 * s_rr))
    r["atfedilen_risk"] = r1 - r0
    # Cohen's kappa
    po = (a + d) / n
    pe = ((a + b) * (a + c) + (c + d) * (b + d)) / n**2
    r["kappa"] = (po - pe) / (1 - pe) if pe < 1 else np.nan
    return r


def ppv_npv_prevalans(se: float, sp: float, prev: np.ndarray):
    """Bayes teoremi ile prevalansa bağlı PKD ve NKD."""
    prev = np.asarray(prev)
    ppv = se * prev / (se * prev + (1 - sp) * (1 - prev))
    npv = sp * (1 - prev) / (sp * (1 - prev) + (1 - se) * prev)
    return ppv, npv


# ---------------------------------------------------------------------------
# ROC / AUC (DeLong)
# ---------------------------------------------------------------------------
def _delong_bilesenleri(y: np.ndarray, skorlar: np.ndarray):
    """skorlar: (k, n). Sun & Xu (2014) hızlı DeLong algoritması."""
    y = np.asarray(y).astype(bool)
    skorlar = np.atleast_2d(skorlar)
    poz, neg = skorlar[:, y], skorlar[:, ~y]
    m, n = poz.shape[1], neg.shape[1]
    tx = np.apply_along_axis(stats.rankdata, 1, poz)
    ty = np.apply_along_axis(stats.rankdata, 1, neg)
    tz = np.apply_along_axis(stats.rankdata, 1, np.hstack([poz, neg]))
    auc = tz[:, :m].sum(axis=1) / (m * n) - (m + 1.0) / (2.0 * n)
    v01 = (tz[:, :m] - tx) / n
    v10 = 1.0 - (tz[:, m:] - ty) / m
    sx = np.atleast_2d(np.cov(v01))
    sy = np.atleast_2d(np.cov(v10))
    return auc, sx / m + sy / n


def auc_delong(y, skor, alfa=0.05):
    """AUC, standart hata ve DeLong güven aralığı (logit dönüşümlü, [0,1] içinde kalır)."""
    auc, cov = _delong_bilesenleri(y, np.asarray(skor)[None, :])
    auc, var = float(auc[0]), float(cov[0, 0])
    se = np.sqrt(var)
    z = stats.norm.ppf(1 - alfa / 2)
    if 0 < auc < 1:
        lg = np.log(auc / (1 - auc))
        se_lg = se / (auc * (1 - auc))
        lo, hi = 1 / (1 + np.exp(-(lg - z * se_lg))), 1 / (1 + np.exp(-(lg + z * se_lg)))
    else:
        lo, hi = auc, auc
    # H0: AUC = 0.5 için z testi
    p = 2 * stats.norm.sf(abs((auc - 0.5) / se)) if se > 0 else 0.0
    return {"auc": auc, "se": se, "ga_alt": lo, "ga_ust": hi, "p_auc_0.5": p}


def delong_karsilastir(y, skor1, skor2):
    """Aynı örneklem üzerindeki iki korelasyonlu ROC eğrisinin AUC farkı (DeLong 1988)."""
    auc, cov = _delong_bilesenleri(y, np.vstack([skor1, skor2]))
    fark = auc[0] - auc[1]
    var = cov[0, 0] + cov[1, 1] - 2 * cov[0, 1]
    z = fark / np.sqrt(var)
    return {"auc1": auc[0], "auc2": auc[1], "fark": fark, "z": z, "p": 2 * stats.norm.sf(abs(z))}


def youden_kesim(y, skor):
    """Youden J = duyarlılık + özgüllük - 1'i en büyükleyen kesim noktası (skor >= kesim -> pozitif)."""
    from sklearn.metrics import roc_curve

    fpr, tpr, esik = roc_curve(y, skor)
    j = tpr - fpr
    i = int(np.argmax(j))
    return {"kesim": float(esik[i]), "duyarlilik": float(tpr[i]), "ozgulluk": float(1 - fpr[i]),
            "youden_j": float(j[i])}


# ---------------------------------------------------------------------------
# Etki büyüklükleri ve post-hoc testler
# ---------------------------------------------------------------------------
def cliffs_delta_ve_auc(x_poz, x_neg):
    """Mann-Whitney U; AUC = U/(n1*n2); Cliff's delta = 2*AUC - 1."""
    u, p = stats.mannwhitneyu(x_poz, x_neg, alternative="two-sided")
    auc = u / (len(x_poz) * len(x_neg))
    return u, p, auc, 2 * auc - 1


def cohens_d(x1, x2):
    n1, n2 = len(x1), len(x2)
    s = np.sqrt(((n1 - 1) * np.var(x1, ddof=1) + (n2 - 1) * np.var(x2, ddof=1)) / (n1 + n2 - 2))
    return (np.mean(x1) - np.mean(x2)) / s


def dunn_testi(gruplar: dict[str, np.ndarray], duzeltme: str = "bonferroni") -> pd.DataFrame:
    """Kruskal-Wallis sonrası Dunn (1964) çoklu karşılaştırma testi (bağlar düzeltmeli)."""
    adlar = list(gruplar)
    tum = np.concatenate([gruplar[a] for a in adlar])
    N = len(tum)
    sira = stats.rankdata(tum)
    _, bag_say = np.unique(tum, return_counts=True)
    bag_duz = (bag_say**3 - bag_say).sum() / (12 * (N - 1))
    ort_sira, nler, bas = {}, {}, 0
    for a in adlar:
        n = len(gruplar[a])
        ort_sira[a] = sira[bas: bas + n].mean()
        nler[a] = n
        bas += n
    satirlar = []
    for i in range(len(adlar)):
        for j in range(i + 1, len(adlar)):
            a, b = adlar[i], adlar[j]
            se = np.sqrt((N * (N + 1) / 12 - bag_duz) * (1 / nler[a] + 1 / nler[b]))
            z = (ort_sira[a] - ort_sira[b]) / se
            satirlar.append({"grup1": a, "grup2": b, "z": z, "p": 2 * stats.norm.sf(abs(z))})
    df = pd.DataFrame(satirlar)
    m = len(df)
    df["p_duzeltilmis"] = np.minimum(df["p"] * m, 1.0) if duzeltme == "bonferroni" else df["p"]
    return df


def holm(pler: np.ndarray) -> np.ndarray:
    """Holm-Bonferroni düzeltmesi."""
    pler = np.asarray(pler, dtype=float)
    m = len(pler)
    sira = np.argsort(pler)
    duz = np.empty(m)
    onceki = 0.0
    for k, i in enumerate(sira):
        v = min(1.0, (m - k) * pler[i])
        onceki = max(onceki, v)
        duz[i] = onceki
    return duz


def hosmer_lemeshow(y, p, g: int = 10):
    """Hosmer-Lemeshow uyum iyiliği testi (g ondalık grup)."""
    df = pd.DataFrame({"y": y, "p": p})
    df["grup"] = pd.qcut(df["p"].rank(method="first"), g, labels=False)
    t = df.groupby("grup").agg(n=("y", "size"), gozlenen=("y", "sum"), beklenen=("p", "sum"))
    hl = (((t["gozlenen"] - t["beklenen"]) ** 2) / (t["beklenen"] * (1 - t["beklenen"] / t["n"]))).sum()
    sd = g - 2
    return float(hl), int(sd), float(stats.chi2.sf(hl, sd)), t


def poisson_ga(k: int, t: float, alfa: float = 0.05):
    """Olay hızı (k / t) için kesin (Garwood) Poisson güven aralığı."""
    lo = stats.chi2.ppf(alfa / 2, 2 * k) / 2 / t if k > 0 else 0.0
    hi = stats.chi2.ppf(1 - alfa / 2, 2 * (k + 1)) / 2 / t
    return k / t, lo, hi


def mcnemar(dogru1: np.ndarray, dogru2: np.ndarray):
    """İki sınıflandırıcının aynı örneklerdeki hatalarının karşılaştırması (süreklilik düzeltmeli)."""
    b = int((dogru1 & ~dogru2).sum())
    c = int((~dogru1 & dogru2).sum())
    if b + c == 0:
        return b, c, 0.0, 1.0
    ki = (abs(b - c) - 1) ** 2 / (b + c)
    return b, c, ki, float(stats.chi2.sf(ki, 1))


def bicim_p(p: float) -> str:
    if p < 0.001:
        return "<0,001"
    return f"{p:.3f}".replace(".", ",")
