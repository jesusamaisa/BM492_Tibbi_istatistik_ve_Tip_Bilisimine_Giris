"""6. adım: Word (COM) ile alanları/İçindekiler'i günceller, .docx'i kaydeder ve PDF'e aktarır.

Kullanım: python 06_word_guncelle_pdf.py <dosya.docx> [<dosya.pptx>]
Microsoft Word / PowerPoint kurulu olmalıdır (Windows).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pythoncom
import win32com.client as win32


def word_guncelle(yol: Path) -> Path:
    pythoncom.CoInitialize()
    word = win32.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        doc = word.Documents.Open(str(yol), ReadOnly=False, AddToRecentFiles=False)
        for _ in range(2):  # SEQ numaraları sonra TOC sayfa numaraları
            doc.Fields.Update()
            for i in range(1, doc.TablesOfContents.Count + 1):
                doc.TablesOfContents(i).Update()
            for i in range(1, doc.TablesOfFigures.Count + 1):
                doc.TablesOfFigures(i).Update()
        doc.Save()
        pdf = yol.with_suffix(".pdf")
        doc.ExportAsFixedFormat(str(pdf), 17)  # wdExportFormatPDF
        sayfa = doc.ComputeStatistics(2)  # wdStatisticPages
        doc.Close(False)
        print(f"Word: {yol.name} güncellendi, {sayfa} sayfa -> {pdf.name}")
        return pdf
    finally:
        word.Quit()


def ppt_pdf(yol: Path) -> Path:
    pythoncom.CoInitialize()
    ppt = win32.DispatchEx("PowerPoint.Application")
    try:
        sun = ppt.Presentations.Open(str(yol), ReadOnly=True, Untitled=False, WithWindow=False)
        pdf = yol.with_suffix(".pdf")
        sun.SaveAs(str(pdf), 32)  # ppSaveAsPDF
        n = sun.Slides.Count
        sun.Close()
        print(f"PowerPoint: {yol.name}, {n} slayt -> {pdf.name}")
        return pdf
    finally:
        ppt.Quit()


if __name__ == "__main__":
    for a in sys.argv[1:]:
        y = Path(a).resolve()
        if y.suffix.lower() == ".docx":
            word_guncelle(y)
        elif y.suffix.lower() == ".pptx":
            ppt_pdf(y)
