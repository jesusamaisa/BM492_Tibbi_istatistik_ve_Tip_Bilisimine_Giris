"use strict";
/* EEG Nöbet Tespiti – canlı eğitim paneli (istemci) */

const $ = (s) => document.querySelector(s);
const bos = (x) => x === null || x === undefined || Number.isNaN(x);
const fmt = (x, d = 3) => (bos(x) ? "–" : Number(x).toFixed(d).replace(".", ","));
const yuzde = (x, d = 1) => (bos(x) ? "–" : "%" + (100 * x).toFixed(d).replace(".", ","));
const tam = (x) => (bos(x) ? "–" : Number(x).toLocaleString("tr-TR"));
const RENK = { turuncu: "#eb6834", mavi: "#2a78d6", su: "#1baf7a", sari: "#eda100", mor: "#6250d6", magenta: "#e87ba4", gri: "#8a8fa6" };
const MODEL_RENK = ["#2a78d6", "#1baf7a", "#eda100", "#e87ba4", "#6250d6", "#008300", "#eb6834", "#e34948"];
let BILGI = null;
let TOPLAM_EPOK = 0;
let ZAMAN = [];
let ESIK = null;
let SONUC_YUKLENDI = false;
let GORUNTU_SIRA = 0;

/* ---------------- tema ve grafik varsayılanları ---------------- */
const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
function temaUygula(t) {
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem("tema", t); } catch (e) { /* depolama yoksa önemli değil */ }
  Chart.defaults.color = css("--metin2");
  Chart.defaults.borderColor = css("--cizgi");
  Object.values(Chart.instances).forEach((c) => c.update("none"));
}
Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
Chart.defaults.font.size = 11.5;
Chart.defaults.animation.duration = 220;
Chart.defaults.plugins.legend.labels.boxWidth = 12;
Chart.defaults.plugins.legend.labels.boxHeight = 12;
Chart.defaults.maintainAspectRatio = false;
let kayitliTema = "light";
try { kayitliTema = localStorage.getItem("tema") || "light"; } catch (e) { /* yok say */ }
temaUygula(kayitliTema);
$("#tema").onclick = () => temaUygula(document.documentElement.dataset.theme === "dark" ? "light" : "dark");

/* ---------------- sekmeler ---------------- */
document.querySelectorAll(".sekme-dugme").forEach((b) => {
  b.onclick = () => {
    document.querySelectorAll(".sekme-dugme").forEach((x) => x.classList.toggle("aktif", x === b));
    document.querySelectorAll(".sekme").forEach((s) => s.classList.toggle("aktif", s.id === "s-" + b.dataset.sekme));
    if (b.dataset.sekme === "goruntu" && !$("#i-stft").src) goruntuYukle();
    if (b.dataset.sekme === "sonuc" && !SONUC_YUKLENDI) sonuclariYukle();
  };
});

/* ---------------- grafikler ---------------- */
const nobetBant = {
  id: "nobetBant",
  beforeDatasetsDraw(chart) {
    const bantlar = chart.$bantlar || [];
    if (!bantlar.length) return;
    const { ctx, chartArea: a, scales: { x } } = chart;
    ctx.save();
    ctx.fillStyle = "rgba(235,104,52,0.20)";
    bantlar.forEach(([b, s]) => {
      const x0 = Math.max(a.left, x.getPixelForValue(b));
      const x1 = Math.min(a.right, x.getPixelForValue(s));
      if (x1 > x0) ctx.fillRect(x0, a.top, x1 - x0, a.bottom - a.top);
    });
    ctx.restore();
  },
};

const cizgi = (label, renk, ek = {}) => ({ label, data: [], borderColor: renk, backgroundColor: renk, pointRadius: 3, borderWidth: 2, tension: 0.25, ...ek });

const gKayip = new Chart($("#g-kayip"), {
  type: "line",
  data: { datasets: [
    cizgi("Anlık eğitim kaybı", "rgba(42,120,214,0.35)", { pointRadius: 0, borderWidth: 1, tension: 0 }),
    cizgi("Eğitim (epok ort.)", RENK.mavi),
    cizgi("Doğrulama", RENK.turuncu),
  ] },
  options: { parsing: false, scales: { x: { type: "linear", min: 0, title: { display: true, text: "Epok" } },
    y: { title: { display: true, text: "Kayıp" } } }, interaction: { mode: "nearest", intersect: false } },
});
const gAuc = new Chart($("#g-auc"), {
  type: "line",
  data: { datasets: [cizgi("Doğrulama hastası", RENK.mavi), cizgi("Test hastası (yalnızca izleme)", RENK.turuncu)] },
  options: { parsing: false, scales: { x: { type: "linear", min: 1, title: { display: true, text: "Epok" }, ticks: { stepSize: 1 } },
    y: { min: 0.5, max: 1, title: { display: true, text: "AUC" } } } },
});
const gRoc = new Chart($("#g-roc"), {
  type: "scatter",
  data: { datasets: [
    { label: "Test ROC", data: [], showLine: true, borderColor: RENK.turuncu, backgroundColor: RENK.turuncu, pointRadius: 0, borderWidth: 2.5 },
    { label: "Şans (AUC = 0,5)", data: [{ x: 0, y: 0 }, { x: 1, y: 1 }], showLine: true, borderColor: RENK.gri, borderDash: [5, 4], pointRadius: 0, borderWidth: 1 },
    { label: "Youden eşiği", data: [], pointRadius: 6, backgroundColor: RENK.mavi, borderColor: "#fff", borderWidth: 2 },
  ] },
  options: { scales: { x: { min: 0, max: 1, title: { display: true, text: "1 − Özgüllük" } }, y: { min: 0, max: 1, title: { display: true, text: "Duyarlılık" } } },
    plugins: { legend: { labels: { filter: (i) => i.datasetIndex !== 1 } } } },
});
const gZaman = new Chart($("#g-zaman"), {
  type: "line",
  data: { datasets: [
    { label: "Nöbet olasılığı", data: [], borderColor: RENK.mavi, backgroundColor: "rgba(42,120,214,0.12)", fill: true, pointRadius: 0, borderWidth: 1.5, tension: 0 },
    { label: "Karar eşiği", data: [], borderColor: RENK.gri, borderDash: [6, 4], pointRadius: 0, borderWidth: 1.5 },
    { label: "Alarm", data: [], type: "scatter", pointStyle: "triangle", pointRadius: 8, backgroundColor: RENK.turuncu, borderColor: RENK.turuncu },
  ] },
  options: { parsing: false, animation: false, scales: { x: { type: "linear", title: { display: true, text: "Kayıt içi zaman (dakika)" } },
    y: { min: 0, max: 1.08, title: { display: true, text: "Olasılık" }, ticks: { callback: (v) => (v <= 1 ? fmt(v, 1) : "") } } } },
  plugins: [nobetBant],
});
const gDikkat = new Chart($("#g-dikkat"), {
  type: "bar",
  data: { labels: [], datasets: [
    { label: "Nöbet epokları", data: [], backgroundColor: RENK.turuncu, borderRadius: 3 },
    { label: "Nöbet-dışı epoklar", data: [], backgroundColor: RENK.mavi, borderRadius: 3 },
  ] },
  options: { scales: { x: { ticks: { autoSkip: false, maxRotation: 70, minRotation: 50, font: { size: 10 } } },
    y: { title: { display: true, text: "Ortalama dikkat ağırlığı" } } } },
});

/* ---------------- yardımcılar ---------------- */
function gunluk(metin) {
  const el = $("#gunluk");
  const t = new Date().toLocaleTimeString("tr-TR");
  el.textContent += `[${t}] ${metin}\n`;
  el.scrollTop = el.scrollHeight;
}
function durum(metin, sinif) {
  const el = $("#durum");
  el.textContent = metin;
  el.className = "rozet " + sinif;
}
function calisiyor(evet) {
  $("#b-basla").disabled = evet;
  $("#b-dur").disabled = !evet;
  ["#f-model", "#f-test", "#f-epok", "#f-lr", "#f-oran", "#f-artirma"].forEach((s) => ($(s).disabled = evet));
}
function sureMetni(sn) {
  if (bos(sn)) return "–";
  const d = Math.floor(sn / 60);
  const s = Math.round(sn % 60);
  return d ? `${d} dk ${s} sn` : `${s} sn`;
}
const ga = (g, f = yuzde) => (g && !bos(g[0]) ? `${f(g[0])} – ${f(g[1])}` : "");

function taniGoster(t, esik) {
  $("#m-a").textContent = tam(t.a_GP);
  $("#m-b").textContent = tam(t.b_YP);
  $("#m-c").textContent = tam(t.c_YN);
  $("#m-d").textContent = tam(t.d_GN);
  $("#esik-metin").textContent = bos(esik) ? "" : `(eşik ≥ ${fmt(esik, 3)}, doğrulama hastasında Youden J)`;
  const satirlar = [
    ["Duyarlılık  a/(a+c)", yuzde(t.duyarlilik), ga(t.duyarlilik_ga)],
    ["Özgüllük  d/(b+d)", yuzde(t.ozgulluk), ga(t.ozgulluk_ga)],
    ["PKD  a/(a+b)", yuzde(t.pkd), ga(t.pkd_ga)],
    ["NKD  d/(c+d)", yuzde(t.nkd, 2), ga(t.nkd_ga, (x) => yuzde(x, 2))],
    ["Pozitif benzerlik oranı", fmt(t.pbo, 1), ga(t.pbo_ga, (x) => fmt(x, 1))],
    ["Negatif benzerlik oranı", fmt(t.nbo, 3), ga(t.nbo_ga, (x) => fmt(x, 3))],
    ["Tanısal odds oranı", fmt(t.dor, 1), ""],
    ["Cohen κ", fmt(t.kappa, 2), ""],
    ["Prevalans (test hastası)", yuzde(t.prevalans, 2), ""],
  ];
  $("#olcutler tbody").innerHTML = satirlar.map((r) => `<tr><td>${r[0]}</td><td>${r[1]}</td><td>${r[2]}</td></tr>`).join("");
  $("#k-sesp").textContent = `${yuzde(t.duyarlilik, 0)} / ${yuzde(t.ozgulluk, 0)}`;
}

function sifirla() {
  [gKayip, gAuc].forEach((c) => c.data.datasets.forEach((d) => (d.data = [])));
  gRoc.data.datasets[0].data = [];
  gRoc.data.datasets[2].data = [];
  gZaman.data.datasets.forEach((d) => (d.data = []));
  gZaman.$bantlar = [];
  gDikkat.data.labels = [];
  gDikkat.data.datasets.forEach((d) => (d.data = []));
  Object.values(Chart.instances).forEach((c) => c.update("none"));
  ["#k-epok", "#k-kayip", "#k-val", "#k-test", "#k-sesp", "#k-sure", "#m-a", "#m-b", "#m-c", "#m-d"].forEach((s) => ($(s).textContent = "–"));
  $("#olcutler tbody").innerHTML = "";
  $("#esik-metin").textContent = "";
  $("#olay-ozet").textContent = "Olay düzeyi sonuçlar eğitim bitince gösterilir.";
  $("#gradcam").innerHTML = '<p class="bos">Eğitim bitince en yüksek skorlu nöbet epokları ve en güçlü yanlış alarm burada görünür.</p>';
  $("#f-dosya").innerHTML = "<option>—</option>";
  $("#f-dosya").disabled = true;
  ZAMAN = [];
}

/* ---------------- WebSocket mesajları ---------------- */
function isle(m) {
  switch (m.tur) {
    case "bilgi":
      gunluk(m.mesaj);
      break;
    case "basladi": {
      sifirla();
      TOPLAM_EPOK = m.ayar.epok;
      calisiyor(true);
      durum("Eğitiliyor", "durum-calisiyor");
      gAuc.options.scales.x.max = TOPLAM_EPOK;
      gKayip.options.scales.x.max = TOPLAM_EPOK;
      $("#k-epok").textContent = `0/${TOPLAM_EPOK}`;
      $("#ilerleme-metin").textContent = "Eğitim başladı";
      gunluk(`${m.model_adi} · ${tam(m.parametre)} parametre · girdi ${m.girdi_boyutu.join("×")} · ${m.cihaz}`);
      gunluk(`Eğitim: ${m.egitim_hastalari.join(", ")} (${tam(m.n_egitim)} epok, ${tam(m.n_egitim_iktal)} iktal) · doğrulama: ${m.dogrulama_hastasi} · test: ${m.test_hastasi} (${tam(m.n_test)} epok, ${tam(m.n_test_iktal)} iktal)`);
      break;
    }
    case "adim": {
      const x = m.epok - 1 + m.adim / m.adim_sayisi;
      gKayip.data.datasets[0].data.push({ x, y: m.kayip });
      gKayip.update("none");
      $("#k-kayip").textContent = fmt(m.kayip, 3);
      $("#ilerleme-cubuk").style.width = `${(100 * x) / TOPLAM_EPOK}%`;
      $("#ilerleme-metin").textContent = `Epok ${m.epok}/${TOPLAM_EPOK} · adım ${m.adim}/${m.adim_sayisi} · anlık kayıp ${fmt(m.kayip, 3)}`;
      break;
    }
    case "epok": {
      gKayip.data.datasets[1].data.push({ x: m.epok, y: m.egitim_kayip });
      gKayip.data.datasets[2].data.push({ x: m.epok, y: m.val_kayip });
      gAuc.data.datasets[0].data.push({ x: m.epok, y: m.val_auc });
      if (!bos(m.test_auc)) gAuc.data.datasets[1].data.push({ x: m.epok, y: m.test_auc });
      const enIyi = m.en_iyi_epok;
      gAuc.data.datasets[0].pointRadius = gAuc.data.datasets[0].data.map((p) => (p.x === enIyi ? 7 : 3));
      gKayip.update();
      gAuc.update();
      gRoc.data.datasets[0].data = m.roc.fpr.map((f, i) => ({ x: f, y: m.roc.tpr[i] }));
      gRoc.data.datasets[2].data = [{ x: 1 - m.tani.ozgulluk, y: m.tani.duyarlilik }];
      gRoc.update();
      taniGoster(m.tani, m.esik);
      $("#k-epok").textContent = `${m.epok}/${TOPLAM_EPOK}`;
      $("#k-kayip").textContent = fmt(m.egitim_kayip, 3);
      $("#k-val").textContent = fmt(m.val_auc, 3);
      $("#k-test").textContent = fmt(m.test_auc, 3);
      $("#k-sure").textContent = sureMetni(m.sure_sn);
      $("#ilerleme-cubuk").style.width = `${(100 * m.epok) / TOPLAM_EPOK}%`;
      $("#ilerleme-metin").textContent = `Epok ${m.epok}/${TOPLAM_EPOK} tamamlandı · en iyi doğrulama epoğu: ${enIyi}`;
      gunluk(`Epok ${m.epok}: eğitim kaybı ${fmt(m.egitim_kayip, 3)} · doğrulama AUC ${fmt(m.val_auc, 3)} · test AUC ${fmt(m.test_auc, 3)} · Se ${yuzde(m.tani.duyarlilik)} · Sp ${yuzde(m.tani.ozgulluk)}`);
      break;
    }
    case "bitti": {
      calisiyor(false);
      durum("Tamamlandı", "durum-bitti");
      ESIK = m.esik;
      taniGoster(m.tani, m.esik);
      $("#k-test").textContent = fmt(m.auc.auc, 3);
      $("#k-sure").textContent = sureMetni(m.sure_sn);
      $("#ilerleme-cubuk").style.width = "100%";
      $("#ilerleme-metin").textContent = `Tamamlandı · seçilen model: epok ${m.en_iyi_epok} · test AUC ${fmt(m.auc.auc, 3)} (%95 GA ${fmt(m.auc.ga_alt, 3)}–${fmt(m.auc.ga_ust, 3)}, DeLong)`;
      const o = m.olay;
      $("#olay-ozet").innerHTML = `<b>Olay düzeyi (${m.k_ardisik} ardışık pozitif epok = alarm):</b> ${o.tespit_edilen}/${o.nobet_sayisi} nöbet yakalandı`
        + ` (${yuzde(o.olay_duyarliligi, 0)}) · medyan gecikme ${bos(o.medyan_gecikme_sn) ? "–" : fmt(o.medyan_gecikme_sn, 0) + " sn"}`
        + ` · ${o.yanlis_alarm} yanlış alarm (${fmt(o.yanlis_alarm_24s, 1)} / 24 saat)`;
      zamanCizelgesi(m.zaman_cizelgesi);
      aciklamaGoster(m.aciklama);
      gunluk(`Bitti: test AUC ${fmt(m.auc.auc, 3)} [${fmt(m.auc.ga_alt, 3)}–${fmt(m.auc.ga_ust, 3)}] · ${o.tespit_edilen}/${o.nobet_sayisi} nöbet · ${fmt(o.yanlis_alarm_24s, 1)} YA/24 sa`);
      break;
    }
    case "durduruldu":
      calisiyor(false);
      durum("Durduruldu", "durum-hazir");
      gunluk("Eğitim kullanıcı tarafından durduruldu.");
      break;
    case "hata":
      calisiyor(false);
      durum("Hata", "durum-hata");
      gunluk("HATA: " + m.mesaj);
      break;
    default:
      break;
  }
}

function zamanCizelgesi(liste) {
  ZAMAN = liste;
  const sec = $("#f-dosya");
  sec.innerHTML = liste.map((f, i) => `<option value="${i}">${f.dosya}${f.nobetler.length ? " · nöbetli" : ""}</option>`).join("");
  sec.disabled = false;
  const ilk = Math.max(0, liste.findIndex((f) => f.nobetler.length));
  sec.value = String(ilk);
  dosyaCiz(ilk);
}
function dosyaCiz(i) {
  const f = ZAMAN[i];
  if (!f) return;
  const dk = (t) => t / 60;
  gZaman.data.datasets[0].data = f.t.map((t, j) => ({ x: dk(t), y: f.skor[j] }));
  const son = dk(f.t[f.t.length - 1] + 4);
  gZaman.data.datasets[1].data = [{ x: 0, y: ESIK }, { x: son, y: ESIK }];
  gZaman.data.datasets[2].data = f.alarmlar.map((o) => ({ x: dk(o[1]), y: 1.04 }));
  gZaman.$bantlar = f.nobetler.map(([b, s]) => [dk(b), dk(s)]);
  gZaman.options.scales.x.min = 0;
  gZaman.options.scales.x.max = son;
  gZaman.update();
}
$("#f-dosya").onchange = (e) => dosyaCiz(Number(e.target.value));

function aciklamaGoster(a) {
  gDikkat.data.labels = a.kanallar;
  gDikkat.data.datasets[0].data = a.dikkat_iktal;
  gDikkat.data.datasets[1].data = a.dikkat_nonik;
  gDikkat.update();
  $("#gradcam").innerHTML = a.ornekler.map((o) => {
    const etiket = o.gercek ? '<span class="etiket gp">Gerçek nöbet</span>' : '<span class="etiket yp">Yanlış alarm</span>';
    return `<figure><img src="${o.goruntu}" alt="Grad-CAM ${o.kanal}">
      <figcaption>${etiket}<br><b>${o.kanal}</b> · ${o.dosya} · ${o.t_sn}. sn<br>olasılık ${fmt(o.olasilik, 3)}</figcaption></figure>`;
  }).join("");
}

function baglan() {
  const ws = new WebSocket(`ws://${location.host}/ws`);
  ws.onopen = () => gunluk("Sunucuya bağlanıldı.");
  ws.onmessage = (e) => isle(JSON.parse(e.data));
  ws.onclose = () => { gunluk("Bağlantı koptu, yeniden deneniyor…"); setTimeout(baglan, 2000); };
}

/* ---------------- kontroller ---------------- */
function bolmeGoster() {
  if (!BILGI) return;
  const test = $("#f-test").value;
  const h = BILGI.hastalar.find((x) => x.id === test);
  const egitim = BILGI.hastalar.filter((x) => x.id !== test && x.id !== h.dogrulama);
  const nob = egitim.reduce((s, x) => s + x.nobet, 0);
  $("#bolme").innerHTML = `Eğitim: <b>${egitim.length} hasta</b> (${nob} nöbet) · Doğrulama: <b>${h.dogrulama}</b><br>`
    + `Test: <b>${h.id}</b> – ${h.cinsiyet === "F" ? "kız" : "erkek"}, ${fmt(h.yas, 1)} yaş, ${h.nobet} nöbet, ${fmt(h.saat, 1)} saat`;
}
$("#f-test").onchange = bolmeGoster;
$("#f-epok").oninput = (e) => ($("#o-epok").textContent = e.target.value);
$("#b-basla").onclick = async () => {
  const govde = {
    tur: $("#f-model").value, test_hasta: $("#f-test").value, epok: Number($("#f-epok").value),
    lr: Number($("#f-lr").value), oran: Number($("#f-oran").value), artirma: $("#f-artirma").checked,
  };
  calisiyor(true);
  const r = await fetch("/api/egitim/basla", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(govde) });
  if (!r.ok) {
    calisiyor(false);
    gunluk("Başlatılamadı: " + (await r.text()));
  }
};
$("#b-dur").onclick = () => fetch("/api/egitim/durdur", { method: "POST" });

/* ---------------- görüntü işleme sekmesi ---------------- */
async function goruntuYukle() {
  const hasta = $("#g-hasta").value || "chb01";
  const tip = $("#g-tip").value;
  const r = await fetch(`/api/goruntu?hasta=${hasta}&tip=${tip}&sira=${GORUNTU_SIRA}`);
  if (!r.ok) { $("#g-bilgi").textContent = "Örnek bulunamadı."; return; }
  const g = await r.json();
  $("#g-bilgi").textContent = `${g.hasta} · ${g.dosya} · ${g.t_sn}.–${g.t_sn + 4}. sn · faz: ${g.faz} · gösterilen kanal (en yüksek güç): ${g.kanal}`;
  $("#g-kanal").textContent = g.kanal;
  $("#i-stft").src = g.stft;
  $("#i-norm").src = g.normalize;
  $("#i-art").src = g.artirma;
  $("#i-montaj").src = g.montaj;
  eegCiz(g);
}
function eegCiz(g) {
  const c = $("#c-eeg");
  const oran = window.devicePixelRatio || 1;
  const w = c.clientWidth || 900;
  const h = 360;
  c.width = w * oran;
  c.height = h * oran;
  c.style.height = h + "px";
  const ctx = c.getContext("2d");
  ctx.setTransform(oran, 0, 0, oran, 0, 0);
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, w, h);
  const sol = 62;
  const n = g.ham_uv.length;
  const serit = h / n;
  const tum = g.ham_uv.flat().map(Math.abs).sort((a, b) => a - b);
  const olcek = (serit * 0.9) / Math.max(tum[Math.floor(tum.length * 0.995)], 1);
  ctx.font = "10.5px Segoe UI, sans-serif";
  g.ham_uv.forEach((x, k) => {
    const y0 = serit * (k + 0.5);
    const vurgu = g.kanallar[k] === g.kanal;
    ctx.fillStyle = vurgu ? RENK.turuncu : "#565b73";
    ctx.fillText(g.kanallar[k], 4, y0 + 3);
    ctx.strokeStyle = vurgu ? RENK.turuncu : "#2b3052";
    ctx.lineWidth = vurgu ? 1.4 : 0.9;
    ctx.beginPath();
    x.forEach((v, i) => {
      const px = sol + ((w - sol - 8) * i) / (x.length - 1);
      const py = y0 - v * olcek;
      if (i) ctx.lineTo(px, py); else ctx.moveTo(px, py);
    });
    ctx.stroke();
  });
  const cubukUv = Math.round((serit * 0.9) / olcek / 10) * 10 || 10;
  ctx.strokeStyle = "#161a33";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(w - 14, h - 10);
  ctx.lineTo(w - 14, h - 10 - cubukUv * olcek);
  ctx.stroke();
  ctx.fillStyle = "#161a33";
  ctx.fillText(`${cubukUv} µV`, w - 62, h - 12);
}
$("#g-hasta").onchange = () => { GORUNTU_SIRA = 0; goruntuYukle(); };
$("#g-tip").onchange = () => { GORUNTU_SIRA = 0; goruntuYukle(); };
$("#g-sonraki").onclick = () => { GORUNTU_SIRA += 1; goruntuYukle(); };

/* ---------------- veri seti sekmesi ---------------- */
function veriSekmesi(b) {
  const t = b.toplam;
  $("#veri-kpi").innerHTML = [
    ["Hasta", b.hastalar.length], ["Nöbet", t.nobet], ["Analiz edilen kayıt", fmt(t.saat, 1) + " sa"],
    ["4 sn'lik epok", tam(t.epok)], ["İktal epok", tam(t.iktal)], ["Örneklem prevalansı", yuzde(t.iktal / t.epok, 2)],
  ].map(([a, v]) => `<div class="kpi"><span>${a}</span><b>${v}</b></div>`).join("");
  $("#t-hastalar").innerHTML = "<thead><tr><th>Hasta</th><th>Cinsiyet</th><th class='sayi'>Yaş</th><th class='sayi'>Kayıt</th>"
    + "<th class='sayi'>Saat</th><th class='sayi'>Nöbet</th><th class='sayi'>Ort. süre (sn)</th><th class='sayi'>İktal epok</th></tr></thead><tbody>"
    + b.hastalar.map((h) => `<tr><td>${h.id}</td><td>${h.cinsiyet === "F" ? "Kız" : "Erkek"}</td><td class="sayi">${fmt(h.yas, 1)}</td>`
      + `<td class="sayi">${h.dosya}</td><td class="sayi">${fmt(h.saat, 1)}</td><td class="sayi">${h.nobet}</td>`
      + `<td class="sayi">${fmt(h.ort_nobet_sn, 0)}</td><td class="sayi">${tam(h.iktal_epok)}</td></tr>`).join("") + "</tbody>";
  new Chart($("#g-hastalar"), {
    type: "bar",
    data: { labels: b.hastalar.map((h) => h.id), datasets: [
      { label: "Nöbet sayısı", data: b.hastalar.map((h) => h.nobet), backgroundColor: RENK.turuncu, borderRadius: 4, yAxisID: "y" },
      { label: "Analiz edilen kayıt (saat)", data: b.hastalar.map((h) => h.saat), backgroundColor: RENK.mavi, borderRadius: 4, yAxisID: "y2" },
    ] },
    options: { scales: { y: { title: { display: true, text: "Nöbet" }, beginAtZero: true },
      y2: { position: "right", grid: { drawOnChartArea: false }, title: { display: true, text: "Saat" }, beginAtZero: true } } },
  });
}

/* ---------------- LOPO sonuçları sekmesi ---------------- */
async function sonuclariYukle() {
  const r = await (await fetch("/api/sonuclar")).json();
  if (!r.hazir) { $("#sonuc-not").textContent = "Çevrimdışı LOPO sonuçları henüz üretilmedi (kod/11_derin_ogrenme.py)."; return; }
  SONUC_YUKLENDI = true;
  $("#i-roc").src = "/sekiller/sekil_derin_roc.png";
  $("#i-roc").hidden = false;
  const oz = r.ozet;
  $("#sonuc-not").innerHTML = `Her model ${oz.hasta_sayisi} kez eğitildi; her seferinde bir hasta tamamen dışarıda bırakıldı. `
    + `Hasta bazında AUC'ler için Friedman χ²(${oz.friedman.sd}) = ${fmt(oz.friedman.ki2, 2)}, ${oz.friedman.p < 0.001 ? "p < 0,001" : "p = " + fmt(oz.friedman.p, 3)}`
    + ` (Kendall W = ${fmt(oz.friedman.kendall_w, 2)}). DeLong ve McNemar p değerleri en iyi klasik yönteme (${oz.referans_model}) göredir.`;
  $("#t-sonuc").innerHTML = "<thead><tr><th>Yöntem</th><th class='sayi'>AUC (%95 GA)</th><th class='sayi'>DeLong p</th><th class='sayi'>Duyarlılık</th>"
    + "<th class='sayi'>Özgüllük</th><th class='sayi'>PKD</th><th class='sayi'>McNemar p</th><th class='sayi'>Yakalanan nöbet</th><th class='sayi'>YA / 24 sa</th><th class='sayi'>Gecikme (sn)</th></tr></thead><tbody>"
    + r.modeller.map((m) => `<tr class="${m.aile === "Derin öğrenme" ? "derin" : ""}"><td>${m.model}</td>`
      + `<td class="sayi">${fmt(m.AUC, 3)} (${fmt(m.AUC_ga_alt, 3)}–${fmt(m.AUC_ga_ust, 3)})</td>`
      + `<td class="sayi">${bos(m.delong_p) ? "ref." : m.delong_p < 0.001 ? "< 0,001" : fmt(m.delong_p, 3)}</td>`
      + `<td class="sayi">${yuzde(m.duyarlilik)}</td><td class="sayi">${yuzde(m.ozgulluk)}</td><td class="sayi">${yuzde(m.pkd)}</td>`
      + `<td class="sayi">${bos(m.mcnemar_p) ? "ref." : m.mcnemar_p < 0.001 ? "< 0,001" : fmt(m.mcnemar_p, 3)}</td>`
      + `<td class="sayi">${m.tespit_edilen}/${m.nobet_sayisi}</td><td class="sayi">${fmt(m.yanlis_alarm_24s, 0)}</td>`
      + `<td class="sayi">${fmt(m.medyan_gecikme_sn, 0)}</td></tr>`).join("") + "</tbody>";
  const modeller = [...new Set(r.hasta_auc.map((x) => x.model))];
  const hastalar = [...new Set(r.hasta_auc.map((x) => x.hasta))];
  new Chart($("#g-hasta-auc"), {
    type: "line",
    data: { labels: hastalar, datasets: modeller.map((m, i) => ({
      label: m, showLine: false, pointRadius: 6, pointHoverRadius: 8,
      pointStyle: m.includes("CNN") ? "rectRot" : "circle",
      backgroundColor: MODEL_RENK[i % MODEL_RENK.length], borderColor: MODEL_RENK[i % MODEL_RENK.length],
      data: hastalar.map((h) => (r.hasta_auc.find((x) => x.hasta === h && x.model === m) || {}).auc),
    })) },
    options: { scales: { y: { suggestedMin: 0.5, max: 1, title: { display: true, text: "AUC (görülmemiş hasta)" } } } },
  });
}

/* ---------------- başlangıç ---------------- */
(async function baslat() {
  BILGI = await (await fetch("/api/bilgi")).json();
  $("#cihaz").textContent = BILGI.cihaz.includes("CPU") ? "CPU" : "GPU · " + BILGI.cihaz.replace("NVIDIA GeForce ", "");
  $("#f-model").innerHTML = BILGI.modeller.map((m) => `<option value="${m.id}">${m.ad}</option>`).join("");
  const sec = BILGI.hastalar.map((h) => `<option value="${h.id}">${h.id} · ${h.nobet} nöbet · ${fmt(h.saat, 1)} sa</option>`).join("");
  $("#f-test").innerHTML = sec;
  $("#g-hasta").innerHTML = BILGI.hastalar.map((h) => `<option value="${h.id}">${h.id}</option>`).join("");
  $("#altbilgi").textContent = BILGI.uyeler.map((u) => u.ad).join(" · ") + " · Düzce Üniversitesi Bilgisayar Mühendisliği";
  bolmeGoster();
  veriSekmesi(BILGI);
  if (BILGI.calisiyor) calisiyor(true);
  baglan();
})();
