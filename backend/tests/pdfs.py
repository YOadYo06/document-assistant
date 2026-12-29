"""Builds small PDFs for tests, so no binary files live in the repository."""
import io
import uuid

from reportlab.pdfgen import canvas


def make_pdf(*pages: str, unique: bool = True) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, invariant=True)
    if unique:
        pdf.setTitle(uuid.uuid4().hex)  # different bytes each time, so no duplicate error
    for text in pages:
        y = 800
        for line in text.split("\n"):
            pdf.drawString(50, y, line)
            y -= 16
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def upload(client, headers, data: bytes, name: str = "doc.pdf"):
    return client.post("/v1/documents", headers=headers, files={"file": (name, data, "application/pdf")})