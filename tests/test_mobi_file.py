"""Unit tests for shared MOBI extraction (AC-413..AC-416).

Surface gate (INV-4): imports src.services.mobi_file:extract_mobi only.
All MOBI inputs are synthetic in-memory PalmDB/MOBI7 fixtures.
"""

import socket
import struct
import tempfile
from pathlib import Path

import pytest

from src.services.mobi_file import extract_mobi


def _make_mobi(
    html_text: str,
    *,
    encryption: int = 0,
    declared_text_len: int | None = None,
) -> bytes:
    """Build a minimal valid PalmDB/MOBI7 file with uncompressed UTF-8 HTML."""
    body = html_text.encode("utf-8")
    rec_size = 4096
    text_recs = [body[i : i + rec_size] for i in range(0, len(body), rec_size)] or [b" "]
    tlen = len(body) if declared_text_len is None else declared_text_len
    palmdoc = struct.pack(">HHIHHHH", 1, 0, tlen, len(text_recs), rec_size, encryption, 0)
    title = b"Synthetic Mobi"
    mobi_hdr = bytearray(232)
    struct.pack_into(">4sIIIII", mobi_hdr, 0, b"MOBI", 232, 2, 65001, 1, 6)
    for off in range(24, 232, 4):
        struct.pack_into(">I", mobi_hdr, off, 0xFFFFFFFF)
    struct.pack_into(">II", mobi_hdr, 68, 16 + 232, len(title))
    struct.pack_into(">I", mobi_hdr, 64, 1 + len(text_recs))
    struct.pack_into(">I", mobi_hdr, 92, 1 + len(text_recs))
    struct.pack_into(">I", mobi_hdr, 112, 0)
    struct.pack_into(">H", mobi_hdr, 226, 0)
    rec0 = palmdoc + bytes(mobi_hdr) + title + b"\x00\x00"
    records = [rec0, *text_recs]
    pdb = bytearray(78)
    pdb[0:14] = b"Synthetic_Mobi"
    pdb[60:68] = b"BOOKMOBI"
    struct.pack_into(">H", pdb, 76, len(records))
    offset = 78 + 8 * len(records) + 2
    entries = bytearray()
    for i, rec in enumerate(records):
        entries += struct.pack(">IB3s", offset, 0, i.to_bytes(3, "big"))
        offset += len(rec)
    return bytes(pdb) + bytes(entries) + b"\x00\x00" + b"".join(records)


def test_mobi_extracts_unicode_strips_scripts_and_cleans_tempdir(monkeypatch):
    """AC-413, AC-414: extracts headings and Unicode, strips scripts/remote images, leaves no mobiex tempdirs."""
    def _no_network(*args, **kwargs):
        raise AssertionError("extract_mobi must never make network connections")

    monkeypatch.setattr(socket, "create_connection", _no_network)

    tmp_root = Path(tempfile.gettempdir())
    before = {p.name for p in tmp_root.glob("mobiex*")}

    raw = _make_mobi(
        "<html><head><style>.x{color:green}</style></head>"
        "<body><script>window.evil='MOBI-XSS';</script>"
        "<h1>Chapter 1: Dawn</h1>"
        "<p>Café naïve — தமிழ் हिन्दी — العربية עברית.</p>"
        "<img src=\"https://remote.invalid/mobi.png\" alt=\"ignored\">"
        "<h2>Chapter 2: Noon</h2>"
        "<p>Closing passage complete.</p>"
        "</body></html>"
    )
    text = extract_mobi(raw)

    after = {p.name for p in tmp_root.glob("mobiex*")}
    assert after <= before, f"left behind temporary mobiex dirs: {after - before}"

    assert "Chapter 1: Dawn" in text and "Chapter 2: Noon" in text, f"got:\n{text}"
    assert text.index("Chapter 1: Dawn") < text.index("Chapter 2: Noon")
    assert "Café naïve" in text and "தமிழ்" in text and "हिन्दी" in text
    assert "العربية" in text and "עברית" in text
    for forbidden in ("MOBI-XSS", "color:green", "remote.invalid", "<script", "<h1>"):
        assert forbidden not in text, f"forbidden token {forbidden!r} leaked in:\n{text}"


def test_mobi_drm_damaged_bomb_and_oversized_rejected():
    """AC-415, AC-416: DRM, empty, misnamed, header bomb, and oversized MOBI rejected cleanly."""
    drm = _make_mobi("<html><body><p>Locked chapter</p></body></html>", encryption=2)
    try:
        got = extract_mobi(drm)
    except ValueError as exc:
        msg = str(exc).lower()
        assert any(k in msg for k in ("protect", "drm", "encrypt")), (
            f"drm: expected DRM refusal, got {exc!r}"
        )
    else:
        pytest.fail(f"drm: expected ValueError, got {got!r}")

    bomb = _make_mobi(
        "<html><body><p>Tiny payload claiming huge size</p></body></html>",
        declared_text_len=30 * 1024 * 1024,
    )
    for label, bad in [
        ("empty", b""),
        ("png-renamed", b"\x89PNG\r\n\x1a\n" + b"\x00" * 100),
        ("plain-text", b"not a mobi book at all" * 10),
        ("header-bomb", bomb),
    ]:
        try:
            got = extract_mobi(bad)
        except ValueError as exc:
            assert str(exc), f"{label}: empty ValueError message"
        else:
            pytest.fail(f"{label}: expected ValueError, got {got!r}")

    big = _make_mobi(f"<html><body><p>{'M' * 2500}</p></body></html>")
    try:
        got = extract_mobi(big, limit=1000)
    except ValueError as exc:
        msg = str(exc).lower()
        assert "more text" in msg or "limit" in msg, f"oversized: unexpected message {exc!r}"
    else:
        pytest.fail(f"oversized MOBI: expected ValueError, got {len(got)} chars")


def test_mobi_palmdoc_header_reserved_and_upfront_drm(monkeypatch):
    """AC-420: 16-byte PalmDOC unpacks encryption at offset 12, ignores reserved at offset 14."""
    # 1. Valid unencrypted MOBI with non-zero reserved field at PalmDOC offset 14 must succeed.
    raw_valid = bytearray(_make_mobi("<html><body><h1>Reserved OK</h1><p>Body text.</p></body></html>"))
    rec0_off = struct.unpack_from(">I", raw_valid, 78)[0]
    struct.pack_into(">H", raw_valid, rec0_off + 14, 0x1234)
    text = extract_mobi(bytes(raw_valid))
    assert "Reserved OK" in text and "Body text." in text

    # 2. DRM (encryption_type != 0 at offset 12) must be rejected upfront before mobi.extract runs.
    import mobi as mobi_lib

    def _boom(*args, **kwargs):
        raise AssertionError("mobi.extract must not be called for DRM-flagged PalmDOC")

    monkeypatch.setattr(mobi_lib, "extract", _boom)
    drm = _make_mobi("<html><body><p>Locked</p></body></html>", encryption=2)
    with pytest.raises(ValueError) as exc_info:
        extract_mobi(drm)
    msg = str(exc_info.value).lower()
    assert any(k in msg for k in ("protect", "drm", "encrypt")), f"got {exc_info.value!r}"


def test_mobi_limit_checks_extracted_text_not_raw_html():
    """AC-421: size limit applies to extracted UTF-8 text bytes, not raw HTML markup bytes."""
    # Heavy HTML/CSS/script markup (> 2500 raw bytes) but tiny extracted plain text (< 100 bytes).
    filler_style = "/* " + ("x" * 2400) + " */"
    html = (
        f"<html><head><style>{filler_style}</style></head>"
        "<body><h1>Short Title</h1><p>Small body.</p></body></html>"
    )
    raw = _make_mobi(html)
    text = extract_mobi(raw, limit=500)
    assert "Short Title" in text and "Small body." in text
