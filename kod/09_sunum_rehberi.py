"""9. adım: Sunum konuşma planı ve soru-cevap hazırlık belgesi (.docx)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from docx.enum.text import WD_ALIGN_PARAGRAPH

sys.path.insert(0, str(Path(__file__).parent))
from ortak import PROJE, SONUC, UYELER  # noqa: E402
from rapor_yardimci import akademik_tablo, baslik, belge_olustur, madde, paragraf, sayfa_no_altbilgi  # noqa: E402

V = json.loads((SONUC / "sunum_verisi.json").read_text(encoding="utf-8"))
doc = belge_olustur()
sayfa_no_altbilgi(doc.sections[0], ilk_sayfa_farkli=False)

paragraf(doc, "BM 492 – Epilepsi Nöbet Tespiti Projesi", kalin=True, boyut=16, hiza=WD_ALIGN_PARAGRAPH.LEFT, sonra=2, satir_tek=True)
paragraf(doc, "Sunum Konuşma Planı ve Soru-Cevap Hazırlığı", boyut=13, hiza=WD_ALIGN_PARAGRAPH.LEFT, sonra=12, satir_tek=True)
paragraf(doc, "Bu belge sunumun “Zaman yönetimi”, “Sunum becerisi” ve “Soru–Cevap performansı” ölçütlerine hazırlık içindir. "
              "Her slaydın ayrıntılı konuşma metni PowerPoint dosyasındaki **konuşmacı notlarında** yer almaktadır "
              "(Görünüm → Not Sayfası veya Sunucu Görünümü).")

baslik(doc, "1. Zaman Planı (hedef: 15–16 dakika + soru-cevap)", 1)
plan = [
    (1, "Kapak", "K1", "0:30", "0:30"), (2, "Problem", "K1", "1:00", "1:30"), (3, "Amaç ve araştırma soruları", "K1", "1:00", "2:30"),
    (4, "Veri ve yöntem", "K1", "1:15", "3:45"), (5, "Örnek EEG", "K1", "0:45", "4:30"), (6, "Tanımlayıcı istatistikler", "K1", "1:00", "5:30"),
    (7, "Hipotez testleri (AS1, AS2)", "K2", "1:15", "6:45"), (8, "Fazlar arası karşılaştırma (AS3)", "K2", "1:00", "7:45"),
    (9, "ROC analizi (AS4)", "K2", "1:00", "8:45"), (10, "Tanı testi 2×2 tablo", "K2", "1:15", "10:00"),
    (11, "Prevalans ve Bayes", "K2", "1:00", "11:00"), (12, "Lojistik regresyon", "K3", "1:00", "12:00"),
    (13, "Alternatif yöntemler (AS5)", "K3", "1:15", "13:15"), (14, "Olay düzeyi değerlendirme", "K3", "1:00", "14:15"),
    (15, "Tartışma", "K3", "0:45", "15:00"), (16, "Sonuç ve öneriler", "K3", "0:45", "15:45"), (17, "Teşekkürler / Sorular", "Tüm grup", "–", "–"),
    ("18–20", "Yedek slaytlar (yalnızca soru gelirse)", "–", "–", "–"),
]
akademik_tablo(doc, ["Slayt", "İçerik", "Konuşmacı", "Süre", "Toplam"], [[str(a), b, c, d, e] for a, b, c, d, e in plan],
               [1.6, 7.6, 2.4, 2.0, 2.4], hiza=["C", "L", "C", "C", "C"], boyut=10,
               not_metni=", ".join(f"K{i}: {ad}" for i, (ad, _) in enumerate(UYELER, 1)) + ". Hoca süre sınırı verirse (ör. 10 dk), slayt 5, 8 ve 12 kısaltılabilir; "
                         "önemli mesajlar slayt 7, 10, 11, 13 ve 14'tedir.")

baslik(doc, "2. Sunum Becerisi İçin Kontrol Listesi", 1)
for m in ["**Prova:** Sunumu en az iki kez kronometre ile, üç konuşmacı birlikte prova edin; geçiş noktaları slayt 6 → 7 ve 11 → 12'dir. Geçiş cümleleri konuşmacı notlarının sonunda yazılıdır.",
          "**Soru paylaşımı:** Soruyu, ilgili bölümü sunan üye yanıtlasın: veri, ön işleme ve tanımlayıcı istatistik → K1; "
          "hipotez testleri, ROC, tanı testi ve prevalans → K2; lojistik regresyon, model karşılaştırması ve sonuçlar → K3.",
          "**Slaydı okumayın:** Başlıklar zaten mesajı veriyor; siz “neden önemli?” sorusunu yanıtlayın.",
          "**Göz teması:** Hocaya ve sınıfa bakın; ekrana yalnızca bir grafiği gösterirken dönün.",
          "**Beden dili:** Ellerinizi serbest bırakın, sabit durmayın ama sürekli de yürümeyin; konuşmayan üyeler aktif dinlesin.",
          "**Ses tonu:** Sayıları vurgulayın (“yüzde doksan bir buçuk”), cümle sonlarında duraksayın.",
          "**Renk dili:** Sunumun başında belirtin: turuncu = nöbet, mavi = nöbet-dışı. Tüm grafikler bu kurala uyar.",
          "**Teknik hazırlık:** Sunumu PDF olarak da yanınızda bulundurun (yazı tipi/sürüm sorunlarına karşı)."]:
    madde(doc, m)

baslik(doc, "3. Olası Sorular ve Yanıtlar", 1)
SC = [
    ("Neden yalnızca 4 hasta kullandınız?",
     "Veri boyutu (4 hasta için bile ≈950 MB) ve proje süresi nedeniyle. Epok düzeyinde örneklem yeterli: Buderer formülüne göre duyarlılığı "
     "0,90 ± 0,05 hassasiyetle tahmin etmek için 139 iktal epok gerekirken 565 iktal epokumuz var. Ancak hasta sayısı genellenebilirliği "
     "sınırlıyor; bunu sınırlılık olarak raporladık ve gelecek çalışmada 23 hastanın tamamını öneriyoruz."),
    ("Neden parametrik olmayan testler seçtiniz?",
     "Shapiro-Wilk ve Lilliefors testlerine göre 24 dağılımın hepsinde normallik reddedildi. Yine de log dönüşüm sonrası ANOVA, Welch ANOVA ve "
     "Tukey de uyguladık; parametrik ve parametrik olmayan testler aynı sonucu verdi."),
    ("Epoklar bağımsız mı? p değerleri güvenilir mi?",
     "Değil; komşu epoklar birbirine bağımlı (otokorelasyon). Bu yüzden epok düzeyindeki p değerlerini ihtiyatla yorumladık ve her nöbeti kendi "
     "nöbet-öncesi tabanıyla karşılaştırarak 24 bağımsız birimle Wilcoxon testi yaptık. Epok düzeyinde 10/12, nöbet düzeyinde 3/12 öznitelik anlamlı kaldı."),
    ("AUC = 0,966 ne anlama geliyor?",
     "Rastgele seçilen bir nöbet epoku ile rastgele seçilen bir nöbet-dışı epok karşılaştırıldığında, nöbet epokunun daha yüksek güç değerine sahip "
     "olma olasılığı %96,6'dır. Bu aynı zamanda Mann-Whitney U istatistiğinin n₁·n₂'ye bölünmüş hâlidir (AUC = U/(n₁n₂))."),
    ("Youden indeksi nedir, neden onu kullandınız?",
     "J = duyarlılık + özgüllük − 1; iki ölçüte eşit ağırlık veren kesim noktasını seçer. Klinikte yanlış alarm ve kaçırılan nöbetin maliyeti farklı "
     "olduğu için ikinci bir çalışma noktası (özgüllük ≥ %99) ve olay düzeyi ödünleşim eğrisi de sunduk."),
    ("Duyarlılık ve özgüllük yüksekken PKD neden bu kadar düşük?",
     f"PKD prevalansa bağlıdır (Bayes teoremi). Örneklemde nöbet oranı {V['orn_prev']} iken PKD {V['pkd']}; gerçek nöbet yükü {V['nobet_yuku']} "
     f"olduğunda PKD {V['pkd_gercek']}'a düşer. Buna karşın NKD {V['nkd_gercek']}; bu yüzden test bir tarama aracıdır."),
    ("Ders notundaki yalancı pozitiflik oranı ile sizin FPR'niz neden farklı?",
     f"Ders notunda P(YP) = b/(a+b), yani test pozitifler içindeki yanlışların oranı ({V['ypders']}). Uluslararası literatürde FPR = b/(b+d) = "
     f"1 − özgüllük ({V['fpr']}). Karışmaması için ikisini de ayrı ayrı raporladık."),
    ("DeLong testi nedir?",
     "Aynı örneklem üzerinde hesaplanan iki ROC eğrisinin AUC'leri arasındaki farkı, eğriler arasındaki korelasyonu hesaba katarak test eden "
     f"parametrik olmayan bir yöntemdir. Log güç ile çizgi uzunluğu arasındaki fark anlamlıydı (z = {V['delong_z']}, p < 0,001)."),
    ("Lojistik regresyondaki OR = 41,5 nasıl yorumlanır?",
     "Değişkenler standartlaştırıldığı için log güçteki 1 standart sapmalık artış (≈ 0,53 log₁₀ birimi, yani varyansta ≈ 3,4 kat artış), diğer "
     "değişkenler sabitken bir epokun nöbet olma odds'unu 41,5 kat artırır."),
    ("Hosmer-Lemeshow testi anlamlı çıktı; model kötü mü?",
     "Hayır. p = 0,045 sınırdadır ve n > 20.000 olduğunda bu test çok küçük kalibrasyon sapmalarını bile anlamlı bulur. Ayırt edicilik (AUC 0,963) yüksektir."),
    ("Karmaşık modeller (RO, SVM, YSA) neden daha kötü çıktı?",
     "Her seferinde yalnızca 3 hastayla eğitildiler ve hastaya özgü örüntüleri ezberlediler (aşırı öğrenme). Hasta-dışarıda-bırak doğrulaması bu sorunu "
     "ortaya çıkarır; rastgele epok bölmesi yapsaydık aynı hastanın komşu epokları hem eğitimde hem testte olacağından sonuçlar yapay olarak yüksek çıkardı."),
    ("Hasta-içi normalizasyon için nöbet etiketi gerekiyor mu?",
     "Hayır. Her hastanın tüm epoklarının medyanı ve çeyrekler arası açıklığı kullanılır; etiket gerekmez. Klinikte hastanın ilk saatlik taban kaydıyla yapılabilir."),
    ("Veri sızıntısı var mı?",
     "Model ve karar eşiği yalnızca eğitim hastalarıyla (iç LOPO döngüsü) belirlendi; test hastası hiçbir aşamada kullanılmadı. Yalnızca olay düzeyi ödünleşim "
     "eğrisi havuzlanmış veride çizildi; bunu iyimser üst sınır olarak belirttik."),
    ("24 saatte 258 yanlış alarm kabul edilebilir mi?",
     f"Hayır; literatürde saatte 0,1–5 (24 saatte 2,4–120) bildiriliyor. Eşiği yükseltince 24/24 nöbet yakalanırken 24 saatte {V['pareto_ya24']} yanlış alarma iniyor. "
     "Artefakt ayıklama ve hastaya özgü kalibrasyonla daha da azaltılabilir."),
    ("Neden 4 saniyelik epok?",
     "Zaman çözünürlüğü ile frekans çözünürlüğü (Welch ile 0,5 Hz) arasında bir denge; literatürde 1–5 sn yaygındır ve en kısa nöbetimiz 27 sn olduğu için her nöbet en az 6 epok içerir."),
    ("Neden Bonn değil de CHB-MIT?",
     "Bonn veri seti seçilmiş, artefaktsız, kısa tek kanallı segmentlerden oluşur ve çok yüksek ama gerçekçi olmayan doğruluklar verir. CHB-MIT sürekli, çok kanallı "
     "ve klinik koşullara daha yakındır."),
    ("Etik ve KVKK açısından sorun var mı?",
     "Hayır. Veriler PhysioNet üzerinden açık erişimle yayımlanmış ve anonimleştirilmiştir; kişisel veri işleme söz konusu değildir."),
    ("Bu sistem hastanede nasıl kullanılabilir?",
     "Tanı koyan değil, uzun EEG kayıtlarında nöbet olmayan bölümleri eleyen ve şüpheli bölümleri önceliklendiren bir karar destek modülü olarak; "
     "HL7/FHIR ile hastane bilgi sistemine entegre edilip son kararı nörolog verir."),
]
for i, (s_, c_) in enumerate(SC, 1):
    soru = paragraf(doc, f"**S{i}. {s_}**", sonra=2, satir_tek=True, hiza=WD_ALIGN_PARAGRAPH.LEFT)
    soru.paragraph_format.keep_with_next = True  # soru, cevabından ayrı sayfaya düşmesin
    paragraf(doc, c_, sonra=8)

cikti = PROJE / "Sunum_Konusma_Plani_ve_Soru_Cevap.docx"
doc.save(cikti)
print("Kaydedildi:", cikti)
