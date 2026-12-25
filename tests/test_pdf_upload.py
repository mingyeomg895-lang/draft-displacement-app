from decimal import Decimal

import pytest

from draft_displacement import pdf_upload


def _make_pdf(content_stream: bytes) -> bytes:
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(content_stream)).encode() + b" >>\nstream\n"
        + content_stream
        + b"\nendstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode())
        pdf.extend(body)
        pdf.extend(b"\nendobj\n")
    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode()
    )
    return bytes(pdf)


def _token(text: str, x: float, y: float, confidence: float = 0.99):
    return pdf_upload.OCRToken(
        text=text,
        confidence=confidence,
        box=((x, y), (x + 40, y), (x + 40, y + 12), (x, y + 12)),
    )


def test_text_pdf_extracts_embedded_text_without_running_ocr(monkeypatch):
    monkeypatch.setattr(
        pdf_upload,
        "_run_ocr",
        lambda image: pytest.fail("text PDF must not invoke OCR"),
    )
    pdf_bytes = _make_pdf(b"BT /F1 12 Tf 72 720 Td (DRAFT DISP 3.000 4306.4) Tj ET")

    uploaded = pdf_upload.read_uploaded_pdf("table.pdf", pdf_bytes)

    assert uploaded.ocr_used is False
    assert uploaded.pages[0].text.strip() == "DRAFT DISP 3.000 4306.4"


def test_scanned_pdf_uses_ocr_and_extracts_draft_displacement(monkeypatch):
    tokens = (
        _token("DRAFT", 10, 10),
        _token("DISP", 100, 10),
        _token("3.000", 10, 30),
        _token("4306.4", 100, 30),
        _token("3.100", 10, 50),
        _token("4474.0", 100, 50),
    )
    monkeypatch.setattr(pdf_upload, "_run_ocr", lambda image: tokens)
    pdf_bytes = _make_pdf(b"")

    uploaded = pdf_upload.read_uploaded_pdf("scan.pdf", pdf_bytes)

    assert uploaded.ocr_used is True
    assert "DRAFT" in uploaded.pages[0].text
    assert uploaded.hydrostatic_points == (
        pdf_upload.HydrostaticPoint(Decimal("3.000"), Decimal("4306.4")),
        pdf_upload.HydrostaticPoint(Decimal("3.100"), Decimal("4474.0")),
    )


def test_bad_pdf_has_a_readable_upload_error():
    with pytest.raises(ValueError, match="유효한 PDF"):
        pdf_upload.read_uploaded_pdf("broken.pdf", b"not a PDF")
