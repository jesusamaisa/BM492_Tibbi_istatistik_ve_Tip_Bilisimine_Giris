"""7. adım: Sunum için sayısal özet (sonuclar/sunum_verisi.json) ve dekoratif EEG şeridi üretir."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import mne  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from PIL import Image  # noqa: E402
from scipy import signal  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from ortak import BANT, FS, OZNITELIK_ADLARI, SEKIL, SONUC, UYELER, VERI  # noqa: E402

mne.set_log_level("ERROR")


def tr(x, d=1):
    return f"{x:.{d}f}".replace(".", ",")


def yz(x, d=1):
    return "%" + tr(100 * x, d)


# ---------------------------------------------------------------------------
# Dekoratif EEG şeridi (şeffaf zemin; nöbet öncesi beyaz, nöbet turuncu)
# ---------------------------------------------------------------------------
raw = mne.io.read_raw_edf(VERI / "chb01" / "chb01_03.edf", preload=True)
k = raw.ch_names.index("F3-C3")
x = raw.get_data(picks=[k])[0] * 1e6
x = signal.sosfiltfilt(signal.butter(4, BANT, btype="bandpass", fs=FS, output="sos"), x)
t0, t1, sb = 2976, 3016, 2996
seg = x[t0 * FS: t1 * FS]
t = np.arange(len(seg)) / FS + t0
fig = plt.figure(figsize=(16, 2.2), dpi=150)
ax = fig.add_axes([0, 0, 1, 1])
ax.plot(t[t < sb], seg[t < sb], color="white", lw=1.4, alpha=0.85)
ax.plot(t[t >= sb], seg[t >= sb], color="#eb6834", lw=1.6)
ax.set_xlim(t0, t1)
ax.axis("off")
fig.savefig(SEKIL / "eeg_serit.png", transparent=True)
plt.close(fig)

# ---------------------------------------------------------------------------
# Sayısal özet
# ---------------------------------------------------------------------------
OZ = json.loads((SONUC / "istatistik_ozet.json").read_text(encoding="utf-8"))
SO = json.loads((SONUC / "siniflandirma_ozet.json").read_text(encoding="utf-8"))
VO = json.loads((SONUC / "veri_ozeti.json").read_text(encoding="utf-8"))
T5 = pd.read_csv(SONUC / "T5_iki_grup.csv")
T6 = pd.read_csv(SONUC / "T6_nobet_duzeyi_eslesmis.csv")
T10 = pd.read_csv(SONUC / "T10_roc_oznitelikler.csv")
T11 = pd.read_csv(SONUC / "T11_delong_karsilastirma.csv")
T11b = pd.read_csv(SONUC / "T11b_hasta_bazinda_auc.csv")
T13 = pd.read_csv(SONUC / "T13_lojistik_regresyon.csv")
T14 = pd.read_csv(SONUC / "T14_model_karsilastirma.csv")
T16 = pd.read_csv(SONUC / "T16_en_iyi_model_hasta_bazinda.csv")
T17 = pd.read_csv(SONUC / "T17_olay_odunlesim.csv")
T14["anahtar"] = T14["model"] + " | " + T14["oznitelik_olcekleme"]
en = T14[T14.anahtar == SO["en_iyi_model"]].iloc[0]
ty, t99 = OZ["tani_ana"]["youden"], OZ["tani_ana"]["ozgulluk99"]
prev = OZ["prevalans_senaryolari"]
kg = f"{OZ['nobet_yuku_tum']:.4f}"
pareto = T17[T17.olay_duyarliligi >= 0.999].sort_values("yanlis_alarm_24s").iloc[0]
g = T10[T10.kod == "log_guc"].iloc[0]
ll = T10[T10.kod == "ll"].iloc[0]
ll08 = T11b[(T11b.hasta == "chb08") & (T11b.oznitelik == OZNITELIK_ADLARI["ll"])].iloc[0]

veri = {
    "n_epok": f"{OZ['n_epok']:,}".replace(",", "."), "n_iktal": str(OZ["n_iktal"]),
    "kayit_saat": tr(VO["kayit_suresi_saat"]), "nobet_n": str(OZ["nobet_suresi"]["n"]),
    "sure_ort": tr(OZ["nobet_suresi"]["ort"]), "sure_ss": tr(OZ["nobet_suresi"]["ss"]),
    "sure_medyan": tr(OZ["nobet_suresi"]["medyan"]), "sure_min": str(OZ["nobet_suresi"]["min"]),
    "sure_max": str(OZ["nobet_suresi"]["max"]),
    "nobet_hizi": tr(OZ["nobet_hizi_saat_tum"][0], 2), "nobet_hizi_gun": tr(24 * OZ["nobet_hizi_saat_tum"][0]),
    "nobet_yuku": yz(OZ["nobet_yuku_tum"], 2), "orn_prev": yz(OZ["orneklem_prevalansi"], 2),
    "kw_sure_p": "< 0,001" if OZ["nobet_suresi_hasta_kw"]["p"] < 0.001 else tr(OZ["nobet_suresi_hasta_kw"]["p"], 3),
    "anlamli_epok": int((T5.p_MWU_holm < 0.05).sum()), "anlamli_nobet": int((T6.p_wilcoxon_holm < 0.05).sum()),
    "buyuk_etki": int((T5.cliffs_delta.abs() >= 0.474).sum()),
    "ll_artan": f"{int(T6[T6.kod == 'll'].artan_nobet.iloc[0])}/{int(T6[T6.kod == 'll'].n.iloc[0])}",
    "anova_F": tr(OZ["anova_logLL"]["F"]), "anova_eta2": tr(OZ["anova_logLL"]["eta2"], 3),
    "anova_sd2": f"{OZ['anova_logLL']['sd2']:,}".replace(",", "."),
    "friedman": tr(OZ["friedman_LL"]["chi2"], 2), "kendall": tr(OZ["friedman_LL"]["kendall_W"], 2),
    "auc_g": tr(g.AUC, 3), "auc_g_ga": f"{tr(g.GA_alt, 3)}–{tr(g.GA_ust, 3)}",
    "auc_ll": tr(ll.AUC, 3), "auc_ll_ga": f"{tr(ll.GA_alt, 3)}–{tr(ll.GA_ust, 3)}",
    "delong_z": tr(T11.iloc[0].z, 2), "ll08": tr(ll08.auc, 3),
    "kesim_y": tr(ty["kesim"], 2), "kesim_99": tr(t99["kesim"], 2),
    "a": f"{ty['a_GP']:,}".replace(",", "."), "b": f"{ty['b_YP']:,}".replace(",", "."),
    "c": f"{ty['c_YN']:,}".replace(",", "."), "d": f"{ty['d_GN']:,}".replace(",", "."),
    "se": yz(ty["duyarlilik"]), "sp": yz(ty["ozgulluk"]), "pkd": yz(ty["pkd"]), "nkd": yz(ty["nkd"]),
    "pbo": tr(ty["pbo"], 1), "nbo": tr(ty["nbo"], 3), "dor": tr(ty["dor"], 1), "kappa": tr(ty["kappa"], 2),
    "se99": yz(t99["duyarlilik"]), "sp99": yz(t99["ozgulluk"]), "pkd99": yz(t99["pkd"]), "pbo99": tr(t99["pbo"], 1),
    "ypders": yz(ty["yp_orani_ders"]), "fpr": yz(ty["fpr"]),
    "pkd_gercek": yz(prev["youden"][kg]["pkd"]), "pkd99_gercek": yz(prev["ozgulluk99"][kg]["pkd"]),
    "nkd_gercek": yz(prev["youden"][kg]["nkd"], 2),
    "lr_r2": tr(OZ["lojistik"]["mcfadden_R2"], 3), "lr_auc": tr(OZ["lojistik"]["auc_orneklem_ici"]["auc"], 3),
    "lr_or_g": tr(T13[T13.kod == "log_guc"].OR.iloc[0]), "lr_or_k": tr(T13[T13.kod == "basiklik"].OR.iloc[0], 2),
    "lr_hasta_ki2": tr(OZ["lojistik_hasta_etkisi"]["LR_ki2"]),
    "vif_n": len(OZ["vif_secilen"]),
    "en_model": SO["en_iyi_model"], "en_auc": tr(en.AUC_havuz, 3), "en_se": yz(en.duyarlilik), "en_sp": yz(en.ozgulluk),
    "en_pkd": yz(en.pkd), "en_bal": yz(en.dengeli_dogruluk), "en_olay": f"{int(round(en.olay_duyarliligi * 24))}/24",
    "en_gecikme": tr(en.medyan_gecikme_sn), "en_ya24": tr(en.yanlis_alarm_24s, 0),
    "pareto_ya24": tr(pareto.yanlis_alarm_24s, 0), "pareto_gecikme": tr(pareto.medyan_gecikme_sn, 0),
    "p80_duy": yz(T17[T17.olay_duyarliligi >= 0.79].sort_values("yanlis_alarm_24s").iloc[0].olay_duyarliligi, 0),
    "p80_ya24": tr(T17[T17.olay_duyarliligi >= 0.79].sort_values("yanlis_alarm_24s").iloc[0].yanlis_alarm_24s, 0),
    "p80_gecikme": tr(T17[T17.olay_duyarliligi >= 0.79].sort_values("yanlis_alarm_24s").iloc[0].medyan_gecikme_sn, 0),
    "modeller": [
        {"model": m, "ham": round(float(T14[(T14.model == m) & (T14.oznitelik_olcekleme == "Ham")].AUC_havuz.iloc[0]), 3),
         "norm": round(float(T14[(T14.model == m) & (T14.oznitelik_olcekleme != "Ham")].AUC_havuz.iloc[0]), 3),
         "bal_norm": round(float(T14[(T14.model == m) & (T14.oznitelik_olcekleme != "Ham")].dengeli_dogruluk.iloc[0]), 3)}
        for m in T14.model.unique()],
    "hasta": T16.round(3).to_dict(orient="records"),
    "uyeler": [{"ad": a, "no": n, "kisa": " ".join(a.split()[:-1])} for a, n in UYELER],
}
# ---------------------------------------------------------------------------
# 10 hasta: veri güdümlü metin parçaları
# ---------------------------------------------------------------------------
T1 = pd.read_csv(SONUC / "T1_hasta_ozellikleri.csv")
T5b = T5.sort_values("cliffs_delta", key=abs, ascending=False)
uzun = T1.sort_values("sure_medyan", ascending=False).iloc[0]
g_h = T11b[T11b.oznitelik == OZNITELIK_ADLARI["log_guc"]].sort_values("auc")
ll_h = T11b[T11b.oznitelik == OZNITELIK_ADLARI["ll"]].sort_values("auc")
w_g = T6[T6.kod == "log_guc"].iloc[0]
w_k = T6[T6.kod == "basiklik"].iloc[0]
vif0 = OZ["vif_gecmis"][0]
T8b = pd.read_csv(SONUC / "T8b_tukey_logLL.csv")
yas_fmt = lambda x: tr(x).replace(",0", "")  # noqa: E731
veri.update({
    "n_hasta": str(len(T1)), "n_kiz": str(int((T1.cinsiyet == "F").sum())), "n_erkek": str(int((T1.cinsiyet == "M").sum())),
    "yas_min": yas_fmt(T1.yas.min()), "yas_max": yas_fmt(T1.yas.max()), "n_dosya": str(VO["dosyalar"]),
    "uzun_hasta": uzun.hasta, "uzun_yas": yas_fmt(uzun.yas), "uzun_medyan": tr(uzun.sure_medyan, 0),
    "g_artan": f"{int(w_g.artan_nobet)}/{int(w_g.n)}", "k_azalan": f"{int(w_k.n - w_k.artan_nobet)}/{int(w_k.n)}",
    "normal_red": f"{OZ['normal_olmayan_sayi']}/{OZ['normallik_toplam']}", "n_esl": str(OZ["eslesmis_nobet_n"]),
    "g_kotu_hasta": g_h.iloc[0].hasta, "g_kotu_auc": tr(g_h.iloc[0].auc, 3), "g_iyi_n": str(int((g_h.auc >= 0.9).sum())),
    "ll_kotu": ", ".join(f"{r.hasta} ({tr(r.auc, 2)})" for r in ll_h[ll_h.auc < 0.7].itertuples()),
    "auc_sinif": "mükemmel" if g.AUC >= 0.9 else ("iyi" if g.AUC >= 0.8 else "orta"),
    "n_auc08": str(int((T10.AUC >= 0.8).sum())),
    "pkd_her": str(round(1 / ty["pkd"])), "alarm_her": str(round(1 / prev["youden"][kg]["pkd"])),
    "orn_kat": tr(OZ["orneklem_prevalansi"] / OZ["nobet_yuku_tum"], 1),
    "vif_n0": str(len(vif0)), "vif_max": tr(max(vif0.values()), 0), "lr_hasta_sd": str(OZ["lojistik_hasta_etkisi"]["sd"]),
    "tukey_ns": ", ".join(f"{r.group1}–{r.group2}" for r in T8b.itertuples() if not r.reject),
    "buyuk_etki_adlar": " ve ".join(T5b[T5b.cliffs_delta.abs() >= 0.474].oznitelik.tolist()),
    "ya_saat_epok": tr(OZ["yanlis_alarm_saat_epok"]["youden"], 0),
    "pbo_kat": tr(ty["pbo"], 0),
})

# ---------------------------------------------------------------------------
# Derin öğrenme (11_derin_ogrenme.py)
# ---------------------------------------------------------------------------
DZ = json.loads((SONUC / "derin_ozet.json").read_text(encoding="utf-8"))
T19 = pd.read_csv(SONUC / "T19_tum_modeller_lopo.csv")
T20 = pd.read_csv(SONUC / "T20_hasta_auc_tum_modeller.csv")
T21 = pd.read_csv(SONUC / "T21_hasta_auc_wilcoxon.csv")
mr = lambda ad: T19[T19.model == ad].iloc[0]  # noqa: E731
en_d, ref = mr(DZ["en_iyi_derin"]), mr(DZ["referans_model"])
genis = T20.pivot(index="hasta", columns="model", values="auc")
pp = lambda x: "< 0,001" if x < 0.001 else "= " + tr(x, 3)  # noqa: E731


def model_ozet(r):
    return {"ad": r.model, "aile": r.aile, "auc": tr(r.AUC, 3), "auc_ga": f"{tr(r.AUC_ga_alt, 3)}–{tr(r.AUC_ga_ust, 3)}",
            "auc_f": round(float(r.AUC), 3), "se": yz(r.duyarlilik), "sp": yz(r.ozgulluk), "pkd": yz(r.pkd),
            "olay": f"{int(r.tespit_edilen)}/{int(r.nobet_sayisi)}", "olay_y": yz(r.olay_duyarliligi, 0),
            "ya24": tr(r.yanlis_alarm_24s, 0), "gecikme": tr(r.medyan_gecikme_sn, 0),
            "delong_p": None if pd.isna(r.delong_p) else pp(r.delong_p),
            "mcnemar_p": None if pd.isna(r.mcnemar_p) else pp(r.mcnemar_p),
            "hasta_auc_medyan": tr(genis[r.model].median(), 3), "hasta_auc_min": tr(genis[r.model].min(), 3)}


wil_ref = T21[(T21.model_1 == DZ["en_iyi_derin"]) & (T21.model_2 == DZ["referans_model"])]
veri["dl"] = {
    "en": model_ozet(en_d), "ref": model_ozet(ref),
    "modeller": [model_ozet(r) for r in T19.itertuples()],
    "fr_ki2": tr(DZ["friedman"]["ki2"], 2), "fr_sd": str(DZ["friedman"]["sd"]), "fr_p": pp(DZ["friedman"]["p"]),
    "fr_w": tr(DZ["friedman"]["kendall_w"], 2), "fr_anlamli": DZ["friedman"]["p"] < 0.05,
    "sira": [{"model": k, "sira": tr(v, 1)} for k, v in DZ["ortalama_sira"].items()],
    "wil_p": pp(float(wil_ref.p_holm.iloc[0])) if len(wil_ref) else None,
    "wil_kazanan": f"{int(wil_ref.kazanan_hasta.iloc[0])}/{len(genis)}" if len(wil_ref) else None,
    "param_2d": f"{DZ['parametre']['spektro2d']:,}".replace(",", "."), "param_1d": f"{DZ['parametre']['ham1d']:,}".replace(",", "."),
    "sure_2d": tr(DZ["kat_basina_sure_sn"]["spektro2d"], 0), "sure_1d": tr(DZ["kat_basina_sure_sn"]["ham1d"], 0),
    "toplam_dk": tr(DZ["toplam_egitim_sn"] / 60, 0), "epok": str(DZ["epok"]), "cihaz": DZ["cihaz"].replace("NVIDIA GeForce ", ""),
    "g_kotu_dl": tr(genis.loc[g_h.iloc[0].hasta, DZ["en_iyi_derin"]], 3),
    "delong_anlamli": (not pd.isna(en_d.delong_p)) and en_d.delong_p < 0.05 and en_d.AUC > ref.AUC,
    "auc_fark": tr(en_d.AUC - ref.AUC, 3),
}

# Şekil en-boy oranları (sunumda bozulmadan yerleştirmek için)
veri["oran"] = {p.stem: round(Image.open(p).size[0] / Image.open(p).size[1], 4) for p in SEKIL.glob("*.png")}
(SONUC / "sunum_verisi.json").write_text(json.dumps(veri, indent=1, ensure_ascii=False), encoding="utf-8")
print(json.dumps({k: v for k, v in veri.items() if k not in ("oran", "hasta")}, ensure_ascii=False)[:1500])
print(veri["oran"])
