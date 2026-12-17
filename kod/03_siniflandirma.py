"""3. adım: Alternatif tespit yöntemlerinin karşılaştırılması (hasta-dışarıda-bırak doğrulama).

Her dış katmanda bir hasta test için ayrılır; model geri kalan 3 hasta ile eğitilir.
Karar eşiği, eğitim hastaları üzerinde iç (hasta-dışarıda-bırak) çapraz doğrulama
ile elde edilen tahminlerde Youden J'yi en büyükleyen değer olarak seçilir
(test hastası eşik seçiminde hiç kullanılmaz -> veri sızıntısı yok).

Çıktı: sonuclar/T14..T17 tabloları, sonuclar/siniflandirma_ozet.json, sekiller/*.png
"""
from __future__ import annotations

import json
import sys
import time
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.base import clone  # noqa: E402
from sklearn.ensemble import RandomForestClassifier  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import matthews_corrcoef, roc_curve  # noqa: E402
from sklearn.neural_network import MLPClassifier  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
from sklearn.svm import SVC  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
import istatistik_araclari as ia  # noqa: E402
from ortak import EPOK_SN, HASTALAR, OZNITELIKLER, RENK, SEKIL, SONUC, mpl_stil  # noqa: E402

warnings.filterwarnings("ignore")
mpl_stil()
RNG = np.random.default_rng(7)

df = pd.read_csv(SONUC / "oznitelikler.csv")
nb = pd.read_csv(SONUC / "nobetler.csv")
df["ll"] = np.log10(df["ll"])          # çizgi uzunluğu log ölçekte
OZN = OZNITELIKLER
y = df["y"].to_numpy()
hasta = df["hasta"].to_numpy()


# ---------------------------------------------------------------------------
# Hasta-içi (denetimsiz) normalizasyon: her hastanın TÜM epoklarının medyan/IQR'si
# (etiket kullanılmaz; klinikte hastanın taban kaydıyla yapılabilir)
# ---------------------------------------------------------------------------
def hasta_ici_normalize(d: pd.DataFrame) -> pd.DataFrame:
    out = d.copy()
    for h, g in d.groupby("hasta"):
        med = g[OZN].median()
        iqr = g[OZN].quantile(0.75) - g[OZN].quantile(0.25)
        # ±5 IQR'de kırpma (winsorizasyon): uç değerlerin doğrusal modelleri bozması engellenir
        out.loc[g.index, OZN] = ((g[OZN] - med) / iqr.replace(0, 1)).clip(-5, 5)
    return out


df_norm = hasta_ici_normalize(df)


class EsikModeli:
    """Tek öznitelikli eşik 'modeli' (skor = öznitelik değeri)."""

    def __init__(self, sutun: int):
        self.sutun = sutun

    def fit(self, X, y_):
        return self

    def skor(self, X):
        return X[:, self.sutun]


def alt_ornekle(X, y_, oran=4, tohum=0):
    """Eğitimi hızlandırmak ve dengesizliği azaltmak için: tüm iktal + oran x iktal kadar nöbet-dışı."""
    r = np.random.default_rng(tohum)
    poz = np.where(y_ == 1)[0]
    neg = np.where(y_ == 0)[0]
    neg = r.choice(neg, size=min(len(neg), oran * len(poz)), replace=False)
    i = np.concatenate([poz, neg])
    return X[i], y_[i]


# Lojistik regresyon, 2. betikte VIF ile seçilen (çoklu doğrusallığı giderilmiş) değişkenleri kullanır;
# göreli bant güçleri toplamı 1 olduğundan (bileşimsel veri) hepsi birlikte doğrusal modele girmez.
_ist = json.loads((SONUC / "istatistik_ozet.json").read_text(encoding="utf-8"))
VIF_OZN = [c if c != "ll_log" else "ll" for c in _ist["vif_secilen"]]
TUM = list(range(len(OZN)))
VIF_IDX = [OZN.index(c) for c in VIF_OZN]
MODELLER = {
    "Tek eşik (log güç)": ("esik", None, TUM),
    "Lojistik regresyon": ("tam", make_pipeline(StandardScaler(), LogisticRegression(
        class_weight="balanced", max_iter=2000, C=1.0)), VIF_IDX),
    "Rastgele orman": ("tam", RandomForestClassifier(
        n_estimators=300, min_samples_leaf=5, class_weight="balanced_subsample", n_jobs=-1, random_state=0), TUM),
    "SVM (RBF)": ("alt", make_pipeline(StandardScaler(), SVC(kernel="rbf", C=1.0, gamma="scale",
                                                              class_weight="balanced")), TUM),
    "YSA (MLP)": ("alt", make_pipeline(StandardScaler(), MLPClassifier(
        hidden_layer_sizes=(32, 16), alpha=1e-3, early_stopping=True, max_iter=500, random_state=0)), TUM),
}
ESIK_SUTUN = OZN.index("log_guc")


def egit_skorla(ad, X_tr, y_tr, X_te):
    tur, model, sutun = MODELLER[ad]
    if tur == "esik":
        m = EsikModeli(ESIK_SUTUN)
        return m.skor(X_te)
    X_tr, X_te = X_tr[:, sutun], X_te[:, sutun]
    m = clone(model)
    if tur == "alt":
        X_tr, y_tr = alt_ornekle(X_tr, y_tr)
    m.fit(X_tr, y_tr)
    if hasattr(m, "predict_proba"):
        try:
            return m.predict_proba(X_te)[:, 1]
        except AttributeError:
            pass
    return m.decision_function(X_te)


def lopo(veri: pd.DataFrame, ad: str):
    """Dış LOPO: test skoru + iç LOPO ile seçilen eşik."""
    X = veri[OZN].to_numpy()
    skor = np.zeros(len(veri))
    tahmin = np.zeros(len(veri), dtype=int)
    esikler = {}
    for h in HASTALAR:
        te = hasta == h
        tr = ~te
        # İç LOPO -> eğitim hastaları için dışarıda-tahmin skorları -> Youden eşiği
        ic_skor = np.zeros(tr.sum())
        tr_idx = np.where(tr)[0]
        for h2 in [x for x in HASTALAR if x != h]:
            ic_te = hasta[tr_idx] == h2
            ic_skor[ic_te] = egit_skorla(ad, X[tr_idx[~ic_te]], y[tr_idx[~ic_te]], X[tr_idx[ic_te]])
        esik = ia.youden_kesim(y[tr], ic_skor)["kesim"]
        skor[te] = egit_skorla(ad, X[tr], y[tr], X[te])
        tahmin[te] = (skor[te] >= esik).astype(int)
        esikler[h] = float(esik)
    return skor, tahmin, esikler


# ---------------------------------------------------------------------------
# Olay (nöbet) düzeyinde değerlendirme
# ---------------------------------------------------------------------------
from olay_degerlendirme import K_ARDISIK, alarmlar  # noqa: E402,F401
from olay_degerlendirme import olay_degerlendir as _olay  # noqa: E402


def olay_degerlendir(d: pd.DataFrame, tahmin: np.ndarray):
    return _olay(d, tahmin, nb)


# ---------------------------------------------------------------------------
# Çalıştır
# ---------------------------------------------------------------------------
sonuclar, skorlar, tahminler, esik_kayit = [], {}, {}, {}
t0 = time.time()
for normal, veri in [("Ham", df), ("Hasta-içi normalize", df_norm)]:
    for ad in MODELLER:
        skor, tah, es = lopo(veri, ad)
        anah = f"{ad} | {normal}"
        skorlar[anah], tahminler[anah], esik_kayit[anah] = skor, tah, es
        r = ia.tani_olcutleri(y, tah)
        a = ia.auc_delong(y, skor)
        hasta_auc = [ia.auc_delong(y[hasta == h], skor[hasta == h])["auc"] for h in HASTALAR]
        olay = olay_degerlendir(df, tah)
        sonuclar.append({
            "model": ad, "oznitelik_olcekleme": normal, "AUC_havuz": a["auc"], "AUC_ga_alt": a["ga_alt"],
            "AUC_ga_ust": a["ga_ust"], "AUC_hasta_ort": float(np.mean(hasta_auc)),
            "AUC_hasta_min": float(np.min(hasta_auc)),
            "duyarlilik": r["duyarlilik"], "duy_ga": r["duyarlilik_ga"], "ozgulluk": r["ozgulluk"],
            "ozg_ga": r["ozgulluk_ga"], "pkd": r["pkd"], "nkd": r["nkd"], "f1": r["f1"],
            "dengeli_dogruluk": r["dengeli_dogruluk"], "kappa": r["kappa"], "mcc": matthews_corrcoef(y, tah),
            "GP": r["a_GP"], "YP": r["b_YP"], "YN": r["c_YN"], "GN": r["d_GN"], **olay,
        })
        print(f"{anah:45s} AUC={a['auc']:.3f} Se={r['duyarlilik']:.3f} Sp={r['ozgulluk']:.3f} "
              f"PKD={r['pkd']:.3f} olay={olay['tespit_edilen']}/{olay['nobet_sayisi']} "
              f"YA/24s={olay['yanlis_alarm_24s']:.1f}  ({time.time() - t0:.0f} sn)")

T14 = pd.DataFrame(sonuclar)
T14.to_csv(SONUC / "T14_model_karsilastirma.csv", index=False, encoding="utf-8-sig")

# En iyi model (dengeli doğruluk ölçütü) ve diğerleriyle istatistiksel karşılaştırma
T14["anahtar"] = T14["model"] + " | " + T14["oznitelik_olcekleme"]
en_iyi = T14.sort_values(["dengeli_dogruluk", "AUC_havuz"], ascending=False)["anahtar"].iloc[0]
dogru_en = tahminler[en_iyi] == y
kars = []
for k in T14["anahtar"]:
    if k == en_iyi:
        continue
    b, c, ki, p = ia.mcnemar(dogru_en, tahminler[k] == y)
    dl = ia.delong_karsilastir(y, skorlar[en_iyi], skorlar[k])
    kars.append({"model_1": en_iyi, "model_2": k, "mcnemar_b": b, "mcnemar_c": c, "mcnemar_ki2": ki,
                 "mcnemar_p": p, "auc_1": dl["auc1"], "auc_2": dl["auc2"], "delong_z": dl["z"], "delong_p": dl["p"]})
T15 = pd.DataFrame(kars)
T15["mcnemar_p_holm"] = ia.holm(T15["mcnemar_p"].to_numpy())
T15["delong_p_holm"] = ia.holm(T15["delong_p"].to_numpy())
T15.to_csv(SONUC / "T15_model_istatistiksel_karsilastirma.csv", index=False, encoding="utf-8-sig")

# En iyi modelin hasta bazında sonuçları
satir = []
for h in HASTALAR:
    m = hasta == h
    r = ia.tani_olcutleri(y[m], tahminler[en_iyi][m])
    o = olay_degerlendir(df[m], tahminler[en_iyi][m])
    satir.append({"hasta": h, "AUC": ia.auc_delong(y[m], skorlar[en_iyi][m])["auc"],
                  "duyarlilik": r["duyarlilik"], "ozgulluk": r["ozgulluk"], "pkd": r["pkd"],
                  "nobet": int(nb[nb.hasta == h].shape[0]),
                  "tespit": o["tespit_edilen"], "medyan_gecikme_sn": o["medyan_gecikme_sn"],
                  "yanlis_alarm_saat": o["yanlis_alarm_saat"], "esik": esik_kayit[en_iyi][h]})
T16 = pd.DataFrame(satir)
T16.to_csv(SONUC / "T16_en_iyi_model_hasta_bazinda.csv", index=False, encoding="utf-8-sig")

# Eşik değiştikçe olay düzeyinde duyarlılık - yanlış alarm ödünleşimi (en iyi model)
odun = []
sk = skorlar[en_iyi]
for q in np.concatenate([np.linspace(0.80, 0.95, 16), np.linspace(0.952, 0.9995, 60)]):
    esik = np.quantile(sk, q)
    o = olay_degerlendir(df, (sk >= esik).astype(int))
    odun.append({"esik_yuzdelik": q, "olay_duyarliligi": o["olay_duyarliligi"], "yanlis_alarm_24s": o["yanlis_alarm_24s"],
                 "medyan_gecikme_sn": o["medyan_gecikme_sn"]})
T17 = pd.DataFrame(odun)
T17.to_csv(SONUC / "T17_olay_odunlesim.csv", index=False, encoding="utf-8-sig")

# Özellik önemi: Rastgele orman (tüm veri, normalize) - Gini önemi
rf = clone(MODELLER["Rastgele orman"][1]).fit(df_norm[OZN].to_numpy(), y)
onem = pd.Series(rf.feature_importances_, index=OZN).sort_values(ascending=False)
onem.to_csv(SONUC / "T18_rf_oznitelik_onemi.csv", encoding="utf-8-sig")

ozet = {"en_iyi_model": en_iyi, "k_ardisik": K_ARDISIK, "lr_oznitelikleri": VIF_OZN,
        "T14": T14.drop(columns=["duy_ga", "ozg_ga", "olay_duyarliligi_ga"]).to_dict(orient="records")}
(SONUC / "siniflandirma_ozet.json").write_text(json.dumps(ozet, indent=2, ensure_ascii=False, default=float),
                                               encoding="utf-8")
np.savez_compressed(SONUC / "oof_tahminler.npz", **{k: v for k, v in tahminler.items()})
(SONUC / "oof_esikler.json").write_text(json.dumps(esik_kayit, indent=1, ensure_ascii=False), encoding="utf-8")
np.savez_compressed(SONUC / "oof_skorlar.npz", **{k.replace(" ", "_").replace("|", "").replace("(", "").replace(")", ""): v
                                                  for k, v in skorlar.items()})

# ===========================================================================
# ŞEKİLLER
# ===========================================================================
MODEL_RENK = dict(zip(MODELLER, [RENK["mavi"], RENK["turuncu"], RENK["su"], RENK["sari"], RENK["magenta"]]))

# Ş: Model karşılaştırma (küçük katlar: her panel bir ölçüt; içi dolu = normalize, boş = ham)
olcutler = [("AUC_havuz", "AUC"), ("duyarlilik", "Duyarlılık"), ("ozgulluk", "Özgüllük"),
            ("pkd", "Pozitif kestirim değeri"), ("olay_duyarliligi", "Nöbet (olay) duyarlılığı"),
            ("yanlis_alarm_24s", "Yanlış alarm / 24 saat")]
fig, axs = plt.subplots(2, 3, figsize=(11, 5.6), sharey=True)
modeller = list(MODELLER)
for ax, (kol, baslik) in zip(axs.ravel(), olcutler):
    for i, m in enumerate(modeller):
        for normal, dolu in [("Ham", False), ("Hasta-içi normalize", True)]:
            v = T14[(T14.model == m) & (T14.oznitelik_olcekleme == normal)][kol].iloc[0]
            ax.scatter(v, i, s=64, marker="o", facecolor=MODEL_RENK[m] if dolu else "white",
                       edgecolor=MODEL_RENK[m], linewidth=2, zorder=3)
        v_h = T14[(T14.model == m) & (T14.oznitelik_olcekleme == "Ham")][kol].iloc[0]
        v_n = T14[(T14.model == m) & (T14.oznitelik_olcekleme == "Hasta-içi normalize")][kol].iloc[0]
        ax.plot([v_h, v_n], [i, i], color="#c3c2b7", lw=1.5, zorder=2)
    ax.set_title(baslik, loc="left", fontsize=10)
    ax.set_yticks(range(len(modeller)))
    ax.set_yticklabels(modeller)
    ax.grid(axis="y", visible=False)
    if kol == "olay_duyarliligi":
        ax.set_xlim(0.80, 1.02)
axs[0, 0].invert_yaxis()  # paylaşılan y ekseni: bir kez çevir (ilk model en üstte)
axs[0, 0].scatter([], [], s=64, facecolor="white", edgecolor=RENK["metin2"], linewidth=2, label="Ham öznitelikler")
axs[0, 0].scatter([], [], s=64, facecolor=RENK["metin2"], edgecolor=RENK["metin2"], linewidth=2, label="Hasta-içi normalize")
fig.legend(*axs[0, 0].get_legend_handles_labels(), loc="upper right", ncol=2, fontsize=9, bbox_to_anchor=(0.99, 1.02))
fig.suptitle("Hasta-dışarıda-bırak doğrulamasında yöntemlerin karşılaştırılması", x=0.01, ha="left",
             fontsize=11, fontweight="bold")
fig.tight_layout()
fig.savefig(SEKIL / "sekil_model_karsilastirma.png")
plt.close(fig)

# Ş: ROC eğrileri (normalize, LOPO havuzlanmış)
fig, ax = plt.subplots(figsize=(5.4, 5.2))
for m in modeller:
    k = f"{m} | Hasta-içi normalize"
    fpr, tpr, _ = roc_curve(y, skorlar[k])
    a = T14[T14.anahtar == k]["AUC_havuz"].iloc[0]
    ax.plot(fpr, tpr, color=MODEL_RENK[m], lw=2, label=f"{m} ({a:.3f})".replace(".", ","))
ax.plot([0, 1], [0, 1], color="#898781", lw=1)
ax.set_xlabel("1 − Özgüllük")
ax.set_ylabel("Duyarlılık")
ax.set_title("ROC eğrileri – görülmemiş hasta (LOPO)", loc="left")
ax.legend(title="Model (AUC)", fontsize=8, title_fontsize=8, loc="lower right")
ax.set_aspect("equal")
fig.savefig(SEKIL / "sekil_roc_modeller.png")
plt.close(fig)

# Ş: Karışıklık matrisi (en iyi model)
r = T14[T14.anahtar == en_iyi].iloc[0]
cm = np.array([[r.GP, r.YN], [r.YP, r.GN]])
fig, ax = plt.subplots(figsize=(4.6, 3.9))
satir_top = cm.sum(axis=1, keepdims=True)
oran = cm / satir_top
ax.imshow(oran, cmap=matplotlib.colors.LinearSegmentedColormap.from_list("m", ["#f0efec", "#2a78d6"]), vmin=0, vmax=1)
for i in range(2):
    for j in range(2):
        ax.text(j, i, f"{int(cm[i, j]):,}".replace(",", ".") + f"\n(%{100 * oran[i, j]:.1f})".replace(".", ","),
                ha="center", va="center", fontsize=11, color="white" if oran[i, j] > 0.6 else RENK["metin"])
ax.set_xticks([0, 1])
ax.set_xticklabels(["Test (+)\nnöbet", "Test (−)\nnöbet yok"])
ax.set_yticks([0, 1])
ax.set_yticklabels(["Gerçek\niktal", "Gerçek\nnöbet-dışı"])
ax.grid(False)
ax.set_title(f"Karışıklık matrisi\n{en_iyi}", loc="left", fontsize=9.5)
fig.savefig(SEKIL / "sekil_karisiklik.png")
plt.close(fig)

# Ş: Zaman çizgisi - örnek kayıt
ornek = "chb03_02.edf"
m = (df.dosya == ornek).to_numpy()
g = df[m].assign(skor=skorlar[en_iyi][m], tah=tahminler[en_iyi][m]).sort_values("t_sn")
esik = esik_kayit[en_iyi][g.hasta.iloc[0]]
fig, axs = plt.subplots(2, 1, figsize=(10, 4.4), sharex=True, gridspec_kw={"height_ratios": [1, 1.4]})
for (sb, se) in nb[nb.dosya == ornek][["baslangic_sn", "bitis_sn"]].to_numpy():
    for ax in axs:
        ax.axvspan(sb / 60, se / 60, color=RENK["iktal"], alpha=0.18, lw=0)
axs[0].plot(g.t_sn / 60, df.loc[g.index, "log_guc"], color=RENK["mavi"], lw=1)
axs[0].set_ylabel("log10 güç")
axs[0].set_title(f"Örnek kayıt {ornek.replace('.edf', '')}: öznitelik ve model çıktısı (turuncu alan: uzman işaretli nöbet)",
                 loc="left")
axs[1].plot(g.t_sn / 60, g.skor, color=RENK["metin2"], lw=1)
axs[1].axhline(esik, color=RENK["metin"], lw=1.2, ls=(0, (4, 3)))
axs[1].text(0.5, esik, " karar eşiği", va="bottom", fontsize=8, color=RENK["metin"])
olasilik_mi = g.skor.min() >= 0 and g.skor.max() <= 1
al = alarmlar(g.drop(columns=["skor"]), g.tah.to_numpy()).get(ornek, [])
ust_y = 1.04 if olasilik_mi else g.skor.max() * 1.05
for (a0, a1, a2) in al:
    axs[1].plot([a1 / 60], [ust_y], marker="v", color=RENK["iktal"], markersize=8, markeredgecolor="white", clip_on=False)
axs[1].set_ylabel("Nöbet olasılığı" if olasilik_mi else "Model skoru")
axs[1].set_xlabel("Zaman (dakika)")
if olasilik_mi:
    axs[1].set_ylim(-0.02, 1.08)
fig.tight_layout()
fig.savefig(SEKIL / "sekil_zaman_cizgisi.png")
plt.close(fig)

# Ş: Olay düzeyi ödünleşim eğrisi
fig, ax = plt.subplots(figsize=(6.2, 3.8))
ax.scatter(T17.yanlis_alarm_24s, 100 * T17.olay_duyarliligi, s=14, color="#b9b8b3", zorder=2,
           label="Tüm eşik değerleri")
# Pareto sınırı: aynı ya da daha az yanlış alarmla daha yüksek duyarlılık veren başka nokta yok
p_ = T17.sort_values(["yanlis_alarm_24s", "olay_duyarliligi"], ascending=[True, False])
sinir, en_iyi_s = [], -1
for r_ in p_.itertuples():
    if r_.olay_duyarliligi > en_iyi_s:
        sinir.append(r_)
        en_iyi_s = r_.olay_duyarliligi
sinir = pd.DataFrame(sinir)
ax.plot(sinir.yanlis_alarm_24s, 100 * sinir.olay_duyarliligi, color=RENK["mavi"], lw=2, marker="o", markersize=5,
        drawstyle="steps-post", zorder=3, label="Pareto sınırı (en iyi çalışma noktaları)")
r = T14[T14.anahtar == en_iyi].iloc[0]
ax.scatter([r.yanlis_alarm_24s], [100 * r.olay_duyarliligi], s=80, color=RENK["iktal"], edgecolor="white",
           linewidth=2, zorder=4, label="Youden eşiği (LOPO iç döngü)")
ax.set_xscale("log")
ax.set_xlabel("Yanlış alarm / 24 saat (log ölçek)")
ax.set_ylabel("Tespit edilen nöbet (%)")
ax.set_title("Olay düzeyinde duyarlılık – yanlış alarm ödünleşimi", loc="left")
ax.legend(fontsize=8, loc="lower right")
fig.savefig(SEKIL / "sekil_olay_odunlesim.png")
plt.close(fig)

pd.set_option("display.width", 250)
print(T14[["anahtar", "AUC_havuz", "AUC_hasta_ort", "AUC_hasta_min", "duyarlilik", "ozgulluk", "pkd", "f1",
           "dengeli_dogruluk", "kappa", "olay_duyarliligi", "medyan_gecikme_sn", "yanlis_alarm_24s"]].round(3).to_string())
print("EN İYİ:", en_iyi)
print(T15.round(4).to_string())
print(T16.round(3).to_string())
print(onem.round(3).to_string())
