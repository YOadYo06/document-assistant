"""Builds the sample PDFs from the text files (pages are separated by a form feed)."""
import io
from pathlib import Path

import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

CORPUS = Path(__file__).parent / "corpus"
FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf",
         "/System/Library/Fonts/Supplemental/Arial.ttf"]


def build(source: Path) -> bytes:
    font = next((f for f in FONTS if Path(f).exists()), None)
    if font is None:
        raise SystemExit("add the path of a .ttf font with Arabic letters to FONTS in eval/corpus_pdf.py")
    pdfmetrics.registerFont(TTFont("Body", font))
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, invariant=True)
    arabic = source.stem.endswith(".ar")
    for page in source.read_text(encoding="utf-8").split("\f"):
        pdf.setFont("Body", 11)
        line = page.strip()
        if arabic:
            pdf.drawRightString(550, 780, get_display(arabic_reshaper.reshape(line)))
        else:
            words, y, current = line.split(), 780, ""
            for word in words:
                if len(current) + len(word) > 80:
                    pdf.drawString(50, y, current)
                    y, current = y - 16, ""
                current = f"{current} {word}".strip()
            pdf.drawString(50, y, current)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()