"""2. adım: Tanımlayıcı ve çıkarımsal istatistik, ROC analizi, tanı testi ölçütleri, lojistik regresyon.

Girdi : sonuclar/oznitelikler.csv, sonuclar/nobetler.csv
Çıktı : sonuclar/T*.csv tabloları, sonuclar/istatistik_ozet.json, sekiller/*.png
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import statsmodels.api as sm  # noqa: E402
from scipy import stats  # noqa: E402
from sklearn.metrics import roc_curve  # noqa: E402
from statsmodels.stats.diagnostic import lilliefors  # noqa: E402
from statsmodels.stats.multicomp import pairwise_tukeyhsd  # noqa: E402
from statsmodels.stats.oneway import anova_oneway  # noqa: E402
from statsmodels.stats.outliers_influence import variance_inflation_factor  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
import istatistik_araclari as ia  # noqa: E402
from ortak import (EPOK_SN, FAZ_ETIKET, FAZ_SIRASI, HASTALAR, OZNITELIK_ADLARI,  # noqa: E402
                   OZNITELIKLER, RENK, SEKIL, SONUC, mpl_stil, ozet_oku)

warnings.filterwarnings("ignore", category=RuntimeWarning)
mpl_stil()
RNG = np.random.default_rng(42)
OZET: dict = {}


def kaydet(df: pd.DataFrame, ad: str):
    df.to_csv(SONUC / f"{ad}.csv", index=False, encoding="utf-8-sig")


def sekil_kaydet(fig, ad: str):
    fig.savefig(SEKIL / f"{ad}.png")
    plt.close(fig)


# ===========================================================================
df = pd.read_csv(SONUC / "oznitelikler.csv")
nb = pd.read_csv(SONUC / "nobetler.csv")
df["ll_log"] = np.log10(df["ll"])
y = df["y"].to_numpy()
iktal = df[df.y == 1]
nonik = df[df.y == 0]
OZET["n_epok"] = len(df)
OZET["n_iktal"] = int(y.sum())
OZET["n_nonik"] = int((1 - y).sum())
OZET["orneklem_prevalansi"] = float(y.mean())
OZET["faz_sayilari"] = df["faz"].value_counts().to_dict()
print("Epok:", len(df), "iktal:", y.sum())

# ===========================================================================
# 1) TANIMLAYICI İSTATİSTİKLER
# ===========================================================================
# 1a) Hasta özellikleri + nöbet sıklığı (insidans hızı) + nöbet yükü
satir = []
for h in HASTALAR:
    dosyalar = ozet_oku(h)
    toplam_sn = sum(d["sure"] for d in dosyalar)
    tum_nobet = [(s, e) for d in dosyalar for (s, e) in d["nobetler"]]
    nobet_sn = sum(e - s for s, e in tum_nobet)
    k = len(tum_nobet)
    hiz, lo, hi = ia.poisson_ga(k, toplam_sn / 3600)
    nh = nb[nb.hasta == h]
    satir.append({
        "hasta": h, "cinsiyet": nh["cinsiyet"].iloc[0], "yas": nh["yas"].iloc[0],
        "toplam_kayit_saat": round(toplam_sn / 3600, 1), "toplam_dosya": len(dosyalar),
        "nobet_sayisi": k, "nobet_hizi_saat": hiz, "nobet_hizi_ga_alt": lo, "nobet_hizi_ga_ust": hi,
        "nobet_hizi_gun": hiz * 24,
        "nobet_yuku_yuzde": 100 * nobet_sn / toplam_sn,
        "sure_ort": nh["sure_sn"].mean(), "sure_ss": nh["sure_sn"].std(ddof=1),
        "sure_medyan": nh["sure_sn"].median(), "sure_min": nh["sure_sn"].min(), "sure_max": nh["sure_sn"].max(),
        "analiz_dosya": nh["dosya"].nunique(),
    })
T1 = pd.DataFrame(satir)
tot_sn = sum(sum(d["sure"] for d in ozet_oku(h)) for h in HASTALAR)
tot_nobet_sn = sum(e - s for h in HASTALAR for d in ozet_oku(h) for (s, e) in d["nobetler"])
tot_k = int(T1["nobet_sayisi"].sum())
hz, lo, hi = ia.poisson_ga(tot_k, tot_sn / 3600)
OZET["toplam_kayit_saat_tum"] = tot_sn / 3600
OZET["toplam_nobet_tum"] = tot_k
OZET["nobet_hizi_saat_tum"] = [hz, lo, hi]
OZET["nobet_yuku_tum"] = tot_nobet_sn / tot_sn
kaydet(T1, "T1_hasta_ozellikleri")

s = nb["sure_sn"]
q1, q3 = s.quantile([0.25, 0.75])
OZET["nobet_suresi"] = {"n": int(len(s)), "ort": s.mean(), "ss": s.std(ddof=1), "medyan": s.median(),
                        "q1": q1, "q3": q3, "min": int(s.min()), "max": int(s.max()),
                        "dk_katsayisi": s.std(ddof=1) / s.mean(), "carpiklik": stats.skew(s),
                        "toplam_sn": int(s.sum())}
# Hastalar arası nöbet süresi farkı: Kruskal-Wallis
kw = stats.kruskal(*[nb.loc[nb.hasta == h, "sure_sn"] for h in HASTALAR])
OZET["nobet_suresi_hasta_kw"] = {"H": kw.statistic, "p": kw.pvalue}

# 1b) Hasta x faz kontenjans tablosu
T2 = pd.crosstab(df["hasta"], df["faz"]).reindex(columns=FAZ_SIRASI + ["ara"], fill_value=0)
T2["toplam"] = T2.sum(axis=1)
T2.loc["toplam"] = T2.sum()
kaydet(T2.reset_index(), "T2_hasta_faz_kontenjans")
ki = stats.chi2_contingency(pd.crosstab(df["hasta"], df["y"]))
OZET["ki_kare_hasta_iktal"] = {"ki2": ki.statistic, "sd": int(ki.dof), "p": ki.pvalue,
                              "cramers_v": float(np.sqrt(ki.statistic / len(df)))}

# 1c) Özniteliklerin sınıflara göre tanımlayıcı istatistikleri
satir = []
for f in OZNITELIKLER:
    for ad, g in [("İktal", iktal[f]), ("Nöbet-dışı", nonik[f])]:
        satir.append({
            "oznitelik": OZNITELIK_ADLARI[f], "grup": ad, "n": len(g), "ortalama": g.mean(),
            "ss": g.std(ddof=1), "medyan": g.median(), "q1": g.quantile(0.25), "q3": g.quantile(0.75),
            "min": g.min(), "max": g.max(), "carpiklik": stats.skew(g), "basiklik": stats.kurtosis(g),
            "dk": g.std(ddof=1) / abs(g.mean()) if g.mean() != 0 else np.nan,
        })
T3 = pd.DataFrame(satir)
kaydet(T3, "T3_tanimlayici")

# ===========================================================================
# 2) NORMALLİK TESTLERİ
# ===========================================================================
satir = []
for f in OZNITELIKLER:
    for ad, g in [("İktal", iktal[f].to_numpy()), ("Nöbet-dışı", nonik[f].to_numpy())]:
        alt = RNG.choice(g, size=min(500, len(g)), replace=False)
        sw = stats.shapiro(alt)
        ks_d, ks_p = lilliefors(g, dist="norm", pvalmethod="approx")
        satir.append({"oznitelik": OZNITELIK_ADLARI[f], "grup": ad, "n": len(g),
                      "shapiro_W": sw.statistic, "shapiro_p": sw.pvalue,
                      "lilliefors_D": ks_d, "lilliefors_p": ks_p,
                      "normal_mi": "Evet" if (sw.pvalue > 0.05 and ks_p > 0.05) else "Hayır"})
T4 = pd.DataFrame(satir)
kaydet(T4, "T4_normallik")
OZET["normal_olmayan_sayi"] = int((T4["normal_mi"] == "Hayır").sum())
OZET["normallik_toplam"] = len(T4)

# ===========================================================================
# 3) İKİ GRUP KARŞILAŞTIRMASI (iktal vs nöbet-dışı) - epok düzeyi
# ===========================================================================
satir = []
for f in OZNITELIKLER:
    a, b = iktal[f].to_numpy(), nonik[f].to_numpy()
    u, p, auc, cd = ia.cliffs_delta_ve_auc(a, b)
    t = stats.ttest_ind(a, b, equal_var=False)
    lev = stats.levene(a, b, center="median")
    satir.append({"oznitelik": OZNITELIK_ADLARI[f], "kod": f, "medyan_iktal": np.median(a),
                  "medyan_nonik": np.median(b), "U": u, "p_MWU": p, "AUC_U": auc, "cliffs_delta": cd,
                  "welch_t": t.statistic, "p_welch": t.pvalue, "cohens_d": ia.cohens_d(a, b),
                  "levene_W": lev.statistic, "p_levene": lev.pvalue})
T5 = pd.DataFrame(satir)
T5["p_MWU_holm"] = ia.holm(T5["p_MWU"].to_numpy())
T5 = T5.sort_values("cliffs_delta", key=np.abs, ascending=False)
kaydet(T5, "T5_iki_grup")

# ===========================================================================
# 4) NÖBET DÜZEYİNDE EŞLEŞTİRİLMİŞ ANALİZ (preiktal taban vs iktal), n = nöbet sayısı
# ===========================================================================
ort = (df[df.faz.isin(["preiktal", "iktal"])]
       .groupby(["nobet_id", "faz"])[OZNITELIKLER].mean().unstack("faz"))
ort = ort.dropna()
OZET["eslesmis_nobet_n"] = len(ort)
satir = []
for f in OZNITELIKLER:
    pre, ik = ort[(f, "preiktal")].to_numpy(), ort[(f, "iktal")].to_numpy()
    fark = ik - pre
    w = stats.wilcoxon(ik, pre)
    t = stats.ttest_rel(ik, pre)
    sw = stats.shapiro(fark)
    artan = int((fark > 0).sum())
    isaret = stats.binomtest(artan, len(fark), 0.5)
    dz = fark.mean() / fark.std(ddof=1)
    satir.append({"oznitelik": OZNITELIK_ADLARI[f], "kod": f, "n": len(fark),
                  "ort_preiktal": pre.mean(), "ort_iktal": ik.mean(), "medyan_fark": np.median(fark),
                  "artan_nobet": artan, "wilcoxon_W": w.statistic, "p_wilcoxon": w.pvalue,
                  "paired_t": t.statistic, "p_paired_t": t.pvalue, "shapiro_fark_p": sw.pvalue,
                  "isaret_p": isaret.pvalue, "cohens_dz": dz})
T6 = pd.DataFrame(satir)
T6["p_wilcoxon_holm"] = ia.holm(T6["p_wilcoxon"].to_numpy())
kaydet(T6, "T6_nobet_duzeyi_eslesmis")

# ===========================================================================
# 5) FAZLAR ARASI KARŞILAŞTIRMA (4 grup): Kruskal-Wallis + Dunn; ANOVA + Levene + Welch + Tukey
# ===========================================================================
faz_df = df[df.faz.isin(FAZ_SIRASI)]
N = len(faz_df)
satir = []
for f in OZNITELIKLER:
    gr = [faz_df.loc[faz_df.faz == z, f].to_numpy() for z in FAZ_SIRASI]
    h = stats.kruskal(*gr)
    satir.append({"oznitelik": OZNITELIK_ADLARI[f], "kod": f, "H": h.statistic, "sd": 3, "p": h.pvalue,
                  "epsilon2": h.statistic / (N - 1),
                  **{f"medyan_{z}": np.median(g) for z, g in zip(FAZ_SIRASI, gr)}})
T7 = pd.DataFrame(satir)
T7["p_holm"] = ia.holm(T7["p"].to_numpy())
kaydet(T7, "T7_kruskal_wallis")

dunn = []
for f in ["ll", "log_guc", "rel_delta", "spek_entropi"]:
    d = ia.dunn_testi({z: faz_df.loc[faz_df.faz == z, f].to_numpy() for z in FAZ_SIRASI})
    d.insert(0, "oznitelik", OZNITELIK_ADLARI[f])
    dunn.append(d)
T8 = pd.concat(dunn)
kaydet(T8, "T8_dunn_posthoc")

# Parametrik karşılık: log10(LL) üzerinde tek yönlü ANOVA
gr = [np.log10(faz_df.loc[faz_df.faz == z, "ll"].to_numpy()) for z in FAZ_SIRASI]
an = stats.f_oneway(*gr)
lev = stats.levene(*gr, center="median")
welch = anova_oneway(gr, use_var="unequal")
tk = pairwise_tukeyhsd(np.log10(faz_df["ll"]), faz_df["faz"])
tk_df = pd.DataFrame(tk.summary().data[1:], columns=tk.summary().data[0])
kaydet(tk_df, "T8b_tukey_logLL")
ss_arasi = sum(len(g) * (g.mean() - np.concatenate(gr).mean()) ** 2 for g in gr)
ss_top = ((np.concatenate(gr) - np.concatenate(gr).mean()) ** 2).sum()
OZET["anova_logLL"] = {"F": an.statistic, "p": an.pvalue, "sd1": 3, "sd2": N - 4,
                       "eta2": ss_arasi / ss_top, "levene_W": lev.statistic, "levene_p": lev.pvalue,
                       "welch_F": float(welch.statistic), "welch_p": float(welch.pvalue),
                       "grup_ort": {z: float(g.mean()) for z, g in zip(FAZ_SIRASI, gr)},
                       "grup_ss": {z: float(g.std(ddof=1)) for z, g in zip(FAZ_SIRASI, gr)},
                       "grup_n": {z: int(len(g)) for z, g in zip(FAZ_SIRASI, gr)}}

# Nöbet düzeyinde (bağımlı ölçümler) Friedman testi: 4 faz, LL
fr = (faz_df[faz_df.faz != "interiktal"].groupby(["nobet_id", "faz"])["ll"].mean().unstack())
inter_h = df[df.faz == "interiktal"].groupby("hasta")["ll"].mean()
fr["interiktal"] = [inter_h[i.split("_")[0]] for i in fr.index]
fr = fr.dropna()[FAZ_SIRASI]
fri = stats.friedmanchisquare(*[fr[c] for c in FAZ_SIRASI])
OZET["friedman_LL"] = {"chi2": fri.statistic, "p": fri.pvalue, "n": len(fr),
                       "kendall_W": fri.statistic / (len(fr) * 3)}

# ===========================================================================
# 6) KORELASYON
# ===========================================================================
sp = df[OZNITELIKLER].corr(method="spearman")
kaydet(sp.reset_index(), "T9_spearman_korelasyon")
pb = []
for f in OZNITELIKLER:
    r, p = stats.pointbiserialr(y, df[f])
    rs, ps = stats.spearmanr(y, df[f])
    pb.append({"oznitelik": OZNITELIK_ADLARI[f], "kod": f, "nokta_ikiserili_r": r, "p": p,
               "spearman_rho": rs, "p_spearman": ps})
T9b = pd.DataFrame(pb)
kaydet(T9b, "T9b_etiket_korelasyon")
r_ll_guc = stats.pearsonr(df["ll_log"], df["log_guc"])
OZET["pearson_logLL_logGuc"] = {"r": r_ll_guc.statistic, "p": r_ll_guc.pvalue}
OZET["spearman_LL_entropi"] = float(sp.loc["ll", "spek_entropi"])

# ===========================================================================
# 7) ROC ANALİZİ (her öznitelik tek başına bir "tanı testi")
# ===========================================================================
satir = []
roc_egrileri = {}
for f in OZNITELIKLER:
    x = df[f].to_numpy()
    yon = 1 if ia.auc_delong(y, x)["auc"] >= 0.5 else -1
    r = ia.auc_delong(y, yon * x)
    yk = ia.youden_kesim(y, yon * x)
    fpr, tpr, _ = roc_curve(y, yon * x)
    roc_egrileri[f] = (fpr, tpr)
    satir.append({"oznitelik": OZNITELIK_ADLARI[f], "kod": f, "yon": "↑ (iktalde artar)" if yon == 1 else "↓ (iktalde azalır)",
                  "AUC": r["auc"], "SH": r["se"], "GA_alt": r["ga_alt"], "GA_ust": r["ga_ust"], "p": r["p_auc_0.5"],
                  "youden_kesim": yon * yk["kesim"], "duyarlilik": yk["duyarlilik"], "ozgulluk": yk["ozgulluk"],
                  "youden_J": yk["youden_j"]})
T10 = pd.DataFrame(satir).sort_values("AUC", ascending=False).reset_index(drop=True)
kaydet(T10, "T10_roc_oznitelikler")
en_iyi = T10["kod"].tolist()
# En iyi özniteliğin diğerleriyle DeLong karşılaştırması
yonler = {r.kod: (1 if r.yon.startswith("↑") else -1) for r in T10.itertuples()}
dl = []
for f in en_iyi[1:5]:
    c = ia.delong_karsilastir(y, yonler[en_iyi[0]] * df[en_iyi[0]].to_numpy(), yonler[f] * df[f].to_numpy())
    dl.append({"oznitelik1": OZNITELIK_ADLARI[en_iyi[0]], "oznitelik2": OZNITELIK_ADLARI[f], **c})
T11 = pd.DataFrame(dl)
kaydet(T11, "T11_delong_karsilastirma")

# Hasta bazında LL AUC (heterojenlik)
hasta_auc = []
for h in HASTALAR:
    m = (df.hasta == h).to_numpy()
    for f in [en_iyi[0], "ll"]:
        r = ia.auc_delong(y[m], df.loc[m, f].to_numpy() * yonler[f])
        hasta_auc.append({"hasta": h, "oznitelik": OZNITELIK_ADLARI[f], **r, "n_iktal": int(y[m].sum()),
                          "n_nonik": int((1 - y[m]).sum()),
                          "medyan_nonik": float(df.loc[m & (y == 0), f].median()),
                          "medyan_iktal": float(df.loc[m & (y == 1), f].median())})
T11b = pd.DataFrame(hasta_auc)
kaydet(T11b, "T11b_hasta_bazinda_auc")

# ===========================================================================
# 8) TANI TESTİ: LL >= Youden kesimi  ve  yüksek özgüllük (≥%99) çalışma noktası
# ===========================================================================
TEST_F = en_iyi[0]           # en yüksek AUC'li öznitelik ana "tanı testi" olarak kullanılır
OZET["ana_test"] = TEST_F


def tani_testi(f: str):
    x_ = df[f].to_numpy() * yonler[f]
    k_y = float(ia.youden_kesim(y, x_)["kesim"])
    fpr_, _, esik_ = roc_curve(y, x_)
    k_99 = float(esik_[np.where(1 - fpr_ >= 0.99)[0][-1]])
    sonuc = {}
    for ad_, k in [("youden", k_y), ("ozgulluk99", k_99)]:
        r = ia.tani_olcutleri(y, x_ >= k)
        r["kesim"] = k * yonler[f]
        tab = np.array([[r["a_GP"], r["b_YP"]], [r["c_YN"], r["d_GN"]]])
        ki_ = stats.chi2_contingency(tab, correction=True)
        r["ki2"], r["ki2_p"] = ki_.statistic, ki_.pvalue
        sonuc[ad_] = r
    return sonuc


tani = tani_testi(TEST_F)
tani_ll = tani_testi("ll")
kesim_y, kesim_99 = tani["youden"]["kesim"], tani["ozgulluk99"]["kesim"]
satirlar = []
for f, tt in [(TEST_F, tani), ("ll", tani_ll)]:
    for ad, r in tt.items():
        satirlar.append({"oznitelik": OZNITELIK_ADLARI[f], "calisma_noktasi": ad, **r})
T12 = pd.DataFrame(satirlar)
kaydet(T12, "T12_tani_testi")


def _json(tt):
    return {k: {kk: (list(vv) if isinstance(vv, tuple) else vv) for kk, vv in v.items()} for k, v in tt.items()}


OZET["tani_ana"] = _json(tani)
OZET["tani_LL"] = _json(tani_ll)

# Örneklem büyüklüğü (Buderer 1996): Se=0,90 ± 0,05 tahmini için gereken iktal epok sayısı
z = ia.Z95
se_hedef, d_hassas = 0.90, 0.05
n_iktal_gerek = int(np.ceil(z**2 * se_hedef * (1 - se_hedef) / d_hassas**2))
sp_hedef = 0.95
n_nonik_gerek = int(np.ceil(z**2 * sp_hedef * (1 - sp_hedef) / 0.02**2))
OZET["orneklem_buyuklugu"] = {"se_hedef": se_hedef, "d": d_hassas, "n_iktal_gerekli": n_iktal_gerek,
                              "n_iktal_mevcut": int(y.sum()), "sp_hedef": sp_hedef, "d_sp": 0.02,
                              "n_nonik_gerekli": n_nonik_gerek, "n_nonik_mevcut": int((1 - y).sum()),
                              "toplam_gerekli_prev": int(np.ceil(n_iktal_gerek / OZET["nobet_yuku_tum"]))}

# ===========================================================================
# 9) PREVALANSIN PKD/NKD ÜZERİNE ETKİSİ (Bayes teoremi)
# ===========================================================================
prev = np.logspace(-4, np.log10(0.5), 300)
OZET["prevalans_senaryolari"] = {}
for ad in ["youden", "ozgulluk99"]:
    se_, sp_ = tani[ad]["duyarlilik"], tani[ad]["ozgulluk"]
    vals = {}
    for p_ in [OZET["nobet_yuku_tum"], OZET["orneklem_prevalansi"], 0.10, 0.50]:
        ppv, npv = ia.ppv_npv_prevalans(se_, sp_, p_)
        vals[f"{p_:.4f}"] = {"pkd": float(ppv), "nkd": float(npv)}
    OZET["prevalans_senaryolari"][ad] = vals
# Saatlik yanlış alarm (epok düzeyi, ardışık birleştirme yok)
OZET["yanlis_alarm_saat_epok"] = {ad: tani[ad]["b_YP"] / (OZET["n_nonik"] * EPOK_SN / 3600) for ad in tani}

# ===========================================================================
# 10) ÇOK DEĞİŞKENLİ LOJİSTİK REGRESYON
# ===========================================================================
aday = ["ll_log", "log_guc", "rel_delta", "rel_teta", "rel_beta", "rel_gama", "spek_entropi",
        "hjorth_mob", "hjorth_kar", "basiklik", "carpiklik"]  # rel_alfa referans (bileşimsel veri)
X = (df[aday] - df[aday].mean()) / df[aday].std(ddof=0)
# Çoklu doğrusallık: VIF > 5 olan değişkenler arasından tek değişkenli ayırt ediciliği
# (|AUC - 0,5|) en düşük olan çıkarılır; bilgi kaybı en aza indirilir.
tek_auc = {c: abs(ia.auc_delong(y, X[c].to_numpy())["auc"] - 0.5) for c in aday}
vif_gecmis = []
while True:
    v = pd.Series([variance_inflation_factor(X.values, i) for i in range(X.shape[1])], index=X.columns)
    vif_gecmis.append(v.round(2).to_dict())
    if v.max() <= 5:
        break
    yuksek = v[v > 5].index
    X = X.drop(columns=min(yuksek, key=lambda c: tek_auc[c]))
secilen = list(X.columns)
OZET["vif_secilen"] = secilen
OZET["vif_son"] = v.to_dict()
OZET["vif_gecmis"] = vif_gecmis
Xc = sm.add_constant(X)
mod = sm.Logit(y, Xc).fit(disp=0, maxiter=200)
ci = mod.conf_int()
T13 = pd.DataFrame({
    "degisken": ["Sabit"] + [OZNITELIK_ADLARI.get(c, "log10 Çizgi uzunluğu" if c == "ll_log" else c) for c in secilen],
    "kod": ["const"] + secilen,
    "B": mod.params.values, "SH": mod.bse.values, "Wald_z": mod.tvalues.values, "p": mod.pvalues.values,
    "OR": np.exp(mod.params.values), "OR_GA_alt": np.exp(ci[0].values), "OR_GA_ust": np.exp(ci[1].values),
})
T13["VIF"] = [np.nan] + [v[c] for c in secilen]
kaydet(T13, "T13_lojistik_regresyon")
p_lr = mod.predict(Xc)
hl, hl_sd, hl_p, hl_tab = ia.hosmer_lemeshow(y, p_lr)
auc_lr = ia.auc_delong(y, p_lr.to_numpy())
OZET["lojistik"] = {"n": int(mod.nobs), "log_olabilirlik": mod.llf, "null_ll": mod.llnull,
                    "LR_ki2": mod.llr, "LR_sd": int(mod.df_model), "LR_p": mod.llr_pvalue,
                    "mcfadden_R2": mod.prsquared, "AIC": mod.aic, "HL": hl, "HL_sd": hl_sd, "HL_p": hl_p,
                    "auc_orneklem_ici": auc_lr}
# Duyarlılık analizi: hasta sabit etkileri eklenmiş model
Xh = pd.concat([Xc, pd.get_dummies(df["hasta"], drop_first=True, dtype=float)], axis=1)
mod_h = sm.Logit(y, Xh).fit(disp=0, maxiter=200)
lr_h = 2 * (mod_h.llf - mod.llf)
OZET["lojistik_hasta_etkisi"] = {"LR_ki2": lr_h, "sd": int(df["hasta"].nunique() - 1), "p": float(stats.chi2.sf(lr_h, df["hasta"].nunique() - 1)),
                                 "mcfadden_R2": mod_h.prsquared,
                                 "OR_ana": float(np.exp(mod_h.params.get(secilen[0], np.nan))),
                                 "ana_degisken": secilen[0]}

# ===========================================================================
# ŞEKİLLER
# ===========================================================================
# Ş1: Nöbet süreleri (hasta bazında nokta grafiği)
fig, ax = plt.subplots(figsize=(6.4, 3.4))
for i, h in enumerate(HASTALAR):
    v = nb.loc[nb.hasta == h, "sure_sn"].to_numpy()
    jit = RNG.uniform(-0.12, 0.12, len(v))
    ax.scatter(v, i + jit, s=46, color=RENK["iktal"], edgecolor="white", linewidth=1.5, zorder=3)
    ax.plot([np.median(v)] * 2, [i - 0.28, i + 0.28], color=RENK["metin"], lw=2, zorder=4)
ax.set_yticks(range(len(HASTALAR)))
ax.set_yticklabels([f"{h} ({T1.loc[T1.hasta == h, 'cinsiyet'].iloc[0]}, {T1.loc[T1.hasta == h, 'yas'].iloc[0]:g} y)"
                    for h in HASTALAR])
ax.invert_yaxis()
ax.set_xlabel("Nöbet süresi (saniye)")
ax.set_title("Hastalara göre nöbet süreleri (siyah çizgi: medyan)", loc="left")
ax.grid(axis="y", visible=False)
sekil_kaydet(fig, "sekil_nobet_sureleri")

# Ş2: Fazlara göre kutu grafikleri (2x2)
goster = ["ll", "log_guc", "rel_delta", "spek_entropi"]
fig, axs = plt.subplots(2, 2, figsize=(9, 6.4))
for ax, f in zip(axs.ravel(), goster):
    veri = [faz_df.loc[faz_df.faz == z, f].to_numpy() for z in FAZ_SIRASI]
    bp = ax.boxplot(veri, widths=0.5, patch_artist=True, showfliers=False,
                    medianprops=dict(color=RENK["metin"], lw=1.6),
                    whiskerprops=dict(color=RENK["metin2"]), capprops=dict(color=RENK["metin2"]))
    for patch, z in zip(bp["boxes"], FAZ_SIRASI):
        patch.set_facecolor(RENK[z])
        patch.set_alpha(0.85)
        patch.set_edgecolor("white")
    ax.set_xticks(range(1, 5))
    ax.set_xticklabels([FAZ_ETIKET[z] for z in FAZ_SIRASI], fontsize=8)
    if f == "ll":
        ax.set_yscale("log")
    h_ = T7.loc[T7.kod == f].iloc[0]
    ax.set_title(f"{OZNITELIK_ADLARI[f]}", loc="left")
    ax.text(1.0, 1.02, f"KW H = {h_.H:.0f}; ε² = {h_.epsilon2:.2f}; p < 0,001".replace(".", ","),
            transform=ax.transAxes, ha="right", va="bottom", fontsize=8, color=RENK["metin2"])
fig.suptitle("Nöbet fazlarına göre öznitelik dağılımları (aykırı değerler gösterilmemiştir)",
             x=0.01, ha="left", fontsize=11, fontweight="bold")
fig.tight_layout()
sekil_kaydet(fig, "sekil_faz_kutu")

# Ş3: Q-Q grafikleri (normallik)
fig, axs = plt.subplots(1, 2, figsize=(8.4, 3.6))
for ax, (ad, g, renk) in zip(axs, [("İktal", iktal["ll"], RENK["iktal"]), ("Nöbet-dışı", nonik["ll"], RENK["interiktal"])]):
    alt = RNG.choice(g.to_numpy(), size=min(1500, len(g)), replace=False)
    (osm, osr), (eg, kes, r) = stats.probplot(alt, dist="norm")
    ax.scatter(osm, osr, s=10, color=renk, alpha=0.6, edgecolor="none")
    ax.plot(osm, eg * osm + kes, color=RENK["metin"], lw=1.4)
    sw = T4[(T4.oznitelik == OZNITELIK_ADLARI["ll"]) & (T4.grup == ad)].iloc[0]
    ax.set_title(f"{ad}: Çizgi uzunluğu Q-Q", loc="left")
    ax.text(0.03, 0.95, f"Shapiro-Wilk W={sw.shapiro_W:.3f}, p{ '<0,001' if sw.shapiro_p < 0.001 else '=' + format(sw.shapiro_p, '.3f')}",
            transform=ax.transAxes, va="top", fontsize=8, color=RENK["metin2"])
    ax.set_xlabel("Teorik normal nicelikler")
    ax.set_ylabel("Gözlenen değerler (µV/örnek)")
fig.tight_layout()
sekil_kaydet(fig, "sekil_qq")

# Ş4: Eşleştirilmiş (nöbet düzeyi) eğim grafiği - LL
fig, ax = plt.subplots(figsize=(4.8, 4.2))
pre, ik = ort[("ll", "preiktal")], ort[("ll", "iktal")]
for a_, b_ in zip(pre, ik):
    ax.plot([0, 1], [a_, b_], color="#b9b8b3", lw=1, zorder=2)
ax.scatter(np.zeros(len(pre)), pre, s=40, color=RENK["preiktal"], edgecolor="white", linewidth=1.5, zorder=3, label="Preiktal (0–5 dk önce)")
ax.scatter(np.ones(len(ik)), ik, s=40, color=RENK["iktal"], edgecolor="white", linewidth=1.5, zorder=3, label="İktal")
ax.set_xticks([0, 1])
ax.set_xticklabels(["Preiktal", "İktal"])
ax.set_xlim(-0.4, 1.4)
ax.set_yscale("log")
ax.set_ylabel("Ortalama çizgi uzunluğu (µV/örnek)")
w = T6.loc[T6.kod == "ll"].iloc[0]
ax.set_title(f"Nöbet düzeyinde LL değişimi (n={int(w.n)})", loc="left", pad=20)
ax.text(0, 1.02, f"Wilcoxon p {'< 0,001' if w.p_wilcoxon < 0.001 else '= ' + ia.bicim_p(w.p_wilcoxon)}; "
        f"{int(w.artan_nobet)}/{int(w.n)} nöbette artış", transform=ax.transAxes, ha="left", va="bottom",
        fontsize=8.5, color=RENK["metin2"])
ax.grid(axis="x", visible=False)
sekil_kaydet(fig, "sekil_eslesmis")

# Ş5: Spearman korelasyon ısı haritası (ıraksak: mavi - gri - kırmızı)
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

cmap = LinearSegmentedColormap.from_list("irak", ["#184f95", "#6da7ec", "#f0efec", "#ec8b8a", "#b52f2f"])
fig, ax = plt.subplots(figsize=(7.6, 6.4))
im = ax.imshow(sp.values, cmap=cmap, vmin=-1, vmax=1)
etik = [OZNITELIK_ADLARI[f].replace(" (kurtosis)", "").replace(" (skewness)", "") for f in OZNITELIKLER]
ax.set_xticks(range(len(etik)))
ax.set_xticklabels(etik, rotation=45, ha="right", fontsize=8)
ax.set_yticks(range(len(etik)))
ax.set_yticklabels(etik, fontsize=8)
for i in range(len(etik)):
    for j in range(len(etik)):
        v_ = sp.values[i, j]
        ax.text(j, i, f"{v_:.2f}".replace("0.", ".").replace("-.", "−."), ha="center", va="center", fontsize=6.5,
                color="white" if abs(v_) > 0.6 else RENK["metin"])
ax.grid(False)
cb = fig.colorbar(im, ax=ax, shrink=0.75)
cb.set_label("Spearman ρ")
ax.set_title("Öznitelikler arası Spearman korelasyon matrisi", loc="left")
sekil_kaydet(fig, "sekil_korelasyon")

# Ş6: AUC orman grafiği
fig, ax = plt.subplots(figsize=(7, 4.6))
t = T10.iloc[::-1]
yy = np.arange(len(t))
ax.hlines(yy, t.GA_alt, t.GA_ust, color=RENK["metin2"], lw=2)
ax.scatter(t.AUC, yy, s=50, color=[RENK["iktal"] if s_.startswith("↑") else RENK["interiktal"] for s_ in t.yon],
           edgecolor="white", linewidth=1.5, zorder=3)
ax.axvline(0.5, color="#898781", lw=1)
ax.set_yticks(yy)
ax.set_yticklabels([f"{a_} {'↑' if s_.startswith('↑') else '↓'}" for a_, s_ in zip(t.oznitelik, t.yon)], fontsize=9)
for yi, a_ in zip(yy, t.AUC):
    ax.text(a_ + 0.012, yi + 0.18, f"{a_:.3f}".replace(".", ","), fontsize=7.5, color=RENK["metin2"])
ax.set_xlim(0.45, 1.0)
ax.set_xlabel("ROC eğrisi altındaki alan (AUC) ve %95 GA (DeLong)")
ax.set_title("Tek öznitelikli tanı testlerinin ayırt edicilik gücü", loc="left")
ax.scatter([], [], color=RENK["iktal"], label="↑ İktalde artan")
ax.scatter([], [], color=RENK["interiktal"], label="↓ İktalde azalan")
ax.legend(loc="lower right", fontsize=8)
ax.grid(axis="y", visible=False)
sekil_kaydet(fig, "sekil_auc_orman")

# Ş7: ROC eğrileri - en iyi 3 öznitelik + lojistik model
fig, ax = plt.subplots(figsize=(5.4, 5.2))
for k_, f in enumerate(en_iyi[:3]):
    fpr_, tpr_ = roc_egrileri[f]
    a_ = T10.loc[T10.kod == f, "AUC"].iloc[0]
    ax.plot(fpr_, tpr_, color=[RENK["mavi"], RENK["su"], RENK["sari"]][k_], lw=2,
            label=f"{OZNITELIK_ADLARI[f]} (AUC={a_:.3f})".replace(".", ","))
fpr_, tpr_, _ = roc_curve(y, p_lr)
ax.plot(fpr_, tpr_, color=RENK["turuncu"], lw=2, label=f"Lojistik regresyon (AUC={auc_lr['auc']:.3f})".replace(".", ","))
yd = tani["youden"]
ax.scatter([1 - yd["ozgulluk"]], [yd["duyarlilik"]], s=60, color=RENK["metin"], zorder=5)
ax.annotate(f"{OZNITELIK_ADLARI[TEST_F]}\nYouden kesimi ≥{kesim_y:.2f}".replace(".", ","), (1 - yd["ozgulluk"], yd["duyarlilik"]),
            xytext=(0.28, 0.62), fontsize=8, arrowprops=dict(arrowstyle="-", color=RENK["metin2"], lw=0.8))
ax.plot([0, 1], [0, 1], color="#898781", lw=1)
ax.set_xlabel("1 − Özgüllük (yanlış pozitif oranı)")
ax.set_ylabel("Duyarlılık (gerçek pozitif oranı)")
ax.set_title("ROC eğrileri (örneklem içi)", loc="left")
ax.legend(loc="lower right", fontsize=7.5)
ax.set_aspect("equal")
sekil_kaydet(fig, "sekil_roc_oznitelik")

# Ş8: Ana test özniteliğinin histogramı + kesim noktaları
fig, ax = plt.subplots(figsize=(7, 3.4))
xv = df[TEST_F].to_numpy()
bins = np.linspace(np.percentile(xv, 0.1), np.percentile(xv, 99.9), 70)
ax.hist(nonik[TEST_F], bins=bins, density=True, color=RENK["interiktal"], alpha=0.55, label=f"Nöbet-dışı (n={len(nonik):,})".replace(",", "."))
ax.hist(iktal[TEST_F], bins=bins, density=True, color=RENK["iktal"], alpha=0.65, label=f"İktal (n={len(iktal):,})".replace(",", "."))
ust = ax.get_ylim()[1]
ax.axvline(kesim_y, color=RENK["metin"], lw=1.5)
ax.text(kesim_y + 0.03, ust * 0.92, f"Youden kesimi = {kesim_y:.2f}".replace(".", ","), fontsize=8)
ax.axvline(kesim_99, color=RENK["metin2"], lw=1.2, ls=(0, (4, 3)))
ax.text(kesim_99 + 0.03, ust * 0.74, f"Özgüllük ≥%99\nkesimi = {kesim_99:.2f}".replace(".", ","), fontsize=8,
        color=RENK["metin2"])
ax.set_xlabel(f"{OZNITELIK_ADLARI[TEST_F]} (log10 µV²)")
ax.set_ylabel("Yoğunluk")
ax.set_title(f"{OZNITELIK_ADLARI[TEST_F]} özniteliğinin sınıflara göre dağılımı", loc="left")
ax.legend(fontsize=8, loc="upper left")
sekil_kaydet(fig, "sekil_ll_histogram")

# Ş9: Prevalans - PKD / NKD
fig, ax = plt.subplots(figsize=(7, 3.8))
for ad, renk, etiket in [("youden", RENK["mavi"], "Youden kesimi"), ("ozgulluk99", RENK["turuncu"], "Özgüllük ≥%99 kesimi")]:
    ppv, npv = ia.ppv_npv_prevalans(tani[ad]["duyarlilik"], tani[ad]["ozgulluk"], prev)
    ax.plot(prev, ppv, color=renk, lw=2, label=f"PKD – {etiket}")
ppv, npv = ia.ppv_npv_prevalans(tani["youden"]["duyarlilik"], tani["youden"]["ozgulluk"], prev)
ax.plot(prev, npv, color=RENK["su"], lw=2, label="NKD – Youden kesimi")
for p_, et, xk, yk, ha in [(OZET["nobet_yuku_tum"], f"Gerçek nöbet yükü\n({len(HASTALAR)} hastanın tüm kayıtları)", 0.93, 0.88, "right"),
                           (OZET["orneklem_prevalansi"], "Bu örneklem", 1.08, 0.53, "left")]:
    ax.axvline(p_, color="#898781", lw=1)
    ax.text(p_ * xk, yk, f"{et}\n%{100 * p_:.2f}".replace(".", ","), fontsize=7.5, color=RENK["metin2"],
            ha=ha, va="top")
ax.set_xscale("log")
ax.set_ylim(0, 1.02)
ax.set_xlabel("Prevalans (iktal epok oranı, log ölçek)")
ax.set_ylabel("Kestirim değeri")
ax.set_title("Prevalansın pozitif/negatif kestirim değerine etkisi (Bayes teoremi)", loc="left")
ax.legend(fontsize=8, loc="center left")
sekil_kaydet(fig, "sekil_prevalans")

# Ş10: Lojistik regresyon OR orman grafiği
t = T13[T13.kod != "const"].iloc[::-1]
fig, ax = plt.subplots(figsize=(6.6, 0.45 * len(t) + 1.2))
yy = np.arange(len(t))
ax.hlines(yy, t.OR_GA_alt, t.OR_GA_ust, color=RENK["metin2"], lw=2)
ax.scatter(t.OR, yy, s=50, color=[RENK["iktal"] if o > 1 else RENK["interiktal"] for o in t.OR],
           edgecolor="white", linewidth=1.5, zorder=3)
ax.axvline(1, color="#898781", lw=1)
ax.set_xscale("log")
ax.set_yticks(yy)
ax.set_yticklabels(t.degisken, fontsize=9)
for yi, o in zip(yy, t.OR):
    ax.text(o, yi + 0.22, f"{o:.2f}".replace(".", ","), fontsize=7.5, color=RENK["metin2"], ha="center")
ax.set_xlabel("Odds oranı (1 SS artış başına, log ölçek) ve %95 GA")
ax.set_title("Çok değişkenli lojistik regresyon", loc="left")
ax.grid(axis="y", visible=False)
sekil_kaydet(fig, "sekil_lojistik_or")

(SONUC / "istatistik_ozet.json").write_text(json.dumps(OZET, indent=2, ensure_ascii=False, default=float),
                                            encoding="utf-8")
print(json.dumps({k: OZET[k] for k in ["n_epok", "n_iktal", "orneklem_prevalansi", "nobet_yuku_tum",
                                        "eslesmis_nobet_n", "anova_logLL", "friedman_LL", "lojistik"]},
                 indent=1, ensure_ascii=False, default=float))
print(T10[["oznitelik", "yon", "AUC", "GA_alt", "GA_ust", "youden_kesim", "duyarlilik", "ozgulluk"]].round(3).to_string())
print(T13.round(3).to_string())
print(pd.DataFrame(tani).T[["kesim", "duyarlilik", "ozgulluk", "pkd", "nkd", "dogruluk", "pbo", "nbo", "dor", "kappa"]].to_string())
