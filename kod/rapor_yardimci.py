"""python-docx için yardımcılar: biçim, alanlar (TOC/SEQ/PAGE), akademik tablo, kaynak numaralama."""
from __future__ import annotations

import re

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

FONT = "Times New Roman"
MAVI = RGBColor(0x1C, 0x3F, 0x6E)


# ---------------------------------------------------------------------------
# Sayı biçimleri (Türkçe)
# ---------------------------------------------------------------------------
def s(x, d=2):
    """Ondalık virgül."""
    if x is None:
        return "–"
    return f"{x:.{d}f}".replace(".", ",")


def tam(n):
    """Binlik ayırıcı nokta."""
    return f"{int(round(n)):,}".replace(",", ".")


def yz(x, d=1):
    """Yüzde: %91,5"""
    return "%" + s(100 * x, d)


def ga(lo, hi, d=2, yuzde=False):
    if yuzde:
        return f"%{s(100 * lo, d)}–{s(100 * hi, d)}"
    return f"{s(lo, d)}–{s(hi, d)}"


def p(pv, d=3):
    if pv < 0.001:
        return "p < 0,001"
    return f"p = {s(pv, d)}"


# ---------------------------------------------------------------------------
# Kaynak numaralandırma (ilk geçiş sırasına göre, IEEE)
# ---------------------------------------------------------------------------
class Kaynaklar:
    def __init__(self, sozluk: dict[str, str]):
        self.sozluk = sozluk
        self.sira: list[str] = []

    def no(self, anahtar: str) -> int:
        if anahtar not in self.sozluk:
            raise KeyError(f"Bilinmeyen kaynak: {anahtar}")
        if anahtar not in self.sira:
            self.sira.append(anahtar)
        return self.sira.index(anahtar) + 1

    def isle(self, metin: str) -> str:
        def degistir(m):
            nolar = sorted(self.no(k.strip().lstrip("@")) for k in m.group(1).split(","))
            # ardışık numaraları aralık yap: [3–5]
            parca, i = [], 0
            while i < len(nolar):
                j = i
                while j + 1 < len(nolar) and nolar[j + 1] == nolar[j] + 1:
                    j += 1
                parca.append(f"{nolar[i]}–{nolar[j]}" if j - i >= 2 else ", ".join(str(n) for n in nolar[i:j + 1]))
                i = j + 1
            return "[" + ", ".join(parca) + "]"

        return re.sub(r"\[(@[^\]]+)\]", degistir, metin)


# ---------------------------------------------------------------------------
# Belge kurulumu
# ---------------------------------------------------------------------------
def belge_olustur() -> Document:
    doc = Document()
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(2.5)
    sec.top_margin = sec.bottom_margin = Cm(2.5)

    st = doc.styles["Normal"]
    st.font.name = FONT
    st.font.size = Pt(12)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    pf = st.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    pf.space_after = Pt(6)
    pf.space_before = Pt(0)
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    for ad, boy, once, sonra in [("Heading 1", 14, 18, 10), ("Heading 2", 12, 12, 6), ("Heading 3", 12, 8, 4)]:
        h = doc.styles[ad]
        h.font.name = FONT
        h.font.size = Pt(boy)
        h.font.bold = True
        h.font.italic = False
        h.font.color.rgb = RGBColor(0, 0, 0)
        rpr = h.element.get_or_add_rPr()
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts")
            rpr.append(rfonts)
        for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            if rfonts.get(qn(a)) is not None:
                del rfonts.attrib[qn(a)]  # tema yazı tipi Times New Roman'ı ezmesin
        for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            rfonts.set(qn(a), FONT)
        hp = h.paragraph_format
        hp.space_before = Pt(once)
        hp.space_after = Pt(sonra)
        hp.keep_with_next = True
        hp.line_spacing_rule = WD_LINE_SPACING.SINGLE
        hp.alignment = WD_ALIGN_PARAGRAPH.LEFT

    cap = doc.styles["Caption"]
    cap.font.name = FONT
    cap.font.size = Pt(10.5)
    cap.font.bold = False
    cap.font.italic = False
    cap.font.color.rgb = RGBColor(0, 0, 0)
    cap.paragraph_format.space_after = Pt(10)
    cap.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    cap.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # TOC stilleri
    for i in (1, 2, 3):
        try:
            t = doc.styles[f"TOC {i}"]
        except KeyError:
            t = doc.styles.add_style(f"TOC {i}", 1)
        t.font.name = FONT
        t.font.size = Pt(11)
        t.paragraph_format.space_after = Pt(2)
        t.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
        t.paragraph_format.left_indent = Cm(0.6 * (i - 1))
    return doc


# ---------------------------------------------------------------------------
# Alanlar
# ---------------------------------------------------------------------------
def _alan(paragraf, talimat: str, yer_tutucu: str = ""):
    """Karmaşık alan (fldChar) ekler: Word'de F9 / açılışta güncellenir."""
    r1 = paragraf.add_run()
    fc1 = OxmlElement("w:fldChar")
    fc1.set(qn("w:fldCharType"), "begin")
    fc1.set(qn("w:dirty"), "true")
    r1._r.append(fc1)
    r2 = paragraf.add_run()
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = f" {talimat} "
    r2._r.append(it)
    r3 = paragraf.add_run()
    fc2 = OxmlElement("w:fldChar")
    fc2.set(qn("w:fldCharType"), "separate")
    r3._r.append(fc2)
    r4 = paragraf.add_run(yer_tutucu)
    r5 = paragraf.add_run()
    fc3 = OxmlElement("w:fldChar")
    fc3.set(qn("w:fldCharType"), "end")
    r5._r.append(fc3)
    return r4


def toc(doc, talimat='TOC \\o "1-3" \\h \\z \\u', yer="(İçindekiler Word'de alanlar güncellenince oluşur.)"):
    par = doc.add_paragraph()
    _alan(par, talimat, yer)
    return par


def sayfa_no_altbilgi(section, ilk_sayfa_farkli=True):
    section.different_first_page_header_footer = ilk_sayfa_farkli
    par = section.footer.paragraphs[0]
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = _alan(par, "PAGE", "1")
    r.font.size = Pt(10)


# ---------------------------------------------------------------------------
# Metin
# ---------------------------------------------------------------------------
def paragraf(doc, metin: str, kaynak: Kaynaklar | None = None, hiza=None, kalin=False, italik=False,
             boyut=None, once=None, sonra=None, girinti=None, renk=None, satir_tek=False):
    if kaynak:
        metin = kaynak.isle(metin)
    par = doc.add_paragraph()
    _zengin(par, metin, kalin, italik, boyut, renk)
    if hiza is not None:
        par.alignment = hiza
    f = par.paragraph_format
    if once is not None:
        f.space_before = Pt(once)
    if sonra is not None:
        f.space_after = Pt(sonra)
    if girinti is not None:
        f.left_indent = Cm(girinti)
    if satir_tek:
        f.line_spacing_rule = WD_LINE_SPACING.SINGLE
    return par


def _zengin(par, metin, kalin=False, italik=False, boyut=None, renk=None):
    """**kalın** ve _italik_ işaretlerini destekler."""
    parcalar = re.split(r"(\*\*[^*]+\*\*|__[^_]+__)", metin)
    for pc in parcalar:
        if not pc:
            continue
        k, i, t = kalin, italik, pc
        if pc.startswith("**") and pc.endswith("**"):
            k, t = True, pc[2:-2]
        elif pc.startswith("__") and pc.endswith("__"):
            i, t = True, pc[2:-2]
        r = par.add_run(t)
        r.bold = k
        r.italic = i
        if boyut:
            r.font.size = Pt(boyut)
        if renk is not None:
            r.font.color.rgb = renk


def madde(doc, metin, kaynak=None, seviye=0, numarali=False):
    if kaynak:
        metin = kaynak.isle(metin)
    stil = "List Number" if numarali else "List Bullet"
    if seviye:
        stil += f" {seviye + 1}"
    par = doc.add_paragraph(style=stil)
    _zengin(par, metin)
    par.paragraph_format.space_after = Pt(3)
    par.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    return par


def baslik(doc, metin, seviye=1, sayfa_basi=False):
    h = doc.add_heading(metin, level=seviye)
    if sayfa_basi:
        h.paragraph_format.page_break_before = True
    return h


def denklem(doc, metin, no=None):
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = par.add_run(metin)
    r.font.name = "Cambria Math"
    r.font.size = Pt(11.5)
    if no:
        r2 = par.add_run(f"    ({no})")
        r2.font.size = Pt(11)
    par.paragraph_format.space_after = Pt(4)
    par.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    return par


def sayfa_sonu(doc):
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


# ---------------------------------------------------------------------------
# Şekil ve tablo başlıkları (SEQ alanlı -> Şekiller/Tablolar listesi)
# ---------------------------------------------------------------------------
class Sayac:
    def __init__(self):
        self.sekil = 0
        self.tablo = 0
        self.etiket: dict[str, str] = {}


def sekil(doc, yol, aciklama, sayac: Sayac, anahtar=None, genislik_cm=15.5, kaynak=None):
    sayac.sekil += 1
    if anahtar:
        sayac.etiket[anahtar] = f"Şekil {sayac.sekil}"
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.paragraph_format.keep_with_next = True
    par.paragraph_format.space_after = Pt(2)
    par.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    par.add_run().add_picture(str(yol), width=Cm(genislik_cm))
    cap = doc.add_paragraph(style="Caption")
    r = cap.add_run("Şekil ")
    r.bold = True
    rn = _alan(cap, "SEQ Şekil \\* ARABIC", str(sayac.sekil))
    rn.bold = True
    r2 = cap.add_run(". ")
    r2.bold = True
    if kaynak:
        aciklama = kaynak.isle(aciklama)
    _zengin(cap, aciklama)
    return cap


def tablo_basligi(doc, aciklama, sayac: Sayac, anahtar=None, kaynak=None):
    sayac.tablo += 1
    if anahtar:
        sayac.etiket[anahtar] = f"Tablo {sayac.tablo}"
    cap = doc.add_paragraph(style="Caption")
    cap.alignment = WD_ALIGN_PARAGRAPH.LEFT
    cap.paragraph_format.keep_with_next = True
    cap.paragraph_format.space_before = Pt(8)
    cap.paragraph_format.space_after = Pt(4)
    r = cap.add_run("Tablo ")
    r.bold = True
    rn = _alan(cap, "SEQ Tablo \\* ARABIC", str(sayac.tablo))
    rn.bold = True
    r2 = cap.add_run(". ")
    r2.bold = True
    if kaynak:
        aciklama = kaynak.isle(aciklama)
    _zengin(cap, aciklama)
    return cap


def _kenar(hucre, ust=None, alt=None):
    tcPr = hucre._tc.get_or_add_tcPr()
    borders = tcPr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tcPr.append(borders)
    for ad, deger in (("top", ust), ("bottom", alt)):
        if deger is None:
            continue
        el = OxmlElement(f"w:{ad}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(deger))
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        borders.append(el)


def _golge(hucre, renk="EEF2F7"):
    tcPr = hucre._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), renk)
    tcPr.append(shd)


def akademik_tablo(doc, basliklar, satirlar, genislikler_cm, boyut=9.5, hiza=None, not_metni=None,
                   kalin_satirlar=(), kaynak=None):
    """Üç çizgili akademik tablo (üst, başlık altı, alt çizgi)."""
    t = doc.add_table(rows=1 + len(satirlar), cols=len(basliklar))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    tblPr = t._tbl.tblPr
    lay = OxmlElement("w:tblLayout")
    lay.set(qn("w:type"), "fixed")
    tblPr.append(lay)
    for j, g in enumerate(genislikler_cm):
        for row in t.rows:
            row.cells[j].width = Cm(g)
    hiza = hiza or (["L"] + ["C"] * (len(basliklar) - 1))
    eslem = {"L": WD_ALIGN_PARAGRAPH.LEFT, "C": WD_ALIGN_PARAGRAPH.CENTER, "R": WD_ALIGN_PARAGRAPH.RIGHT}

    def yaz(hucre, metin, kalin=False, h="L"):
        hucre.text = ""
        par = hucre.paragraphs[0]
        if kaynak:
            metin = kaynak.isle(str(metin))
        _zengin(par, str(metin), kalin=kalin, boyut=boyut)
        par.alignment = eslem[h]
        pf = par.paragraph_format
        pf.space_after = Pt(1)
        pf.space_before = Pt(1)
        pf.line_spacing_rule = WD_LINE_SPACING.SINGLE

    for j, b in enumerate(basliklar):
        c = t.rows[0].cells[j]
        yaz(c, b, kalin=True, h=hiza[j])
        _kenar(c, ust=12, alt=6)
        _golge(c)
    for i, satir in enumerate(satirlar, start=1):
        for j, v in enumerate(satir):
            c = t.rows[i].cells[j]
            yaz(c, v, kalin=(i - 1) in kalin_satirlar, h=hiza[j])
            if i == len(satirlar):
                _kenar(c, alt=12)
    # başlık satırı her sayfada tekrarlansın
    trPr = t.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader")
    th.set(qn("w:val"), "true")
    trPr.append(th)
    for row in t.rows:
        trPr = row._tr.get_or_add_trPr()
        cs = OxmlElement("w:cantSplit")
        trPr.append(cs)
    if not_metni:
        par = doc.add_paragraph()
        if kaynak:
            not_metni = kaynak.isle(not_metni)
        _zengin(par, not_metni, boyut=9)
        par.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
        par.paragraph_format.space_after = Pt(10)
        par.alignment = WD_ALIGN_PARAGRAPH.LEFT
    else:
        doc.add_paragraph().paragraph_format.space_after = Pt(4)
    return t


def yeni_bolum(doc):
    return doc.add_section(WD_SECTION.NEW_PAGE)
