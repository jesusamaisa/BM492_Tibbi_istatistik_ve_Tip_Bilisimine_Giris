"""4. adım: Rapor/sunum için açıklayıcı şekiller.

- sekil_eeg_ornek.png : nöbet başlangıcı etrafında ham EEG (chb01_03, 2996. sn)
- sekil_akis.png      : çalışmanın iş akışı (yöntem diyagramı)
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import mne  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402
from scipy import signal  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from ortak import BANT, FS, KANALLAR, RENK, SEKIL, SONUC, VERI, mpl_stil  # noqa: E402

mpl_stil()
mne.set_log_level("ERROR")

# ---------------------------------------------------------------------------
# 1) Örnek EEG
# ---------------------------------------------------------------------------
dosya, sb, se = "chb01_03.edf", 2996, 3036
raw = mne.io.read_raw_edf(VERI / "chb01" / dosya, preload=True)
adlar = raw.ch_names
goster = ["FP1-F7", "F7-T7", "T7-P7", "FP1-F3", "F3-C3", "FP2-F4", "F4-C4", "FP2-F8", "F8-T8", "FZ-CZ"]
idx = [adlar.index(k) if k in adlar else adlar.index(k + "-0") for k in goster]
x = raw.get_data(picks=idx) * 1e6
sos = signal.butter(4, BANT, btype="bandpass", fs=FS, output="sos")
x = signal.sosfiltfilt(sos, x, axis=-1)
t0, t1 = sb - 20, sb + 30
seg = x[:, t0 * FS: t1 * FS]
t = np.arange(seg.shape[1]) / FS + t0

fig = plt.figure(figsize=(10, 6.2))
gs = fig.add_gridspec(2, 1, height_ratios=[3.2, 1], hspace=0.35)
ax = fig.add_subplot(gs[0])
aralik = 400
for i, (k, s_) in enumerate(zip(goster, seg)):
    ax.plot(t, s_ - i * aralik, color=RENK["metin"], lw=0.6)
ax.axvspan(sb, min(se, t1), color=RENK["iktal"], alpha=0.15, lw=0)
ax.axvline(sb, color=RENK["iktal"], lw=1.5)
ax.text(sb + 0.3, aralik * 0.9, "Nöbet başlangıcı (uzman işareti)", color=RENK["metin"], fontsize=9)
ax.set_yticks([-i * aralik for i in range(len(goster))])
ax.set_yticklabels(goster, fontsize=8)
ax.set_xlim(t0, t1)
ax.set_ylim(-(len(goster) - 0.3) * aralik, aralik * 1.4)
ax.grid(axis="y", visible=False)
ax.set_xlabel("Zaman (saniye)")
ax.plot([t1 + 0.8, t1 + 0.8], [-aralik * 1.0, 0], color=RENK["metin"], lw=2, clip_on=False)
ax.text(t1 + 1.2, -aralik * 0.5, f"{aralik} µV", ha="left", va="center", fontsize=8)
ax.set_title("Örnek kafa derisi EEG kaydı: chb01_03 (11 yaş, K) – 10 bipolar kanal, 0,5–40 Hz",
             loc="left")

# Alt panel: tüm kayıt boyunca epok bazında log güç
df = pd.read_csv(SONUC / "oznitelikler.csv")
g = df[df.dosya == dosya].sort_values("t_sn")
ax2 = fig.add_subplot(gs[1])
ax2.plot(g.t_sn / 60, g.log_guc, color=RENK["mavi"], lw=1)
ax2.axvspan(sb / 60, se / 60, color=RENK["iktal"], alpha=0.25, lw=0)
ax2.set_xlim(0, 60)
ax2.set_ylabel("log10 güç")
ax2.set_xlabel("Zaman (dakika) – 1 saatlik kaydın tamamı, 4 sn'lik epoklar")
ax2.annotate("nöbet", (sb / 60, g.log_guc.max()), xytext=(sb / 60 - 9, g.log_guc.max() - 0.1),
             fontsize=8, arrowprops=dict(arrowstyle="-", color=RENK["metin2"], lw=0.8))
fig.savefig(SEKIL / "sekil_eeg_ornek.png")
plt.close(fig)

# ---------------------------------------------------------------------------
# 2) İş akışı diyagramı
# ---------------------------------------------------------------------------
import json  # noqa: E402

VO = json.loads((SONUC / "veri_ozeti.json").read_text(encoding="utf-8"))
n_hasta = pd.read_csv(SONUC / "oznitelikler.csv", usecols=["hasta"]).hasta.nunique()
saat = f"{VO['kayit_suresi_saat']:.1f}".replace(".", ",")
adimlar = [
    ("1 · Veri", f"CHB-MIT kafa derisi EEG
{n_hasta} hasta · {VO['dosyalar']} kayıt
{saat} saat · {VO['nobet_sayisi']} nöbet"),
    ("2 · Ön işleme", "18 bipolar kanal
0,5–40 Hz Butterworth
4 sn'lik epoklar"),
    ("3 · Öznitelik", "12 öznitelik / epok
LL, güç, Hjorth
göreli bant güçleri"),
    ("4 · Görüntü işleme", "STFT spektrogramı
log + hasta-içi
normalizasyon, artırma"),
    ("5 · Etiketleme", "İnteriktal · Preiktal
İktal · Postiktal
(uzman işaretleri)"),
    ("6 · İstatistik", "Tanımlayıcı · Normallik
MWU · Wilcoxon
KW + Dunn · ANOVA"),
    ("7 · Tanı testi", "ROC · AUC (DeLong)
Youden kesimi
Se · Sp · PKD · NKD"),
    ("8 · Klasik modeller", "Eşik · LR · RO
SVM · YSA
hasta-dışarıda-bırak"),
    ("9 · Derin öğrenme", "2D-CNN (spektrogram)
1D-CNN (ham EEG)
kanal dikkati, Grad-CAM"),
    ("10 · Değerlendirme", "DeLong · McNemar
Friedman · olay düzeyi
canlı web paneli"),
]
renkler = [RENK["mavi"]] * 2 + [RENK["su"]] * 3 + [RENK["turuncu"]] * 2 + [RENK["mor"]] * 3
fig, ax = plt.subplots(figsize=(12.5, 4.6))
ax.set_xlim(0, 5)
ax.set_ylim(0, 2)
ax.axis("off")
for i, ((baslik, metin), r) in enumerate(zip(adimlar, renkler)):
    sut, sat = i % 5, i // 5
    x0, y0 = sut + 0.07, (1 - sat) + 0.10
    ax.add_patch(FancyBboxPatch((x0, y0), 0.86, 0.80, boxstyle="round,pad=0,rounding_size=0.05",
                                facecolor="white", edgecolor=r, linewidth=2))
    ax.add_patch(FancyBboxPatch((x0, y0 + 0.58), 0.86, 0.22, boxstyle="round,pad=0,rounding_size=0.05",
                                facecolor=r, edgecolor=r, linewidth=2))
    ax.text(x0 + 0.43, y0 + 0.69, baslik, ha="center", va="center", color="white", fontsize=10, fontweight="bold")
    ax.text(x0 + 0.43, y0 + 0.29, metin, ha="center", va="center", color=RENK["metin"], fontsize=8.6, linespacing=1.45)
    if sut < 4:
        ax.annotate("", xy=(sut + 1.07, y0 + 0.40), xytext=(sut + 0.93, y0 + 0.40),
                    arrowprops=dict(arrowstyle="-|>", color=RENK["metin2"], lw=1.4))
ax.plot([4.5, 4.5, 0.5, 0.5], [1.10, 1.0, 1.0, 0.96], color=RENK["metin2"], lw=1.4, solid_joinstyle="round")
ax.annotate("", xy=(0.5, 0.90), xytext=(0.5, 0.97),
            arrowprops=dict(arrowstyle="-|>", color=RENK["metin2"], lw=1.4))
fig.savefig(SEKIL / "sekil_akis.png")
plt.close(fig)
print("ok")
