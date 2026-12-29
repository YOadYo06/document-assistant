"""PDF -> list of page texts. Pages without a text layer (scans) go through OCR."""
import threading

import pypdfium2 as pdfium
import pytesseract

from app.config import settings
from app.text import clean

# PDFium is not thread-safe: only one thread may use it at a time
PDF_LOCK = threading.Lock()
OCR_LANGUAGES = "fra+eng+ara"


class UnreadableDocument(Exception):
    """The file itself is the problem, so retrying will not help."""


def extract_pages(data: bytes) -> list[str]:
    with PDF_LOCK:
        try:
            pdf = pdfium.PdfDocument(data)
        except pdfium.PdfiumError as error:
            raise UnreadableDocument(f"cannot open PDF: {error}")
        try:
            if len(pdf) > settings.max_pages:
                raise UnreadableDocument(f"more than {settings.max_pages} pages")
            pages = []
            for page in pdf:
                text = clean(page.get_textpage().get_text_range())
                if len(text) < 20:  # probably a scanned image
                    image = page.render(scale=3).to_pil()  # about 216 dpi
                    text = clean(pytesseract.image_to_string(image, lang=OCR_LANGUAGES, timeout=60))
                pages.append(text)
            return pages
        finally:
            pdf.close()