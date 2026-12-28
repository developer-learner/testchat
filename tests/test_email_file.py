"""Unit tests for shared .eml extraction (AC-406..AC-409).

Surface gate (INV-4): imports src.services.email_file:extract_eml only.
All email inputs are synthetic fixtures generated in memory.
"""

from email.message import EmailMessage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import socket

import pytest

from src.services.email_file import extract_eml


def test_eml_headers_unicode_and_attachments_listed_without_opening():
    """AC-406, AC-408: headers, accents, Indian scripts, RTL, and attachment names only."""
    msg = EmailMessage()
    msg["From"] = "Renée Patel <renee@example.org>"
    msg["To"] = "Arjun Rao <arjun@example.org>"
    msg["Cc"] = "Nadia Haddad <nadia@example.org>"
    msg["Date"] = "Mon, 28 Dec 2026 09:30:00 +0530"
    msg["Subject"] = "Café agenda — தமிழ் & العربية"
    msg.set_content(
        "Bonjour café résumé naïve.\n"
        "தமிழ் மற்றும் हिन्दी குறிப்புகள்.\n"
        "مرحبا بالعالم — עברית.\n",
        charset="utf-8",
    )
    msg.add_attachment(
        b"%PDF-1.4\nSECRET-ATTACHMENT-PAYLOAD-999\n",
        maintype="application",
        subtype="pdf",
        filename="invoice.pdf",
    )
    msg.add_attachment(
        b"\x89PNG\r\n\x1a\n" + b"RAW-PNG-SECRET",
        maintype="image",
        subtype="png",
        filename="diagram.png",
    )

    text = extract_eml(msg.as_bytes())

    assert "From: Renée Patel <renee@example.org>" in text, f"missing From in:\n{text}"
    assert "To: Arjun Rao <arjun@example.org>" in text, f"missing To in:\n{text}"
    assert "Cc: Nadia Haddad <nadia@example.org>" in text, f"missing Cc in:\n{text}"
    assert "Date: Mon, 28 Dec 2026 09:30:00 +0530" in text, f"missing Date in:\n{text}"
    assert "Subject: Café agenda — தமிழ் & العربية" in text, f"missing Subject in:\n{text}"
    assert "café résumé naïve" in text
    assert "தமிழ் மற்றும் हिन्दी" in text
    assert "مرحبا بالعالم" in text and "עברית" in text
    assert "Attachments:" in text and "invoice.pdf" in text and "diagram.png" in text
    assert "SECRET-ATTACHMENT-PAYLOAD-999" not in text
    assert "RAW-PNG-SECRET" not in text


def test_eml_multipart_alternative_extracts_text_once_and_html_only_strips_scripts(monkeypatch):
    """AC-407: plain+HTML extracted once; HTML-only strips scripts/styles/remote images without network."""
    def _no_network(*args, **kwargs):
        raise AssertionError("extract_eml must never make network connections")

    monkeypatch.setattr(socket, "create_connection", _no_network)

    both = EmailMessage()
    both["From"] = "sender@example.org"
    both["To"] = "reader@example.org"
    both["Subject"] = "Dual format notice"
    both.set_content("Unique plain notice 412.\nSecond line.")
    both.add_alternative(
        "<html><body><p>Unique plain notice 412.</p><p>HTML-ONLY-SHADOW-88</p></body></html>",
        subtype="html",
    )

    both_text = extract_eml(both.as_bytes())
    assert both_text.count("Unique plain notice 412.") == 1, f"duplicated body:\n{both_text}"
    assert "HTML-ONLY-SHADOW-88" not in both_text, f"HTML sibling leaked:\n{both_text}"

    html_only = EmailMessage()
    html_only["From"] = "alerts@example.org"
    html_only["To"] = "reader@example.org"
    html_only["Subject"] = "HTML report"
    html_only.set_content(
        "<html><head><title>HiddenHeadTitle</title>"
        "<style>.banner { color: red; }</style></head>"
        "<body><script>window.evil = 'XSS-MARKER';</script>"
        "<noscript>NoScriptNoise</noscript>"
        "<iframe>FrameSecret</iframe>"
        "<h1>Quarterly Summary</h1>"
        "<p>Line one &amp; café.</p>"
        "<img src=\"https://tracker.invalid/pixel.png\" alt=\"ignored\">"
        "<p>Line two complete.</p></body></html>",
        subtype="html",
    )

    html_text = extract_eml(html_only.as_bytes())
    assert "Quarterly Summary" in html_text
    assert "Line one & café." in html_text
    assert "Line two complete." in html_text
    for forbidden in (
        "XSS-MARKER",
        "color: red",
        "HiddenHeadTitle",
        "NoScriptNoise",
        "FrameSecret",
        "tracker.invalid",
        "<script",
        "<p>",
    ):
        assert forbidden not in html_text, f"forbidden token {forbidden!r} leaked in:\n{html_text}"


def test_eml_legacy_encoding_and_long_quoted_thread():
    """AC-407: legacy charsets (windows-1252 / iso-8859-1) and long quoted threads."""
    win_raw = (
        b"From: Billing <billing@example.org>\r\n"
        b"To: Team <team@example.org>\r\n"
        b"Date: Tue, 20 Oct 2026 11:00:00 +0000\r\n"
        b"Subject: Old encoding check\r\n"
        b"MIME-Version: 1.0\r\n"
        b"Content-Type: text/plain; charset=\"windows-1252\"\r\n"
        b"Content-Transfer-Encoding: 8bit\r\n"
        b"\r\n"
        + "Total is €50 at Café — naïve résumé.\r\n".encode("cp1252")
    )
    win_text = extract_eml(win_raw)
    assert "€50" in win_text and "Café" in win_text and "naïve résumé" in win_text, f"got:\n{win_text}"

    iso_raw = (
        b"From: Archive <archive@example.org>\r\n"
        b"To: Reader <reader@example.org>\r\n"
        b"Subject: Latin1 QP\r\n"
        b"MIME-Version: 1.0\r\n"
        b"Content-Type: text/plain; charset=\"iso-8859-1\"\r\n"
        b"Content-Transfer-Encoding: quoted-printable\r\n"
        b"\r\n"
        b"Cr=E8me br=FBl=E9e ready.\r\n"
    )
    iso_text = extract_eml(iso_raw)
    assert "Crème brûlée ready." in iso_text, f"got:\n{iso_text}"

    quoted_lines = ["Latest reply: approved for Friday.", ""]
    for depth in range(1, 5):
        prefix = ">" * depth + " "
        quoted_lines.append(f"{prefix}On Day {depth}, Someone wrote:")
        for line_no in range(20):
            quoted_lines.append(f"{prefix}Quoted line {depth}-{line_no} in thread.")
    quoted_lines.append(">>>> FINAL-QUOTED-MARKER-777")

    thread_msg = EmailMessage()
    thread_msg["From"] = "lead@example.org"
    thread_msg["To"] = "eng@example.org"
    thread_msg["Subject"] = "Re: Re: Re: Schedule"
    thread_msg.set_content("\n".join(quoted_lines))

    thread_text = extract_eml(thread_msg.as_bytes())
    assert "Latest reply: approved for Friday." in thread_text
    assert "FINAL-QUOTED-MARKER-777" in thread_text


def test_eml_damaged_empty_misnamed_and_oversized_rejected():
    """AC-409: empty, binary/misnamed, headerless, blank-body, MIME-bomb, and oversized rejected."""
    for label, bad in [
        ("empty", b""),
        ("png-renamed", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"),
        ("zip-renamed", b"PK\x03\x04\x14\x00\x00\x00"),
        ("plain-no-headers", b"Just some random words with no email headers at all.\n"),
        ("headers-only-blank", b"From: a@example.org\r\nSubject: Empty\r\n\r\n   \r\n"),
    ]:
        try:
            got = extract_eml(bad)
        except ValueError as exc:
            assert str(exc), f"{label}: ValueError message must not be empty"
        else:
            pytest.fail(f"{label}: expected ValueError, but extract_eml returned {got!r}")

    bomb = MIMEMultipart()
    bomb["From"] = "bomb@example.org"
    bomb["Subject"] = "Too many parts"
    for i in range(520):
        bomb.attach(MIMEText(f"part {i}", "plain"))
    try:
        got = extract_eml(bomb.as_bytes())
    except ValueError as exc:
        assert str(exc), "bomb: ValueError message must not be empty"
    else:
        pytest.fail(f"mime-bomb (520 parts): expected ValueError, got {len(got)} chars")

    big = EmailMessage()
    big["From"] = "big@example.org"
    big["Subject"] = "Oversized"
    big.set_content("A" * 2500)
    try:
        got = extract_eml(big.as_bytes(), limit=1000)
    except ValueError as exc:
        msg = str(exc).lower()
        assert "more text" in msg or "limit" in msg, f"oversized: unexpected message {exc!r}"
    else:
        pytest.fail(f"oversized (2500B > limit=1000): expected ValueError, got {len(got)} chars")
