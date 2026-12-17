"""Ortak ayarlar, yollar ve yardımcı fonksiyonlar.

BM 492 Tıbbi İstatistik ve Tıp Bilişimine Giriş - Epilepsi Tespiti Projesi
"""
from __future__ import annotations

import os
import re
from pathlib import Path

# --------------------------------------------------------------------------
# Yollar
# --------------------------------------------------------------------------
PROJE = Path(__file__).resolve().parents[1]
VERI = Path(os.environ.get("EPI_VERI", r"C:\Users\muham\epilepsi_veri"))
SONUC = PROJE / "sonuclar"
SEKIL = PROJE / "sekiller"
SONUC.mkdir(exist_ok=True)
SEKIL.mkdir(exist_ok=True)

# Proje grubu (ad SOYAD, öğrenci no); sunumdaki konuşmacı sırası da budur
UYELER = [("Muhammet Sait ASLAN", "211001079"), ("Muhammed İsa ERKAN", "221001019"),
          ("Furkan ALABAŞ", "221001077")]
# CHB-MIT'ten amaçlı örneklemle seçilen 10 hasta (yalnızca nöbet içeren kayıtlar indirildi)
HASTALAR = ["chb01", "chb02", "chb03", "chb05", "chb08", "chb11", "chb14", "chb18", "chb20", "chb22"]
# Derin öğrenme girdileri (spektrogram görüntüleri, ham EEG) OneDrive dışında önbelleğe yazılır
ONBELLEK = VERI / "onbellek"

# --------------------------------------------------------------------------
# Sinyal ve epok ayarları
# --------------------------------------------------------------------------
FS = 256                 # Hz (CHB-MIT örnekleme frekansı)
EPOK_SN = 4              # epok uzunluğu (saniye), örtüşmesiz
BANT = (0.5, 40.0)       # band-geçiren filtre (Hz)
PRE_POST_SN = 300        # preiktal / postiktal pencere (5 dk)
INTERIKTAL_MIN_SN = 600  # interiktal: en yakın nöbete >= 10 dk

# Uluslararası 10-20 sistemine göre 18 bipolar ("double banana") kanal
KANALLAR = [
    "FP1-F7", "F7-T7", "T7-P7", "P7-O1",
    "FP1-F3", "F3-C3", "C3-P3", "P3-O1",
    "FP2-F4", "F4-C4", "C4-P4", "P4-O2",
    "FP2-F8", "F8-T8", "T8-P8", "P8-O2",
    "FZ-CZ", "CZ-PZ",
]

FREKANS_BANTLARI = {
    "delta": (0.5, 4.0),
    "teta": (4.0, 8.0),
    "alfa": (8.0, 13.0),
    "beta": (13.0, 30.0),
    "gama": (30.0, 40.0),
}

# Öznitelik adları -> rapordaki Türkçe görünen adlar
OZNITELIK_ADLARI = {
    "ll": "Çizgi uzunluğu (LL)",
    "log_guc": "log10 Güç (varyans)",
    "rel_delta": "Göreli δ gücü",
    "rel_teta": "Göreli θ gücü",
    "rel_alfa": "Göreli α gücü",
    "rel_beta": "Göreli β gücü",
    "rel_gama": "Göreli γ gücü",
    "spek_entropi": "Spektral entropi",
    "hjorth_mob": "Hjorth hareketlilik",
    "hjorth_kar": "Hjorth karmaşıklık",
    "basiklik": "Basıklık (kurtosis)",
    "carpiklik": "Çarpıklık (skewness)",
}
OZNITELIKLER = list(OZNITELIK_ADLARI)

FAZ_SIRASI = ["interiktal", "preiktal", "iktal", "postiktal"]
FAZ_ETIKET = {
    "interiktal": "İnteriktal\n(≥10 dk uzak)",
    "preiktal": "Preiktal\n(0–5 dk önce)",
    "iktal": "İktal\n(nöbet)",
    "postiktal": "Postiktal\n(0–5 dk sonra)",
}

# --------------------------------------------------------------------------
# Renk paleti (dataviz referans paleti, açık tema). Renk varlığa bağlıdır.
# --------------------------------------------------------------------------
RENK = {
    "interiktal": "#2a78d6",  # mavi  (nöbet-dışı / interiktal)
    "iktal": "#eb6834",       # turuncu (nöbet)
    "preiktal": "#1baf7a",    # su yeşili
    "postiktal": "#eda100",   # sarı
    "mavi": "#2a78d6", "turuncu": "#eb6834", "su": "#1baf7a", "sari": "#eda100",
    "magenta": "#e87ba4", "yesil": "#008300", "mor": "#6250d6", "kirmizi": "#e34948",
    "metin": "#0b0b0b", "metin2": "#52514e", "izgara": "#e4e3df", "yuzey": "#ffffff",
}
KATEGORIK = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300",
             "#6250d6", "#e34948"]


# --------------------------------------------------------------------------
# Özet (summary) dosyası okuma: dosya başlangıç saatleri + nöbet zamanları
# --------------------------------------------------------------------------
def _saniye(hms: str) -> int:
    h, m, s = (int(x) for x in hms.strip().split(":"))
    return h * 3600 + m * 60 + s


def ozet_oku(hasta: str) -> list[dict]:
    """chbXX-summary.txt dosyasını okur.

    Her dosya için: ad, mutlak başlangıç (sn, ilk dosyaya göre), süre,
    nöbetler [(baslangic_sn, bitis_sn), ...] (dosya başına göre) döndürür.
    Gece yarısı geçişleri (ör. 23:59 -> 00:00) gün eklenerek düzeltilir.
    """
    metin = (VERI / hasta / f"{hasta}-summary.txt").read_text(errors="ignore")
    bloklar = re.split(r"\n\s*\n", metin)
    dosyalar: list[dict] = []
    gun = 0
    onceki = None
    for b in bloklar:
        m = re.search(r"File Name:\s*(\S+\.edf)", b)
        if not m:
            continue
        ad = m.group(1)
        bas = re.search(r"File Start Time:\s*([\d:]+)", b)
        bit = re.search(r"File End Time:\s*([\d:]+)", b)
        if not bas or not bit:
            continue
        t0 = _saniye(bas.group(1)) % 86400
        t1 = _saniye(bit.group(1))
        mutlak = t0 + gun * 86400
        if onceki is not None and mutlak < onceki:
            gun += 1
            mutlak = t0 + gun * 86400
        onceki = mutlak
        sure = (t1 - _saniye(bas.group(1))) % 86400
        bas_list = [int(x) for x in re.findall(r"Seizure\s*\d*\s*Start Time:\s*(\d+)", b)]
        bit_list = [int(x) for x in re.findall(r"Seizure\s*\d*\s*End Time:\s*(\d+)", b)]
        dosyalar.append({
            "hasta": hasta,
            "dosya": ad,
            "mutlak_bas": mutlak,
            "sure": sure,
            "nobetler": list(zip(bas_list, bit_list)),
        })
    return dosyalar


def denek_bilgisi() -> dict:
    """SUBJECT-INFO dosyasından cinsiyet ve yaş."""
    bilgi = {}
    p = VERI / "SUBJECT-INFO"
    if p.exists():
        for satir in p.read_text(errors="ignore").splitlines():
            parca = satir.split()
            if len(parca) >= 3 and parca[0].startswith("chb"):
                bilgi[parca[0]] = {"cinsiyet": parca[1], "yas": float(parca[2])}
    return bilgi


def mpl_stil():
    """Tüm şekiller için ortak, sade matplotlib stili."""
    import locale

    import matplotlib as mpl

    # Eksen sayılarında Türkçe ondalık ayırıcı (virgül)
    for loc in ("tr_TR.UTF-8", "Turkish_Turkey.1254", "tr_TR"):
        try:
            locale.setlocale(locale.LC_NUMERIC, loc)
            mpl.rcParams["axes.formatter.use_locale"] = True
            break
        except locale.Error:
            continue

    mpl.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.titlesize": 11,
        "axes.titleweight": "bold",
        "axes.labelsize": 10,
        "axes.edgecolor": "#b9b8b3",
        "axes.linewidth": 0.8,
        "axes.labelcolor": RENK["metin"],
        "axes.titlecolor": RENK["metin"],
        "xtick.color": RENK["metin2"],
        "ytick.color": RENK["metin2"],
        "axes.grid": True,
        "grid.color": RENK["izgara"],
        "grid.linewidth": 0.8,
        "grid.linestyle": "-",
        "axes.axisbelow": True,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "legend.frameon": False,
        "figure.dpi": 110,
        "savefig.dpi": 220,
        "savefig.bbox": "tight",
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "lines.linewidth": 2,
        "lines.solid_capstyle": "round",
    })
