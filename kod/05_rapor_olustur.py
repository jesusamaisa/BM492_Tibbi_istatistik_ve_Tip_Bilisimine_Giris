"""5. adım: Proje raporunu (Word .docx) analiz çıktılarından otomatik üretir.

Tüm sayılar sonuclar/ klasöründeki tablolardan okunur; analiz yeniden çalıştırılırsa rapor da güncellenir.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

sys.path.insert(0, str(Path(__file__).parent))
from ortak import OZNITELIK_ADLARI, PROJE, SEKIL, SONUC, UYELER  # noqa: E402
from rapor_yardimci import (MAVI, Kaynaklar, Sayac, akademik_tablo, baslik, belge_olustur,  # noqa: E402
                            denklem, ga, madde, p, paragraf, s, sayfa_no_altbilgi, sayfa_sonu, sekil,
                            tablo_basligi, tam, toc, yz)

# ===========================================================================
# Veriler
# ===========================================================================
OZ = json.loads((SONUC / "istatistik_ozet.json").read_text(encoding="utf-8"))
VO = json.loads((SONUC / "veri_ozeti.json").read_text(encoding="utf-8"))
SO = json.loads((SONUC / "siniflandirma_ozet.json").read_text(encoding="utf-8"))
oku = lambda ad: pd.read_csv(SONUC / f"{ad}.csv")  # noqa: E731
T1, T3, T4, T5, T6, T7 = (oku(x) for x in ["T1_hasta_ozellikleri", "T3_tanimlayici", "T4_normallik", "T5_iki_grup",
                                            "T6_nobet_duzeyi_eslesmis", "T7_kruskal_wallis"])
T8, T8b, T10, T11, T11b = (oku(x) for x in ["T8_dunn_posthoc", "T8b_tukey_logLL", "T10_roc_oznitelikler",
                                            "T11_delong_karsilastirma", "T11b_hasta_bazinda_auc"])
T12, T13, T14, T15, T16, T17 = (oku(x) for x in ["T12_tani_testi", "T13_lojistik_regresyon", "T14_model_karsilastirma",
                                                 "T15_model_istatistiksel_karsilastirma",
                                                 "T16_en_iyi_model_hasta_bazinda", "T17_olay_odunlesim"])
T9b = oku("T9b_etiket_korelasyon")
T2 = oku("T2_hasta_faz_kontenjans")
nb = oku("nobetler")


def tup(x):
    """CSV'de '(a, b)' biçiminde saklanan güven aralığını çözer."""
    return tuple(float(v) for v in str(x).strip("()").split(","))


def satir(df, **kosul):
    m = np.ones(len(df), bool)
    for k, v in kosul.items():
        m &= (df[k] == v).to_numpy()
    return df[m].iloc[0]


AD = OZNITELIK_ADLARI
N_EP, N_IK = OZ["n_epok"], OZ["n_iktal"]
NS = OZ["nobet_suresi"]
TA = OZ["tani_ana"]
ty, t99 = TA["youden"], TA["ozgulluk99"]
tll = OZ["tani_LL"]["youden"]
LR = OZ["lojistik"]
AN = OZ["anova_logLL"]
FR = OZ["friedman_LL"]
ROC_G = satir(T10, kod="log_guc")
ROC_LL = satir(T10, kod="ll")
DL1 = T11.iloc[0]
w_ll, w_g, w_k = satir(T6, kod="ll"), satir(T6, kod="log_guc"), satir(T6, kod="basiklik")
T14["anahtar"] = T14["model"] + " | " + T14["oznitelik_olcekleme"]
EN = satir(T14, anahtar=SO["en_iyi_model"])
LRN = satir(T14, model="Lojistik regresyon", oznitelik_olcekleme="Hasta-içi normalize")
mc_lr = satir(T15, model_2="Lojistik regresyon | Hasta-içi normalize")
mc_ham = satir(T15, model_2="Tek eşik (log güç) | Ham")
pareto = T17[T17.olay_duyarliligi >= 0.999].sort_values("yanlis_alarm_24s").iloc[0]
p80 = T17[T17.olay_duyarliligi >= 0.79].sort_values("yanlis_alarm_24s").iloc[0]
prev = OZ["prevalans_senaryolari"]
k_gercek = f"{OZ['nobet_yuku_tum']:.4f}"
k_orn = f"{OZ['orneklem_prevalansi']:.4f}"
g_auc = T11b[T11b.oznitelik == AD["log_guc"]].sort_values("auc")
ll_auc = T11b[T11b.oznitelik == AD["ll"]].sort_values("auc")
g_kotu = g_auc[g_auc.auc < 0.7]
ll_kotu = ll_auc[ll_auc.auc < 0.7]
anlamli_iki = int((T5.p_MWU_holm < 0.05).sum())
buyuk_etki = T5[T5.cliffs_delta.abs() >= 0.474]
OB = OZ["orneklem_buyuklugu"]
toplam_saat = VO["kayit_suresi_saat"]
N_HASTA = len(T1)
N_KIZ, N_ERKEK = int((T1.cinsiyet == "F").sum()), int((T1.cinsiyet == "M").sum())
YAS = f"{s(T1.yas.min(), 1).replace(',0', '')}–{s(T1.yas.max(), 0)}"
UZUN = T1.sort_values("sure_medyan", ascending=False).iloc[0]
EN_UZUN_NOBET = T1.sort_values("sure_max", ascending=False).iloc[0]
VERI_GB = 2.1
# Derin öğrenme çıktıları (11_derin_ogrenme.py)
DZ = json.loads((SONUC / "derin_ozet.json").read_text(encoding="utf-8"))
DV = DZ["veri"]
T19, T20, T21 = oku("T19_tum_modeller_lopo"), oku("T20_hasta_auc_tum_modeller"), oku("T21_hasta_auc_wilcoxon")
DER = T19[T19.aile == "Derin öğrenme"]
D_EN = satir(T19, model=DZ["en_iyi_derin"])
D_REF = satir(T19, model=DZ["referans_model"])
D2, D1, DT = (satir(T19, model=m) for m in ["2D-CNN (spektrogram görüntüsü)", "1D-CNN (ham EEG)", "CNN topluluğu (2D + 1D)"])
FRD = DZ["friedman"]
genis_auc = T20.pivot(index="hasta", columns="model", values="auc")


def tukey_harfleri(tablo, gruplar):
    """Tukey HSD sonucundan kompakt harf gösterimi (aynı harf = anlamlı fark yok)."""
    from itertools import combinations
    fark = {frozenset((r.group1, r.group2)) for r in tablo.itertuples() if r.reject}
    kume = []
    for k in range(len(gruplar), 0, -1):
        for alt in combinations(gruplar, k):
            if all(frozenset(c) not in fark for c in combinations(alt, 2)) and not any(set(alt) <= set(x) for x in kume):
                kume.append(alt)
    harf = {g: "" for g in gruplar}
    for i, alt in enumerate(sorted(kume, key=lambda a: min(gruplar.index(g) for g in a))):
        for g in alt:
            harf[g] += "abcdefgh"[i]
    return harf


TUKEY = tukey_harfleri(T8b, ["interiktal", "preiktal", "iktal", "postiktal"])
FAZ_AD = {"interiktal": "interiktal", "preiktal": "preiktal", "iktal": "iktal", "postiktal": "postiktal"}

# ===========================================================================
# Kaynakça (anahtar -> IEEE biçimli künye)
# ===========================================================================
KAYNAKLAR = {
    "fisher2014": "R. S. Fisher, C. Acevedo, A. Arzimanoglou vd., “ILAE official report: a practical clinical definition of epilepsy,” Epilepsia, c. 55, sy. 4, ss. 475–482, 2014.",
    "who2024": "World Health Organization, “Epilepsy – Fact sheet,” 7 Şubat 2024. [Çevrimiçi]. Erişim: https://www.who.int/news-room/fact-sheets/detail/epilepsy",
    "fiest2017": "K. M. Fiest, K. M. Sauro, S. Wiebe vd., “Prevalence and incidence of epilepsy: a systematic review and meta-analysis of international studies,” Neurology, c. 88, sy. 3, ss. 296–303, 2017.",
    "calisir2006": "N. Çalışır, İ. Bora, E. İrgil, M. Boz, “Prevalence of epilepsy in Bursa city center, an urban area of Turkey,” Epilepsia, c. 47, sy. 10, ss. 1691–1699, 2006.",
    "baumgartner2018": "C. Baumgartner ve J. P. Koren, “Seizure detection using scalp-EEG,” Epilepsia, c. 59, ek S1, ss. 14–22, 2018.",
    "ders": "T. Karagül Yıldız, “BM 492 Tıbbi İstatistik ve Tıp Bilişimine Giriş – Ders notları (Sağlık alanına özel istatistikler, ROC analizi),” Düzce Üniversitesi Bilgisayar Mühendisliği Bölümü, 2025.",
    "gotman1982": "J. Gotman, “Automatic recognition of epileptic seizures in the EEG,” Electroencephalography and Clinical Neurophysiology, c. 54, sy. 5, ss. 530–540, 1982.",
    "esteller2001": "R. Esteller, J. Echauz, T. Tcheng, B. Litt, B. Pless, “Line length: an efficient feature for seizure onset detection,” Proc. 23rd Annu. Int. Conf. IEEE Engineering in Medicine and Biology Society, c. 2, ss. 1707–1710, 2001.",
    "hjorth1970": "B. Hjorth, “EEG analysis based on time domain properties,” Electroencephalography and Clinical Neurophysiology, c. 29, sy. 3, ss. 306–310, 1970.",
    "tzallas2009": "A. T. Tzallas, M. G. Tsipouras, D. I. Fotiadis, “Epileptic seizure detection in EEGs using time–frequency analysis,” IEEE Trans. Information Technology in Biomedicine, c. 13, sy. 5, ss. 703–710, 2009.",
    "shoeb2010": "A. H. Shoeb ve J. V. Guttag, “Application of machine learning to epileptic seizure detection,” Proc. 27th Int. Conf. Machine Learning (ICML), ss. 975–982, 2010.",
    "shoeb2009": "A. H. Shoeb, “Application of machine learning to epileptic seizure onset detection and treatment,” Doktora tezi, Massachusetts Institute of Technology, 2009.",
    "acharya2018": "U. R. Acharya, S. L. Oh, Y. Hagiwara, J. H. Tan, H. Adeli, “Deep convolutional neural network for the automated detection and diagnosis of seizure using EEG signals,” Computers in Biology and Medicine, c. 100, ss. 270–278, 2018.",
    "shoeibi2021": "A. Shoeibi, M. Khodatars, N. Ghassemi vd., “Epileptic seizures detection using deep learning techniques: a review,” Int. J. Environmental Research and Public Health, c. 18, sy. 11, 5780, 2021.",
    "abbasi2019": "B. Abbasi ve D. M. Goldenholz, “Machine learning applications in epilepsy,” Epilepsia, c. 60, sy. 10, ss. 2037–2047, 2019.",
    "andrzejak2001": "R. G. Andrzejak, K. Lehnertz, F. Mormann, C. Rieke, P. David, C. E. Elger, “Indications of nonlinear deterministic and finite-dimensional structures in time series of brain electrical activity: dependence on recording region and brain state,” Physical Review E, c. 64, 061907, 2001.",
    "goldberger2000": "A. L. Goldberger, L. A. N. Amaral, L. Glass vd., “PhysioBank, PhysioToolkit, and PhysioNet: components of a new research resource for complex physiologic signals,” Circulation, c. 101, sy. 23, ss. e215–e220, 2000.",
    "shah2018": "V. Shah, E. von Weltin, S. Lopez vd., “The Temple University Hospital Seizure Detection Corpus,” Frontiers in Neuroinformatics, c. 12, 83, 2018.",
    "beniczky2018": "S. Beniczky ve P. Ryvlin, “Standards for testing and clinical validation of seizure detection devices,” Epilepsia, c. 59, ek S1, ss. 9–13, 2018.",
    "beniczky2021": "S. Beniczky, S. Wiebe, J. Jeppesen vd., “Automated seizure detection using wearable devices: a clinical practice guideline of the International League Against Epilepsy and the International Federation of Clinical Neurophysiology,” Epilepsia, c. 62, sy. 3, ss. 632–646, 2021.",
    "dan2024": "J. Dan, U. Pale, A. Amirshahi vd., “SzCORE: Seizure Community Open-Source Research Evaluation framework for the validation of electroencephalography-based automated seizure detection algorithms,” Epilepsia, 2024, doi: 10.1111/epi.18113.",
    "ali2024": "E. Ali, M. Angelova, C. Karmakar, “Epileptic seizure detection using CHB-MIT dataset: the overlooked perspectives,” Royal Society Open Science, c. 11, 230601, 2024.",
    "moutonnet2024": "N. Moutonnet, S. White, B. P. Campbell vd., “Clinical translation of machine learning algorithms for seizure detection in scalp electroencephalography: systematic review,” arXiv ön baskı, arXiv:2404.15332, 2024.",
    "bossuyt2015": "P. M. Bossuyt, J. B. Reitsma, D. E. Bruns vd., “STARD 2015: an updated list of essential items for reporting diagnostic accuracy studies,” BMJ, c. 351, h5527, 2015.",
    "welch1967": "P. D. Welch, “The use of fast Fourier transform for the estimation of power spectra,” IEEE Trans. Audio and Electroacoustics, c. 15, sy. 2, ss. 70–73, 1967.",
    "cliff1993": "N. Cliff, “Dominance statistics: ordinal analyses to answer ordinal questions,” Psychological Bulletin, c. 114, sy. 3, ss. 494–509, 1993.",
    "holm1979": "S. Holm, “A simple sequentially rejective multiple test procedure,” Scandinavian Journal of Statistics, c. 6, sy. 2, ss. 65–70, 1979.",
    "dunn1964": "O. J. Dunn, “Multiple comparisons using rank sums,” Technometrics, c. 6, sy. 3, ss. 241–252, 1964.",
    "hanley1982": "J. A. Hanley ve B. J. McNeil, “The meaning and use of the area under a receiver operating characteristic (ROC) curve,” Radiology, c. 143, sy. 1, ss. 29–36, 1982.",
    "delong1988": "E. R. DeLong, D. M. DeLong, D. L. Clarke-Pearson, “Comparing the areas under two or more correlated receiver operating characteristic curves: a nonparametric approach,” Biometrics, c. 44, sy. 3, ss. 837–845, 1988.",
    "sun2014": "X. Sun ve W. Xu, “Fast implementation of DeLong's algorithm for comparing the areas under correlated receiver operating characteristic curves,” IEEE Signal Processing Letters, c. 21, sy. 11, ss. 1389–1393, 2014.",
    "youden1950": "W. J. Youden, “Index for rating diagnostic tests,” Cancer, c. 3, sy. 1, ss. 32–35, 1950.",
    "buderer1996": "N. M. F. Buderer, “Statistical methodology: I. Incorporating the prevalence of disease into the sample size calculation for sensitivity and specificity,” Academic Emergency Medicine, c. 3, sy. 9, ss. 895–900, 1996.",
    "hosmer2013": "D. W. Hosmer, S. Lemeshow, R. X. Sturdivant, Applied Logistic Regression, 3. baskı. Hoboken, NJ: Wiley, 2013.",
    "gramfort2013": "A. Gramfort, M. Luessi, E. Larson vd., “MEG and EEG data analysis with MNE-Python,” Frontiers in Neuroscience, c. 7, 267, 2013.",
    "virtanen2020": "P. Virtanen, R. Gommers, T. E. Oliphant vd., “SciPy 1.0: fundamental algorithms for scientific computing in Python,” Nature Methods, c. 17, ss. 261–272, 2020.",
    "seabold2010": "S. Seabold ve J. Perktold, “Statsmodels: econometric and statistical modeling with Python,” Proc. 9th Python in Science Conf., ss. 92–96, 2010.",
    "pedregosa2011": "F. Pedregosa, G. Varoquaux, A. Gramfort vd., “Scikit-learn: machine learning in Python,” Journal of Machine Learning Research, c. 12, ss. 2825–2830, 2011.",
    "truong2018": "N. D. Truong, A. D. Nguyen, L. Kuhlmann, M. R. Bonyadi, J. Yang, S. Ippolito, O. Kavehei, “Convolutional neural networks for seizure prediction using intracranial and scalp electroencephalogram,” Neural Networks, c. 105, ss. 104–111, 2018.",
    "roy2019": "Y. Roy, H. Banville, I. Albuquerque, A. Gramfort, T. H. Falk, J. Faubert, “Deep learning-based electroencephalography analysis: a systematic review,” Journal of Neural Engineering, c. 16, sy. 5, 051001, 2019.",
    "lawhern2018": "V. J. Lawhern, A. J. Solon, N. R. Waytowich, S. M. Gordon, C. P. Hung, B. J. Lance, “EEGNet: a compact convolutional neural network for EEG-based brain–computer interfaces,” Journal of Neural Engineering, c. 15, sy. 5, 056013, 2018.",
    "selvaraju2017": "R. R. Selvaraju, M. Cogswell, A. Das, R. Vedantam, D. Parikh, D. Batra, “Grad-CAM: visual explanations from deep networks via gradient-based localization,” Proc. IEEE Int. Conf. Computer Vision (ICCV), ss. 618–626, 2017.",
    "vaswani2017": "A. Vaswani, N. Shazeer, N. Parmar vd., “Attention is all you need,” Advances in Neural Information Processing Systems 30 (NIPS), ss. 5998–6008, 2017.",
    "park2019": "D. S. Park, W. Chan, Y. Zhang, C.-C. Chiu, B. Zoph, E. D. Cubuk, Q. V. Le, “SpecAugment: a simple data augmentation method for automatic speech recognition,” Proc. Interspeech, ss. 2613–2617, 2019.",
    "allen1977": "J. B. Allen, “Short term spectral analysis, synthesis, and modification by discrete Fourier transform,” IEEE Trans. Acoustics, Speech, and Signal Processing, c. 25, sy. 3, ss. 235–238, 1977.",
    "ioffe2015": "S. Ioffe ve C. Szegedy, “Batch normalization: accelerating deep network training by reducing internal covariate shift,” Proc. 32nd Int. Conf. Machine Learning (ICML), ss. 448–456, 2015.",
    "loshchilov2019": "I. Loshchilov ve F. Hutter, “Decoupled weight decay regularization,” Int. Conf. Learning Representations (ICLR), 2019.",
    "smith2019": "L. N. Smith ve N. Topin, “Super-convergence: very fast training of neural networks using large learning rates,” Proc. SPIE 11006, Artificial Intelligence and Machine Learning for Multi-Domain Operations Applications, 1100612, 2019.",
    "paszke2019": "A. Paszke, S. Gross, F. Massa vd., “PyTorch: an imperative style, high-performance deep learning library,” Advances in Neural Information Processing Systems 32 (NeurIPS), ss. 8024–8035, 2019.",
    "bradski2000": "G. Bradski, “The OpenCV library,” Dr. Dobb's Journal of Software Tools, c. 25, sy. 11, ss. 120–125, 2000.",
    "friedman1937": "M. Friedman, “The use of ranks to avoid the assumption of normality implicit in the analysis of variance,” Journal of the American Statistical Association, c. 32, sy. 200, ss. 675–701, 1937.",
    "demsar2006": "J. Demšar, “Statistical comparisons of classifiers over multiple data sets,” Journal of Machine Learning Research, c. 7, ss. 1–30, 2006.",
    "mcnemar1947": "Q. McNemar, “Note on the sampling error of the difference between correlated proportions or percentages,” Psychometrika, c. 12, sy. 2, ss. 153–157, 1947.",
    "kemp1992": "B. Kemp, A. Värri, A. C. Rosa, K. D. Nielsen, J. Gade, “A simple format for exchange of digitized polygraphic recordings,” Electroencephalography and Clinical Neurophysiology, c. 82, sy. 5, ss. 391–393, 1992.",
    "sutton2020": "R. T. Sutton, D. Pincock, D. C. Baumgart, D. C. Sadowski, R. N. Fedorak, K. I. Kroeker, “An overview of clinical decision support systems: benefits, risks, and strategies for success,” npj Digital Medicine, c. 3, 17, 2020.",
}
K = Kaynaklar(KAYNAKLAR)
S = Sayac()
doc = belge_olustur()
TABLO_SIRA = ["t_hip", "t_lit", "t_faz", "t_ozn", "t_2x2", "t_derin_ayar", "t_gerekce", "t_hasta", "t_tanim", "t_mwu", "t_wil",
              "t_anova", "t_roc", "t_tani", "t_prev", "t_lr", "t_model", "t_hasta_sonuc", "t_derin", "t_derin_wil",
              "t_ekA", "t_ekB", "t_ekC", "t_ekD"]
SEKIL_SIRA = ["s_akis", "s_goruntu", "s_mimari", "s_sure", "s_eeg", "s_qq", "s_esl", "s_faz", "s_kor", "s_auc", "s_roc",
              "s_hist", "s_prev", "s_or", "s_model", "s_kar", "s_zaman", "s_odun", "s_derin_egitim", "s_derin_roc",
              "s_hasta_auc", "s_gradcam", "s_kanal", "s_web"]


def R(anahtar):
    """Tablo/şekil numarası (önceden belirlenen sıraya göre; sonda doğrulanır)."""
    if anahtar in TABLO_SIRA:
        return f"Tablo {TABLO_SIRA.index(anahtar) + 1}"
    return f"Şekil {SEKIL_SIRA.index(anahtar) + 1}"

J = WD_ALIGN_PARAGRAPH


def P(metin, **kw):
    return paragraf(doc, metin, kaynak=K, **kw)


def M(metin, **kw):
    return madde(doc, metin, kaynak=K, **kw)


def H(metin, seviye=1, yeni=False):
    return baslik(doc, metin, seviye, sayfa_basi=yeni)


def SEK(dosya, aciklama, anahtar=None, gen=15.5):
    return sekil(doc, SEKIL / dosya, aciklama, S, anahtar=anahtar, genislik_cm=gen, kaynak=K)


def TB(aciklama, anahtar=None):
    return tablo_basligi(doc, aciklama, S, anahtar=anahtar, kaynak=K)


def TAB(bas, sat, gen, **kw):
    return akademik_tablo(doc, bas, sat, gen, kaynak=K, **kw)


# ===========================================================================
# KAPAK
# ===========================================================================
for metin, boy, kalin, once in [
    ("T.C.", 13, True, 0), ("DÜZCE ÜNİVERSİTESİ", 14, True, 0), ("MÜHENDİSLİK FAKÜLTESİ", 13, True, 0),
    ("BİLGİSAYAR MÜHENDİSLİĞİ BÖLÜMÜ", 13, True, 0),
]:
    paragraf(doc, metin, hiza=J.CENTER, kalin=kalin, boyut=boy, sonra=2, satir_tek=True)
paragraf(doc, "BM 492 – TIBBİ İSTATİSTİK VE TIP BİLİŞİMİNE GİRİŞ", hiza=J.CENTER, boyut=12, once=36, sonra=4, satir_tek=True)
paragraf(doc, "DÖNEM PROJESİ RAPORU", hiza=J.CENTER, boyut=12, kalin=True, sonra=60, satir_tek=True)
paragraf(doc, "EEG SİNYALLERİNDEN EPİLEPTİK NÖBET TESPİTİ:", hiza=J.CENTER, boyut=18, kalin=True, sonra=4,
         satir_tek=True, renk=MAVI)
paragraf(doc, "Tanı Testi Ölçütleri, ROC Analizi ve Alternatif Yöntemlerin İstatistiksel Karşılaştırması",
         hiza=J.CENTER, boyut=14, sonra=80, satir_tek=True, renk=MAVI)
paragraf(doc, "Hazırlayanlar", hiza=J.CENTER, kalin=True, sonra=4, satir_tek=True)
for i, (ad, no) in enumerate(UYELER):
    paragraf(doc, f"{ad} – {no}", hiza=J.CENTER, sonra=36 if i == len(UYELER) - 1 else 2, satir_tek=True)
paragraf(doc, "Ders Sorumlusu", hiza=J.CENTER, kalin=True, sonra=4, satir_tek=True)
paragraf(doc, "Dr. Öğr. Üyesi Tuba KARAGÜL YILDIZ", hiza=J.CENTER, sonra=76, satir_tek=True)
paragraf(doc, "Düzce – Kasım 2026", hiza=J.CENTER, kalin=True, satir_tek=True)
sayfa_no_altbilgi(doc.sections[0], ilk_sayfa_farkli=True)
sayfa_sonu(doc)

# ===========================================================================
# ÖZET / ABSTRACT
# ===========================================================================
H("ÖZET")
P(f"**Amaç:** Epilepsi, dünya genelinde yaklaşık 50 milyon kişiyi etkileyen ve tanısında elektroensefalografinin (EEG) "
  f"altın standart olduğu kronik bir nörolojik hastalıktır. Uzun süreli EEG kayıtlarının uzmanlarca gözle incelenmesi zaman alıcı "
  f"olduğundan, nöbetleri otomatik olarak işaretleyen karar destek araçlarına ihtiyaç vardır. Bu çalışmada, nicel EEG "
  f"özniteliklerinin bir **tanı testi** olarak nöbet (iktal dönem) tespitindeki başarısı tıbbi istatistik yöntemleriyle değerlendirilmiştir. "
  f"**Yöntem:** Açık erişimli CHB-MIT kafa derisi EEG veri tabanından 4 pediatrik hastaya ait, toplam {s(toplam_saat, 1)} saatlik 24 kayıt ve "
  f"uzmanlarca işaretlenmiş {NS['n']} nöbet kullanılmıştır. Sinyaller 4 saniyelik {tam(N_EP)} epoka bölünmüş ve her epoktan 12 öznitelik "
  f"çıkarılmıştır. Tanımlayıcı istatistikler, normallik testleri, Mann-Whitney U, Wilcoxon işaretli sıralar, Kruskal-Wallis/Dunn, "
  f"tek yönlü ANOVA/Tukey, Friedman, korelasyon, ROC analizi (DeLong), duyarlılık/özgüllük/kestirim değerleri, benzerlik oranları ve "
  f"çok değişkenli lojistik regresyon uygulanmıştır. Alternatif yöntemler (tek eşik, lojistik regresyon, rastgele orman, SVM, yapay sinir ağı) "
  f"hasta-dışarıda-bırak doğrulamasıyla karşılaştırılmıştır. "
  f"**Bulgular:** En ayırt edici öznitelik EEG gücü olmuştur (AUC = {s(ROC_G.AUC, 3)}; %95 GA {ga(ROC_G.GA_alt, ROC_G.GA_ust, 3)}). "
  f"Youden kesim noktasında duyarlılık {yz(ty['duyarlilik'])}, özgüllük {yz(ty['ozgulluk'])}, pozitif benzerlik oranı {s(ty['pbo'], 1)} bulunmuştur. "
  f"Güç ve çizgi uzunluğu nöbetlerin tamamında ({w_g.artan_nobet}/{w_g.n}) nöbet öncesine göre artmıştır (Wilcoxon {p(w_g.p_wilcoxon)}). "
  f"Görülmemiş hastalarda en basit yöntem (hasta-içi normalize güç eşiği) karmaşık modellerden daha iyi genellenmiş; nöbetlerin "
  f"{yz(EN.olay_duyarliligi, 0)}'ünü medyan {s(EN.medyan_gecikme_sn, 1)} sn gecikmeyle yakalamıştır. Ancak gerçek nöbet yükü "
  f"({yz(OZ['nobet_yuku_tum'], 2)}) dikkate alındığında pozitif kestirim değeri {yz(prev['youden'][k_gercek]['pkd'])}'a düşmektedir. "
  f"**Sonuç:** Nicel EEG gücü, yüksek duyarlılıklı bir tarama testi olarak kullanılabilir; ancak düşük prevalans nedeniyle klinik "
  f"kullanım için yanlış alarmları azaltan olay düzeyi karar kuralları ve hastaya özgü kalibrasyon gereklidir.")
P("**Anahtar Kelimeler:** Epilepsi, EEG, nöbet tespiti, ROC analizi, duyarlılık ve özgüllük, prevalans, lojistik regresyon, CHB-MIT")

H("ABSTRACT")


def en(x, d=1):
    return f"{x:,.{d}f}"


def enp(x, d=1):
    return f"{100 * x:.{d}f}%"


P(f"**Objective:** Epilepsy affects about 50 million people worldwide, and electroencephalography (EEG) is the reference method for "
  f"documenting seizures. Because visual review of long-term EEG is time consuming, automated decision-support tools are needed. "
  f"This project evaluates quantitative EEG features as a **diagnostic test** for ictal activity using medical statistics. "
  f"**Methods:** {en(toplam_saat)} hours of scalp EEG (24 recordings, {NS['n']} expert-annotated seizures) from four pediatric patients of the "
  f"open CHB-MIT database were divided into {N_EP:,} four-second epochs, and 12 features were extracted per epoch. Descriptive statistics, "
  f"normality tests, non-parametric and parametric hypothesis tests, ROC analysis (DeLong), sensitivity, specificity, predictive values, "
  f"likelihood ratios and multivariable logistic regression were applied; alternative detectors were compared using leave-one-patient-out validation. "
  f"**Results:** EEG power was the most discriminative feature (AUC = {ROC_G.AUC:.3f}). At the Youden cut-off, sensitivity was "
  f"{enp(ty['duyarlilik'])} and specificity {enp(ty['ozgulluk'])}. On unseen patients the simplest detector (patient-normalised power threshold) "
  f"generalised better than complex models and detected {enp(EN.olay_duyarliligi, 0)} of seizures (median latency {EN.medyan_gecikme_sn:.1f} s), "
  f"but at the true seizure burden ({enp(OZ['nobet_yuku_tum'], 2)}) the positive predictive value fell to {enp(prev['youden'][k_gercek]['pkd'])}. "
  f"**Conclusion:** EEG power is a sensitive screening test; clinical use requires event-level decision rules and patient-specific calibration "
  f"to control false alarms.")
P("**Keywords:** Epilepsy, EEG, seizure detection, ROC analysis, sensitivity and specificity, prevalence, logistic regression")
sayfa_sonu(doc)

paragraf(doc, "İÇİNDEKİLER", kalin=True, boyut=14, hiza=J.LEFT, sonra=10, satir_tek=True)  # TOC'ye girmesin
toc(doc)
sayfa_sonu(doc)
H("ŞEKİLLER LİSTESİ")
toc(doc, 'TOC \\h \\z \\c "Şekil"', "(Şekiller listesi Word'de alanlar güncellenince oluşur.)")
H("TABLOLAR LİSTESİ")
toc(doc, 'TOC \\h \\z \\c "Tablo"', "(Tablolar listesi Word'de alanlar güncellenince oluşur.)")
sayfa_sonu(doc)

H("KISALTMALAR VE SİMGELER")
kisalt = [
    ("AUC", "ROC eğrisi altında kalan alan (Area Under the Curve)"), ("CHB-MIT", "Children's Hospital Boston – MIT EEG veri tabanı"),
    ("ÇAA (IQR)", "Çeyrekler arası açıklık"), ("DOR", "Tanısal odds oranı (Diagnostic Odds Ratio)"),
    ("EEG", "Elektroensefalografi"), ("GA", "Güven aralığı (%95)"), ("GP / YP / YN / GN", "Gerçek pozitif / yalancı pozitif / yalancı negatif / gerçek negatif"),
    ("KW", "Kruskal-Wallis H testi"), ("LL", "Çizgi uzunluğu (Line Length)"), ("LOPO", "Hasta-dışarıda-bırak doğrulama (Leave-One-Patient-Out)"),
    ("MWU", "Mann-Whitney U testi"), ("NBO / PBO", "Negatif / pozitif benzerlik oranı (LR− / LR+)"),
    ("NKD / PKD", "Negatif / pozitif kestirim değeri (NPV / PPV)"), ("OR", "Odds oranı"),
    ("P(D) / P(Ö)", "Duyarlılık / özgüllük"), ("RO", "Rastgele orman (Random Forest)"), ("ROC", "Alıcı işletim karakteristiği (Receiver Operating Characteristic)"),
    ("SS", "Standart sapma"), ("SVM", "Destek vektör makinesi"), ("VIF", "Varyans şişirme faktörü"), ("YA", "Yanlış alarm"),
    ("YSA (MLP)", "Yapay sinir ağı (çok katmanlı algılayıcı)"),
    ("CNN", "Evrişimli sinir ağı (Convolutional Neural Network)"), ("EDF", "European Data Format – biyosinyal kayıt standardı"),
    ("GPU", "Grafik işlem birimi"), ("Grad-CAM", "Gradyan ağırlıklı sınıf aktivasyon haritası"),
    ("STFT", "Kısa zamanlı Fourier dönüşümü (Short-Time Fourier Transform)"), ("API", "Uygulama programlama arayüzü"),
]
kisalt = sorted(kisalt, key=lambda x: x[0].replace("Ç", "C").replace("Ö", "O").lower())
TAB(["Kısaltma", "Açıklama"], kisalt, [3.5, 12.5], hiza=["L", "L"], boyut=10)

# ===========================================================================
# 1. GİRİŞ
# ===========================================================================
H("1. GİRİŞ", yeni=True)
H("1.1. Problemin Tanımı ve Önemi", 2)
P("Epilepsi; beynin anormal, aşırı ve senkron nöronal aktivitesi sonucu ortaya çıkan, tekrarlayan ve provoke olmayan nöbetlerle "
  "karakterize kronik bir nörolojik hastalıktır. Uluslararası Epilepsi ile Savaş Ligi (ILAE) tanımına göre, 24 saatten uzun aralıkla "
  "en az iki provoke olmayan nöbet geçirilmesi ya da tek nöbet sonrası tekrarlama riskinin yüksek olması epilepsi tanısı için yeterlidir [@fisher2014]. "
  "Dünya Sağlık Örgütü'ne göre dünyada yaklaşık 50 milyon kişi epilepsi ile yaşamaktadır ve uygun tanı ve tedaviyle hastaların "
  "%70'e varan kısmı nöbetsiz yaşayabilmektedir [@who2024].")
P("Sağlık alanına özel istatistikler açısından değerlendirildiğinde, 222 çalışmayı kapsayan bir meta-analizde aktif epilepsinin nokta "
  "**prevalansı** 1000 kişide 6,38 (%95 GA 5,57–7,30), yaşam boyu prevalansı 1000 kişide 7,60 ve **insidans hızı** 100.000 kişi-yılda 61,44 "
  "olarak hesaplanmıştır [@fiest2017]. Türkiye'de Bursa kent merkezinde yapılan toplum tabanlı bir çalışmada aktif epilepsi prevalansı "
  "1000'de 8,5, yaşam boyu prevalans 1000'de 12,2 bulunmuştur [@calisir2006]. Bu değerler, Türkiye nüfusu dikkate alındığında yüz binlerle "
  "ifade edilen bir hasta kitlesine karşılık gelmektedir.")
P("Nöbetlerin belgelenmesinde ve sınıflandırılmasında EEG temel yöntemdir. Ancak epilepsi izleme ünitelerinde kayıtlar günlerce sürmekte; "
  "20 kanallı, 256 Hz örneklenmiş tek bir 24 saatlik kayıt 400 milyondan fazla veri noktası içermektedir. Bu kayıtların uzman nörologlarca "
  "gözle taranması hem zaman alıcı hem de yorumcular arası değişkenliğe açıktır. Bu nedenle nöbetleri otomatik işaretleyen sistemler, "
  "hastane bilgi sistemlerine entegre edilebilecek **klinik karar destek** araçları olarak önem kazanmıştır. Güncel kafa derisi EEG tabanlı "
  "sistemlerin duyarlılığı yaklaşık %75–90 aralığında, yanlış alarm sıklığı ise saatte 0,1–5 arasında bildirilmektedir [@baumgartner2018]; "
  "yani problem henüz çözülmüş değildir.")
P("Bu projede problem, dersin “Sağlık alanına özel istatistikler” ve “ROC analizi” konularıyla doğrudan ilişkili olarak bir **tanı testi "
  "değerlendirme problemi** biçiminde çerçevelenmiştir [@ders]: Uzmanın nöbet işaretlemesi “altın standart (referans test)”, EEG'den hesaplanan "
  "nicel öznitelik ya da model çıktısı ise “değerlendirilen tanı testi” kabul edilmiştir. Böylece duyarlılık, özgüllük, kestirim değerleri, "
  "benzerlik oranları ve ROC eğrisi gibi tıbbi istatistik ölçütleri kullanılarak otomatik tespitin klinik değeri sayısal olarak ortaya konmuştur.")

H("1.2. Projenin Amacı", 2)
P("Projenin genel amacı, kafa derisi EEG kayıtlarından nöbet dönemlerini (iktal dönem) ayırt etmede nicel EEG özniteliklerinin ve bunlara "
  "dayalı modellerin tanısal performansını istatistiksel olarak değerlendirmektir. Özel amaçlar şunlardır:")
for m in ["Nöbet ve nöbet-dışı dönemlerde EEG özniteliklerinin dağılımlarını tanımlayıcı istatistiklerle ortaya koymak,",
          "Özniteliklerin nöbet fazları (interiktal, preiktal, iktal, postiktal) arasında farklılık gösterip göstermediğini uygun hipotez testleriyle sınamak,",
          "Her özniteliği bir tanı testi olarak ele alıp ROC analizi ile ayırt edicilik gücünü ve optimal kesim noktasını belirlemek,",
          "Prevalansın pozitif/negatif kestirim değerlerine etkisini Bayes teoremi ile inceleyerek klinik kullanılabilirliği tartışmak,",
          "Tek eşik, lojistik regresyon ve makine öğrenmesi yöntemlerini daha önce görülmemiş hastalar üzerinde karşılaştırmak,",
          "EEG'yi zaman-frekans **görüntüsüne** dönüştüren bir görüntü işleme hattı kurup bu görüntülerle eğitilen **derin öğrenme** "
          "(evrişimli sinir ağı) modellerini klasik yöntemlerle eşleştirilmiş istatistiksel testlerle karşılaştırmak,",
          "Model eğitimini ve karar destek çıktısını canlı izlenebilir kılan **web tabanlı bir panel** (tıp bilişimi uygulaması) geliştirmek."]:
    M(m)

H("1.3. Araştırma Soruları ve Hipotezler", 2)
P("Çalışmada aşağıdaki araştırma sorularına (AS) yanıt aranmış ve ilgili istatistiksel hipotezler α = 0,05 anlamlılık düzeyinde sınanmıştır:")
TB("Araştırma soruları, hipotezler ve kullanılan testler", "t_hip")
TAB(["No", "Araştırma sorusu", "H₀ (sıfır hipotezi)", "Test"],
    [["AS1", "Öznitelikler iktal ve nöbet-dışı epoklarda farklı mıdır?", "İki grubun dağılımları aynıdır", "Mann-Whitney U (Holm)"],
     ["AS2", "Aynı nöbet içinde iktal dönem, nöbet öncesi tabana göre değişir mi?", "Eşleştirilmiş farkların medyanı 0'dır", "Wilcoxon işaretli sıralar, eşleştirilmiş t"],
     ["AS3", "Öznitelikler dört nöbet fazında farklı mıdır?", "Dört fazın dağılımları/ortalamaları eşittir", "Kruskal-Wallis + Dunn; ANOVA + Tukey; Friedman"],
     ["AS4", "Tek bir öznitelik nöbeti tanı testi olarak ayırt edebilir mi?", "AUC = 0,5 (ayırt edicilik yok)", "ROC, DeLong z testi"],
     ["AS5", "Çok değişkenli/karmaşık modeller tek eşikten daha iyi midir?", "İki yöntemin AUC'si / hata oranı eşittir", "DeLong, McNemar"],
     ["AS6", "Spektrogram görüntüsüyle eğitilen derin öğrenme, öznitelik tabanlı yöntemlerden daha iyi genellenir mi?",
      "Hasta bazında AUC dağılımları ve havuzlanmış AUC'ler eşittir", "DeLong, McNemar, Friedman + Wilcoxon (Holm)"]],
    [1.1, 5.4, 5.0, 4.5], hiza=["C", "L", "L", "L"])

H("1.4. Kapsam ve Sınırlar", 2)
P(f"Çalışma, halka açık ve anonimleştirilmiş bir veri tabanı üzerinde yürütülen geriye dönük (retrospektif) bir tanı doğruluğu "
  "çalışmasıdır. Kapsam; pediatrik hastalarda kafa derisi EEG ile **nöbet tespiti** (nöbetin gerçekleştiği anı yakalama) ile sınırlıdır; "
  "nöbet öncesinden **tahmin** (prediction) bu çalışmanın kapsamı dışındadır. Hesaplama ve veri boyutu kısıtları nedeniyle {N_HASTA} hastanın "
  f"nöbet içeren kayıtları kullanılmıştır; bu seçimin sonuçlara etkisi Bölüm 5.6'da tartışılmıştır. Geliştirilen yöntemler ve web paneli "
  f"onaylı bir klinik cihaz değil, istatistiksel bir değerlendirme çerçevesi ve karar destek prototipidir.")
H("1.5. Raporun Düzeni", 2)
P("Bölüm 2'de konuyla ilgili literatür özetlenmiş, Bölüm 3'te veri seti, ön işleme, öznitelikler ve istatistiksel yöntemler gerekçeleriyle "
  "açıklanmıştır. Bölüm 4'te bulgular tablo ve şekillerle sunulmuş, Bölüm 5'te literatürle karşılaştırılarak eleştirel biçimde tartışılmış, "
  "Bölüm 6'da sonuçlar ve gelecek çalışmalar için öneriler verilmiştir. Kod yapısı Ek E'de, canlı eğitim panelinin kullanımı Ek G'de verilmiştir.")

# ===========================================================================
# 2. LİTERATÜR
# ===========================================================================
H("2. LİTERATÜR TARAMASI", yeni=True)
H("2.1. EEG'de Nöbetin Görünümü", 2)
P("İktal EEG örüntüleri genellikle ani başlangıçlı, ritmik ve zaman içinde frekansı ve genliği evrilen aktivite ile karakterizedir. "
  "Nöbet sırasında sinyalin genliği ve “eğriliği” artar, baskın frekans değişir; nöbet bitiminde ise sıklıkla yavaş dalga (delta) "
  "aktivitesinin baskın olduğu bir postiktal dönem gözlenir. Pediatrik hastalarda nöbet tipleri ve yerleşimleri heterojen olduğundan, "
  "aynı öznitelik farklı hastalarda farklı davranabilir; bu durum otomatik tespitin temel güçlüklerinden biridir [@shoeb2009].")
H("2.2. Öznitelik Tabanlı Klasik Yaklaşımlar", 2)
P("Otomatik nöbet tespitinin öncü çalışmalarından Gotman (1982), EEG'yi yarım dalgalara ayırıp genlik, süre ve ritmisite kurallarına "
  "dayalı bir sistem önermiştir [@gotman1982]. Esteller ve arkadaşları (2001), hesaplama maliyeti çok düşük olan **çizgi uzunluğu (line length)** "
  "özniteliğini tanımlamış; 10 hastanın 1.215 saatlik intrakraniyal kaydında ortalama 4,1 sn gecikme ve saatte 0,051 yanlış pozitifle "
  "nöbet başlangıçlarını yakalamıştır [@esteller2001]. Hjorth (1970) parametreleri (aktivite, hareketlilik, karmaşıklık) sinyalin zaman "
  "alanındaki istatistiksel özelliklerini özetleyen klasik ölçütlerdir [@hjorth1970]. Frekans bantlarındaki güç dağılımı ve zaman-frekans "
  "analizine dayalı öznitelikler de yapay sinir ağlarıyla birlikte yaygın biçimde kullanılmıştır [@tzallas2009].")
H("2.3. Makine Öğrenmesi ve Derin Öğrenme Yaklaşımları", 2)
P("Shoeb ve Guttag (2010), CHB-MIT veri tabanında her hasta için ayrı eğitilen (hastaya özgü) destek vektör makinesi ile 173 nöbetin "
  "%96'sını medyan 3 sn gecikmeyle tespit etmiş ve 24 saatte medyan 2 yanlış tespit bildirmiştir [@shoeb2010]. Derin öğrenme alanında "
  "Acharya ve arkadaşları (2018), 13 katmanlı bir evrişimli sinir ağı ile Bonn veri setinde %88,7 doğruluk, %95 duyarlılık ve %90 "
  "özgüllük elde etmiştir [@acharya2018]. Derin öğrenme tabanlı çalışmaları derleyen güncel incelemeler, bu yöntemlerin manuel öznitelik "
  "mühendisliği ihtiyacını azalttığını ancak büyük ve etiketli veri gerektirdiğini vurgulamaktadır [@shoeibi2021]. Abbasi ve Goldenholz "
  "(2019) ise epilepside makine öğrenmesi uygulamalarını derledikleri çalışmada, yüksek raporlanan doğrulukların çoğunlukla küçük ve seçilmiş "
  "veri setlerinden elde edildiğine ve genellenebilirliğin sınırlı olduğuna dikkat çekmiştir [@abbasi2019].")
P("EEG'nin **zaman-frekans görüntüsüne** dönüştürülüp görüntü sınıflandırmada başarılı olan evrişimli sinir ağlarıyla (CNN) işlenmesi "
  "güncel yaklaşımların önemli bir kolunu oluşturur. Truong ve arkadaşları (2018), kısa zamanlı Fourier dönüşümüyle (STFT) elde edilen "
  "spektrogramları CNN'e girdi olarak vermiş ve yöntemi CHB-MIT dahil üç veri setinde öznitelik mühendisliği olmadan uygulamıştır "
  "[@truong2018, @allen1977]. Roy ve arkadaşlarının (2019) 156 çalışmayı kapsayan sistematik derlemesi, EEG'de derin öğrenme "
  "çalışmalarının yaklaşık %40'ının CNN kullandığını, ancak sonuçların çoğunlukla hasta-içi bölmelerle raporlandığını ve "
  "tekrarlanabilirliğin sınırlı olduğunu göstermiştir [@roy2019]. EEGNet gibi az parametreli, kanal ve zaman eksenlerini ayrı işleyen "
  "mimariler küçük veri setlerinde aşırı öğrenmeyi azaltmak için önerilmiştir [@lawhern2018]. Modellerin klinik kabulü için "
  "açıklanabilirlik de önem kazanmıştır: Grad-CAM, CNN'in kararında etkili olan görüntü bölgelerini ısı haritası olarak gösterir "
  "[@selvaraju2017]; dikkat (attention) mekanizmaları ise girdinin hangi kısmına ne kadar ağırlık verildiğini doğrudan ölçer [@vaswani2017].")
H("2.4. Veri Setleri", 2)
P("Literatürde en sık kullanılan veri setlerinden Bonn veri seti, her biri 23,6 sn süren tek kanallı 5 × 100 segmentten oluşur ve "
  "seçilmiş, artefakttan arındırılmış kısa kayıtlar içerdiği için yüksek doğruluklar raporlanmasına elverişlidir [@andrzejak2001]. "
  "PhysioNet üzerinden yayımlanan CHB-MIT veri tabanı ise Boston Çocuk Hastanesi'nde kaydedilmiş, 23 pediatrik hastaya ait yaklaşık "
  "916 saatlik sürekli, çok kanallı kafa derisi EEG içerir ve gerçek klinik koşullara daha yakındır [@shoeb2009, @goldberger2000]. "
  "Temple Üniversitesi Hastanesi (TUH) nöbet derlemi ise binlerce hastayı kapsayan en büyük açık klinik EEG derlemidir [@shah2018].")
H("2.5. Değerlendirme Yöntemleri ve Klinik Standartlar", 2)
P("Nöbet tespit algoritmalarının değerlendirilmesinde epok düzeyi (her kısa pencere için doğru/yanlış) ve olay düzeyi (her nöbetin "
  "yakalanıp yakalanmadığı, gecikme ve 24 saatteki yanlış alarm sayısı) ölçütler birbirinden ayrılmalıdır. Beniczky ve Ryvlin (2018), "
  "tespit cihazlarının klinik doğrulaması için faz tabanlı standartlar önermiş [@beniczky2018]; ILAE ve IFCN'nin 2021 klinik uygulama "
  "kılavuzu ise giyilebilir cihazların yalnızca jeneralize tonik-klonik nöbetlerde önerilebileceğini belirtmiştir [@beniczky2021]. "
  "SzCORE çerçevesi, farklı doğrulama yöntemlerinin sonuçları nasıl değiştirdiğini göstermiş ve standart bir değerlendirme protokolü "
  "önermiştir [@dan2024]. Ali ve arkadaşları (2024), CHB-MIT çalışmalarının çoğunun yalnızca nöbet içeren kayıtları kullandığını ve "
  "bu nedenle iyimser sonuçlar verdiğini; sürekli kayıtlarda hasta-dışarıda-bırak doğrulamasıyla duyarlılığın %75,3'e düştüğünü "
  "göstermiştir [@ali2024]. Güncel bir sistematik derleme de hastaya özgü ve hastalar arası sonuçların sıklıkla karıştırıldığını ve "
  "klinik açıdan anlamlı ölçütlerin raporlanmadığını vurgulamaktadır [@moutonnet2024].")
H("2.6. Literatürün Özeti", 2)
TB("Seçilmiş çalışmaların karşılaştırmalı özeti", "t_lit")
TAB(["Çalışma", "Veri", "Yöntem", "Doğrulama", "Başlıca sonuç"],
    [["Gotman, 1982 [@gotman1982]", "Kafa derisi EEG", "Genlik/ritmisite kuralları", "Klinik kayıtlar", "İlk otomatik tespit sistemlerinden"],
     ["Esteller vd., 2001 [@esteller2001]", "İntrakraniyal, 10 hasta, 1.215 sa", "Çizgi uzunluğu + eşik", "Hasta bazında", "4,1 sn gecikme; 0,051 YP/saat"],
     ["Shoeb ve Guttag, 2010 [@shoeb2010]", "CHB-MIT, 24 vaka", "Hastaya özgü SVM", "Hasta-içi, kayıt dışarıda", "Nöbetlerin %96'sı; 3 sn; 2 YP/24 sa"],
     ["Acharya vd., 2018 [@acharya2018]", "Bonn (kısa segment)", "13 katmanlı CNN", "10 katlı çapraz doğrulama", "Doğruluk %88,7; Se %95; Sp %90"],
     ["Truong vd., 2018 [@truong2018]", "CHB-MIT, Freiburg, Kaggle", "STFT spektrogramı + CNN", "Hasta bazında, kayıt dışarıda", "Öznitelik mühendisliği gerektirmeyen görüntü tabanlı yaklaşım"],
     ["Baumgartner ve Koren, 2018 [@baumgartner2018]", "Ticari sistemler (derleme)", "Çeşitli", "Klinik çalışmalar", "Se %75–90; 0,1–5 YP/saat"],
     ["Ali vd., 2024 [@ali2024]", "CHB-MIT, sürekli kayıt", "92 öznitelik + RO", "Hasta-dışarıda-bırak", "Olay duyarlılığı %75,3"],
     ["Bu çalışma", f"CHB-MIT, {N_HASTA} hasta, {NS['n']} nöbet", "12 öznitelik + tanı testi; LR/RO/SVM/YSA; spektrogram 2D-CNN, 1D-CNN",
      "Hasta-dışarıda-bırak (LOPO)", f"{D_EN.model}: AUC {s(D_EN.AUC, 3)}; nöbet duyarlılığı {yz(D_EN.olay_duyarliligi, 0)}"]],
    [3.6, 3.0, 3.3, 2.8, 3.3], hiza=["L"] * 5, boyut=9, kalin_satirlar=(7,))
H("2.7. Araştırma Boşluğu ve Bu Çalışmanın Katkısı", 2)
P("Literatürdeki çalışmaların önemli bir kısmı yalnızca doğruluk (accuracy) gibi tek bir ölçüt raporlamakta; güven aralıkları, "
  "prevalansa bağlı kestirim değerleri, benzerlik oranları gibi tıbbi istatistiğin temel ölçütlerine ve epokların bağımsız olmamasından "
  "kaynaklanan sözde tekrarlama (pseudo-replication) sorununa yer vermemektedir. Bu çalışmanın katkıları şunlardır:")
for m in ["Otomatik nöbet tespitini, ders kapsamında işlenen **tanı testi çerçevesinde** (2×2 tablo, P(D), P(Ö), PKD, NKD, PBO, NBO, ROC) ele almak,",
          "Hipotez testlerini hem epok düzeyinde hem de **nöbet düzeyinde (bağımsız birimler)** yaparak istatistiksel ve klinik anlamlılığı ayırmak,",
          "Bayes teoremiyle **gerçek nöbet prevalansında** kestirim değerlerini hesaplayarak klinik yorumu somutlaştırmak,",
          "Alternatif yöntemleri veri sızıntısı olmayan **hasta-dışarıda-bırak** doğrulamasıyla ve DeLong/McNemar testleriyle karşılaştırmak,",
          "Spektrogram görüntüsü tabanlı derin öğrenme modellerini aynı epoklar üzerinde klasik yöntemlerle **eşleştirilmiş** biçimde ve "
          "hasta bazında **Friedman** testiyle karşılaştırmak; kararları Grad-CAM ve kanal dikkati ile açıklamak,",
          "Eğitimi ve tanı testi ölçütlerini canlı gösteren **web tabanlı karar destek paneli** ile tıp bilişimi boyutunu somutlaştırmak."]:
    M(m)

# ===========================================================================
# 3. MATERYAL VE YÖNTEM
# ===========================================================================
H("3. MATERYAL VE YÖNTEM", yeni=True)
P(f"Çalışmanın iş akışı aşağıda özetlenmiştir ({R('s_akis')}). Raporlama, tanı doğruluğu çalışmaları için önerilen STARD 2015 ilkeleri gözetilerek "
  "yapılmıştır [@bossuyt2015].")
SEK("sekil_akis.png", "Çalışmanın iş akışı: veri, ön işleme, öznitelik çıkarımı, etiketleme, istatistiksel analiz, tanı testi değerlendirmesi, modelleme ve klinik değerlendirme", "s_akis")
H("3.1. Çalışma Tasarımı", 2)
P("Çalışma, geriye dönük bir **tanı doğruluğu** çalışmasıdır. **Referans test (altın standart):** CHB-MIT veri tabanında uzman "
  "nörofizyologlarca saniye düzeyinde işaretlenmiş nöbet başlangıç ve bitiş zamanlarıdır. **Değerlendirilen test:** 4 saniyelik EEG "
  "epoklarından hesaplanan nicel öznitelikler ve bunlara dayalı karar kurallarıdır. **Analiz birimi:** epok (n = "
  f"{tam(N_EP)}); bağımsızlık varsayımı gerektiren çıkarımsal testlerde ek olarak **nöbet** (n = {NS['n']}) birim olarak kullanılmıştır.")
H("3.2. Veri Seti ve Örneklem", 2)
P(f"Veriler PhysioNet üzerinden açık erişimle (ODC-By lisansı) yayımlanan CHB-MIT Kafa Derisi EEG Veri Tabanı'ndan alınmıştır "
  "[@goldberger2000, @shoeb2009]. Kayıtlar 256 Hz örnekleme frekansı ve 16 bit çözünürlükle, uluslararası 10–20 sistemine göre "
  "bipolar montajda alınmış ve tıp bilişiminde biyosinyal değişimi için yaygın kullanılan **EDF (European Data Format)** standardında "
  "saklanmıştır [@kemp1992]. Veri tabanındaki 23 hastadan, (i) en az 3 nöbeti olan, (ii) 18 standart bipolar kanalın tamamı bulunan ve "
  f"kayıtları 1 saatlik standart dosyalardan oluşan, (iii) yaş-cinsiyet çeşitliliği sağlayan {N_HASTA} hasta **amaçlı (yargısal) örnekleme** "
  f"ile seçilmiş; bu hastaların nöbet içeren tüm kayıtları ({VO['dosyalar']} dosya, {s(toplam_saat, 1)} saat, yaklaşık {s(VERI_GB, 1)} GB) "
  f"analize alınmıştır. Seçilen hastaların özellikleri Bölüm 4.1'de verilmiştir ({R('t_hasta')}).")
P("**Etik:** Veriler anonimleştirilmiş olup kişisel tanımlayıcı bilgi içermemektedir; PhysioNet kullanım koşulları çerçevesinde "
  "kullanılmıştır. Dolayısıyla KVKK ve GDPR kapsamında kişisel veri işleme söz konusu değildir ve etik kurul onayı gerektirmemektedir.")
H("3.3. Ön İşleme", 2)
for m in ["Her kayıttan 10–20 sisteminin 18 standart bipolar kanalı (“çift muz” montajı) seçilmiştir.",
          "Sinyallere 4. dereceden, sıfır fazlı Butterworth band geçiren filtre (0,5–40 Hz) uygulanmıştır; böylece taban kayması ve 60 Hz şebeke gürültüsü bastırılmıştır.",
          "Sinyaller 4 saniyelik (1024 örnek) örtüşmesiz epoklara bölünmüştür.",
          f"Kalite kontrol: herhangi bir kanalı düz (SS < 0,5 µV) olan {VO['duz_sinyal_dislanan']} epok ile nöbet sınırını kesen "
          f"{VO['gecis_dislanan']} geçiş epoku analiz dışı bırakılmıştır. Sonuçta {tam(N_EP)} epok analize girmiştir."]:
    M(m)
H("3.4. Etiketleme ve Nöbet Fazları", 2)
P("Her dosyanın başlangıç saati kullanılarak tüm epoklar hastaya ait mutlak bir zaman eksenine yerleştirilmiş; böylece komşu "
  "dosyalardaki nöbetler de hesaba katılmıştır. Her epok, en yakın nöbete göre aşağıdaki fazlardan birine atanmıştır (öncelik: iktal > "
  "postiktal > preiktal). Tespit analizlerinde **iktal** epoklar pozitif sınıf (y = 1), geri kalan tüm epoklar nöbet-dışı (y = 0) kabul edilmiştir.")
fz = OZ["faz_sayilari"]
TB("Nöbet fazlarının tanımı ve epok sayıları", "t_faz")
TAB(["Faz", "Tanım", "Epok sayısı"],
    [["İnteriktal", "En yakın nöbete en az 10 dk uzaklıkta", tam(fz["interiktal"])],
     ["Preiktal", "Nöbet başlangıcından önceki 0–5 dk", tam(fz["preiktal"])],
     ["İktal", "Uzman işaretli nöbet süresi içinde (epok tamamen nöbet içinde)", tam(fz["iktal"])],
     ["Postiktal", "Nöbet bitiminden sonraki 0–5 dk", tam(fz["postiktal"])],
     ["Ara", "Nöbete 5–10 dk uzaklıkta (yalnızca tespit analizinde, nöbet-dışı)", tam(fz["ara"])],
     ["Toplam", "", tam(N_EP)]],
    [2.8, 9.7, 3.0], hiza=["L", "L", "C"], kalin_satirlar=(5,))

H("3.5. Öznitelik Çıkarımı", 2)
P("Her epokta ve her kanalda aşağıdaki 12 öznitelik hesaplanmış, ardından 18 kanalın ortalaması alınmıştır. x[n] µV cinsinden "
  "filtrelenmiş sinyali, N = 1024 epok uzunluğunu göstermektedir. Spektral öznitelikler Welch yöntemiyle (2 sn Hann pencere, %50 örtüşme, "
  "0,5 Hz çözünürlük) kestirilen güç spektral yoğunluğundan hesaplanmıştır [@welch1967].")
denklem(doc, "LL = (1/(N−1)) · Σ |x[n] − x[n−1]|", 1)
denklem(doc, "Güç = log₁₀( Var(x) ) ,   Göreli bant gücü = P_bant / P_(0,5–40 Hz)", 2)
denklem(doc, "Hareketlilik = √( Var(x′) / Var(x) ) ,   Karmaşıklık = Hareketlilik(x′) / Hareketlilik(x)", 3)
denklem(doc, "H_spektral = − Σ p_k · log₂ p_k / log₂ K ,   p_k = P(f_k) / Σ P(f_k)", 4)
TB("Kullanılan öznitelikler ve fizyolojik anlamları", "t_ozn")
TAB(["Öznitelik", "Alan", "Fizyolojik yorum"],
    [["Çizgi uzunluğu (LL) [@esteller2001]", "Zaman", "Genlik ve frekansın birlikte artışı; sinyalin “kıvrımlılığı”"],
     ["log₁₀ güç (varyans)", "Zaman", "Sinyal enerjisi; iktal dönemde genlik artışı"],
     ["Göreli δ, θ, α, β, γ gücü", "Frekans", "Bant güçlerinin toplam güce oranı (0,5–4, 4–8, 8–13, 13–30, 30–40 Hz)"],
     ["Spektral entropi", "Frekans", "Spektrumun düzensizliği; ritmik nöbet aktivitesinde azalır"],
     ["Hjorth hareketlilik, karmaşıklık [@hjorth1970]", "Zaman", "Ortalama frekans ve frekans içeriğinin değişkenliği"],
     ["Basıklık, çarpıklık", "İstatistiksel", "Genlik dağılımının şekli; diken (spike) aktivitesine duyarlı"]],
    [5.2, 2.3, 8.5], hiza=["L", "C", "L"])

H("3.6. İstatistiksel Analiz Yöntemleri", 2)
P("Tüm analizlerde anlamlılık düzeyi α = 0,05 alınmış, çoklu karşılaştırmalarda Holm düzeltmesi uygulanmıştır [@holm1979]. "
  "Analizler Python 3.12 ortamında MNE-Python, SciPy, statsmodels ve scikit-learn kütüphaneleriyle yapılmıştır "
  "[@gramfort2013, @virtanen2020, @seabold2010, @pedregosa2011].")
H("3.6.1. Tanımlayıcı istatistikler ve sağlık istatistikleri", 3)
P("Sürekli değişkenler için ortalama, standart sapma (SS), medyan, çeyrekler arası açıklık (ÇAA), değişim katsayısı (DK), çarpıklık ve "
  "basıklık hesaplanmıştır. Hasta × faz dağılımı kontenjans tablosu ile özetlenmiş ve ki-kare bağımsızlık testi uygulanmıştır. Her hastanın "
  "veri tabanındaki **tüm** kayıtları kullanılarak nöbet sıklığı bir **insidans hızı** (nöbet/saat, kesin Poisson %95 GA ile) ve toplam "
  "nöbet süresinin toplam kayıt süresine oranı **nöbet yükü (prevalans)** olarak hesaplanmıştır.")
H("3.6.2. Normallik değerlendirmesi", 3)
P("Normallik, Shapiro-Wilk testi (n > 5000 olduğunda test aşırı güçlü hale geldiğinden rastgele 500 gözlemlik alt örneklemde) ve "
  "Lilliefors düzeltmeli Kolmogorov-Smirnov testi ile ve Q-Q grafikleriyle değerlendirilmiştir. Normallik reddedildiğinde parametrik "
  "olmayan testler birincil analiz olarak seçilmiştir.")
H("3.6.3. Hipotez testleri", 3)
M("**İki bağımsız grup (AS1):** Mann-Whitney U testi; etki büyüklüğü olarak Cliff δ = 2·AUC − 1 ve AUC = U/(n₁n₂) kullanılmıştır [@cliff1993]. "
  "Destekleyici olarak Welch t testi, Cohen d ve varyans homojenliği için Levene testi raporlanmıştır.")
M(f"**Eşleştirilmiş gruplar (AS2):** Epoklar zaman içinde birbirine bağımlı olduğundan (otokorelasyon), her nöbet için iktal ve preiktal "
  "epokların ortalaması alınmış; n = {NS['n']} bağımsız nöbet üzerinde Wilcoxon işaretli sıralar testi, eşleştirilmiş t testi ve işaret testi "
  "uygulanmıştır. Etki büyüklüğü Cohen dz ile verilmiştir.")
M("**Dörtten fazla grup (AS3):** Kruskal-Wallis H testi (etki büyüklüğü ε² = H/(n−1)) ve Dunn çoklu karşılaştırma testi (Bonferroni) "
  "[@dunn1964]; parametrik karşılık olarak log₁₀(LL) üzerinde tek yönlü ANOVA, Levene, varyanslar eşit değilse Welch ANOVA ve Tukey HSD; "
  "nöbet düzeyinde tekrarlı ölçümler için Friedman testi ve Kendall W.")
M("**Korelasyon:** Öznitelikler arasında Spearman sıra korelasyonu; ikili etiketle ilişki için nokta-iki serili korelasyon.")
H("3.6.4. Tanı testi ölçütleri ve ROC analizi (AS4)", 3)
P("Her öznitelik için ROC eğrisi çizilmiş, AUC ve standart hatası DeLong yöntemiyle hesaplanmış [@hanley1982, @delong1988, @sun2014], "
  "H₀: AUC = 0,5 hipotezi z testiyle sınanmıştır. Optimal kesim noktası Youden indeksi (J = duyarlılık + özgüllük − 1) ile belirlenmiştir [@youden1950]. "
  "Klinik açıdan yanlış alarmların önemi nedeniyle ek olarak özgüllüğün en az %99 olduğu ikinci bir çalışma noktası incelenmiştir. "
  "Ders notlarındaki 2×2 tablo gösterimi kullanılmıştır [@ders]:")
TB("2×2 tanı testi tablosu ve hesaplanan ölçütler", "t_2x2")
TAB(["", "Gerçek: Nöbet var (H+)", "Gerçek: Nöbet yok (H−)", "Ölçüt"],
    [["Test (+)", "a (GP)", "b (YP)", "PKD = a/(a+b)"],
     ["Test (−)", "c (YN)", "d (GN)", "NKD = d/(c+d)"],
     ["Ölçüt", "Duyarlılık P(D) = a/(a+c)", "Özgüllük P(Ö) = d/(b+d)", "Doğruluk = (a+d)/n"]],
    [2.4, 4.4, 4.4, 4.8], hiza=["L", "C", "C", "L"])
P("Bunlara ek olarak pozitif benzerlik oranı PBO = P(D)/(1−P(Ö)), negatif benzerlik oranı NBO = (1−P(D))/P(Ö), tanısal odds oranı "
  "DOR = ad/bc, göreli risk GR = [a/(a+b)]/[c/(c+d)], atfedilen risk AR = a/(a+b) − c/(c+d) ve Cohen κ hesaplanmıştır. Oranlar için "
  "Wilson skor, PBO/NBO/DOR/GR için logaritmik yöntemle %95 güven aralıkları verilmiştir. Test sonucu ile gerçek durum arasındaki "
  "ilişki ki-kare bağımsızlık testiyle (Yates düzeltmeli) sınanmıştır. **Not:** Ders notlarında yalancı pozitiflik oranı P(YP) = b/(a+b) "
  "(test pozitifler içindeki yanlışlar) olarak tanımlanırken, uluslararası literatürde yanlış pozitif oranı FPR = b/(b+d) = 1 − özgüllük "
  "olarak kullanılmaktadır; karışıklığı önlemek için raporda her iki tanım da ayrı ayrı verilmiştir.")
P("Prevalansın kestirim değerlerine etkisi Bayes teoremi ile incelenmiştir:")
denklem(doc, "PKD = P(D)·π / [ P(D)·π + (1 − P(Ö))·(1 − π) ] ,   NKD = P(Ö)·(1 − π) / [ P(Ö)·(1 − π) + (1 − P(D))·π ]", 5)
P(f"Burada π prevalansı göstermektedir. Örneklem büyüklüğünün yeterliliği Buderer formülüyle (n = z²·Se·(1−Se)/d²) "
  f"değerlendirilmiştir [@buderer1996].")
H("3.6.5. Çok değişkenli lojistik regresyon", 3)
P("İktal olma olasılığını açıklayan bağımsız değişkenler standartlaştırılmış (z-puanı) ve çoklu doğrusal bağlantı varyans şişirme faktörü "
  "(VIF) ile denetlenmiştir: VIF > 5 olan değişkenler arasından tek değişkenli ayırt ediciliği (|AUC − 0,5|) en düşük olan, tüm VIF ≤ 5 "
  "olana kadar sırayla çıkarılmıştır. Göreli bant güçleri toplamı 1 olan bileşimsel veri olduğundan α bandı referans olarak modele "
  "alınmamıştır. Sonuçlar 1 SS artış başına odds oranı (OR) ve %95 GA ile; model uyumu olabilirlik oranı testi, McFadden R² ve "
  "Hosmer-Lemeshow testi ile değerlendirilmiştir [@hosmer2013]. Hastalar arası farklılık, hasta sabit etkileri eklenen ikinci bir modelle sınanmıştır.")
H("3.6.6. Alternatif yöntemlerin karşılaştırılması (AS5)", 3)
P("Beş yöntem karşılaştırılmıştır: (1) tek öznitelikli eşik (log güç), (2) lojistik regresyon (VIF ile seçilmiş değişkenler), "
  "(3) rastgele orman (300 ağaç), (4) RBF çekirdekli destek vektör makinesi ve (5) iki gizli katmanlı (32–16) yapay sinir ağı. Her yöntem "
  "ham öznitelikler ve **hasta-içi normalize** öznitelikler (her hastanın tüm epoklarının medyanı ve ÇAA'sı ile ölçekleme, ±5 ÇAA'da kırpma; "
  "etiket kullanılmaz) ile ayrı ayrı denenmiştir.")
P(f"Doğrulama için **hasta-dışarıda-bırak (LOPO)** şeması kullanılmıştır: her adımda bir hasta test için ayrılmış, model diğer {N_HASTA - 1} hasta ile "
  "eğitilmiştir. Karar eşiği yalnızca eğitim hastaları üzerinde yapılan **iç LOPO** döngüsünün tahminlerinde Youden J ile seçilmiş; "
  "böylece test hastasının bilgisi hiçbir aşamada modele sızmamıştır. Modeller DeLong testi (AUC) ve McNemar testi (hata oranları) ile "
  f"karşılaştırılmıştır. **Olay düzeyinde** ardışık {SO['k_ardisik']} pozitif epok (8 sn) bir alarm olarak kabul edilmiş; bir nöbetle "
  "örtüşen alarm “tespit”, örtüşmeyen alarm “yanlış alarm” sayılmış; tespit gecikmesi ve 24 saatteki yanlış alarm sayısı hesaplanmıştır.")

H("3.6.7. Görüntü işleme ve derin öğrenme (AS6)", 3)
P(f"**Görüntü işleme hattı.** Öznitelik çıkarımında kullanılan epokların aynısı (n = {tam(DV['n_epok'])}) her kanal için bir zaman-frekans "
  f"görüntüsüne dönüştürülmüştür ({R('s_goruntu')}): (i) 0,5–40 Hz filtreli sinyale 1 sn'lik Hann penceresi ve 0,25 sn adımla STFT "
  f"uygulanmış [@allen1977], 1–40 Hz aralığındaki güç 40 × 13 piksellik bir görüntü olarak alınmıştır; (ii) dinamik aralığı sıkıştırmak "
  f"için logaritmik yoğunluk dönüşümü (10·log₁₀, dB) yapılmıştır; (iii) **hasta-içi kontrast normalizasyonu** ile her hasta, kanal ve "
  f"frekans satırı o hastanın tüm epoklarının medyanı ve ÇAA'sı ile ölçeklenmiş ve ±5'te kırpılmıştır (etiket kullanılmadığı için veri "
  f"sızıntısı yoktur); (iv) 18 kanal, 18 × 40 × 13 boyutlu çok kanallı bir görüntü tensöründe birleştirilmiştir. Eğitim sırasında "
  f"görüntülere **veri artırma** uygulanmıştır: rastgele frekans ve zaman maskeleri (SpecAugment) [@park2019], zaman kaydırma, %10 "
  f"olasılıkla kanal düşürme (elektrot temas kaybı benzetimi) ve Gauss gürültüsü. Görüntü işleme adımlarında OpenCV ve SciPy "
  f"kullanılmıştır [@bradski2000, @virtanen2020]. Karşılaştırma için ham sinyal de 128 Hz'e örnek azaltılarak (18 × 512) ikinci bir "
  f"modele verilmiştir.")
SEK("sekil_goruntu_isleme.png", "Görüntü işleme hattı: interiktal (üst) ve iktal (alt) epok için (a) ham sinyal, (b) STFT log-güç spektrogramı, "
    "(c) hasta-içi robust normalizasyon sonrası görüntü, (d) eğitimde uygulanan veri artırma (SpecAugment maskeleri)", "s_goruntu")
P(f"**Mimari.** Her iki modelde de her EEG kanalı **aynı (paylaşımlı)** evrişimli kodlayıcıdan geçirilmiştir ({R('s_mimari')}). Bu tasarım, "
  f"nöbet odağının hastadan hastaya farklı kanallarda olmasına karşı modeli dayanıklı kılmak için seçilmiştir. Kodlayıcı dört evrişim "
  f"bloğundan (evrişim + toplu normalizasyon [@ioffe2015] + ReLU + havuzlama) oluşur ve her kanal için 64 boyutlu bir belirteç üretir. "
  f"Kanal belirteçleri, kanalların konumunu kodlayan öğrenilebilir gömmelerle toplanıp 4 başlıklı bir **Transformer öz-dikkat** "
  f"katmanından geçirilir [@vaswani2017]; böylece nöbetin kanallar arası yayılımı modellenir. Ardından **dikkat havuzlama** ile her kanala "
  f"bir ağırlık (α) verilerek tek bir temsil elde edilir ve tam bağlantılı katmanla nöbet olasılığı hesaplanır. α ağırlıkları, modelin "
  f"hangi kanala dayandığını doğrudan gösterdiği için açıklanabilirlik sağlar; ayrıca son evrişim katmanında Grad-CAM ile görüntü "
  f"üzerinde ısı haritaları üretilmiştir [@selvaraju2017]. Spektrogram modeli {tam(DZ['parametre']['spektro2d'])}, ham sinyal modeli "
  f"{tam(DZ['parametre']['ham1d'])} parametre içerir; bu küçük boyut, sınırlı veri ile aşırı öğrenmeyi azaltmak için bilinçli olarak seçilmiştir [@lawhern2018].")
SEK("sekil_derin_mimari.png", "Derin öğrenme mimarisi: kanal-paylaşımlı CNN, kanallar arası Transformer öz-dikkati ve dikkat havuzlama", "s_mimari")
P(f"**Eğitim ve doğrulama.** Modeller PyTorch ile [@paszke2019] {DZ['cihaz']} ekran kartında, karma hassasiyetle (FP16) eğitilmiştir. "
  f"Sınıf dengesizliği nedeniyle her eğitim turunda tüm iktal epoklar ve 5 katı kadar rastgele nöbet-dışı epok kullanılmıştır (dengeli alt "
  f"örnekleme). Doğrulama yine **hasta-dışarıda-bırak** ile yapılmıştır; her katmanda test hastasından sonraki hasta **doğrulama hastası**, "
  f"kalan {N_HASTA - 2} hasta eğitim hastası olarak ayrılmıştır. Erken durdurma (en yüksek doğrulama AUC'si) ve karar eşiği (Youden J) "
  f"yalnızca doğrulama hastasından belirlenmiş, test hastası hiçbir seçimde kullanılmamıştır. İki modelin olasılıklarının ortalaması "
  f"üçüncü bir model (**topluluk**) olarak değerlendirilmiştir. Eğitim ayarları aşağıda özetlenmiştir ({R('t_derin_ayar')}).")
TB("Derin öğrenme modellerinin eğitim ayarları", "t_derin_ayar")
TAB(["Ayar", "Değer", "Gerekçe"],
    [["Girdi", "Spektrogram 18 × 40 × 13 / ham EEG 18 × 512", "Aynı epoklar → klasik yöntemlerle eşleştirilmiş karşılaştırma"],
     ["Kayıp fonksiyonu", "İkili çapraz entropi", "Olasılık çıktısı; ROC ve Youden ile uyumlu"],
     ["Optimizasyon", "AdamW (ağırlık azalması 10⁻³) [@loshchilov2019]", "Düzenlileştirme ile birlikte kararlı öğrenme"],
     ["Öğrenme oranı", "OneCycle, en fazla 2·10⁻³ [@smith2019]", "Az epokta hızlı yakınsama"],
     ["Epok / yığın", f"{DZ['epok']} epok · 256 örnek", "Erken durdurma ile en iyi epok seçilir"],
     ["Sınıf dengesizliği", "Her turda iktal : nöbet-dışı = 1 : 5", "Azınlık sınıfı (%2,4) öğrenilebilir hale gelir"],
     ["Veri artırma", "SpecAugment, zaman kaydırma, kanal düşürme, gürültü", "Hastalar arası genellemeyi artırır"],
     ["Doğrulama", f"LOPO: 1 test + 1 doğrulama + {N_HASTA - 2} eğitim hastası", "Veri sızıntısı yok; gerçek kullanım senaryosu"],
     ["Donanım", f"{DZ['cihaz']} · FP16", f"Katman başına ≈ {s(DZ['kat_basina_sure_sn']['spektro2d'], 0)} sn (2D-CNN)"]],
    [3.3, 6.2, 6.5], hiza=["L", "L", "L"], boyut=9)
P(f"**İstatistiksel karşılaştırma.** Derin modeller, klasik yöntemlerle **aynı epoklar** üzerinde değerlendirildiğinden karşılaştırmalar "
  f"eşleştirilmiş testlerle yapılmıştır: havuzlanmış AUC farkı DeLong testiyle [@delong1988], Youden eşiğindeki kararların uyumsuzluğu "
  f"McNemar testiyle [@mcnemar1947] sınanmıştır. Epokların hastalar içinde kümelenmesi nedeniyle asıl karşılaştırma **hasta bazında** "
  f"yapılmıştır: {N_HASTA} hastanın (blok) her birinde her yöntemin AUC'si hesaplanmış, yöntemler arası fark **Friedman testi** ve "
  f"Kendall W ile, ikili karşılaştırmalar Holm düzeltmeli **Wilcoxon işaretli sıralar** testiyle sınanmıştır [@friedman1937, @demsar2006].")

H("3.6.8. Web tabanlı canlı eğitim ve karar destek paneli", 3)
P("Tıp bilişiminin temel amaçlarından biri, analiz sonuçlarının klinisyenin kullanabileceği bir **klinik karar destek sistemi (KDSS)** "
  "biçiminde sunulmasıdır [@sutton2020]. Bu amaçla yerel bilgisayarda çalışan bir web paneli geliştirilmiştir. Sunucu tarafında Python "
  "FastAPI ile bir REST API ve WebSocket bağlantısı, istemci tarafında HTML/JavaScript ile etkileşimli grafikler kullanılmıştır. Panelde "
  "kullanıcı modeli ve test hastasını seçer; model ekran kartında eğitilirken her adımda kayıp, her epokta doğrulama/test AUC'si, ROC eğrisi, "
  "ders gösterimindeki 2×2 tablo (a, b, c, d) ve Wilson güven aralıklı duyarlılık, özgüllük, PKD, NKD ve benzerlik oranları **canlı** "
  "güncellenir. Eğitim bitince test hastasının zaman çizelgesi (nöbet olasılığı, uzman işaretli nöbetler, alarmlar), olay düzeyi sonuçlar, "
  "Grad-CAM görüntüleri ve kanal dikkati gösterilir. Ayrıca görüntü işleme hattının her adımı ve tüm LOPO sonuçları ayrı sekmelerde "
  "incelenebilir. Veri ve modeller yerel makineden çıkmadığı için hasta verisinin gizliliği korunur.")
H("3.7. Yöntem Seçiminin Gerekçesi", 2)
P(f"Kullanılan her yöntemin bu projeye uygunluğu ve olası alternatifleri aşağıda özetlenmiştir ({R('t_gerekce')}).")
TB("Yöntemlerin seçilme gerekçeleri ve değerlendirilen alternatifler", "t_gerekce")
TAB(["Yöntem", "Seçilme gerekçesi", "Alternatif / neden tercih edilmedi"],
    [["Parametrik olmayan testler (MWU, KW, Wilcoxon)", "Tüm özniteliklerde normallik reddedildi; aykırı değerlere dayanıklı",
      "t testi/ANOVA: normallik varsayımı ihlal edildi; yalnızca log dönüşümlü LL'de destekleyici olarak kullanıldı"],
     ["Nöbet düzeyinde eşleştirilmiş analiz", "Epoklar bağımsız değil; nöbet bağımsız birimdir; her nöbet kendi tabanıyla karşılaştırılır",
      "Yalnızca epok düzeyi test: aşırı küçük p değerleri (sözde tekrarlama)"],
     ["ROC analizi + Youden J", "Sürekli bir test değişkeninin tüm eşiklerde değerlendirilmesi; dersin konusu",
      "Tek eşikte doğruluk: dengesiz sınıflarda yanıltıcı"],
     ["Bayes ile prevalans analizi", "PKD/NKD prevalansa bağlıdır; örneklem prevalansı gerçek prevalanstan farklıdır",
      "Yalnızca örneklem PKD'si: klinik başarıyı abartır"],
     ["Lojistik regresyon + VIF", "Yorumlanabilir OR değerleri; olasılık çıktısı", "Tüm değişkenleri koymak: çoklu doğrusallık, kararsız katsayılar"],
     ["Hasta-dışarıda-bırak doğrulama", "Gerçek kullanım senaryosu: daha önce görülmemiş hasta",
      "Rastgele epok bölme: aynı hastanın komşu epokları hem eğitim hem testte → veri sızıntısı"],
     ["Spektrogram görüntüsü + CNN", "Öznitelikleri elle tanımlamadan zaman-frekans örüntülerini öğrenir; görüntü işleme yöntemleri uygulanabilir",
      "Yalnızca elle tasarlanmış öznitelikler: kanal ortalaması fokal ve hastaya özgü örüntüleri kaçırır"],
     ["Kanal-paylaşımlı kodlayıcı + dikkat", "Az parametre, nöbet odağının yerinden bağımsızlık, kanal düzeyinde açıklanabilirlik",
      "18 kanalı tek görüntü gibi işleyen standart CNN: çok parametre, kanal konumuna aşırı bağımlılık"],
     ["Friedman + Wilcoxon (hasta bazında)", "Epoklar hastalar içinde kümelenir; bağımsız birim hastadır",
      "Yalnızca havuzlanmış epok AUC'si: büyük hastaların etkisi baskın, p değerleri iyimser"]],
    [4.0, 6.0, 6.0], hiza=["L", "L", "L"], boyut=9)

# ===========================================================================
# 4. BULGULAR
# ===========================================================================
H("4. BULGULAR", yeni=True)
H("4.1. Tanımlayıcı Bulgular", 2)
r_h = T1.set_index("hasta")
P(f"Çalışmaya alınan {N_HASTA} hastanın ({N_KIZ} kız, {N_ERKEK} erkek; yaş aralığı {YAS}) veri tabanındaki toplam kayıt süresi {s(OZ['toplam_kayit_saat_tum'], 1)} saat, "
  f"toplam nöbet sayısı {OZ['toplam_nobet_tum']}'dir. Buna göre nöbet insidans hızı saatte {s(OZ['nobet_hizi_saat_tum'][0], 3)} "
  f"(%95 GA {ga(OZ['nobet_hizi_saat_tum'][1], OZ['nobet_hizi_saat_tum'][2], 3)}), yani günde yaklaşık {s(24 * OZ['nobet_hizi_saat_tum'][0], 1)} nöbettir. "
  f"Toplam nöbet süresinin kayıt süresine oranı olan nöbet yükü (prevalans) {yz(OZ['nobet_yuku_tum'], 2)}'dir ({R('t_hasta')}).")
TB("Hastaların özellikleri, nöbet insidans hızı ve nöbet yükü", "t_hasta")
TAB(["Hasta", "Cinsiyet / yaş", "Kayıt (saat)", "Nöbet (n)", "Nöbet hızı /saat (%95 GA)", "Nöbet yükü", "Süre ort ± SS (sn)", "Medyan (min–maks)"],
    [[r.hasta, f"{'K' if r.cinsiyet == 'F' else 'E'} / {s(r.yas, 1).replace(',0', '')}", s(r.toplam_kayit_saat, 1), int(r.nobet_sayisi),
      f"{s(r.nobet_hizi_saat, 3)} ({ga(r.nobet_hizi_ga_alt, r.nobet_hizi_ga_ust, 2)})", yz(r.nobet_yuku_yuzde / 100, 2),
      f"{s(r.sure_ort, 1)} ± {s(r.sure_ss, 1)}", f"{s(r.sure_medyan, 0)} ({int(r.sure_min)}–{int(r.sure_max)})"] for r in T1.itertuples()],
    [1.4, 1.9, 1.6, 1.4, 3.2, 1.7, 2.6, 2.4], boyut=9,
    not_metni="K: kız, E: erkek. Nöbet hızı ve yükü, hastanın veri tabanındaki tüm kayıtları üzerinden hesaplanmıştır; nöbet hızı için kesin (Garwood) Poisson güven aralığı kullanılmıştır.")
P(f"Nöbet süreleri ortalama {s(NS['ort'], 1)} ± {s(NS['ss'], 1)} sn, medyan {s(NS['medyan'], 1)} sn (ÇAA {s(NS['q1'], 1)}–{s(NS['q3'], 1)}), "
  f"en kısa {NS['min']} sn ve en uzun {NS['max']} sn'dir. Değişim katsayısının {s(NS['dk_katsayisi'], 2)} ve çarpıklığın {s(NS['carpiklik'], 2)} "
  f"olması dağılımın sağa çarpık ve heterojen olduğunu göstermektedir. Nöbet süreleri hastalar arasında anlamlı farklılık göstermiştir "
  f"(Kruskal-Wallis H = {s(OZ['nobet_suresi_hasta_kw']['H'], 2)}, {p(OZ['nobet_suresi_hasta_kw']['p'])}); medyan nöbet süresi en uzun hasta "
  f"{UZUN.hasta} ({s(UZUN.yas, 1).replace(',0', '')} yaş, medyan {s(UZUN.sure_medyan, 0)} sn), tek başına en uzun nöbet ise {EN_UZUN_NOBET.hasta} "
  f"hastasındadır ({int(EN_UZUN_NOBET.sure_max)} sn) ({R('s_sure')}).")
SEK("sekil_nobet_sureleri.png", "Hastalara göre nöbet sürelerinin dağılımı (her nokta bir nöbet; siyah çizgi medyan)", "s_sure", gen=12.5)
P(f"Analize giren {tam(N_EP)} epokun {tam(N_IK)}'i iktal olup örneklemdeki iktal prevalansı {yz(OZ['orneklem_prevalansi'], 2)}'dir. "
  f"İktal epok oranı hastalar arasında farklıdır (χ²({OZ['ki_kare_hasta_iktal']['sd']}) = {s(OZ['ki_kare_hasta_iktal']['ki2'], 1)}, "
  f"{p(OZ['ki_kare_hasta_iktal']['p'])}); ancak Cramér V = {s(OZ['ki_kare_hasta_iktal']['cramers_v'], 3)} ilişkinin zayıf olduğunu göstermektedir. "
  f"Bir nöbetin başlangıcındaki ham EEG ve bir saatlik kayıt boyunca güç özniteliğinin seyri aşağıda görülmektedir ({R('s_eeg')}).")
SEK("sekil_eeg_ornek.png", "Örnek kayıt (chb01_03): nöbet başlangıcı çevresinde 10 kanallık EEG (üstte) ve 1 saatlik kayıt boyunca epok bazında log₁₀ güç (altta; turuncu alan nöbet)", "s_eeg")
P(f"Seçilmiş özniteliklerin sınıflara göre tanımlayıcı istatistikleri aşağıda verilmiştir ({R('t_tanim')}; tüm öznitelikler için Ek A).")
TB("Ana özniteliklerin iktal ve nöbet-dışı epoklardaki tanımlayıcı istatistikleri", "t_tanim")
sec = [AD[k] for k in ["log_guc", "ll", "rel_delta", "spek_entropi", "hjorth_kar", "basiklik"]]
rows = []
for o in sec:
    for g in ["İktal", "Nöbet-dışı"]:
        r = satir(T3, oznitelik=o, grup=g)
        rows.append([o if g == "İktal" else "", g, tam(r.n), f"{s(r.ortalama, 3)} ± {s(r.ss, 3)}", s(r.medyan, 3),
                     f"{s(r.q1, 3)}–{s(r.q3, 3)}", s(r.carpiklik, 2)])
TAB(["Öznitelik", "Grup", "n", "Ort ± SS", "Medyan", "ÇAA (Q1–Q3)", "Çarpıklık"], rows, [3.5, 1.9, 1.3, 3.0, 1.6, 2.7, 1.9], boyut=9)

H("4.2. Normallik", 2)
P(f"Normallik testlerinin sonuçları Ek B'de verilmiştir. 12 özniteliğin iki gruptaki toplam {OZ['normallik_toplam']} dağılımının "
  f"{OZ['normal_olmayan_sayi']}'ünde normallik en az bir testle reddedilmiştir (p < 0,05). Logaritmik dönüşüm uygulanan güç özniteliğinde bile "
  f"(Shapiro-Wilk W = {s(satir(T4, oznitelik=AD['log_guc'], grup='İktal').shapiro_W, 3)}) dağılım normalden sapmaktadır. Q-Q "
  f"grafikleri ({R('s_qq')}) çizgi uzunluğunun belirgin biçimde sağa çarpık olduğunu göstermektedir. Bu nedenle birincil analizlerde parametrik olmayan "
  f"testler kullanılmıştır.")
SEK("sekil_qq.png", "Çizgi uzunluğunun iktal ve nöbet-dışı epoklardaki normal Q-Q grafikleri", "s_qq", gen=14)

H("4.3. İktal ve Nöbet-Dışı Epokların Karşılaştırılması (AS1)", 2)
P(f"Mann-Whitney U testi sonuçları aşağıda verilmiştir ({R('t_mwu')}). Holm düzeltmesinden sonra 12 öznitelikten {anlamli_iki}'i iki grup arasında "
  f"anlamlı farklılık göstermiştir. Ancak çok büyük örneklem (n = {tam(N_EP)}) nedeniyle küçük farklar bile anlamlı çıkmaktadır; bu nedenle "
  f"etki büyüklükleri belirleyicidir. Büyük etki (|δ| ≥ 0,474) yalnızca "
  + " ve ".join(f"**{r.oznitelik}** (δ = {s(r.cliffs_delta, 2)})" for r in buyuk_etki.itertuples())
  + f" için gözlenmiş; diğer özniteliklerde etki küçük ya da ihmal edilebilir düzeyde kalmıştır. Bu bulgu, **istatistiksel anlamlılık ile "
  f"klinik/pratik anlamlılığın aynı şey olmadığını** açıkça göstermektedir.")
TB("İktal ve nöbet-dışı epokların Mann-Whitney U testi ile karşılaştırılması", "t_mwu")
TAB(["Öznitelik", "Medyan (iktal)", "Medyan (nöbet-dışı)", "p (Holm)", "Cliff δ", "AUC (=U/n₁n₂)", "Cohen d"],
    [[r.oznitelik, s(r.medyan_iktal, 3), s(r.medyan_nonik, 3), p(r.p_MWU_holm).replace("p ", "").replace("= ", ""),
      s(r.cliffs_delta, 3), s(r.AUC_U, 3), s(r.cohens_d, 2)] for r in T5.itertuples()],
    [4.2, 2.0, 2.3, 1.9, 1.6, 2.2, 1.6], boyut=9,
    not_metni="Öznitelikler etki büyüklüğüne (|δ|) göre sıralanmıştır. Cliff δ yorumu: |δ| < 0,147 ihmal edilebilir; < 0,33 küçük; < 0,474 orta; ≥ 0,474 büyük.")

H("4.4. Nöbet Düzeyinde Eşleştirilmiş Analiz (AS2)", 2)
P(f"Epokların bağımsız olmaması sorununu ortadan kaldırmak için her nöbetin iktal ortalaması kendi preiktal (0–5 dk önce) ortalamasıyla "
  f"karşılaştırılmıştır (n = {OZ['eslesmis_nobet_n']} nöbet; {R('t_wil')}). Çizgi uzunluğu nöbetlerin **{w_ll.artan_nobet}/{w_ll.n}**'inde arttı "
  f"(medyan artış {s(w_ll.medyan_fark, 2)} µV/örnek; Wilcoxon W = {s(w_ll.wilcoxon_W, 0)}, {p(w_ll.p_wilcoxon_holm)}; dz = {s(w_ll.cohens_dz, 2)}). "
  f"Log güç de nöbetlerin {w_g.artan_nobet}/{w_g.n}'inde arttı ({p(w_g.p_wilcoxon_holm)}; dz = {s(w_g.cohens_dz, 2)}); güç farklarının normal "
  f"dağıldığı (Shapiro-Wilk p = {s(w_g.shapiro_fark_p, 3)}) göz önüne alındığında eşleştirilmiş t testi de aynı sonucu vermiştir "
  f"(t({int(w_g.n) - 1}) = {s(w_g.paired_t, 2)}, {p(w_g.p_paired_t)}). Basıklık ise nöbetlerin {int(w_k.n - w_k.artan_nobet)}/{w_k.n}'inde azalmıştır "
  f"({p(w_k.p_wilcoxon_holm)}, Holm). Epok düzeyinde anlamlı bulunan göreli bant güçlerinin "
  + ("**hiçbiri**" if not (T6[T6.kod.str.startswith("rel_")].p_wilcoxon_holm < 0.05).any() else "çoğu")
  + " nöbet düzeyinde Holm düzeltmesi sonrası anlamlı değildir. Yani bu özniteliklerdeki epok düzeyi anlamlılık büyük ölçüde örneklem "
  "büyüklüğünden kaynaklanmaktadır.")
TB(f"Nöbet düzeyinde preiktal ve iktal ortalamaların karşılaştırılması (n = {NS['n']} nöbet)", "t_wil")
TAB(["Öznitelik", "Ort. preiktal", "Ort. iktal", "Artan nöbet", "Wilcoxon p (Holm)", "Eşl. t p", "Cohen dz"],
    [[r.oznitelik, s(r.ort_preiktal, 3), s(r.ort_iktal, 3), f"{r.artan_nobet}/{r.n}",
      p(r.p_wilcoxon_holm).replace("p ", "").replace("= ", ""), p(r.p_paired_t).replace("p ", "").replace("= ", ""),
      s(r.cohens_dz, 2)] for r in T6.itertuples()],
    [4.2, 2.1, 2.0, 1.9, 2.6, 1.9, 1.6], boyut=9)
SEK("sekil_eslesmis.png", "Her nöbette preiktal ve iktal ortalama çizgi uzunluğu (gri çizgiler aynı nöbeti birleştirir)", "s_esl", gen=9.5)

H("4.5. Nöbet Fazları Arasındaki Farklar (AS3)", 2)
ll_dunn = T8[T8.oznitelik == AD["ll"]]
ll_ns = [f"{r.grup1}–{r.grup2}" for r in ll_dunn.itertuples() if r.p_duzeltilmis >= 0.05]
tk_ns = [f"{r.group1}–{r.group2}" for r in T8b.itertuples() if not r.reject]
med = T7.set_index("kod")
FAZ_SIRA4 = ["interiktal", "preiktal", "iktal", "postiktal"]
dlt_max = max(FAZ_SIRA4, key=lambda f: med.loc["rel_delta", f"medyan_{f}"])
ent_min = min(FAZ_SIRA4, key=lambda f: med.loc["spek_entropi", f"medyan_{f}"])
P(f"Kruskal-Wallis testine göre tüm öznitelikler dört faz arasında anlamlı farklılık göstermiştir (tümü {p(T7.p_holm.max())}, Holm); "
  f"etki büyüklükleri ε² = {s(T7.epsilon2.min(), 3)}–{s(T7.epsilon2.max(), 3)} aralığındadır (en büyük {T7.sort_values('epsilon2').iloc[-1].oznitelik}). "
  f"Dunn testine göre çizgi uzunluğunda " + (", ".join(ll_ns) + " fazları arasında fark yoktur; " if ll_ns else "tüm faz çiftleri farklıdır; ")
  + f"iktal faz diğer tüm fazlardan anlamlı biçimde ayrışmaktadır. Göreli δ gücünün medyanı en yüksek {dlt_max} fazda "
  f"({s(med.loc['rel_delta', f'medyan_{dlt_max}'], 3)}), spektral entropi en düşük {ent_min} fazdadır "
  f"({s(med.loc['spek_entropi', f'medyan_{ent_min}'], 3)})" + ("; bu, literatürde tanımlanan **postiktal yavaşlama** ile uyumludur"
  if dlt_max == "postiktal" else "; postiktal yavaşlama bu örneklemde kanal ortalamasında belirgin değildir") + f" ({R('s_faz')}).")
P(f"Parametrik karşılık olarak log₁₀(LL) üzerinde yapılan tek yönlü ANOVA da anlamlıdır: F({AN['sd1']}, {tam(AN['sd2'])}) = {s(AN['F'], 1)}, "
  f"{p(AN['p'])}, η² = {s(AN['eta2'], 3)}. Levene testine göre varyanslar homojen olmadığından (W = {s(AN['levene_W'], 2)}, {p(AN['levene_p'])}) "
  f"Welch ANOVA uygulanmış ve sonuç değişmemiştir (F = {s(AN['welch_F'], 1)}, {p(AN['welch_p'])}). Tukey HSD testinde "
  + (", ".join(tk_ns) + " farkları anlamsızdır; yani ortalama düzeyde yalnızca iktal faz ayrışmaktadır. " if tk_ns else "tüm farklar anlamlıdır. ")
  + f"Bağımsız nöbetler üzerinde yapılan Friedman testi de fazlar arası farkı doğrulamıştır (χ²(3) = {s(FR['chi2'], 2)}, {p(FR['p'])}, "
  f"Kendall W = {s(FR['kendall_W'], 2)}). Parametrik ve parametrik olmayan testlerin aynı sonucu vermesi bulgunun sağlamlığını desteklemektedir.")
TB("Log₁₀(çizgi uzunluğu) için fazlara göre ortalamalar ve tek yönlü ANOVA", "t_anova")
TAB(["Faz", "n", "Ortalama", "SS", "Tukey HSD grubu"],
    [[{"interiktal": "İnteriktal", "preiktal": "Preiktal", "iktal": "İktal", "postiktal": "Postiktal"}[f], tam(AN["grup_n"][f]), s(AN["grup_ort"][f], 3), s(AN["grup_ss"][f], 3), TUKEY[f]]
     for f in ["interiktal", "preiktal", "iktal", "postiktal"]],
    [3.2, 2.2, 2.5, 2.5, 3.6],
    not_metni=f"F({AN['sd1']}, {tam(AN['sd2'])}) = {s(AN['F'], 1)}, {p(AN['p'])}, η² = {s(AN['eta2'], 3)}. Aynı harfi paylaşan gruplar arasında Tukey HSD'ye göre anlamlı fark yoktur.")
SEK("sekil_faz_kutu.png", "Nöbet fazlarına göre seçilmiş özniteliklerin kutu grafikleri", "s_faz")

H("4.6. Korelasyon Analizi", 2)
P(f"Öznitelikler arası Spearman korelasyon matrisi aşağıda verilmiştir ({R('s_kor')}). Log₁₀(LL) ile log güç arasında güçlü pozitif doğrusal ilişki "
  f"vardır (Pearson r = {s(OZ['pearson_logLL_logGuc']['r'], 2)}, {p(OZ['pearson_logLL_logGuc']['p'])}); spektral öznitelikler de birbirleriyle "
  f"yüksek düzeyde ilişkilidir. Bu durum, çok değişkenli modellerde çoklu doğrusal bağlantı riskine işaret etmektedir (Bölüm 4.10). "
  f"Etiketle nokta-iki serili korelasyon en yüksek log güç için r = {s(satir(T9b, kod='log_guc').nokta_ikiserili_r, 2)} bulunmuştur. "
  f"AUC'nin {s(ROC_G.AUC, 3)} olmasına karşın korelasyonun düşük kalması, sınıf dengesizliğinde korelasyon katsayısının ayırt edicilik "
  f"gücünü olduğundan küçük gösterdiğini; bu nedenle tanı testlerinde ROC analizinin daha uygun olduğunu göstermektedir.")
SEK("sekil_korelasyon.png", "Öznitelikler arası Spearman korelasyon matrisi", "s_kor", gen=13)

H("4.7. ROC Analizi (AS4)", 2)
P(f"Her özniteliğin tek başına bir tanı testi olarak ROC analizi sonuçları aşağıda verilmiştir ({R('t_roc')}, {R('s_auc')}). Tüm özniteliklerde "
  f"H₀: AUC = 0,5 reddedilmiştir; ancak yalnızca iki öznitelik {'“mükemmel” (AUC ≥ 0,9)' if ROC_LL.AUC >= 0.9 else '“iyi” (AUC ≥ 0,8)'} "
  f"ayırt edicilik göstermiştir: **log güç** "
  f"(AUC = {s(ROC_G.AUC, 3)}; %95 GA {ga(ROC_G.GA_alt, ROC_G.GA_ust, 3)}) ve **çizgi uzunluğu** (AUC = {s(ROC_LL.AUC, 3)}; "
  f"%95 GA {ga(ROC_LL.GA_alt, ROC_LL.GA_ust, 3)}). DeLong testine göre log gücün AUC'si çizgi uzunluğundan anlamlı derecede yüksektir "
  f"(fark = {s(DL1.fark, 3)}, z = {s(DL1.z, 2)}, {p(DL1.p)}). Spektral entropi ve basıklık gibi öznitelikler nöbette **azalan** yönde "
  f"ayırt edicidir (AUC < 0,5 olduğundan ters yönde değerlendirilmiştir).")
TB("Özniteliklerin ROC analizi sonuçları (DeLong %95 GA) ve Youden kesim noktaları", "t_roc")
TAB(["Öznitelik", "Yön", "AUC", "%95 GA", "Kesim", "Duyarlılık", "Özgüllük"],
    [[r.oznitelik, "↑" if r.yon.startswith("↑") else "↓", s(r.AUC, 3), ga(r.GA_alt, r.GA_ust, 3), s(r.youden_kesim, 3),
      yz(r.duyarlilik), yz(r.ozgulluk)] for r in T10.itertuples()],
    [4.4, 1.2, 1.6, 2.8, 1.8, 2.1, 2.1], boyut=9,
    not_metni="↑: iktal dönemde artar (test pozitif: değer ≥ kesim); ↓: iktal dönemde azalır (test pozitif: değer ≤ kesim).")
SEK("sekil_auc_orman.png", "Tek öznitelikli tanı testlerinin AUC değerleri ve %95 güven aralıkları", "s_auc", gen=13.5)
P(f"Hasta bazında incelendiğinde (Ek C) tablo heterojendir: log gücün AUC'si {int((g_auc.auc >= 0.9).sum())}/{N_HASTA} hastada 0,9'un "
  f"üzerindeyken " + ", ".join(f"{r.hasta} hastasında {s(r.auc, 3)}" for r in g_kotu.itertuples())
  + (" bulunmuştur. AUC'nin 0,5'in altına inmesi, bu hastada nöbetlerin güç **azalmasıyla** (ör. düşük voltajlı hızlı aktivite / "
     "elektrodekremental başlangıç) seyrettiğini, yani testin bu hastada **ters yönde** çalıştığını göstermektedir. "
     if (g_kotu.auc < 0.5).any() else " bulunmuştur. ")
  + "Çizgi uzunluğu ise " + ", ".join(f"{r.hasta} ({s(r.auc, 3)})" for r in ll_kotu.itertuples())
  + " hastalarında zayıf kalmıştır; kas artefaktı ve hızlı aktivite gibi nöbet dışı olaylar LL'yi artırmaktadır. Bu bulgular "
  "**hastalar arası heterojenliğin** tek bir öznitelik ve tek bir eşiğin genellenmesini zorlaştırdığını göstermekte ve öğrenilmiş, "
  "hastaya uyum sağlayan temsillere (Bölüm 4.13) gerekçe oluşturmaktadır.")
SEK("sekil_roc_oznitelik.png", "En iyi üç özniteliğin ve lojistik regresyon modelinin ROC eğrileri (örneklem içi)", "s_roc", gen=11)

H("4.8. Tanı Testi Performansı", 2)
P(f"En yüksek AUC'ye sahip log güç özniteliği “EEG güç testi” olarak tanımlanmış ve iki çalışma noktasında 2×2 tablo ölçütleri "
  f"hesaplanmıştır ({R('t_tani')}, {R('s_hist')}). **Youden kesim noktasında (log₁₀ güç ≥ {s(ty['kesim'], 2)})** test, nöbet epoklarının "
  f"{yz(ty['duyarlilik'])}'ini yakalamış (duyarlılık; %95 GA {ga(*tup(T12.duyarlilik_ga[0]), d=1, yuzde=True)}), nöbet-dışı epokların "
  f"{yz(ty['ozgulluk'])}'ini doğru biçimde negatif bulmuştur (özgüllük). PBO = {s(ty['pbo'], 2)}, testin pozitif çıkmasının nöbet olasılığını "
  f"yaklaşık {s(ty['pbo'], 0)} kat artırdığını; NBO = {s(ty['nbo'], 3)} ise negatif sonucun nöbeti güçlü biçimde dışladığını göstermektedir. "
  f"Test sonucu ile gerçek durum arasındaki ilişki anlamlıdır (χ²(1) = {tam(ty['ki2'])}, {p(ty['ki2_p'])}).")
P(f"Bununla birlikte pozitif kestirim değeri yalnızca {yz(ty['pkd'])}'dur: test pozitif çıkan her {round(1 / ty['pkd'])} epoktan yaklaşık "
  f"{round(1 / ty['pkd']) - 1}'si aslında nöbet değildir. "
  f"Ders notundaki tanımla yalancı pozitiflik oranı P(YP) = b/(a+b) = {yz(ty['yp_orani_ders'])} iken, literatürdeki yanlış pozitif oranı "
  f"FPR = 1 − özgüllük = {yz(ty['fpr'])}'dur. İki oranın bu kadar farklı olması, düşük prevalansta test pozitiflerinin çoğunun yanlış alarm "
  f"olmasından kaynaklanmaktadır. **Özgüllüğün ≥ %99 olduğu kesimde (≥ {s(t99['kesim'], 2)})** PKD {yz(t99['pkd'])}'a, PBO {s(t99['pbo'], 1)}'ya "
  f"yükselirken duyarlılık {yz(t99['duyarlilik'])}'ye düşmektedir; bu, duyarlılık ile özgüllük arasındaki kaçınılmaz **ödünleşimi** göstermektedir. "
  f"Karşılaştırma için çizgi uzunluğunun Youden kesiminde duyarlılığı {'daha yüksek' if tll['duyarlilik'] > ty['duyarlilik'] else 'daha düşük'} "
  f"({yz(tll['duyarlilik'])}), özgüllüğü ise {'daha düşüktür' if tll['ozgulluk'] < ty['ozgulluk'] else 'daha yüksektir'} ({yz(tll['ozgulluk'])}).")


def olc(r, ad, d=1, yuzde=True):
    v = r[ad]
    if yuzde:
        g = tup(r[ad + "_ga"])
        return f"{yz(v, d)} ({ga(g[0], g[1], d, yuzde=True)})"
    return s(v, d)


def oran(r, ad, d=2):
    g = tup(r[ad + "_ga"])
    return f"{s(r[ad], d)} ({ga(g[0], g[1], d)})"


g_y, g_99, l_y = T12.iloc[0], T12.iloc[1], T12.iloc[2]
TB("EEG güç testinin iki çalışma noktasında ve çizgi uzunluğunun Youden noktasında tanı testi ölçütleri (%95 GA)", "t_tani")
TAB(["Ölçüt", f"Log güç ≥ {s(g_y.kesim, 2)} (Youden)", f"Log güç ≥ {s(g_99.kesim, 2)} (Özg. ≥ %99)", f"LL ≥ {s(l_y.kesim, 2)} (Youden)"],
    [["2×2 tablo: a / b / c / d", f"{tam(g_y.a_GP)} / {tam(g_y.b_YP)} / {tam(g_y.c_YN)} / {tam(g_y.d_GN)}",
      f"{tam(g_99.a_GP)} / {tam(g_99.b_YP)} / {tam(g_99.c_YN)} / {tam(g_99.d_GN)}", f"{tam(l_y.a_GP)} / {tam(l_y.b_YP)} / {tam(l_y.c_YN)} / {tam(l_y.d_GN)}"],
     ["Duyarlılık P(D)", olc(g_y, "duyarlilik"), olc(g_99, "duyarlilik"), olc(l_y, "duyarlilik")],
     ["Özgüllük P(Ö)", olc(g_y, "ozgulluk"), olc(g_99, "ozgulluk"), olc(l_y, "ozgulluk")],
     ["Pozitif kestirim değeri (PKD)", olc(g_y, "pkd"), olc(g_99, "pkd"), olc(l_y, "pkd")],
     ["Negatif kestirim değeri (NKD)", olc(g_y, "nkd"), olc(g_99, "nkd"), olc(l_y, "nkd")],
     ["Doğruluk", olc(g_y, "dogruluk"), olc(g_99, "dogruluk"), olc(l_y, "dogruluk")],
     ["Pozitif benzerlik oranı (PBO)", oran(g_y, "pbo"), oran(g_99, "pbo", 1), oran(l_y, "pbo")],
     ["Negatif benzerlik oranı (NBO)", oran(g_y, "nbo", 3), oran(g_99, "nbo", 3), oran(l_y, "nbo", 3)],
     ["Tanısal odds oranı (DOR)", oran(g_y, "dor", 1), oran(g_99, "dor", 1), oran(l_y, "dor", 1)],
     ["Göreli risk (GR)", oran(g_y, "goreli_risk", 1), oran(g_99, "goreli_risk", 1), oran(l_y, "goreli_risk", 1)],
     ["Atfedilen risk (AR)", s(g_y.atfedilen_risk, 3), s(g_99.atfedilen_risk, 3), s(l_y.atfedilen_risk, 3)],
     ["Youden J", s(g_y.youden_j, 3), s(g_99.youden_j, 3), s(l_y.youden_j, 3)],
     ["Cohen κ", s(g_y.kappa, 3), s(g_99.kappa, 3), s(l_y.kappa, 3)],
     ["P(YP) = b/(a+b) (ders tanımı)", yz(g_y.yp_orani_ders), yz(g_99.yp_orani_ders), yz(l_y.yp_orani_ders)],
     ["FPR = 1 − P(Ö) (literatür)", yz(g_y.fpr), yz(g_99.fpr), yz(l_y.fpr)]],
    [4.6, 3.9, 3.9, 3.6], hiza=["L", "C", "C", "C"], boyut=9,
    not_metni=f"n = {tam(N_EP)} epok, örneklem prevalansı {yz(OZ['orneklem_prevalansi'], 2)}. Oranlar için Wilson, PBO/NBO/DOR/GR için log yöntemiyle güven aralığı.")
SEK("sekil_ll_histogram.png", "Log güç özniteliğinin sınıflara göre dağılımı ve iki kesim noktası", "s_hist", gen=14)
P(f"**Örneklem büyüklüğü yeterliliği:** Duyarlılığı 0,90 ± 0,05 hassasiyetle (%95 güven) tahmin etmek için en az {OB['n_iktal_gerekli']} iktal epok, "
  f"özgüllüğü 0,95 ± 0,02 hassasiyetle tahmin etmek için en az {OB['n_nonik_gerekli']} nöbet-dışı epok gerekmektedir [@buderer1996]. "
  f"Çalışmada {tam(OB['n_iktal_mevcut'])} iktal ve {tam(OB['n_nonik_mevcut'])} nöbet-dışı epok bulunduğundan epok düzeyindeki kestirimler için "
  f"örneklem yeterlidir. Ancak hasta sayısı ({N_HASTA}) genellenebilirlik açısından sınırlıdır (Bölüm 5.6).")

H("4.9. Prevalansın Kestirim Değerlerine Etkisi", 2)
P(f"Örneklemdeki iktal oranı ({yz(OZ['orneklem_prevalansi'], 2)}), yalnızca nöbet içeren kayıtlar seçildiği için gerçek nöbet yükünden "
  f"({yz(OZ['nobet_yuku_tum'], 2)}) yaklaşık {s(OZ['orneklem_prevalansi'] / OZ['nobet_yuku_tum'], 1)} kat yüksektir. Bayes teoremi ile hesaplanan "
  f"kestirim değerleri aşağıda verilmiştir ({R('t_prev')}, {R('s_prev')}). Gerçek prevalansta Youden kesimiyle PKD {yz(prev['youden'][k_gercek]['pkd'])}'a, "
  f"özgüllüğü %99 olan kesimle bile {yz(prev['ozgulluk99'][k_gercek]['pkd'])}'a düşmektedir. Buna karşın NKD, gerçekçi düşük prevalanslarda "
  f"(gerçek nöbet yükü ve bu örneklem) %{s(100 * min(prev['youden'][k_gercek]['nkd'], prev['youden'][k_orn]['nkd']), 1)}'in üzerindedir; "
  f"prevalans arttıkça (ör. %50 dengeli örneklemde {yz(prev['youden']['0.5000']['nkd'])}) NKD de düşmektedir. Epok düzeyinde Youden kesimi "
  f"saatte yaklaşık {s(OZ['yanlis_alarm_saat_epok']['youden'], 0)} yanlış pozitif epok üretmektedir.")
TB("Farklı prevalans senaryolarında pozitif ve negatif kestirim değerleri", "t_prev")
sen = [(k_gercek, "Gerçek nöbet yükü"), (k_orn, "Bu örneklem"), ("0.1000", "Yüksek riskli izlem"), ("0.5000", "Dengeli örneklem")]
TAB(["Senaryo", "Prevalans", "PKD (Youden)", "NKD (Youden)", "PKD (Özg. ≥ %99)", "NKD (Özg. ≥ %99)"],
    [[ad, yz(float(k), 2), yz(prev["youden"][k]["pkd"]), yz(prev["youden"][k]["nkd"], 2), yz(prev["ozgulluk99"][k]["pkd"]),
      yz(prev["ozgulluk99"][k]["nkd"], 2)] for k, ad in sen],
    [3.8, 2.0, 2.4, 2.4, 2.7, 2.7], boyut=9.5)
SEK("sekil_prevalans.png", "Prevalansa bağlı olarak pozitif ve negatif kestirim değerlerinin değişimi", "s_prev", gen=14)

H("4.10. Çok Değişkenli Lojistik Regresyon", 2)
vif0 = OZ["vif_gecmis"][0]
vif_ilk3 = sorted(vif0, key=vif0.get, reverse=True)[:3]
AD_LOG = {**AD, "ll_log": "log LL"}
P(f"Başlangıçtaki {len(vif0)} aday değişkende VIF değerleri {s(max(vif0.values()), 0)}'ya kadar yükselmiştir "
  f"(ör. {', '.join(AD_LOG.get(k, k) for k in vif_ilk3)}). VIF tabanlı eleme sonucunda "
  f"{len(OZ['vif_secilen'])} değişken kalmış ve tümünün VIF değeri {s(max(OZ['vif_son'].values()), 2)}'nin altına inmiştir. Model istatistiksel olarak "
  f"anlamlıdır (olabilirlik oranı χ²({LR['LR_sd']}) = {s(LR['LR_ki2'], 1)}, {p(LR['LR_p'])}; McFadden R² = {s(LR['mcfadden_R2'], 3)}). "
  f"Hosmer-Lemeshow testi {'anlamlıdır' if LR['HL_p'] < 0.05 else 'anlamlı değildir'} (χ²({LR['HL_sd']}) = {s(LR['HL'], 2)}, {p(LR['HL_p'])})"
  + ("; çok büyük örneklemde bu testin küçük kalibrasyon sapmalarını bile yakaladığı bilinmektedir" if LR['HL_p'] < 0.05 else "; model iyi kalibre edilmiştir")
  + f". Sonuçlar aşağıda verilmiştir ({R('t_lr')}, {R('s_or')}).")
lr_rows = [[r.degisken, s(r.B, 3), s(r.SH, 3), s(r.Wald_z, 2), p(r.p).replace("p ", "").replace("= ", ""),
            f"{s(r.OR, 2)} ({ga(r.OR_GA_alt, r.OR_GA_ust, 2)})", "–" if pd.isna(r.VIF) else s(r.VIF, 2)]
           for r in T13.itertuples() if r.kod != "const"]
TB("Çok değişkenli lojistik regresyon sonuçları (bağımsız değişkenler standartlaştırılmıştır)", "t_lr")
TAB(["Değişken", "B", "SH", "Wald z", "p", "OR (%95 GA) / 1 SS", "VIF"], lr_rows, [4.0, 1.6, 1.4, 1.7, 1.8, 3.6, 1.4], boyut=9,
    not_metni=f"n = {tam(LR['n'])}; −2LL = {s(-2 * LR['log_olabilirlik'], 1)}; AIC = {s(LR['AIC'], 1)}; örneklem içi AUC = {s(LR['auc_orneklem_ici']['auc'], 3)} "
              f"({ga(LR['auc_orneklem_ici']['ga_alt'], LR['auc_orneklem_ici']['ga_ust'], 3)}).")
or_g = satir(T13, kod="log_guc")
P(f"Log güçteki 1 standart sapmalık artış, diğer değişkenler sabitken bir epokun iktal olma odds'unu {s(or_g.OR, 1)} kat artırmaktadır "
  f"(%95 GA {ga(or_g.OR_GA_alt, or_g.OR_GA_ust, 1)}). Basıklıktaki artış ise odds'u {'azaltmaktadır' if satir(T13, kod='basiklik').OR < 1 else 'artırmaktadır'} "
  f"(OR = {s(satir(T13, kod='basiklik').OR, 2)}); bu, nöbet sırasında genlik dağılımının daha düzgün (ritmik) hale gelmesiyle uyumludur. "
  f"Modelin örneklem içi AUC'si ({s(LR['auc_orneklem_ici']['auc'], 3)}), tek başına log güçten ({s(ROC_G.AUC, 3)}) "
  f"{'yalnızca biraz yüksektir; yani ek değişkenlerin ayırt ediciliğe katkısı sınırlıdır' if LR['auc_orneklem_ici']['auc'] - ROC_G.AUC < 0.03 else 'belirgin biçimde yüksektir'}. "
  f"Hasta sabit etkileri eklendiğinde model anlamlı biçimde iyileşmiştir (olabilirlik oranı "
  f"χ²({OZ['lojistik_hasta_etkisi']['sd']}) = {s(OZ['lojistik_hasta_etkisi']['LR_ki2'], 1)}, {p(OZ['lojistik_hasta_etkisi']['p'])}); bu, hastalar arasında taban EEG düzeyinin farklı "
  f"olduğunu ve bir **hasta-içi normalizasyon** gereksinimini göstermektedir.")
SEK("sekil_lojistik_or.png", "Lojistik regresyonda odds oranları ve %95 güven aralıkları (log ölçek)", "s_or", gen=12.5)

H("4.11. Alternatif Yöntemlerin Görülmemiş Hastalarda Karşılaştırılması (AS5)", 2)
P(f"Beş yöntemin ham ve hasta-içi normalize özniteliklerle hasta-dışarıda-bırak doğrulamasındaki sonuçları aşağıda "
  f"verilmiştir ({R('t_model')}, {R('s_model')}). Dengeli doğruluğa göre en iyi sonucu **hasta-içi normalize tek eşik** yöntemi vermiştir (AUC = {s(EN.AUC_havuz, 3)}, "
  f"duyarlılık {yz(EN.duyarlilik)}, özgüllük {yz(EN.ozgulluk)}, dengeli doğruluk {yz(EN.dengeli_dogruluk)}). Normalize lojistik regresyon çok "
  f"yakın bir performans göstermiştir (AUC = {s(LRN.AUC_havuz, 3)}, dengeli doğruluk {yz(LRN.dengeli_dogruluk)}). Rastgele orman, SVM ve YSA "
  f"gibi daha karmaşık modeller görülmemiş hastalarda daha düşük başarı göstermiştir (AUC {s(T14[T14.model.isin(['Rastgele orman', 'SVM (RBF)', 'YSA (MLP)'])].AUC_havuz.min(), 3)}–"
  f"{s(T14[T14.model.isin(['Rastgele orman', 'SVM (RBF)', 'YSA (MLP)'])].AUC_havuz.max(), 3)}). Hasta-içi normalizasyon tüm modellerde özgüllüğü artırmıştır.")
P(f"DeLong testine göre normalize tek eşiğin AUC'si, ham tek eşik dışındaki tüm yöntemlerden anlamlı derecede yüksektir (tümü {p(T15[T15.model_2 != mc_ham.model_2].delong_p_holm.max())}, Holm); "
  f"ham ve normalize tek eşik arasında AUC farkı anlamlı değildir ({p(mc_ham.delong_p_holm)}). Öte yandan McNemar testine göre normalize lojistik "
  f"regresyon epok düzeyinde biraz daha az hata yapmaktadır (b = {int(mc_lr.mcnemar_b)}, c = {int(mc_lr.mcnemar_c)}, {p(mc_lr.mcnemar_p_holm)}). "
  f"Yani “en iyi yöntem” seçilen ölçüte (sıralama başarısı mı, belirli bir eşikteki hata mı) göre değişmektedir; pratikte iki yöntem eşdeğer kabul edilebilir.")
TB("Hasta-dışarıda-bırak doğrulamasında yöntemlerin karşılaştırılması", "t_model")
mrows = []
for r in T14.itertuples():
    mrows.append([r.model, "Norm." if r.oznitelik_olcekleme.startswith("Hasta") else "Ham", s(r.AUC_havuz, 3), yz(r.duyarlilik),
                  yz(r.ozgulluk), yz(r.pkd), yz(r.dengeli_dogruluk), f"{int(round(r.olay_duyarliligi * 24))}/24",
                  s(r.medyan_gecikme_sn, 1), s(r.yanlis_alarm_24s, 0)])
en_i = int(np.where(T14.anahtar == SO["en_iyi_model"])[0][0])
TAB(["Yöntem", "Ölçek", "AUC", "Duyarl.", "Özgül.", "PKD", "Dengeli doğr.", "Nöbet tespit", "Gecikme (sn)", "YA / 24 sa"],
    mrows, [2.9, 1.4, 1.2, 1.5, 1.5, 1.4, 1.6, 1.5, 1.6, 1.4], boyut=8.5, kalin_satirlar=(en_i,),
    not_metni="Norm.: hasta-içi normalize öznitelikler. Kalın satır: dengeli doğruluğa göre en iyi yöntem. Gecikme: medyan tespit gecikmesi. YA: yanlış alarm.")
SEK("sekil_model_karsilastirma.png", "Yöntemlerin görülmemiş hastalardaki performansı (boş daire: ham, dolu daire: hasta-içi normalize öznitelikler)", "s_model")
P(f"Hasta bazında sonuçlar aşağıda verilmiştir ({R('t_hasta_sonuc')}). En iyi yöntem her hastada AUC > 0,94 sağlamış ve tüm nöbetleri yakalamıştır; "
  "en düşük duyarlılık, en uzun nöbetlere sahip chb08 hastasında gözlenmiştir.")
TB("En iyi yöntemin hasta bazında sonuçları", "t_hasta_sonuc")
TAB(["Test hastası", "AUC", "Duyarlılık", "Özgüllük", "PKD", "Nöbet tespit", "Medyan gecikme (sn)", "YA / saat"],
    [[r.hasta, s(r.AUC, 3), yz(r.duyarlilik), yz(r.ozgulluk), yz(r.pkd), f"{r.tespit}/{r.nobet}", s(r.medyan_gecikme_sn, 1),
      s(r.yanlis_alarm_saat, 1)] for r in T16.itertuples()],
    [2.4, 1.6, 2.0, 2.0, 1.7, 1.8, 2.6, 1.9], boyut=9.5)
SEK("sekil_karisiklik.png", "En iyi yöntemin karışıklık matrisi (4 test katmanının birleşimi; satır yüzdeleri)", "s_kar", gen=8.5)

H("4.12. Olay (Nöbet) Düzeyinde Değerlendirme", 2)
P(f"Olay düzeyinde en iyi yöntem {int(round(EN.olay_duyarliligi * 24))} nöbetin tamamını yakalamıştır (olay duyarlılığı "
  f"{yz(EN.olay_duyarliligi, 0)}; Wilson %95 GA %86,2–100). Medyan tespit gecikmesi {s(EN.medyan_gecikme_sn, 1)} sn (ÇAA "
  f"{s(EN.gecikme_q1, 1)}–{s(EN.gecikme_q3, 1)}) olmuştur. Ancak Youden eşiğinde 24 saatte {s(EN.yanlis_alarm_24s, 0)} yanlış alarm "
  f"(saatte ≈ {s(EN.yanlis_alarm_24s / 24, 1)}) oluşmuştur; bu değer klinik sistemler için bildirilen aralığın (saatte 0,1–5) üzerindedir "
  f"[@baumgartner2018]. Ödünleşim eğrisi ({R('s_odun')}), eşik yükseltildiğinde yanlış alarmların hızla azaldığını göstermektedir: tüm nöbetleri "
  f"yakalamaya devam ederek yanlış alarm sayısı 24 saatte {s(pareto.yanlis_alarm_24s, 0)}'e (medyan gecikme {s(pareto.medyan_gecikme_sn, 0)} sn), "
  f"nöbetlerin %{s(100 * p80.olay_duyarliligi, 0)}'ini yakalayarak 24 saatte {s(p80.yanlis_alarm_24s, 0)}'ye indirilebilmektedir. Bu sonuç, "
  f"epok düzeyinde optimal olan Youden eşiğinin klinik (olay düzeyi) kullanım için optimal olmadığını göstermektedir.")
SEK("sekil_zaman_cizgisi.png", "Örnek kayıt (chb03_02): log güç ve model skoru; turuncu alan uzman işaretli nöbet, üçgenler alarmlar", "s_zaman")
SEK("sekil_olay_odunlesim.png", "Olay düzeyinde nöbet duyarlılığı ile 24 saatteki yanlış alarm sayısı arasındaki ödünleşim", "s_odun", gen=12.5)

# ===========================================================================
# 5. TARTIŞMA
# ===========================================================================
H("5. TARTIŞMA", yeni=True)
H("5.1. Temel Bulguların Yorumu", 2)
P("Bu çalışmada, nöbeti ayırt etmede en güçlü bilgiyi genlik/enerji tabanlı özniteliklerin (log güç ve çizgi uzunluğu) taşıdığı "
  "bulunmuştur. Bu sonuç, otomatik tespitin ilk çalışmalarından beri kullanılan genlik kriterleri [@gotman1982] ve çizgi uzunluğu "
  "yaklaşımıyla [@esteller2001] uyumludur. Frekans tabanlı özniteliklerin etkisinin küçük kalması ise iki nedene bağlanabilir: (i) "
  "pediatrik nöbetlerin bir kısmı yavaş (δ) bir kısmı hızlı ritimlerle seyretmekte, dolayısıyla farklı yönlerdeki değişimler birbirini "
  "dengelemektedir; (ii) öznitelikler 18 kanalın ortalaması alınarak hesaplandığından, odaksal (fokal) nöbetlerdeki bölgesel değişimler seyrelmektedir.")
P("Faz analizi fizyolojik açıdan anlamlı bir tablo ortaya koymuştur: iktal dönemde genlik belirgin biçimde artmakta, postiktal dönemde "
  "ise δ gücü artıp spektral entropi azalarak “postiktal yavaşlama” görülmektedir. Preiktal dönem ile postiktal dönemin çizgi uzunluğu "
  "açısından ayırt edilememesi, nöbet tespitinde nöbet sonrası dönemin önemli bir “zor negatif” kaynağı olduğunu göstermektedir.")
H("5.2. İstatistiksel Anlamlılık ve Klinik Anlamlılık", 2)
P(f"Epok düzeyinde n = {tam(N_EP)} olduğundan 12 öznitelikten {anlamli_iki}'si anlamlı bulunmuş; oysa yalnızca 2'sinin etki büyüklüğü büyüktür. "
  f"Daha da önemlisi, aynı analiz bağımsız birim olan nöbetler (n = 24) üzerinde tekrarlandığında yalnızca 3 öznitelik anlamlı kalmıştır. "
  f"Komşu epoklar birbirine bağımlı olduğundan, epok düzeyindeki p değerleri bağımsız gözlem varsayımını ihlal etmekte ve olduğundan küçük "
  f"çıkmaktadır (sözde tekrarlama). Bu nedenle bu çalışmada etki büyüklükleri, güven aralıkları ve nöbet düzeyi testler birlikte raporlanmıştır. "
  f"Benzer şekilde, nokta-iki serili korelasyonun düşük (r ≈ 0,3) fakat AUC'nin çok yüksek (≈ 0,97) olması, dengesiz sınıflarda "
  f"korelasyonun yanıltıcı olabileceğini göstermektedir.")
H("5.3. Literatürle Karşılaştırma", 2)
P(f"Görülmemiş hastalarda tüm nöbetlerin medyan {s(EN.medyan_gecikme_sn, 1)} sn gecikmeyle yakalanması, hastaya özgü SVM ile bildirilen %96 "
  f"duyarlılık ve 3 sn gecikme [@shoeb2010] ile karşılaştırılabilir düzeydedir. Ancak yanlış alarm sayısı (24 saatte {s(EN.yanlis_alarm_24s, 0)}) "
  f"hastaya özgü yaklaşımın (24 saatte ≈ 2) çok üzerindedir. Bunun nedeni, yöntemimizin hasta için özel eğitim gerektirmeyen genel bir yöntem "
  f"olması ve yalnızca tek bir özniteliğe dayanmasıdır. Ali ve arkadaşlarının sürekli kayıtlarda hasta-dışarıda-bırak doğrulamasıyla bildirdiği "
  f"%75,3 duyarlılık [@ali2024] ile karşılaştırıldığında bizim daha yüksek duyarlılığımızın bir kısmı, yalnızca nöbet içeren kayıtların "
  f"kullanılmasından ve 4 hastalık küçük örneklemden kaynaklanıyor olabilir. Bonn veri setinde bildirilen çok yüksek doğruluklar [@acharya2018] "
  f"ise seçilmiş kısa segmentlere dayandığından gerçek klinik koşullara doğrudan aktarılamaz [@abbasi2019].")
H("5.4. Prevalans Sorunu ve Klinik Yorum", 2)
P(f"Çalışmanın en önemli klinik mesajı, yüksek duyarlılık ve özgüllüğe rağmen düşük prevalansta pozitif kestirim değerinin dramatik "
  f"biçimde düşmesidir. Nöbetler toplam kayıt süresinin yalnızca {yz(OZ['nobet_yuku_tum'], 2)}'sini oluşturduğundan, özgüllük %99 olsa bile "
  f"alarmların yalnızca yaklaşık {yz(prev['ozgulluk99'][k_gercek]['pkd'], 0)}'si gerçek nöbettir. Buna karşın NKD %99'un üzerindedir. Dolayısıyla "
  f"geliştirilen test, tek başına tanı koyan bir araç olarak değil, uzun kayıtlarda **“nöbet olmayan bölümleri güvenle eleyen” bir tarama/önceliklendirme "
  f"aracı** olarak değerlendirilmelidir. Bu yaklaşım, nörologun inceleme süresini azaltabilir; nihai karar uzmanda kalmalıdır.")
H("5.5. Alternatif Çözümler ve Farklı Görüşler", 2)
M("**Basit model mi, karmaşık model mi?** Bulgularımızda tek eşik yöntemi, rastgele orman, SVM ve YSA'dan daha iyi genellenmiştir. "
  "Yalnızca 4 hastayla eğitilen karmaşık modeller hastaya özgü örüntüleri ezberlemekte (aşırı öğrenme) ve yeni hastaya aktarılamamaktadır. "
  "Öte yandan binlerce hastalık derlemlerde [@shah2018] derin öğrenmenin daha başarılı olduğunu bildiren çalışmalar vardır [@shoeibi2021]; "
  "yani sonuç veri büyüklüğüne bağlıdır ve “karmaşık model her zaman daha iyidir” görüşü bu ölçekte desteklenmemiştir.")
M("**Hastaya özgü mü, genel mi?** Hastaya özgü modeller çok az yanlış alarm üretir [@shoeb2010] ancak her hasta için önceden kaydedilmiş "
  "nöbet gerektirir. Genel modeller yeni hastaya hemen uygulanabilir fakat heterojenlikten etkilenir. Bu çalışmada önerilen **etiket "
  "gerektirmeyen hasta-içi normalizasyon**, iki yaklaşım arasında pratik bir orta yol sunmuş ve tüm modellerde özgüllüğü artırmıştır.")
M("**Hangi eşik?** Youden indeksi duyarlılık ve özgüllüğe eşit ağırlık verir. Klinikte kaçırılan bir nöbetin maliyeti (ör. düşme, "
  "SUDEP riski) ile yanlış alarmın maliyeti (alarm yorgunluğu) farklıdır. Ödünleşim eğrisi, eşiğin kullanım amacına göre (izleme ünitesi, "
  "evde izlem) maliyet-fayda analiziyle seçilmesi gerektiğini göstermektedir.")
M("**Hangi başarı ölçütü?** AUC, tüm eşiklerdeki sıralama başarısını özetler; ancak dengesiz veride klinik başarıyı yansıtmayabilir. "
  "Bu nedenle PKD, olay düzeyi duyarlılık ve 24 saatteki yanlış alarm sayısının birlikte raporlanması gerektiği görüşü [@beniczky2018, @dan2024] "
  "bulgularımızla desteklenmiştir: AUC'ye göre ve hata oranına göre “en iyi” yöntem farklı çıkmıştır.")
M("**Farklı veri kaynakları:** ILAE-IFCN kılavuzu, jeneralize tonik-klonik nöbetlerde ivmeölçer, EMG gibi giyilebilir sensörleri önermektedir "
  "[@beniczky2021]. EEG tabanlı yaklaşım ile çok modlu (EEG + kalp hızı + hareket) yaklaşımların birleştirilmesi yanlış alarmları azaltabilir.")
M("**Parametrik ve parametrik olmayan yaklaşım:** Normallik reddedildiği için parametrik olmayan testler birincil seçilmiş, log dönüşüm "
  "sonrası ANOVA ve Tukey ile tutarlılık sınanmıştır. İki yaklaşımın aynı sonucu vermesi bulguların yöntem seçiminden bağımsız olduğunu göstermektedir.")
H("5.6. Sınırlılıklar", 2)
for m in ["**Küçük ve seçilmiş örneklem:** Yalnızca 4 pediatrik hasta ve onların nöbet içeren kayıtları kullanılmıştır; sonuçlar yetişkinlere ve tüm nöbet tiplerine genellenemez. LOPO doğrulaması yalnızca 4 katmandan oluşmaktadır.",
          f"**Prevalans yanlılığı:** Örneklem prevalansı ({yz(OZ['orneklem_prevalansi'], 2)}) gerçek nöbet yükünün yaklaşık 6 katıdır; bu, PKD ve yanlış alarm oranlarını etkiler. Bölüm 4.9'da Bayes düzeltmesi ile bu etki nicel olarak gösterilmiştir.",
          "**Bağımlı gözlemler:** Epoklar zamansal olarak bağımlıdır; bu nedenle epok düzeyi p değerleri ihtiyatla yorumlanmalıdır (nöbet düzeyi analizler bu sorunu kısmen giderir).",
          f"**Artefakt ayıklaması yapılmamıştır:** Kas ve hareket artefaktları yanlış alarmların önemli bir kaynağıdır ({R('s_zaman')}).",
          "**Kanal ortalaması:** Odaksal nöbetlerin bölgesel bilgisi kaybolmuştur.",
          "**Referans standart:** Nöbet sınırları tek bir uzman işaretlemesine dayanmaktadır; yorumcular arası uyum bilinmemektedir.",
          "**Ödünleşim eğrisindeki eşikler** havuzlanmış veride belirlenmiştir; bu nedenle bu eğri iyimser bir üst sınır olarak yorumlanmalıdır."]:
    M(m)

# ===========================================================================
# 6. SONUÇ VE ÖNERİLER
# ===========================================================================
H("6. SONUÇ VE ÖNERİLER", yeni=True)
H("6.1. Sonuç", 2)
P("Bu proje, otomatik epileptik nöbet tespitini tıbbi istatistiğin tanı testi çerçevesinde değerlendirmiş ve araştırma sorularına şu yanıtları vermiştir:")
for m in [f"**AS1:** İktal ve nöbet-dışı epoklar arasında 12 öznitelikten {anlamli_iki}'i istatistiksel olarak farklıdır; ancak yalnızca log güç ve çizgi uzunluğunda etki büyüklüğü büyüktür.",
          f"**AS2:** Log güç ve çizgi uzunluğu nöbetlerin tamamında (24/24) nöbet öncesi tabana göre artmıştır; basıklık azalmıştır. Göreli bant güçlerindeki değişimler nöbet düzeyinde anlamlı değildir.",
          f"**AS3:** Öznitelikler dört faz arasında farklıdır; iktal dönem genlik artışı, postiktal dönem ise δ yavaşlaması ile karakterizedir.",
          f"**AS4:** Log güç, AUC = {s(ROC_G.AUC, 3)} ile mükemmel ayırt edicilik gösteren bir tanı testidir (Youden kesiminde duyarlılık {yz(ty['duyarlilik'])}, özgüllük {yz(ty['ozgulluk'])}, PBO {s(ty['pbo'], 1)}).",
          f"**AS5:** Görülmemiş hastalarda karmaşık modeller tek eşikten daha iyi değildir; hasta-içi normalize tek eşik ve lojistik regresyon en iyi sonuçları vermiştir. Tüm nöbetler yakalanmış, ancak yanlış alarm sayısı klinik kullanım için yüksektir.",
          f"Gerçek prevalansta PKD {yz(prev['youden'][k_gercek]['pkd'])}'a düştüğünden yöntem, nöbet olmayan bölümleri güvenle eleyen (NKD > %99) bir tarama ve önceliklendirme aracı olarak değerlendirilmelidir."]:
    M(m)
H("6.2. Gelecek Çalışmalar İçin Öneriler", 2)
for m in ["**Örneklemin genişletilmesi:** CHB-MIT'in 23 hastasının tamamı ve nöbet içermeyen sürekli kayıtlar kullanılarak gerçek prevalansta değerlendirme yapılması; Siena veya TUH gibi bağımsız veri setlerinde dış doğrulama [@shah2018].",
          "**Kanal bazlı ve uzamsal öznitelikler:** Kanal ortalaması yerine kanalların en büyük değeri veya uzamsal örüntüler kullanılarak odaksal nöbetlerin daha iyi yakalanması.",
          "**Artefakt ayıklama:** Bağımsız bileşen analizi (ICA) veya artefakt sınıflandırıcıları ile kas/hareket kaynaklı yanlış alarmların azaltılması.",
          "**Zamansal bağlam:** Ardışık epokları birlikte değerlendiren saklı Markov modelleri veya tekrarlayan sinir ağlarıyla olay düzeyi kararların iyileştirilmesi.",
          "**Maliyet duyarlı eşik seçimi:** Karar eğrisi analizi ile kaçırılan nöbet ve yanlış alarm maliyetlerinin açıkça modellenmesi.",
          "**Hastaya özgü kalibrasyon:** Hastanın ilk birkaç nöbetiyle eşiğin güncellenmesi (Bayesçi güncelleme) ve hastanın kendi nöbet sıklığına göre PKD'nin yeniden hesaplanması.",
          "**Klinik entegrasyon:** Yöntemin hastane bilgi sistemine (HBYS) HL7/FHIR standartlarıyla entegre edilen bir karar destek modülü olarak, ileriye dönük bir çalışmada nörolog inceleme süresine etkisinin ölçülmesi."]:
    M(m)

# ===========================================================================
# KAYNAKLAR
# ===========================================================================
H("KAYNAKLAR", yeni=True)
for i, k in enumerate(K.sira, 1):
    par = paragraf(doc, f"[{i}]  {KAYNAKLAR[k]}", hiza=J.LEFT, boyut=10.5, sonra=4, satir_tek=True)
    par.paragraph_format.left_indent = Cm(0.9)
    par.paragraph_format.first_line_indent = Cm(-0.9)
kullanilmayan = set(KAYNAKLAR) - set(K.sira)

# ===========================================================================
# EKLER
# ===========================================================================
H("EKLER", yeni=True)
H("Ek A. Tüm Özniteliklerin Tanımlayıcı İstatistikleri", 2)
TB("Tüm özniteliklerin sınıflara göre tanımlayıcı istatistikleri", "t_ekA")
rows = []
for r in T3.itertuples():
    rows.append([r.oznitelik if r.grup == "İktal" else "", r.grup, f"{s(r.ortalama, 3)} ± {s(r.ss, 3)}", s(r.medyan, 3),
                 f"{s(r.q1, 3)}–{s(r.q3, 3)}", f"{s(r.min, 2)}–{s(r.max, 2)}", s(r.carpiklik, 2), s(r.basiklik, 2)])
TAB(["Öznitelik", "Grup", "Ort ± SS", "Medyan", "ÇAA", "Min–Maks", "Çarp.", "Bas."], rows,
    [3.6, 1.9, 2.6, 1.5, 2.3, 2.3, 1.1, 1.1], boyut=8)
H("Ek B. Normallik Testleri", 2)
TB("Shapiro-Wilk (n = 500 alt örneklem) ve Lilliefors testleri", "t_ekB")
TAB(["Öznitelik", "Grup", "Shapiro-Wilk W", "p", "Lilliefors D", "p", "Normal mi?"],
    [[r.oznitelik if r.grup == "İktal" else "", r.grup, s(r.shapiro_W, 3), p(r.shapiro_p).replace("p ", "").replace("= ", ""),
      s(r.lilliefors_D, 3), p(r.lilliefors_p).replace("p ", "").replace("= ", ""), r.normal_mi] for r in T4.itertuples()],
    [3.9, 2.0, 2.2, 1.8, 2.0, 1.8, 2.0], boyut=8.5)
H("Ek C. Hasta Bazında ROC Analizi", 2)
TB("Log güç ve çizgi uzunluğunun hasta bazında AUC değerleri", "t_ekC")
TAB(["Hasta", "Öznitelik", "AUC (%95 GA)", "İktal n", "Nöbet-dışı n", "Medyan (nöbet-dışı)", "Medyan (iktal)"],
    [[r.hasta, r.oznitelik, f"{s(r.auc, 3)} ({ga(r.ga_alt, r.ga_ust, 3)})", r.n_iktal, tam(r.n_nonik), s(r.medyan_nonik, 2),
      s(r.medyan_iktal, 2)] for r in T11b.itertuples()],
    [1.6, 3.8, 3.2, 1.4, 2.0, 2.2, 1.8], boyut=9)
H("Ek D. Hasta × Faz Kontenjans Tablosu", 2)
TB("Hastalara ve nöbet fazlarına göre epok sayıları", "t_ekD")
TAB(["Hasta", "İnteriktal", "Preiktal", "İktal", "Postiktal", "Ara", "Toplam"],
    [[r.hasta.capitalize() if r.hasta == "toplam" else r.hasta, tam(r.interiktal), tam(r.preiktal), tam(r.iktal), tam(r.postiktal),
      tam(r.ara), tam(r.toplam)] for r in T2.itertuples()],
    [2.4, 2.2, 2.0, 1.8, 2.0, 1.8, 2.0], kalin_satirlar=(len(T2) - 1,))
H("Ek E. Yazılım, Dosya Yapısı ve Tekrarlanabilirlik", 2)
P("Tüm analizler açık kaynak Python kodu ile yapılmış olup proje klasöründeki “kod” dizininde yer almaktadır. Rastgele işlemlerde sabit "
  "tohum değerleri kullanılmıştır; aynı veri ile kodların sırasıyla çalıştırılması rapordaki tüm tablo ve şekilleri yeniden üretir.")
TAB(["Dosya", "İşlev"],
    [["kod/ortak.py", "Yollar, sabitler, kanal listesi, renk paleti, özet dosyası okuyucu"],
     ["kod/01_oznitelik_cikarimi.py", "EDF okuma, filtreleme, epoklama, 12 öznitelik, faz etiketleme"],
     ["kod/istatistik_araclari.py", "Wilson GA, 2×2 tanı ölçütleri, DeLong, Dunn, Holm, Hosmer-Lemeshow, McNemar"],
     ["kod/02_istatistik_analizi.py", "Tanımlayıcı istatistik, hipotez testleri, ROC, tanı testi, prevalans, lojistik regresyon"],
     ["kod/03_siniflandirma.py", "Hasta-dışarıda-bırak model karşılaştırması ve olay düzeyi değerlendirme"],
     ["kod/04_eeg_ve_akis_sekilleri.py", "Örnek EEG ve iş akışı şekilleri"],
     ["kod/05_rapor_olustur.py", "Bu raporun tablolardan otomatik üretilmesi"],
     ["sonuclar/, sekiller/", "Tüm ara tablolar (CSV/JSON) ve şekiller (PNG)"]],
    [5.6, 10.4], hiza=["L", "L"], boyut=9.5)
H("Ek F. Grup İçi İş Bölümü", 2)
P("Aşağıdaki tablo öneri niteliğindedir; grup üyeleri gerçek katkılarına göre düzenlemelidir.")
TAB(["Görev"] + [f"{ad}\n({no})" for ad, no in UYELER],
    [["Literatür taraması", "EEG'de nöbet, veri setleri", "Klasik öznitelikler, tanı testi ve ROC",
      "Makine öğrenmesi, klinik standartlar"],
     ["Veri hazırlama ve öznitelik çıkarımı", "✓", "", ""],
     ["Tanımlayıcı istatistik ve normallik", "✓", "", ""],
     ["Hipotez testleri (MWU, Wilcoxon, KW, ANOVA, Friedman)", "", "✓", ""],
     ["ROC, tanı testi ve prevalans analizi", "", "✓", ""],
     ["Lojistik regresyon ve model karşılaştırması", "", "", "✓"],
     ["Olay (nöbet) düzeyinde değerlendirme", "", "", "✓"],
     ["Rapor yazımı", "Özet, Bölüm 1, 3.1–3.5, 4.1–4.2", "Bölüm 2, 3.6.1–3.6.4, 4.3–4.9",
      "Bölüm 3.6.5–3.7, 4.10–4.12, 5, 6"],
     ["Sunum", "Slayt 1–6", "Slayt 7–11", "Slayt 12–16"]],
    [4.6, 3.8, 3.8, 3.8], hiza=["L", "C", "C", "C"], boyut=9.5)

cikti = PROJE / "Epilepsi_Nobet_Tespiti_Proje_Raporu.docx"
doc.save(cikti)
print("Kaydedildi:", cikti)
print("Kullanılan kaynak sayısı:", len(K.sira), "| kullanılmayan:", kullanilmayan)
print("Şekil:", S.sekil, "Tablo:", S.tablo)
print(S.etiket)
beklenen = {k: R(k) for k in TABLO_SIRA + SEKIL_SIRA}
hatali = {k: (v, beklenen.get(k)) for k, v in S.etiket.items() if beklenen.get(k) != v}
assert not hatali, f"Numaralandırma uyuşmazlığı: {hatali}"
print("Numaralandırma doğrulandı.")
