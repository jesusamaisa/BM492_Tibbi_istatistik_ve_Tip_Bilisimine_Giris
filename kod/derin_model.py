"""Derin öğrenme çekirdeği: veri, modeller, veri artırma, eğitim döngüsü, Grad-CAM.

11_derin_ogrenme.py (çevrimdışı LOPO deneyi) ve web/sunucu.py (canlı eğitim paneli) aynı kodu kullanır.

Mimari (her iki model için ortak fikir):
  kanal-paylaşımlı kodlayıcı (her EEG kanalı aynı CNN'den geçer)  ->  kanal belirteçleri (18 x d)
  -> Transformer kodlayıcı katmanı (kanallar arası öz-dikkat; nöbetin kanallar arası yayılımı)
  -> dikkat havuzlama (hangi kanal ne kadar katkı verdi?)  ->  sınıflandırıcı (nöbet olasılığı)
Kanal-paylaşımlı tasarım, nöbet odağının hastadan hastaya farklı kanallarda olmasına karşı
modeli dayanıklı kılar (görülmemiş hastaya genelleme).
"""
from __future__ import annotations

import math
import time
import warnings
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F
from sklearn.metrics import roc_auc_score

from ortak import HASTALAR, KANALLAR, ONBELLEK

warnings.filterwarnings("ignore", message=".*flash attention.*")
warnings.filterwarnings("ignore", message=".*enable_nested_tensor.*")

MODEL_ADLARI = {"spektro2d": "Spektrogram 2D-CNN + kanal dikkati", "ham1d": "Ham EEG 1D-CNN + kanal dikkati"}
MODEL_KISA = {"spektro2d": "2D-CNN (spektrogram)", "ham1d": "1D-CNN (ham EEG)"}


# ---------------------------------------------------------------------------
# Veri
# ---------------------------------------------------------------------------
class Veri:
    """Önbellekteki tensörleri bir kez yükler; istenirse tamamını GPU'ya taşır (float16)."""

    def __init__(self, cihaz: str | torch.device | None = None):
        self.cihaz = torch.device(cihaz or ("cuda" if torch.cuda.is_available() else "cpu"))
        self.meta = pd.read_csv(ONBELLEK / "meta.csv")
        self.y = self.meta["y"].to_numpy().astype(np.int64)
        self.hasta = self.meta["hasta"].to_numpy()
        self._tensor: dict[str, torch.Tensor] = {}

    def X(self, tur: str) -> torch.Tensor:
        if tur not in self._tensor:
            dosya = {"spektro2d": "spektro.npy", "ham1d": "ham.npy"}[tur]
            arr = np.load(ONBELLEK / dosya, mmap_mode="r")
            t = torch.from_numpy(np.array(arr))                    # float16 (kopya; mmap salt okunur)
            self._tensor[tur] = t.to(self.cihaz) if self.cihaz.type == "cuda" else t
        return self._tensor[tur]

    def bosalt(self, haric: str | None = None):
        for k in list(self._tensor):
            if k != haric:
                del self._tensor[k]
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    def maske(self, hastalar) -> np.ndarray:
        return np.isin(self.hasta, list(hastalar))


# ---------------------------------------------------------------------------
# Modeller
# ---------------------------------------------------------------------------
class KanalBaglami(nn.Module):
    """Kanal belirteçleri (B, C, d) -> kanal konum gömmesi + Transformer + dikkat havuzlama."""

    def __init__(self, d: int, n_kanal: int = len(KANALLAR), p: float = 0.3):
        super().__init__()
        self.konum = nn.Parameter(torch.zeros(1, n_kanal, d))
        self.transformer = nn.TransformerEncoderLayer(d_model=d, nhead=4, dim_feedforward=2 * d, dropout=0.1,
                                                      batch_first=True, norm_first=True)
        self.skor = nn.Sequential(nn.Linear(d, d // 2), nn.Tanh(), nn.Linear(d // 2, 1))
        self.bas = nn.Sequential(nn.LayerNorm(d), nn.Dropout(p), nn.Linear(d, 32), nn.GELU(), nn.Dropout(p),
                                 nn.Linear(32, 1))

    def forward(self, h):
        h = self.transformer(h + self.konum)
        a = torch.softmax(self.skor(h).squeeze(-1), dim=1)           # (B, C) kanal dikkat ağırlıkları
        g = (a.unsqueeze(-1) * h).sum(1)
        return self.bas(g).squeeze(-1), a


class Spektro2DCNN(nn.Module):
    """Girdi: (B, 18, 40, 13) spektrogram görüntüsü."""

    def __init__(self, d: int = 64):
        super().__init__()
        self.kodlayici = nn.Sequential(
            nn.Conv2d(1, 16, 3, padding=1), nn.BatchNorm2d(16), nn.ReLU(),
            nn.Conv2d(16, 32, 3, padding=1), nn.BatchNorm2d(32), nn.ReLU(), nn.MaxPool2d((2, 1)),   # 20 x 13
            nn.Conv2d(32, 48, 3, padding=1), nn.BatchNorm2d(48), nn.ReLU(), nn.MaxPool2d(2),        # 10 x 6
            nn.Conv2d(48, d, 3, padding=1), nn.BatchNorm2d(d), nn.ReLU(),                           # Grad-CAM katmanı
        )
        self.baglam = KanalBaglami(d)

    def forward(self, x, ayrintili: bool = False):
        B, C, Fq, T = x.shape
        z = self.kodlayici(x.reshape(B * C, 1, Fq, T))
        h = z.mean(dim=(2, 3)).reshape(B, C, -1)
        logit, a = self.baglam(h)
        return (logit, a, z) if ayrintili else logit


class Ham1DCNN(nn.Module):
    """Girdi: (B, 18, 512) ham EEG (128 Hz, 4 sn)."""

    def __init__(self, d: int = 64):
        super().__init__()
        self.kodlayici = nn.Sequential(
            nn.Conv1d(1, 16, 7, padding=3), nn.BatchNorm1d(16), nn.ReLU(), nn.MaxPool1d(4),        # 128
            nn.Conv1d(16, 32, 5, padding=2), nn.BatchNorm1d(32), nn.ReLU(), nn.MaxPool1d(4),       # 32
            nn.Conv1d(32, 48, 5, padding=2), nn.BatchNorm1d(48), nn.ReLU(), nn.MaxPool1d(2),       # 16
            nn.Conv1d(48, d, 3, padding=1), nn.BatchNorm1d(d), nn.ReLU(),                          # Grad-CAM katmanı
        )
        self.baglam = KanalBaglami(d)

    def forward(self, x, ayrintili: bool = False):
        B, C, T = x.shape
        z = self.kodlayici(x.reshape(B * C, 1, T))
        h = z.mean(dim=2).reshape(B, C, -1)
        logit, a = self.baglam(h)
        return (logit, a, z) if ayrintili else logit


def model_olustur(tur: str) -> nn.Module:
    return {"spektro2d": Spektro2DCNN, "ham1d": Ham1DCNN}[tur]()


def parametre_sayisi(m: nn.Module) -> int:
    return sum(p.numel() for p in m.parameters() if p.requires_grad)


# ---------------------------------------------------------------------------
# Veri artırma (yalnızca eğitimde, GPU üzerinde)
# ---------------------------------------------------------------------------
def artir(x: torch.Tensor, tur: str) -> torch.Tensor:
    B = x.shape[0]
    C = x.shape[1]
    # kanal düşürme: her kanal %10 olasılıkla sıfırlanır (elektrot temas kaybı benzetimi)
    x = x * (torch.rand(B, C, *([1] * (x.dim() - 2)), device=x.device) > 0.1)
    if tur == "spektro2d":
        Fq, T = x.shape[2], x.shape[3]
        x = torch.roll(x, shifts=int(torch.randint(-2, 3, (1,))), dims=3)            # zaman kaydırma
        # SpecAugment: frekans ve zaman maskeleme (görüntü üzerinde dikdörtgen maskeler)
        f0 = torch.randint(0, Fq - 6, (B, 1, 1, 1), device=x.device)
        fw = torch.randint(0, 7, (B, 1, 1, 1), device=x.device)
        fr = torch.arange(Fq, device=x.device).view(1, 1, Fq, 1)
        x = x.masked_fill((fr >= f0) & (fr < f0 + fw), 0.0)
        t0 = torch.randint(0, T - 3, (B, 1, 1, 1), device=x.device)
        tw = torch.randint(0, 4, (B, 1, 1, 1), device=x.device)
        tr = torch.arange(T, device=x.device).view(1, 1, 1, T)
        x = x.masked_fill((tr >= t0) & (tr < t0 + tw), 0.0)
        x = x + 0.1 * torch.randn_like(x)
    else:
        x = torch.roll(x, shifts=int(torch.randint(-64, 65, (1,))), dims=2)          # zaman kaydırma
        x = x * (0.8 + 0.4 * torch.rand(B, 1, 1, device=x.device))                  # genlik ölçekleme
        x = x + 0.05 * torch.randn_like(x)
    return x


# ---------------------------------------------------------------------------
# Eğitim
# ---------------------------------------------------------------------------
@dataclass
class Ayarlar:
    tur: str = "spektro2d"
    epok: int = 15
    lr: float = 2e-3
    batch: int = 256
    oran: int = 5                 # her eğitim turunda: tüm iktal + oran x iktal kadar rastgele nöbet-dışı
    artirma: bool = True
    tohum: int = 0
    agirlik_azalma: float = 1e-3


@dataclass
class Sonuc:
    model: nn.Module
    gecmis: list = field(default_factory=list)
    en_iyi_epok: int = 0
    val_skor: np.ndarray | None = None
    test_skor: np.ndarray | None = None
    sure_sn: float = 0.0


@torch.no_grad()
def skorla(model: nn.Module, X: torch.Tensor, idx: np.ndarray, cihaz, batch: int = 1024) -> np.ndarray:
    model.eval()
    out = []
    for i in range(0, len(idx), batch):
        xb = X[idx[i:i + batch]].to(cihaz, non_blocking=True).float()
        with torch.autocast(device_type=cihaz.type, dtype=torch.float16, enabled=cihaz.type == "cuda"):
            out.append(torch.sigmoid(model(xb)).float().cpu().numpy())
    return np.concatenate(out) if out else np.zeros(0)


def _auc(y, s):
    return float(roc_auc_score(y, s)) if 0 < y.sum() < len(y) else float("nan")


def egit(veri: Veri, ayar: Ayarlar, egitim_hastalari, dogrulama_hastalari, test_hastalari=(),
         geri_bildirim=None, durdur=lambda: False) -> Sonuc:
    """Modeli eğitir; doğrulama AUC'si en yüksek epoktaki ağırlıklar saklanır (erken durdurma).

    geri_bildirim(olay: dict) her ~20 adımda ('adim') ve her epok sonunda ('epok') çağrılır.
    Test hastası(ları) model seçiminde KULLANILMAZ; yalnızca izleme amaçlı skorlanır.
    """
    cihaz = veri.cihaz
    torch.manual_seed(ayar.tohum)
    np.random.seed(ayar.tohum)
    rng = np.random.default_rng(ayar.tohum)
    X = veri.X(ayar.tur)
    y = veri.y
    tr = np.where(veri.maske(egitim_hastalari))[0]
    va = np.where(veri.maske(dogrulama_hastalari))[0]
    te = np.where(veri.maske(test_hastalari))[0] if len(test_hastalari) else np.zeros(0, int)
    poz, neg = tr[y[tr] == 1], tr[y[tr] == 0]

    model = model_olustur(ayar.tur).to(cihaz)
    opt = torch.optim.AdamW(model.parameters(), lr=ayar.lr, weight_decay=ayar.agirlik_azalma)
    adim_sayisi = math.ceil(len(poz) * (1 + ayar.oran) / ayar.batch)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=ayar.lr, total_steps=ayar.epok * adim_sayisi,
                                                pct_start=0.2)
    scaler = torch.amp.GradScaler(cihaz.type, enabled=cihaz.type == "cuda")
    kayip_fn = nn.BCEWithLogitsLoss()
    en_iyi, en_iyi_durum, gecmis = -1.0, None, []
    t0 = time.time()
    sonuc = Sonuc(model=model)
    for ep in range(1, ayar.epok + 1):
        model.train()
        secim = np.concatenate([poz, rng.choice(neg, size=min(len(neg), ayar.oran * len(poz)), replace=False)])
        rng.shuffle(secim)
        toplam, n = 0.0, 0
        for b in range(adim_sayisi):
            if durdur():
                break
            ib = secim[b * ayar.batch:(b + 1) * ayar.batch]
            if len(ib) == 0:
                break
            xb = X[ib].to(cihaz, non_blocking=True).float()
            yb = torch.as_tensor(y[ib], dtype=torch.float32, device=cihaz)
            if ayar.artirma:
                xb = artir(xb, ayar.tur)
            with torch.autocast(device_type=cihaz.type, dtype=torch.float16, enabled=cihaz.type == "cuda"):
                kayip = kayip_fn(model(xb), yb)
            opt.zero_grad(set_to_none=True)
            scaler.scale(kayip).backward()
            scaler.unscale_(opt)
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt)
            scaler.update()
            sched.step()
            toplam += float(kayip) * len(ib)
            n += len(ib)
            if geri_bildirim and b % 2 == 0:
                geri_bildirim({"tur": "adim", "epok": ep, "adim": b + 1, "adim_sayisi": adim_sayisi,
                               "kayip": float(kayip), "lr": sched.get_last_lr()[0]})
        if durdur():
            break
        vs = skorla(model, X, va, cihaz)
        eps = 1e-6
        val_kayip = float(-np.mean(y[va] * np.log(vs + eps) + (1 - y[va]) * np.log(1 - vs + eps)))
        val_auc = _auc(y[va], vs)
        ts = skorla(model, X, te, cihaz) if len(te) else None
        kayit = {"epok": ep, "egitim_kayip": toplam / max(n, 1), "val_kayip": val_kayip, "val_auc": val_auc,
                 "test_auc": _auc(y[te], ts) if ts is not None else None, "sure_sn": time.time() - t0,
                 "lr": sched.get_last_lr()[0]}
        gecmis.append(kayit)
        if val_auc > en_iyi:
            en_iyi = val_auc
            en_iyi_durum = {k: v.detach().clone() for k, v in model.state_dict().items()}
            sonuc.en_iyi_epok, sonuc.val_skor, sonuc.test_skor = ep, vs, ts
        if geri_bildirim:
            geri_bildirim({"tur": "epok", **kayit, "en_iyi_epok": sonuc.en_iyi_epok,
                           "val_skor": vs, "test_skor": ts})
    if en_iyi_durum is not None:
        model.load_state_dict(en_iyi_durum)
    sonuc.gecmis, sonuc.sure_sn = gecmis, time.time() - t0
    return sonuc


# ---------------------------------------------------------------------------
# Açıklanabilirlik: Grad-CAM (son evrişim katmanı) + kanal dikkat ağırlıkları
# ---------------------------------------------------------------------------
def gradcam(model: nn.Module, x: torch.Tensor):
    """x: (B, C, ...) -> (olasılık (B,), kanal dikkati (B, C), CAM (B, C, *girdi_boyutu) [0,1])."""
    model.eval()
    x = x.float().requires_grad_(False)
    logit, a, z = model(x, ayrintili=True)
    z.retain_grad()
    logit.sum().backward()
    w = z.grad.mean(dim=tuple(range(2, z.dim())), keepdim=True)
    cam = F.relu((w * z).sum(1, keepdim=True))                    # (B*C, 1, ...)
    hedef = x.shape[2:]
    mod = "bilinear" if len(hedef) == 2 else "linear"
    cam = F.interpolate(cam, size=hedef, mode=mod, align_corners=False).squeeze(1)
    B, C = x.shape[:2]
    cam = cam.reshape(B, C, *hedef)
    mx = cam.flatten(1).max(1)[0].clamp_min(1e-8).view(B, *([1] * (cam.dim() - 1)))
    return torch.sigmoid(logit).detach(), a.detach(), (cam / mx).detach()
