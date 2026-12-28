"""Attachment parser and transport contracts, using generated document bytes."""
from base64 import b64encode
from io import BytesIO

import pytest
from docx import Document
from fastapi.testclient import TestClient

from pypdf import PdfWriter

from src.main import app

CLIENT = TestClient(app)


def _pdf():
    stream = b"BT /F1 14 Tf 30 60 Td (Moon-829) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 250 120] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
    ]
    data = b"%PDF-1.4\n"
    offsets = []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += b"%d 0 obj\n" % number + obj + b"\nendobj\n"
    table = b"xref\n0 6\n0000000000 65535 f \n"
    table += b"".join(b"%010d 00000 n \n" % pos for pos in offsets)
    return data + table + b"trailer\n<< /Root 1 0 R /Size 6 >>\nstartxref\n%d\n%%%%EOF\n" % len(data)


def test_plain_documents():
    """AC-224."""
    from src.services.attachments import extract_file

    data = "தமிழ்,32\nline two".encode()
    for ext in ("TXT", "md", "csv", "py", "js", "ts", "c", "cpp", "java", "swift"):
        name = "sample." + ext
        assert extract_file(name, data) == dict(
            name=name, size=len(data), data=b64encode(data).decode(), text=data.decode()
        )


def test_pdf_text():
    """AC-225."""
    from src.services.attachments import extract_file

    raw = _pdf()
    result = extract_file("bill.pdf", raw)
    assert "Moon-829" in result["text"]
    assert result["data"] == b64encode(raw).decode()


def test_docx_body_and_cells():
    """AC-226."""
    from src.services.attachments import extract_file

    out = BytesIO()
    word = Document()
    word.add_paragraph("Week 43")
    word.add_table(1, 1).cell(0, 0).text = "Fennel 492"
    word.save(out)
    text = extract_file("sales.docx", out.getvalue())["text"]
    assert "Week 43" in text and "Fennel 492" in text


def test_unreadable_files():
    """AC-250."""
    from src.services.attachments import extract_file

    scanned = PdfWriter()
    scanned.add_blank_page(width=200, height=100)
    image_only = BytesIO()
    scanned.write(image_only)
    scanned.encrypt("private", algorithm="RC4-128")
    locked = BytesIO()
    scanned.write(locked)
    for name, raw in [
        ("scan.pdf", image_only.getvalue()), ("private.pdf", locked.getvalue()),
        ("one.txt", b"\x00bad"), ("q.py", b"\xfe\x81\xfd"), ("bad.pdf", b"abc"),
        ("one.docx", b"no"), ("../x.txt", b"hello"), ("run.exe", b"abc"),
        ("blank.txt", b"  "), ("huge.md", b"x" * 1_000_001),
    ]:
        with pytest.raises(ValueError, match=".+"):
            extract_file(name, raw)


def test_upload_bytes():
    """AC-228."""
    response = CLIENT.post("/api/v1/attachments", params={"name": "May.md"}, content=b"May 8")
    assert response.status_code == 200
    assert response.json() == {"name": "May.md", "size": 5, "data": "TWF5IDg=", "text": "May 8"}


def test_rejected_upload():
    """AC-229."""
    for name, raw, status in [
        ("x.docx", b"bad", 422), ("x.exe", b"abc", 422), ("big.txt", b"x" * (25 * 1024 * 1024 + 1), 413)
    ]:
        response = CLIENT.post("/api/v1/attachments", params={"name": name}, content=raw)
        assert response.status_code == status
        assert isinstance(response.json()["detail"], str) and response.json()["detail"]
