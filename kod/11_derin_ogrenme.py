"""11. adım: Görüntü tabanlı derin öğrenme – LOPO eğitimi ve klasik yöntemlerle istatistiksel karşılaştırma.

Tasarım
  * Dış döngü: hasta-dışarıda-bırak (LOPO). Her katmanda 1 test hastası, 1 doğrulama hastası
    (listede test hastasından sonraki), 8 eğitim hastası.
  * Erken durdurma (en iyi doğrulama AUC'si) ve karar eşiği (Youden J) YALNIZCA doğrulama hastasından.
  * Modeller: 2D-CNN (spektrogram görüntüsü), 1D-CNN (ham EEG), ikisinin olasılık ortalaması (topluluk).
  * Klasik yöntemlerle AYNI epoklar üzerinde eşleştirilmiş karşılaştırma: DeLong (AUC), McNemar (kararlar),
    hasta bazında AUC'ler için Friedman + Wilcoxon (Holm), olay düzeyi duyarlılık / yanlış alarm.

Çalıştırma: python 11_derin_ogrenme.py [--yeniden]   (eğitim sonuçları önbellekte varsa yeniden eğitmez)
Çıktı: sonuclar/T19..T21, derin_ozet.json, oof_derin.npz; sekiller/sekil_goruntu_isleme, sekil_derin_*.png
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import torch  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402
from scipy import stats  # noqa: E402
from sklearn.metrics import roc_curve  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
import derin_model as dm  # noqa: E402
import istatistik_araclari as ia  # noqa: E402
from olay_degerlendirme import olay_degerlendir  # noqa: E402
from ortak import HASTALAR, KANALLAR, ONBELLEK, RENK, SEKIL, SONUC, mpl_stil  # noqa: E402

mpl_stil()
EPOK = 15
TURLER = ["spektro2d", "ham1d"]
MODEL_DIR = ONBELLEK / "modeller"
MODEL_DIR.mkdir(exist_ok=True)

ap = argparse.ArgumentParser()
ap.add_argument("--yeniden", action="store_true")
ARG = ap.parse_args()

D = dm.Veri()
meta = D.meta
y, hasta = D.y, D.hasta
oz = pd.read_csv(SONUC / "oznitelikler.csv", usecols=["hasta", "dosya", "epok", "t_sn", "y"])
assert len(oz) == len(meta) and (oz["dosya"].to_numpy() == meta["dosya"].to_numpy()).all() \
    and (oz["epok"].to_numpy() == meta["epok"].to_numpy()).all(), "Önbellek ile öznitelik tablosu hizalı değil: 10'u yeniden çalıştırın"
nb = pd.read_csv(SONUC / "nobetler.csv")


def dogrulama_hastasi(h: str) -> str:
    return HASTALAR[(HASTALAR.index(h) + 1) % len(HASTALAR)]


# ===========================================================================
# 1) LOPO eğitimi (önbellekli)
# ===========================================================================
ONB = SONUC / "oof_derin.npz"
if ARG.yeniden or not ONB.exists():
    kayit, gecmisler, bilgi = {}, {}, {}
    t_tum = time.time()
    for tur in TURLER:
        skor = np.full(len(y), np.nan)
        val_skor = {}
        for i, h in enumerate(HASTALAR):
            dog = dogrulama_hastasi(h)
            egitim = [x for x in HASTALAR if x not in (h, dog)]
            r = dm.egit(D, dm.Ayarlar(tur=tur, epok=EPOK, tohum=i), egitim, [dog], [h])
            skor[hasta == h] = r.test_skor
            val_skor[h] = r.val_skor
            gecmisler[f"{tur}|{h}"] = {"gecmis": r.gecmis, "en_iyi_epok": r.en_iyi_epok, "sure_sn": r.sure_sn}
            torch.save(r.model.state_dict(), MODEL_DIR / f"{tur}_{h}.pt")
            g = r.gecmis[r.en_iyi_epok - 1]
            print(f"{tur:9s} test={h} doğr.={dog}  en iyi epok={r.en_iyi_epok:2d}  val AUC={g['val_auc']:.3f}  "
                  f"test AUC={g['test_auc']:.3f}  ({r.sure_sn:.0f} sn, toplam {time.time() - t_tum:.0f} sn)", flush=True)
        kayit[tur] = skor
        for h in HASTALAR:
            kayit[f"{tur}__val__{h}"] = val_skor[h]
        bilgi[tur] = {"parametre": dm.parametre_sayisi(dm.model_olustur(tur))}
        D.bosalt()
    np.savez_compressed(ONB, **kayit)
    (SONUC / "derin_egitim_gecmisi.json").write_text(json.dumps(
        {"gecmis": gecmisler, "bilgi": bilgi, "toplam_sure_sn": time.time() - t_tum, "epok": EPOK,
         "cihaz": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU"},
        indent=1, ensure_ascii=False, default=float), encoding="utf-8")
Z = np.load(ONB)
GE = json.loads((SONUC / "derin_egitim_gecmisi.json").read_text(encoding="utf-8"))

# ===========================================================================
# 2) Skorlar, eşikler, kararlar
# ===========================================================================
skorlar, tahminler, esikler = {}, {}, {}
DERIN = {"spektro2d": "2D-CNN (spektrogram görüntüsü)", "ham1d": "1D-CNN (ham EEG)", "topluluk": "CNN topluluğu (2D + 1D)"}
for tur in TURLER + ["topluluk"]:
    s = (Z["spektro2d"] + Z["ham1d"]) / 2 if tur == "topluluk" else Z[tur]
    tah = np.zeros(len(y), int)
    es = {}
    for h in HASTALAR:
        dog = dogrulama_hastasi(h)
        vs = (Z[f"spektro2d__val__{h}"] + Z[f"ham1d__val__{h}"]) / 2 if tur == "topluluk" else Z[f"{tur}__val__{h}"]
        es[h] = ia.youden_kesim(y[hasta == dog], vs)["kesim"]
        tah[hasta == h] = (s[hasta == h] >= es[h]).astype(int)
    skorlar[DERIN[tur]], tahminler[DERIN[tur]], esikler[DERIN[tur]] = s, tah, es

# Klasik yöntemler (03): her model için daha iyi ölçekleme sürümü
T14 = pd.read_csv(SONUC / "T14_model_karsilastirma.csv")
SO = json.loads((SONUC / "siniflandirma_ozet.json").read_text(encoding="utf-8"))
OOF = np.load(SONUC / "oof_skorlar.npz")
OOT = np.load(SONUC / "oof_tahminler.npz")
temiz = lambda k: k.replace(" ", "_").replace("|", "").replace("(", "").replace(")", "")  # noqa: E731
KLASIK = {}
for m, g in T14.groupby("model", sort=False):
    r = g.sort_values("AUC_havuz", ascending=False).iloc[0]
    anah = f"{m} | {r.oznitelik_olcekleme}"
    ad = f"{m} – {'normalize' if r.oznitelik_olcekleme != 'Ham' else 'ham'}"
    KLASIK[ad] = anah
    skorlar[ad], tahminler[ad] = OOF[temiz(anah)], OOT[anah]
REF_ANAH = SO["en_iyi_model"]
REF = next(ad for ad, a in KLASIK.items() if a == REF_ANAH) if REF_ANAH in KLASIK.values() else None
if REF is None:  # en iyi klasik model daha düşük AUC'li ölçekleme sürümüyse ayrıca ekle
    REF = REF_ANAH.replace(" | ", " – ")
    skorlar[REF], tahminler[REF] = OOF[temiz(REF_ANAH)], OOT[REF_ANAH]
    KLASIK[REF] = REF_ANAH

# ===========================================================================
# 3) Karşılaştırma tablosu (T19) ve hasta bazında AUC (T20)
# ===========================================================================
satirlar, hasta_auc = [], []
for ad in list(KLASIK) + list(DERIN.values()):
    s, t = skorlar[ad], tahminler[ad]
    a = ia.auc_delong(y, s)
    r = ia.tani_olcutleri(y, t)
    o = olay_degerlendir(oz, t, nb)
    dl = ia.delong_karsilastir(y, skorlar[REF], s) if ad != REF else None
    mc = ia.mcnemar(tahminler[REF] == y, t == y) if ad != REF else None
    satirlar.append({
        "model": ad, "aile": "Derin öğrenme" if ad in DERIN.values() else "Klasik (öznitelik)",
        "AUC": a["auc"], "AUC_ga_alt": a["ga_alt"], "AUC_ga_ust": a["ga_ust"],
        "delong_z": dl["z"] if dl else np.nan, "delong_p": dl["p"] if dl else np.nan,
        "duyarlilik": r["duyarlilik"], "ozgulluk": r["ozgulluk"], "pkd": r["pkd"], "nkd": r["nkd"],
        "dengeli_dogruluk": r["dengeli_dogruluk"], "kappa": r["kappa"], "f1": r["f1"],
        "mcnemar_b": mc[0] if mc else np.nan, "mcnemar_c": mc[1] if mc else np.nan,
        "mcnemar_p": mc[3] if mc else np.nan,
        "tespit_edilen": o["tespit_edilen"], "nobet_sayisi": o["nobet_sayisi"], "olay_duyarliligi": o["olay_duyarliligi"],
        "medyan_gecikme_sn": o["medyan_gecikme_sn"], "yanlis_alarm_24s": o["yanlis_alarm_24s"],
    })
    for h in HASTALAR:
        m = hasta == h
        hasta_auc.append({"hasta": h, "model": ad, "auc": ia.auc_delong(y[m], s[m])["auc"],
                          "duyarlilik": ia.tani_olcutleri(y[m], t[m])["duyarlilik"],
                          "ozgulluk": ia.tani_olcutleri(y[m], t[m])["ozgulluk"]})
T19 = pd.DataFrame(satirlar)
dl_p = T19["delong_p"].to_numpy()
ok = ~np.isnan(dl_p)
T19.loc[ok, "delong_p_holm"] = ia.holm(dl_p[ok])
T19.to_csv(SONUC / "T19_tum_modeller_lopo.csv", index=False, encoding="utf-8-sig")
T20 = pd.DataFrame(hasta_auc)
T20.to_csv(SONUC / "T20_hasta_auc_tum_modeller.csv", index=False, encoding="utf-8-sig")

# Friedman: 10 hasta (blok) x k model (işlem)
genis = T20.pivot(index="hasta", columns="model", values="auc")[T19.model.tolist()]
fr = stats.friedmanchisquare(*[genis[c].to_numpy() for c in genis.columns])
k, n = genis.shape[1], genis.shape[0]
kendall_w = fr.statistic / (n * (k - 1))
ortalama_sira = genis.rank(axis=1, ascending=False).mean().sort_values()
# Post-hoc: en iyi derin model ve topluluk vs referans + derin modeller arası (Wilcoxon, Holm)
cift = [(DERIN["topluluk"], REF), (DERIN["spektro2d"], REF), (DERIN["ham1d"], REF), (DERIN["spektro2d"], DERIN["ham1d"])]
wil = []
for a_, b_ in cift:
    w = stats.wilcoxon(genis[a_], genis[b_], zero_method="wilcox")
    wil.append({"model_1": a_, "model_2": b_, "medyan_fark": float((genis[a_] - genis[b_]).median()),
                "W": float(w.statistic), "p": float(w.pvalue), "kazanan_hasta": int((genis[a_] > genis[b_]).sum())})
T21 = pd.DataFrame(wil)
T21["p_holm"] = ia.holm(T21["p"].to_numpy())
T21.to_csv(SONUC / "T21_hasta_auc_wilcoxon.csv", index=False, encoding="utf-8-sig")

en_derin = T19[T19.aile == "Derin öğrenme"].sort_values("AUC", ascending=False).iloc[0]
egitim_sure = {t: float(np.mean([GE["gecmis"][f"{t}|{h}"]["sure_sn"] for h in HASTALAR])) for t in TURLER}
en_iyi_epok = {t: float(np.median([GE["gecmis"][f"{t}|{h}"]["en_iyi_epok"] for h in HASTALAR])) for t in TURLER}
DV = json.loads((SONUC / "derin_veri_ozeti.json").read_text(encoding="utf-8"))
ozet = {
    "hasta_sayisi": n, "model_sayisi": k, "referans_model": REF, "en_iyi_derin": en_derin["model"],
    "friedman": {"ki2": float(fr.statistic), "sd": k - 1, "p": float(fr.pvalue), "kendall_w": float(kendall_w)},
    "ortalama_sira": ortalama_sira.round(2).to_dict(),
    "wilcoxon": T21.to_dict(orient="records"),
    "parametre": {t: GE["bilgi"][t]["parametre"] for t in TURLER},
    "epok": GE["epok"], "cihaz": GE["cihaz"], "toplam_egitim_sn": GE["toplam_sure_sn"],
    "kat_basina_sure_sn": egitim_sure, "medyan_en_iyi_epok": en_iyi_epok, "veri": DV,
    "esikler": {m: v for m, v in esikler.items()},
}
(SONUC / "derin_ozet.json").write_text(json.dumps(ozet, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
print(T19[["model", "AUC", "AUC_ga_alt", "AUC_ga_ust", "delong_p", "duyarlilik", "ozgulluk", "pkd",
           "tespit_edilen", "yanlis_alarm_24s", "medyan_gecikme_sn"]].round(3).to_string())
print("Friedman:", ozet["friedman"])
print(T21.round(4).to_string())

# ===========================================================================
# 4) ŞEKİLLER
# ===========================================================================
MR = {DERIN["spektro2d"]: RENK["turuncu"], DERIN["ham1d"]: RENK["mor"], DERIN["topluluk"]: RENK["kirmizi"]}
KR = [RENK["mavi"], RENK["su"], RENK["sari"], RENK["magenta"], RENK["yesil"]]
for i, ad in enumerate(KLASIK):
    MR[ad] = KR[i % len(KR)]


def iraksak_cmap():
    from matplotlib.colors import LinearSegmentedColormap
    return LinearSegmentedColormap.from_list("mbt", [RENK["mavi"], "#fafaf8", RENK["turuncu"]])


# --- 4a) Görüntü işleme hattı: interiktal vs iktal epok ---
NORM = np.load(ONBELLEK / "normalizasyon.npz")
HAM = np.load(ONBELLEK / "ham.npy", mmap_mode="r")
SP = np.load(ONBELLEK / "spektro.npy", mmap_mode="r")
LG = pd.read_csv(SONUC / "oznitelikler.csv", usecols=["log_guc"])["log_guc"].to_numpy()
h0 = "chb01"
ik = np.where((hasta == h0) & (y == 1))[0]
i_ik = ik[np.argsort(-LG[ik])][len(ik) // 4]
ii = np.where((hasta == h0) & (meta["faz"].to_numpy() == "interiktal"))[0]
i_ii = ii[len(ii) // 2]
kanal = KANALLAR.index("F3-C3") if "F3-C3" in KANALLAR else 0
fig, axs = plt.subplots(2, 4, figsize=(13, 5.6), gridspec_kw={"width_ratios": [1.5, 1, 1, 1]})
for r_, (idx, baslik) in enumerate([(i_ii, "İnteriktal epok"), (i_ik, "İktal (nöbet) epoğu")]):
    x = HAM[idx, kanal].astype(float) * NORM[f"{h0}_ham_olcek"][kanal]
    t = np.arange(len(x)) / 128
    renk = RENK["turuncu"] if r_ else RENK["mavi"]
    axs[r_, 0].plot(t, x, color=renk, lw=1)
    axs[r_, 0].set_ylabel(f"{baslik}\n{KANALLAR[kanal]} (µV)")
    axs[r_, 0].set_xlim(0, 4)
    Sn = SP[idx, kanal].astype(float)
    Sdb = Sn * NORM[f"{h0}_spek_iqr"][kanal][:, None] + NORM[f"{h0}_spek_medyan"][kanal][:, None]
    ext = [0, 4, 1, 40]
    im1 = axs[r_, 1].imshow(Sdb, origin="lower", aspect="auto", extent=ext, cmap="inferno", vmin=-10, vmax=35)
    im2 = axs[r_, 2].imshow(Sn, origin="lower", aspect="auto", extent=ext, cmap=iraksak_cmap(), vmin=-3, vmax=3)
    torch.manual_seed(3 + r_)
    Sa = dm.artir(torch.from_numpy(SP[idx][None].astype(np.float32)), "spektro2d")[0, kanal].numpy()
    axs[r_, 3].imshow(Sa, origin="lower", aspect="auto", extent=ext, cmap=iraksak_cmap(), vmin=-3, vmax=3)
    for a_ in axs[r_, 1:]:
        a_.grid(False)
        a_.set_ylabel("Frekans (Hz)")
    if r_ == 1:
        for a_ in axs[1]:
            a_.set_xlabel("Zaman (sn)")
for j, b in enumerate(["(a) Ham sinyal (0,5–40 Hz)", "(b) STFT log-güç (dB)", "(c) Hasta-içi robust z", "(d) Veri artırma (eğitim)"]):
    axs[0, j].set_title(b, loc="left", fontsize=10)
fig.colorbar(im1, ax=axs[:, 1], shrink=0.75, label="dB", pad=0.02)
fig.colorbar(im2, ax=axs[:, 2:], shrink=0.75, label="z (medyan/IQR)", pad=0.02)
fig.savefig(SEKIL / "sekil_goruntu_isleme.png")
plt.close(fig)

# --- 4b) Mimari şeması ---
fig, ax = plt.subplots(figsize=(13, 3.1))
ax.set_xlim(0, 13)
ax.set_ylim(0, 3.1)
ax.axis("off")
kutular = [
    ("Girdi görüntüsü\n18 kanal × 40 Hz × 13\n(veya ham: 18 × 512)", RENK["mavi"]),
    ("Kanal-paylaşımlı CNN\n4 evrişim bloğu\n(BN + ReLU + havuzlama)", RENK["su"]),
    ("18 kanal belirteci\n(64 boyut)\n+ kanal konum gömmesi", RENK["sari"]),
    ("Transformer kodlayıcı\n4 başlıklı öz-dikkat\n(kanallar arası ilişki)", RENK["mor"]),
    ("Dikkat havuzlama\nkanal ağırlıkları α\n(açıklanabilirlik)", RENK["magenta"]),
    ("Sınıflandırıcı\nTam bağlantılı + σ\nP(nöbet)", RENK["turuncu"]),
]
w, gap = 1.85, 0.32
for i, (metin, renk) in enumerate(kutular):
    x0 = 0.1 + i * (w + gap)
    ax.add_patch(FancyBboxPatch((x0, 0.7), w, 1.7, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=renk + "22", ec=renk, lw=1.6))
    ax.text(x0 + w / 2, 1.55, metin, ha="center", va="center", fontsize=9.2)
    if i < len(kutular) - 1:
        ax.annotate("", xy=(x0 + w + gap - 0.03, 1.55), xytext=(x0 + w + 0.03, 1.55),
                    arrowprops=dict(arrowstyle="-|>", color=RENK["metin2"], lw=1.4))
ax.text(0.1, 0.25, f"Parametre: 2D-CNN {ozet['parametre']['spektro2d']:,} · 1D-CNN {ozet['parametre']['ham1d']:,}".replace(",", ".")
        + " · Kayıp: ikili çapraz entropi · Optimizasyon: AdamW + OneCycle · Karma hassasiyet (FP16, GPU) · Grad-CAM: son evrişim katmanı",
        fontsize=8.8, color=RENK["metin2"])
fig.savefig(SEKIL / "sekil_derin_mimari.png")
plt.close(fig)

# --- 4c) Öğrenme eğrileri ---
fig, axs = plt.subplots(1, 2, figsize=(11, 3.8))
for tur in TURLER:
    G = [GE["gecmis"][f"{tur}|{h}"]["gecmis"] for h in HASTALAR]
    L = min(len(g) for g in G)
    tr_k = np.array([[g[e]["egitim_kayip"] for e in range(L)] for g in G])
    va_k = np.array([[g[e]["val_kayip"] for e in range(L)] for g in G])
    va_a = np.array([[g[e]["val_auc"] for e in range(L)] for g in G])
    ep = np.arange(1, L + 1)
    c = MR[DERIN[tur]]
    axs[0].plot(ep, tr_k.mean(0), color=c, label=f"{dm.MODEL_KISA[tur]} – eğitim")
    axs[0].plot(ep, va_k.mean(0), color=c, ls="--", label=f"{dm.MODEL_KISA[tur]} – doğrulama")
    axs[1].plot(ep, np.median(va_a, 0), color=c, label=dm.MODEL_KISA[tur])
    axs[1].fill_between(ep, np.percentile(va_a, 25, 0), np.percentile(va_a, 75, 0), color=c, alpha=0.18, lw=0)
axs[0].set(xlabel="Epok", ylabel="Kayıp (BCE)", title="Öğrenme eğrileri (10 katman ortalaması)")
axs[1].set(xlabel="Epok", ylabel="Doğrulama AUC", title="Doğrulama AUC (medyan, ÇAA bandı)")
axs[0].legend(fontsize=8)
axs[1].legend(fontsize=8, loc="lower right")
fig.savefig(SEKIL / "sekil_derin_egitim.png")
plt.close(fig)

# --- 4d) Havuzlanmış ROC ---
fig, ax = plt.subplots(figsize=(6.2, 5.6))
goster = [REF] + [a for a in KLASIK if a.startswith("Lojistik") and a != REF][:1] + list(DERIN.values())
for ad in goster:
    f_, t_, _ = roc_curve(y, skorlar[ad])
    a = T19[T19.model == ad].iloc[0]
    ax.plot(f_, t_, color=MR[ad], lw=2.2 if ad in DERIN.values() else 1.6, ls="-" if ad in DERIN.values() else "--",
            label=f"{ad}: {a.AUC:.3f}".replace(".", ","))
ax.plot([0, 1], [0, 1], color="#b9b8b3", lw=1, ls=":")
ax.set(xlabel="1 − Özgüllük", ylabel="Duyarlılık", title="Görülmemiş hastalarda ROC (havuzlanmış, LOPO)", xlim=(0, 1), ylim=(0, 1))
ax.legend(fontsize=7.8, loc="lower right", title="AUC", title_fontsize=8)
fig.savefig(SEKIL / "sekil_derin_roc.png")
plt.close(fig)

# --- 4e) Hasta bazında AUC ---
fig, ax = plt.subplots(figsize=(11, 4.2))
sira = list(ortalama_sira.index)
for j, ad in enumerate(sira):
    d_ = genis[ad]
    ax.scatter(np.arange(n) + (j - len(sira) / 2) * 0.07, d_.to_numpy(), s=36 if ad in DERIN.values() else 26,
               marker="D" if ad in DERIN.values() else "o", color=MR[ad], label=f"{ad} (ort. sıra {ortalama_sira[ad]:.1f})".replace(".", ","),
               zorder=3)
ax.set_xticks(range(n), genis.index)
ax.set_ylabel("AUC (test hastası)")
ax.set_title(f"Hasta bazında AUC – Friedman χ²({k - 1}) = {fr.statistic:.2f}, p = {fr.pvalue:.4f}, Kendall W = {kendall_w:.2f}".replace(".", ","),
             loc="left")
ax.legend(fontsize=7.5, ncol=2, loc="lower left")
fig.savefig(SEKIL / "sekil_hasta_auc.png")
plt.close(fig)

# --- 4f) Grad-CAM örnekleri ve kanal dikkati ---
cihaz = D.cihaz
X2 = D.X("spektro2d")
s2 = skorlar[DERIN["spektro2d"]]
ornek_h = [h for h in ["chb01", "chb05", "chb14", "chb20"] if h in HASTALAR][:4]
fig, axs = plt.subplots(2, len(ornek_h), figsize=(3.2 * len(ornek_h), 5.2))
dikkat_ik = np.zeros((len(HASTALAR), len(KANALLAR)))
for j, h in enumerate(HASTALAR):
    model = dm.model_olustur("spektro2d").to(cihaz)
    model.load_state_dict(torch.load(MODEL_DIR / f"spektro2d_{h}.pt", map_location=cihaz))
    model.eval()
    te = np.where(hasta == h)[0]
    with torch.no_grad():
        ik_te = te[y[te] == 1]
        _, a_, _ = model(X2[ik_te].to(cihaz).float(), ayrintili=True)
        dikkat_ik[j] = a_.float().cpu().numpy().mean(0)
    if h in ornek_h:
        c = ornek_h.index(h)
        idx = ik_te[np.argmax(s2[ik_te])]
        p_, a_, cam = dm.gradcam(model, X2[[idx]].to(cihaz))
        kk = int(a_[0].argmax())
        Sn = X2[idx, kk].float().cpu().numpy()
        axs[0, c].imshow(Sn, origin="lower", aspect="auto", extent=[0, 4, 1, 40], cmap=iraksak_cmap(), vmin=-3, vmax=3)
        axs[1, c].imshow(Sn, origin="lower", aspect="auto", extent=[0, 4, 1, 40], cmap="gray", vmin=-3, vmax=3)
        c_ = cam[0, kk].cpu().numpy()
        axs[1, c].imshow(c_ / max(c_.max(), 1e-8), origin="lower", aspect="auto", extent=[0, 4, 1, 40], cmap="jet", alpha=0.5,
                         vmin=0, vmax=1)
        axs[0, c].set_title(f"{h} · {KANALLAR[kk]}\nP(nöbet) = {float(p_[0]):.2f}".replace(".", ","), fontsize=9.5)
        for a_ in axs[:, c]:
            a_.grid(False)
        axs[1, c].set_xlabel("Zaman (sn)")
axs[0, 0].set_ylabel("Normalize spektrogram\nFrekans (Hz)")
axs[1, 0].set_ylabel("Grad-CAM bindirme\nFrekans (Hz)")
fig.suptitle("2D-CNN Grad-CAM: test hastasında en yüksek skorlu nöbet epoğu (dikkat ağırlığı en yüksek kanal)", x=0.01, ha="left",
             fontsize=11, fontweight="bold")
fig.savefig(SEKIL / "sekil_gradcam.png")
plt.close(fig)

fig, ax = plt.subplots(figsize=(11, 4.0))
im = ax.imshow(dikkat_ik * len(KANALLAR), aspect="auto", cmap="YlOrRd", vmin=0)
ax.set_xticks(range(len(KANALLAR)), KANALLAR, rotation=60, ha="right", fontsize=8.5)
ax.set_yticks(range(len(HASTALAR)), HASTALAR)
ax.grid(False)
ax.set_title("Nöbet epoklarında kanal dikkati (1 = eşit ağırlık); her hasta kendi test katmanındaki modelden", loc="left")
fig.colorbar(im, ax=ax, label="Göreli dikkat (× 1/18)", pad=0.01)
fig.savefig(SEKIL / "sekil_kanal_dikkat.png")
plt.close(fig)
pd.DataFrame(dikkat_ik, index=HASTALAR, columns=KANALLAR).to_csv(SONUC / "T22_kanal_dikkati_iktal.csv", encoding="utf-8-sig")
print("Şekiller kaydedildi.")
