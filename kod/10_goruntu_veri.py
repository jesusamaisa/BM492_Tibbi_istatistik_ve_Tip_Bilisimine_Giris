"""10. adım: Derin öğrenme girdileri – EEG epoklarından spektrogram GÖRÜNTÜLERİ ve ham sinyal tensörleri.

Görüntü işleme hattı (her epok, her kanal için):
  1) 0,5–40 Hz band-geçiren filtre (01 ile aynı)
  2) Kısa zamanlı Fourier dönüşümü (STFT): Hann penceresi 1 sn (256 örnek), adım 0,25 sn (64 örnek)
     -> 1–40 Hz x 13 zaman çerçevesi = 40 x 13 piksellik zaman-frekans görüntüsü
  3) Logaritmik yoğunluk dönüşümü: 10·log10(güç)  (dB; dinamik aralığı sıkıştırır)
  4) Hasta-içi kontrast normalizasyonu: her hasta, kanal ve frekans satırı için tüm epokların
     medyanı/IQR'si ile robust z-skoru, ±5'te kırpma (etiket KULLANILMAZ -> veri sızıntısı yok)
  5) float16 olarak 18 kanallı görüntü tensörü (N, 18, 40, 13)
Ham sinyal: 128 Hz'e örnek azaltma (resample_poly), hasta-içi kanal ölçekleme -> (N, 18, 512)

Satırlar sonuclar/oznitelikler.csv ile birebir hizalıdır (aynı epoklar, aynı etiketler) ->
derin modeller klasik modellerle eşleştirilmiş (paired) testlerle karşılaştırılabilir.
Çıktı (OneDrive dışında): ONBELLEK/spektro.npy, ham.npy, meta.csv, normalizasyon.npz
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import mne
import numpy as np
import pandas as pd
from scipy import signal

sys.path.insert(0, str(Path(__file__).parent))
from ortak import BANT, EPOK_SN, FS, HASTALAR, KANALLAR, ONBELLEK, SONUC, VERI  # noqa: E402

mne.set_log_level("ERROR")
ONBELLEK.mkdir(parents=True, exist_ok=True)

NPERSEG, ADIM = 256, 64            # 1 sn pencere, 0,25 sn adım
FREK = np.arange(1, 41)            # 1..40 Hz (1 Hz çözünürlük)
HAM_FS = 128                       # ham sinyal için örnek azaltma


def kanallari_sec(raw):
    adlar = raw.ch_names
    secim = []
    for k in KANALLAR:
        if k in adlar:
            secim.append(adlar.index(k))
        elif f"{k}-0" in adlar:
            secim.append(adlar.index(f"{k}-0"))
        else:
            raise ValueError(f"Kanal bulunamadı: {k}")
    return raw.get_data(picks=secim) * 1e6


def spektrogram(ep: np.ndarray) -> np.ndarray:
    """ep: (n, 18, 1024) -> log-güç spektrogramı (n, 18, 40, 13) dB."""
    f, t, S = signal.spectrogram(ep, fs=FS, window="hann", nperseg=NPERSEG, noverlap=NPERSEG - ADIM,
                                 detrend=False, scaling="density", mode="psd", axis=-1)
    S = S[..., FREK, :]                               # (n, 18, 40, 13)
    return 10 * np.log10(S + 1e-6)


def main():
    t0 = time.time()
    df = pd.read_csv(SONUC / "oznitelikler.csv", usecols=["hasta", "dosya", "epok", "t_sn", "faz", "nobet_id", "y"])
    df["satir"] = np.arange(len(df))
    n = len(df)
    spek = np.lib.format.open_memmap(ONBELLEK / "spektro_ham.npy", mode="w+", dtype=np.float32,
                                     shape=(n, len(KANALLAR), len(FREK), 13))
    ham = np.lib.format.open_memmap(ONBELLEK / "ham.npy", mode="w+", dtype=np.float16,
                                    shape=(n, len(KANALLAR), EPOK_SN * HAM_FS))
    sos = signal.butter(4, BANT, btype="bandpass", fs=FS, output="sos")
    for (h, dosya), g in df.groupby(["hasta", "dosya"], sort=False):
        raw = mne.io.read_raw_edf(VERI / h / dosya, preload=True)
        x = signal.sosfiltfilt(sos, kanallari_sec(raw), axis=-1)
        n_ep = x.shape[1] // (EPOK_SN * FS)
        ep = x[:, : n_ep * EPOK_SN * FS].reshape(x.shape[0], n_ep, EPOK_SN * FS).transpose(1, 0, 2)
        ep = ep[g["epok"].to_numpy()]
        idx = g["satir"].to_numpy()
        spek[idx] = spektrogram(ep).astype(np.float32)
        ham[idx] = signal.resample_poly(ep, 1, FS // HAM_FS, axis=-1).astype(np.float16)
        print(f"{h} {dosya}: {len(idx)} epok  ({time.time() - t0:.0f} sn)", flush=True)

    # Hasta-içi normalizasyon (etiketsiz): spektrogram -> satır (kanal x frekans) bazında medyan/IQR
    spek_n = np.lib.format.open_memmap(ONBELLEK / "spektro.npy", mode="w+", dtype=np.float16, shape=spek.shape)
    istat = {}
    for h, g in df.groupby("hasta", sort=False):
        idx = g["satir"].to_numpy()
        S = np.asarray(spek[idx])
        med = np.median(S, axis=(0, 3), keepdims=True)                       # (1, 18, 40, 1)
        q1, q3 = np.percentile(S, [25, 75], axis=(0, 3), keepdims=True)
        iqr = np.maximum(q3 - q1, 1e-3)
        spek_n[idx] = np.clip((S - med) / iqr, -5, 5).astype(np.float16)
        H = np.asarray(ham[idx], dtype=np.float32)
        olcek = np.median(H.std(axis=-1), axis=0)                            # (18,) kanal başına tipik genlik
        ham[idx] = np.clip(H / olcek[None, :, None], -20, 20).astype(np.float16)
        istat[h] = {"spek_medyan": med.squeeze(), "spek_iqr": iqr.squeeze(), "ham_olcek": olcek}
        print(f"normalize: {h}", flush=True)
    spek_n.flush()
    ham.flush()
    del spek
    np.savez_compressed(ONBELLEK / "normalizasyon.npz",
                        **{f"{h}_{k}": v for h, d in istat.items() for k, v in d.items()})
    df.drop(columns="satir").to_csv(ONBELLEK / "meta.csv", index=False)
    (ONBELLEK / "spektro_ham.npy").unlink()   # ara dosya (normalize edilmemiş, float32) silinir
    bilgi = {"n_epok": int(n), "n_iktal": int(df.y.sum()), "spektro_boyut": list(spek_n.shape),
             "ham_boyut": list(ham.shape), "stft": {"pencere_sn": NPERSEG / FS, "adim_sn": ADIM / FS,
                                                    "frek_hz": [int(FREK[0]), int(FREK[-1])]},
             "ham_fs": HAM_FS, "sure_sn": round(time.time() - t0, 1)}
    (SONUC / "derin_veri_ozeti.json").write_text(json.dumps(bilgi, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(bilgi, ensure_ascii=False))


if __name__ == "__main__":
    main()
