import io
from pathlib import Path

import arabic_reshaper
import pytest
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from app.parsing import UnreadableDocument, extract_pages
from app.text import detect_language, search_form
from tests.pdfs import make_pdf

FONT = next(f for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf",
                        "/System/Library/Fonts/Supplemental/Arial.ttf") if Path(f).exists())  # any font with Arabic


def test_pages_stay_separate():
    pages = extract_pages(make_pdf("first page about holidays", "second page about salaries"))
    assert "holidays" in pages[0] and "salaries" in pages[1]


def test_scanned_page_is_read_with_ocr():
    image = Image.new("RGB", (900, 200), "white")
    ImageDraw.Draw(image).text((30, 60), "Invoice number 4812", fill="black", font=ImageFont.load_default(60))
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawImage(ImageReader(image), 50, 600, width=450, height=100)  # a picture, no text layer
    pdf.save()
    assert "4812" in extract_pages(buffer.getvalue())[0]


def test_arabic_comes_out_in_reading_order():
    sentence = "يحق للموظف إجازة سنوية مدتها 22 يوما"
    pdfmetrics.registerFont(TTFont("DejaVu", FONT))
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.setFont("DejaVu", 14)
    pdf.drawRightString(500, 700, get_display(arabic_reshaper.reshape(sentence)))  # as a real PDF stores it
    pdf.save()
    assert extract_pages(buffer.getvalue())[0] == sentence


def test_broken_file_is_reported():
    with pytest.raises(UnreadableDocument):
        extract_pages(b"%PDF-1.7 garbage")


def test_language_and_arabic_normalization():
    assert detect_language("Combien de jours de congé sont prévus pour le salarié ?") == "fr"
    assert detect_language("How many days of leave does the employee get?") == "en"
    assert detect_language("كم عدد أيام الإجازة السنوية؟") == "ar"
    assert search_form("الإِجَازَةُ") == "الاجازة"