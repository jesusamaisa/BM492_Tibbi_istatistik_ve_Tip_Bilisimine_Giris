"""Canlı eğitim paneli – FastAPI + WebSocket.

Çalıştırma (proje klasöründen):
    python web/sunucu.py            -> http://127.0.0.1:8000  (tarayıcı otomatik açılır)
    python web/sunucu.py --port 8050 --acma

Sunum sırasında "Canlı Eğitim" sekmesinde model ve test hastası seçilip "Eğitimi başlat"a basılır.
Model, test hastası hiç görülmeden diğer hastalarla eğitilir; her epokta kayıp, AUC, ROC eğrisi ve
2x2 tanı testi tablosu canlı güncellenir. Eğitim sonunda test hastasının zaman çizelgesi, olay düzeyi
sonuçları ve Grad-CAM açıklama görüntüleri gösterilir.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import math
import sys
import threading
import time
import traceback
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "kod"))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import torch  # noqa: E402
import uvicorn  # noqa: E402
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402
from sklearn.metrics import roc_curve  # noqa: E402

import derin_model as dm  # noqa: E402
import istatistik_araclari as ia  # noqa: E402
from olay_degerlendirme import K_ARDISIK, alarmlar, olay_degerlendir  # noqa: E402
from ortak import EPOK_SN, HASTALAR, KANALLAR, ONBELLEK, SEKIL, SONUC, UYELER, denek_bilgisi  # noqa: E402

STATIK = Path(__file__).resolve().parent / "static"

# ---------------------------------------------------------------------------
# Veri (bir kez yüklenir)
# ---------------------------------------------------------------------------
VERI = dm.Veri()
META = VERI.meta
NB = pd.read_csv(SONUC / "nobetler.csv")
NORM = np.load(ONBELLEK / "normalizasyon.npz")
LOG_GUC = pd.read_csv(SONUC / "oznitelikler.csv", usecols=["log_guc"])["log_guc"].to_numpy()
BILGI = denek_bilgisi()


def dogrulama_hastasi(test: str) -> str:
    """LOPO'da doğrulama hastası: listede test hastasından sonraki hasta (11_derin_ogrenme.py ile aynı kural)."""
    return HASTALAR[(HASTALAR.index(test) + 1) % len(HASTALAR)]


def temizle(o):
    """JSON için: numpy tipleri -> Python, NaN/inf -> None."""
    if isinstance(o, dict):
        return {str(k): temizle(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [temizle(v) for v in o]
    if isinstance(o, np.ndarray):
        return temizle(o.tolist())
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if (math.isnan(f) or math.isinf(f)) else f
    if isinstance(o, (np.bool_,)):
        return bool(o)
    return o


# ---------------------------------------------------------------------------
# Görüntü işleme yardımcıları (OpenCV)
# ---------------------------------------------------------------------------
def _lut_iraksak() -> np.ndarray:
    """Mavi (#2a78d6) – beyaz – turuncu (#eb6834) ıraksak renk tablosu (BGR, 256x1x3)."""
    mavi, beyaz, tur = np.array([214, 120, 42]), np.array([250, 250, 248]), np.array([52, 104, 235])
    t = np.linspace(-1, 1, 256)[:, None]
    renk = np.where(t < 0, beyaz + (mavi - beyaz) * (-t), beyaz + (tur - beyaz) * t)
    return renk.astype(np.uint8).reshape(256, 1, 3)


LUT_IRAKSAK = _lut_iraksak()


def png64(img: np.ndarray) -> str:
    ok, buf = cv2.imencode(".png", img)
    return "data:image/png;base64," + base64.b64encode(buf.tobytes()).decode()


def spektro_goruntu(S: np.ndarray, vmin: float, vmax: float, iraksak: bool = False, fx: int = 18, fy: int = 6):
    """S: (40 frekans, 13 zaman) -> renkli, büyütülmüş görüntü (düşük frekans altta)."""
    u = np.clip((S - vmin) / (vmax - vmin), 0, 1)
    u = (np.flipud(u) * 255).astype(np.uint8)
    u = cv2.resize(u, (u.shape[1] * fx, u.shape[0] * fy), interpolation=cv2.INTER_CUBIC)
    if iraksak:
        return cv2.applyColorMap(u, LUT_IRAKSAK)
    return cv2.applyColorMap(u, cv2.COLORMAP_INFERNO)


def cam_bindir(S: np.ndarray, cam: np.ndarray, fx: int = 18, fy: int = 6):
    """Normalize spektrogram (gri) + Grad-CAM ısı haritası (JET) alfa karışımı."""
    taban = spektro_goruntu(S, -3, 3, iraksak=True, fx=fx, fy=fy)
    cam = cam / max(float(cam.max()), 1e-8)            # gösterilen kanala göre ölçekle
    c = (np.flipud(np.clip(cam, 0, 1)) * 255).astype(np.uint8)
    c = cv2.resize(c, (taban.shape[1], taban.shape[0]), interpolation=cv2.INTER_CUBIC)
    isi = cv2.applyColorMap(c, cv2.COLORMAP_JET)
    return cv2.addWeighted(taban, 0.45, isi, 0.55, 0)


def sinyal_cam_goruntu(x: np.ndarray, cam: np.ndarray, w: int = 520, h: int = 130):
    """1D: ham sinyal çizgisi, arka planda Grad-CAM yoğunluğu."""
    cam = cam / max(float(cam.max()), 1e-8)
    c = (np.clip(cam, 0, 1) * 255).astype(np.uint8)[None, :]
    isi = cv2.applyColorMap(cv2.resize(c, (w, h), interpolation=cv2.INTER_LINEAR), cv2.COLORMAP_JET)
    img = cv2.addWeighted(np.full((h, w, 3), 255, np.uint8), 0.55, isi, 0.45, 0)
    s = x / (np.abs(x).max() + 1e-6)
    pts = np.stack([np.linspace(0, w - 1, len(s)), h / 2 - s * (h * 0.42)], 1).astype(np.int32)
    cv2.polylines(img, [pts], False, (40, 30, 20), 1, cv2.LINE_AA)
    return img


def montaj(Sn: np.ndarray, kanal_vurgu: int | None = None):
    """18 kanalın normalize spektrogramlarını 6x3 ızgarada tek görüntüde birleştirir (etiketli)."""
    karolar = []
    for k in range(len(KANALLAR)):
        g = spektro_goruntu(Sn[k], -3, 3, iraksak=True, fx=7, fy=3)
        g = cv2.copyMakeBorder(g, 18, 4, 4, 4, cv2.BORDER_CONSTANT, value=(255, 255, 255))
        renk = (52, 104, 235) if k == kanal_vurgu else (60, 60, 60)
        cv2.putText(g, KANALLAR[k], (5, 13), cv2.FONT_HERSHEY_SIMPLEX, 0.4, renk, 1, cv2.LINE_AA)
        karolar.append(g)
    satirlar = [np.hstack(karolar[i:i + 6]) for i in range(0, 18, 6)]
    return np.vstack(satirlar)


# ---------------------------------------------------------------------------
# Yayın (eğitim iş parçacığı -> tüm tarayıcılar)
# ---------------------------------------------------------------------------
class Yayin:
    def __init__(self):
        self.istemciler: set[WebSocket] = set()
        self.gecmis: list[dict] = []
        self.son_adim: dict | None = None
        self.dongu: asyncio.AbstractEventLoop | None = None
        self.kilit = threading.Lock()

    def gonder(self, msg: dict):
        msg = temizle(msg)
        with self.kilit:
            if msg["tur"] == "adim":
                self.son_adim = msg
            else:
                if msg["tur"] == "basladi":
                    self.gecmis, self.son_adim = [], None
                self.gecmis.append(msg)
        if self.dongu:
            asyncio.run_coroutine_threadsafe(self._yay(json.dumps(msg)), self.dongu)

    async def _yay(self, metin: str):
        for ws in list(self.istemciler):
            try:
                await ws.send_text(metin)
            except Exception:
                self.istemciler.discard(ws)

    def anlik(self) -> list[dict]:
        with self.kilit:
            return list(self.gecmis) + ([self.son_adim] if self.son_adim else [])


YAYIN = Yayin()


# ---------------------------------------------------------------------------
# Eğitim yöneticisi
# ---------------------------------------------------------------------------
class EgitimIstegi(BaseModel):
    tur: str = Field("spektro2d", pattern="^(spektro2d|ham1d)$")
    test_hasta: str = "chb01"
    epok: int = Field(12, ge=2, le=40)
    lr: float = Field(2e-3, gt=0, lt=0.1)
    oran: int = Field(5, ge=1, le=20)
    artirma: bool = True


class Egitim:
    def __init__(self):
        self.thread: threading.Thread | None = None
        self.dur = threading.Event()

    def calisiyor(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def baslat(self, istek: EgitimIstegi):
        self.dur.clear()
        self.thread = threading.Thread(target=self._calistir, args=(istek,), daemon=True)
        self.thread.start()

    def _calistir(self, istek: EgitimIstegi):
        try:
            self._egit(istek)
        except Exception as e:  # hata tarayıcıya iletilir
            traceback.print_exc()
            YAYIN.gonder({"tur": "hata", "mesaj": f"{type(e).__name__}: {e}"})

    def _egit(self, istek: EgitimIstegi):
        test = istek.test_hasta
        dog = dogrulama_hastasi(test)
        egitim = [h for h in HASTALAR if h not in (test, dog)]
        ayar = dm.Ayarlar(tur=istek.tur, epok=istek.epok, lr=istek.lr, oran=istek.oran, artirma=istek.artirma)
        YAYIN.gonder({"tur": "bilgi", "mesaj": "Veri ekran kartına yükleniyor…"})
        VERI.bosalt(haric=istek.tur)
        X = VERI.X(istek.tur)
        y = VERI.y
        te = np.where(VERI.hasta == test)[0]
        va = np.where(VERI.hasta == dog)[0]
        tr = np.where(VERI.maske(egitim))[0]
        n_poz = int(y[tr].sum())
        YAYIN.gonder({
            "tur": "basladi", "ayar": istek.model_dump(), "model_adi": dm.MODEL_ADLARI[istek.tur],
            "egitim_hastalari": egitim, "dogrulama_hastasi": dog, "test_hastasi": test,
            "n_egitim": len(tr), "n_egitim_iktal": n_poz, "n_tur_basina": n_poz * (1 + istek.oran),
            "n_dogrulama": len(va), "n_test": len(te), "n_test_iktal": int(y[te].sum()),
            "parametre": dm.parametre_sayisi(dm.model_olustur(istek.tur)), "girdi_boyutu": list(X.shape[1:]),
            "cihaz": torch.cuda.get_device_name(0) if VERI.cihaz.type == "cuda" else "CPU",
            "zaman": time.strftime("%H:%M:%S"),
        })
        son = [0.0]
        yv, yt = y[va], y[te]

        def geri_bildirim(olay: dict):
            if olay["tur"] == "adim":
                if time.time() - son[0] >= 0.12:
                    son[0] = time.time()
                    YAYIN.gonder(olay)
                return
            vs, ts = olay.pop("val_skor"), olay.pop("test_skor")
            esik = ia.youden_kesim(yv, vs)["kesim"]
            r = ia.tani_olcutleri(yt, (ts >= esik).astype(int))
            fpr, tpr, _ = roc_curve(yt, ts)
            sec = np.unique(np.linspace(0, len(fpr) - 1, min(len(fpr), 160)).astype(int))
            olay.update({"esik": esik, "roc": {"fpr": fpr[sec], "tpr": tpr[sec]}, "tani": _tani_ozet(r)})
            YAYIN.gonder(olay)

        sonuc = dm.egit(VERI, ayar, egitim, [dog], [test], geri_bildirim=geri_bildirim, durdur=self.dur.is_set)
        if self.dur.is_set():
            YAYIN.gonder({"tur": "durduruldu"})
            return
        YAYIN.gonder({"tur": "bilgi", "mesaj": "Eğitim bitti; test hastası değerlendiriliyor ve Grad-CAM hesaplanıyor…"})
        vs, ts = sonuc.val_skor, sonuc.test_skor
        esik = ia.youden_kesim(yv, vs)["kesim"]
        tah = (ts >= esik).astype(int)
        d = META.iloc[te].reset_index(drop=True)
        a = ia.auc_delong(yt, ts)
        r = ia.tani_olcutleri(yt, tah)
        olay = olay_degerlendir(d, tah, NB)
        YAYIN.gonder({
            "tur": "bitti", "en_iyi_epok": sonuc.en_iyi_epok, "sure_sn": sonuc.sure_sn, "esik": esik,
            "auc": a, "tani": _tani_ozet(r), "olay": olay, "k_ardisik": K_ARDISIK,
            "zaman_cizelgesi": _zaman_cizelgesi(d, ts, tah),
            "aciklama": _aciklama(sonuc.model, X, te, ts, istek.tur),
        })


def _tani_ozet(r: dict) -> dict:
    anahtar = ["a_GP", "b_YP", "c_YN", "d_GN", "duyarlilik", "duyarlilik_ga", "ozgulluk", "ozgulluk_ga", "pkd",
               "pkd_ga", "nkd", "nkd_ga", "pbo", "pbo_ga", "nbo", "nbo_ga", "dor", "kappa", "dengeli_dogruluk",
               "yp_orani_ders", "prevalans"]
    return {k: r[k] for k in anahtar}


def _zaman_cizelgesi(d: pd.DataFrame, skor: np.ndarray, tah: np.ndarray) -> list[dict]:
    al = alarmlar(d, tah)
    cikti = []
    for dosya, g in d.assign(s=skor).groupby("dosya", sort=False):
        g = g.sort_values("epok")
        nob = NB[NB.dosya == dosya][["baslangic_sn", "bitis_sn"]].to_numpy().tolist()
        cikti.append({"dosya": dosya, "t": g["t_sn"].to_numpy(), "skor": np.round(g["s"].to_numpy(), 4),
                      "nobetler": nob, "alarmlar": [list(o) for o in al.get(dosya, [])]})
    return cikti


def _aciklama(model, X, te, skor, tur):
    """Grad-CAM: en yüksek skorlu 4 iktal epok + en yüksek skorlu nöbet-dışı epok; kanal dikkat ortalamaları."""
    y = VERI.y[te]
    ik = te[y == 1][np.argsort(-skor[y == 1])][:4]
    yp = te[y == 0][np.argsort(-skor[y == 0])][:1]
    ornek_idx = np.concatenate([ik, yp])
    xb = X[ornek_idx].to(VERI.cihaz).float()
    olas, dikkat, cam = dm.gradcam(model, xb)
    olas, dikkat, cam = olas.cpu().numpy(), dikkat.cpu().numpy(), cam.cpu().numpy()
    xs = xb.detach().cpu().numpy()
    ornekler = []
    for i, idx in enumerate(ornek_idx):
        k = int(np.argmax(dikkat[i]))
        m = META.iloc[idx]
        if tur == "spektro2d":
            goruntu = png64(cam_bindir(xs[i, k], cam[i, k]))
            taban = png64(spektro_goruntu(xs[i, k], -3, 3, iraksak=True))
        else:
            goruntu = png64(sinyal_cam_goruntu(xs[i, k], cam[i, k]))
            taban = None
        ornekler.append({"dosya": m["dosya"], "t_sn": int(m["t_sn"]), "gercek": int(m["y"]),
                         "olasilik": float(olas[i]), "kanal": KANALLAR[k], "dikkat": dikkat[i],
                         "goruntu": goruntu, "taban": taban})
    # tüm test epoklarında ortalama kanal dikkati (iktal vs nöbet-dışı)
    model.eval()
    toplam = {0: np.zeros(len(KANALLAR)), 1: np.zeros(len(KANALLAR))}
    sayi = {0: 0, 1: 0}
    with torch.no_grad():
        for i in range(0, len(te), 1024):
            ib = te[i:i + 1024]
            _, a, _ = model(X[ib].to(VERI.cihaz).float(), ayrintili=True)
            a = a.float().cpu().numpy()
            for c in (0, 1):
                m = VERI.y[ib] == c
                toplam[c] += a[m].sum(0)
                sayi[c] += int(m.sum())
    return {"ornekler": ornekler, "kanallar": KANALLAR,
            "dikkat_iktal": toplam[1] / max(sayi[1], 1), "dikkat_nonik": toplam[0] / max(sayi[0], 1)}


EGITIM = Egitim()

# ---------------------------------------------------------------------------
# Uygulama
# ---------------------------------------------------------------------------
@asynccontextmanager
async def omur(_app: FastAPI):
    YAYIN.dongu = asyncio.get_running_loop()
    # Spektrogram tensörünü önceden ekran kartına al (ilk eğitim hızlı başlasın)
    threading.Thread(target=lambda: VERI.X("spektro2d"), daemon=True).start()
    yield
    EGITIM.dur.set()


app = FastAPI(title="EEG Nöbet Tespiti – Canlı Eğitim Paneli", lifespan=omur)
app.mount("/static", StaticFiles(directory=STATIK), name="static")
app.mount("/sekiller", StaticFiles(directory=SEKIL), name="sekiller")


@app.get("/")
def ana_sayfa():
    return FileResponse(STATIK / "index.html")


@app.get("/api/bilgi")
def bilgi():
    hastalar = []
    for h in HASTALAR:
        g = META[META.hasta == h]
        n = NB[NB.hasta == h]
        b = BILGI.get(h, {})
        hastalar.append({"id": h, "yas": b.get("yas"), "cinsiyet": b.get("cinsiyet"), "dosya": int(g.dosya.nunique()),
                         "saat": len(g) * EPOK_SN / 3600, "epok": len(g), "iktal_epok": int(g.y.sum()),
                         "nobet": len(n), "ort_nobet_sn": float(n.sure_sn.mean()) if len(n) else None,
                         "dogrulama": dogrulama_hastasi(h)})
    return temizle({
        "uyeler": [{"ad": a, "no": n} for a, n in UYELER], "hastalar": hastalar,
        "modeller": [{"id": k, "ad": v} for k, v in dm.MODEL_ADLARI.items()],
        "cihaz": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU",
        "toplam": {"epok": len(META), "iktal": int(META.y.sum()), "nobet": len(NB),
                   "saat": len(META) * EPOK_SN / 3600},
        "calisiyor": EGITIM.calisiyor(),
    })


@app.get("/api/goruntu")
def goruntu(hasta: str = "chb01", tip: str = "iktal", sira: int = 0):
    """Görüntü işleme hattının adımları: ham EEG -> STFT -> log -> hasta-içi normalizasyon -> artırma -> montaj."""
    if hasta not in HASTALAR:
        raise HTTPException(404, "Hasta yok")
    m = (VERI.hasta == hasta) & (VERI.y == (1 if tip == "iktal" else 0))
    if tip != "iktal":
        m &= (META["faz"] == "interiktal").to_numpy()
    aday = np.where(m)[0]
    if not len(aday):
        raise HTTPException(404, "Uygun epok yok")
    if tip == "iktal":   # tipik bir nöbet epoğu: güce göre sıralı listenin ilk çeyreğinden başlanır (uç artefakt değil)
        aday = aday[np.argsort(-LOG_GUC[aday])]
        idx = int(aday[(len(aday) // 4 + sira * 3) % len(aday)])
    else:
        idx = int(np.random.default_rng(sira).permutation(aday)[0])
    ham = np.load(ONBELLEK / "ham.npy", mmap_mode="r")[idx].astype(np.float32)
    Sn = np.load(ONBELLEK / "spektro.npy", mmap_mode="r")[idx].astype(np.float32)
    olcek = NORM[f"{hasta}_ham_olcek"]
    med, iqr = NORM[f"{hasta}_spek_medyan"], NORM[f"{hasta}_spek_iqr"]
    S_db = Sn * iqr[:, :, None] + med[:, :, None]          # (normalizasyon geri alınır; ±5 kırpma dışında birebir)
    k = int(np.argmax(ham.std(-1)))
    torch.manual_seed(sira)
    Sa = dm.artir(torch.from_numpy(Sn[None]), "spektro2d")[0].numpy()
    lo, hi = np.percentile(S_db[k], [2, 98])
    r = META.iloc[idx]
    return temizle({
        "hasta": hasta, "dosya": r["dosya"], "t_sn": int(r["t_sn"]), "faz": r["faz"], "kanal": KANALLAR[k],
        "kanallar": KANALLAR, "ham_uv": np.round(ham * olcek[:, None], 1)[:, ::2],  # 64 Hz görüntüleme
        "stft": png64(spektro_goruntu(S_db[k], lo, hi)), "stft_aralik": [float(lo), float(hi)],
        "normalize": png64(spektro_goruntu(Sn[k], -3, 3, iraksak=True)),
        "artirma": png64(spektro_goruntu(Sa[k], -3, 3, iraksak=True)),
        "montaj": png64(montaj(Sn, k)),
    })


@app.post("/api/egitim/basla")
def egitim_basla(istek: EgitimIstegi):
    if istek.test_hasta not in HASTALAR:
        raise HTTPException(400, "Geçersiz hasta")
    if EGITIM.calisiyor():
        raise HTTPException(409, "Bir eğitim zaten sürüyor")
    EGITIM.baslat(istek)
    return {"ok": True}


@app.post("/api/egitim/durdur")
def egitim_durdur():
    EGITIM.dur.set()
    return {"ok": True}


@app.get("/api/sonuclar")
def sonuclar():
    """11_derin_ogrenme.py'nin çevrimdışı LOPO sonuçları (varsa)."""
    p1, p2, p3 = SONUC / "T19_tum_modeller_lopo.csv", SONUC / "T20_hasta_auc_tum_modeller.csv", SONUC / "derin_ozet.json"
    if not (p1.exists() and p2.exists() and p3.exists()):
        return {"hazir": False}
    return temizle({"hazir": True, "modeller": pd.read_csv(p1).to_dict(orient="records"),
                    "hasta_auc": pd.read_csv(p2).to_dict(orient="records"),
                    "ozet": json.loads(p3.read_text(encoding="utf-8"))})


@app.websocket("/ws")
async def ws(ws: WebSocket):
    await ws.accept()
    YAYIN.istemciler.add(ws)
    try:
        for msg in YAYIN.anlik():
            await ws.send_text(json.dumps(msg))
        while True:
            await ws.receive_text()      # istemci mesajı beklenmez; bağlantı açık tutulur
    except WebSocketDisconnect:
        pass
    finally:
        YAYIN.istemciler.discard(ws)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--acma", action="store_true", help="tarayıcıyı otomatik açma")
    arg = ap.parse_args()
    if not arg.acma:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{arg.port}")).start()
    uvicorn.run(app, host="127.0.0.1", port=arg.port, log_level="warning")
