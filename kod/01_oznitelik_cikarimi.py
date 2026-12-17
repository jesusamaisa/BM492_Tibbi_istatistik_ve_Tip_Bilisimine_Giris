"""1. adım: EDF kayıtlarından epok bazlı öznitelik çıkarımı.

Çıktılar
--------
sonuclar/oznitelikler.csv : her satır bir 4 sn'lik epok (hasta, dosya, zaman, faz, etiket, öznitelikler)
sonuclar/nobetler.csv     : her satır bir nöbet (hasta, cinsiyet, yaş, dosya, başlangıç, bitiş, süre)
sonuclar/veri_ozeti.json  : epok sayıları, dışlanan epoklar vb.

Çalıştırma:  python 01_oznitelik_cikarimi.py
"""
from __future__ import annotations

import json
import sys
import time

import mne
import numpy as np
import pandas as pd
from scipy import signal, stats

sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
from ortak import (BANT, EPOK_SN, FREKANS_BANTLARI, FS, HASTALAR, INTERIKTAL_MIN_SN,  # noqa: E402
                   KANALLAR, PRE_POST_SN, SONUC, VERI, denek_bilgisi, ozet_oku)

mne.set_log_level("ERROR")


def kanallari_sec(raw: mne.io.BaseRaw) -> np.ndarray:
    """18 standart bipolar kanalı seçer (yinelenen T8-P8 için ilkini alır). µV döndürür."""
    adlar = raw.ch_names
    secim = []
    for k in KANALLAR:
        if k in adlar:
            secim.append(adlar.index(k))
        elif f"{k}-0" in adlar:
            secim.append(adlar.index(f"{k}-0"))
        else:
            raise ValueError(f"Kanal bulunamadı: {k}")
    return raw.get_data(picks=secim) * 1e6  # V -> µV


def epok_oznitelikleri(x: np.ndarray) -> dict[str, np.ndarray]:
    """x: (n_epok, n_kanal, n_ornek) µV. Her öznitelik kanallar üzerinden ortalanır."""
    dx = np.diff(x, axis=-1)
    ddx = np.diff(dx, axis=-1)
    var_x = x.var(axis=-1)
    var_dx = dx.var(axis=-1)
    var_ddx = ddx.var(axis=-1)

    # Zaman alanı
    ll = np.abs(dx).mean(axis=-1)                       # çizgi uzunluğu (µV/örnek)
    mob = np.sqrt(var_dx / var_x)                       # Hjorth hareketlilik
    kar = np.sqrt(var_ddx / var_dx) / mob               # Hjorth karmaşıklık
    kurt = stats.kurtosis(x, axis=-1, fisher=True)
    skew = stats.skew(x, axis=-1)

    # Frekans alanı (Welch, 2 sn pencere, %50 örtüşme -> 0.5 Hz çözünürlük)
    f, pxx = signal.welch(x, fs=FS, nperseg=2 * FS, noverlap=FS, axis=-1)
    tum = (f >= BANT[0]) & (f <= BANT[1])
    toplam = pxx[..., tum].sum(axis=-1)
    rel = {}
    for ad, (lo, hi) in FREKANS_BANTLARI.items():
        m = (f >= lo) & (f < hi) if ad != "gama" else (f >= lo) & (f <= hi)
        rel[ad] = pxx[..., m].sum(axis=-1) / toplam
    p = pxx[..., tum] / toplam[..., None]
    sent = -(p * np.log2(p + 1e-20)).sum(axis=-1) / np.log2(tum.sum())

    ozn = {
        "ll": ll,
        "log_guc": np.log10(var_x),
        "rel_delta": rel["delta"],
        "rel_teta": rel["teta"],
        "rel_alfa": rel["alfa"],
        "rel_beta": rel["beta"],
        "rel_gama": rel["gama"],
        "spek_entropi": sent,
        "hjorth_mob": mob,
        "hjorth_kar": kar,
        "basiklik": kurt,
        "carpiklik": skew,
    }
    return {k: v.mean(axis=1) for k, v in ozn.items()}  # kanallar üzerinden ortalama


def faz_belirle(t0_mutlak: np.ndarray, nobetler_mutlak: list[tuple[float, float, str]]):
    """Her epok için faz, en yakın nöbet kimliği ve nöbete uzaklık (sn)."""
    n = len(t0_mutlak)
    t1 = t0_mutlak + EPOK_SN
    faz = np.array(["ara"] * n, dtype=object)
    nid = np.array([""] * n, dtype=object)
    uzak = np.full(n, np.inf)
    # en yakın nöbet uzaklığı
    for (sb, se, sid) in nobetler_mutlak:
        d = np.where(t1 <= sb, sb - t1, np.where(t0_mutlak >= se, t0_mutlak - se, 0.0))
        daha_yakin = d < uzak
        uzak[daha_yakin] = d[daha_yakin]
        nid[daha_yakin] = sid
    faz[uzak >= INTERIKTAL_MIN_SN] = "interiktal"
    # öncelik: iktal > geçiş > postiktal > preiktal
    for (sb, se, sid) in nobetler_mutlak:
        pre = (t1 <= sb) & (t0_mutlak >= sb - PRE_POST_SN)
        faz[pre & (faz != "iktal") & (faz != "gecis")] = "preiktal"
    for (sb, se, sid) in nobetler_mutlak:
        post = (t0_mutlak >= se) & (t1 <= se + PRE_POST_SN)
        faz[post & (faz != "iktal") & (faz != "gecis")] = "postiktal"
    for (sb, se, sid) in nobetler_mutlak:
        ik = (t0_mutlak >= sb) & (t1 <= se)
        gecis = (t0_mutlak < se) & (t1 > sb) & ~ik     # nöbet sınırını kesen epok
        faz[gecis & (faz != "iktal")] = "gecis"
        faz[ik] = "iktal"
        nid[ik | gecis] = sid
    return faz, nid, uzak


def main():
    bilgi = denek_bilgisi()
    tum_satirlar = []
    nobet_satirlari = []
    ozet = {"dosyalar": 0, "toplam_epok": 0, "duz_sinyal_dislanan": 0, "gecis_dislanan": 0}
    t_basla = time.time()

    for hasta in HASTALAR:
        dosyalar = ozet_oku(hasta)
        # Hastanın tüm nöbetleri (mutlak zaman) -> komşu dosyalardaki nöbetler de hesaba katılır
        nobetler_mutlak = []
        for d in dosyalar:
            for i, (sb, se) in enumerate(d["nobetler"], 1):
                sid = f"{d['dosya'].replace('.edf', '')}_n{i}"
                nobetler_mutlak.append((d["mutlak_bas"] + sb, d["mutlak_bas"] + se, sid))
                nobet_satirlari.append({
                    "hasta": hasta, "cinsiyet": bilgi.get(hasta, {}).get("cinsiyet"),
                    "yas": bilgi.get(hasta, {}).get("yas"), "dosya": d["dosya"],
                    "nobet_id": sid, "baslangic_sn": sb, "bitis_sn": se, "sure_sn": se - sb,
                })
        nobetli = [d for d in dosyalar if d["nobetler"]]
        for d in nobetli:
            yol = VERI / hasta / d["dosya"]
            if not yol.exists():
                print(f"  ! bulunamadı, atlanıyor: {yol}")
                continue
            raw = mne.io.read_raw_edf(yol, preload=True, verbose="ERROR")
            assert int(raw.info["sfreq"]) == FS
            x = kanallari_sec(raw)
            sos = signal.butter(4, BANT, btype="bandpass", fs=FS, output="sos")
            x = signal.sosfiltfilt(sos, x, axis=-1)
            n_ep = x.shape[1] // (EPOK_SN * FS)
            ep = x[:, : n_ep * EPOK_SN * FS].reshape(x.shape[0], n_ep, EPOK_SN * FS).transpose(1, 0, 2)

            # Kalite kontrol: herhangi bir kanalı düz (std < 0.5 µV) olan epoklar dışlanır
            duz = (ep.std(axis=-1) < 0.5).any(axis=1)

            ozn = epok_oznitelikleri(ep)
            t0 = np.arange(n_ep) * EPOK_SN
            faz, nid, uzak = faz_belirle(d["mutlak_bas"] + t0, nobetler_mutlak)

            df = pd.DataFrame({
                "hasta": hasta, "dosya": d["dosya"], "epok": np.arange(n_ep), "t_sn": t0,
                "faz": faz, "nobet_id": nid, "nobete_uzaklik_sn": uzak, "duz": duz,
            })
            for k, v in ozn.items():
                df[k] = v
            ozet["dosyalar"] += 1
            ozet["toplam_epok"] += n_ep
            tum_satirlar.append(df)
            print(f"{hasta} {d['dosya']}: {n_ep} epok, iktal={int((faz == 'iktal').sum())}, "
                  f"düz={int(duz.sum())}  ({time.time() - t_basla:.0f} sn)")

    df = pd.concat(tum_satirlar, ignore_index=True)
    ozet["duz_sinyal_dislanan"] = int(df["duz"].sum())
    ozet["gecis_dislanan"] = int((df["faz"] == "gecis").sum())
    df = df[~df["duz"] & (df["faz"] != "gecis")].drop(columns="duz").reset_index(drop=True)
    df["y"] = (df["faz"] == "iktal").astype(int)
    df.to_csv(SONUC / "oznitelikler.csv", index=False)

    nb = pd.DataFrame(nobet_satirlari)
    nb = nb[nb["dosya"].isin(df["dosya"].unique())]
    nb.to_csv(SONUC / "nobetler.csv", index=False)

    ozet["analize_giren_epok"] = len(df)
    ozet["faz_sayilari"] = df["faz"].value_counts().to_dict()
    ozet["nobet_sayisi"] = len(nb)
    ozet["kayit_suresi_saat"] = round(ozet["toplam_epok"] * EPOK_SN / 3600, 2)
    (SONUC / "veri_ozeti.json").write_text(json.dumps(ozet, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(ozet, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
