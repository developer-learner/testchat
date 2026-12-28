"""Unit tests for shared EPUB extraction (AC-412, AC-414, AC-415, AC-416).

Surface gate (INV-4): imports src.services.epub_file:extract_epub only.
All EPUB inputs are synthetic in-memory ZIP archives.
"""

from io import BytesIO
import socket
import zipfile

import pytest

from src.services.epub_file import extract_epub


def _make_epub(
    chapters: list[tuple[str, str]],
    *,
    spine_order: list[str] | None = None,
    extra_entries: dict[str, bytes] | None = None,
) -> bytes:
    """Build a minimal valid EPUB archive in memory."""
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0"?>'
            '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/content.opf" '
            'media-type="application/oebps-package+xml"/></rootfiles></container>',
        )
        manifest_items = []
        ids: list[str] = []
        for idx, (fname, html) in enumerate(chapters, 1):
            item_id = f"ch{idx}"
            ids.append(item_id)
            manifest_items.append(
                f'<item id="{item_id}" href="{fname}" media-type="application/xhtml+xml"/>'
            )
            zf.writestr(f"OEBPS/{fname}", html.encode("utf-8"))
        order = spine_order if spine_order is not None else ids
        spine_refs = [f'<itemref idref="{item_id}"/>' for item_id in order]
        opf = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
            '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            "<dc:title>Synthetic Anthology</dc:title></metadata>"
            f"<manifest>{''.join(manifest_items)}</manifest>"
            f"<spine>{''.join(spine_refs)}</spine>"
            "</package>"
        )
        zf.writestr("OEBPS/content.opf", opf.encode("utf-8"))
        for path, payload in (extra_entries or {}).items():
            zf.writestr(path, payload)
    return buf.getvalue()


def test_epub_spine_order_headings_unicode_and_strips_scripts(monkeypatch):
    """AC-412, AC-414: chapters follow OPF spine order (not filename order), keep headings/Unicode, strip scripts."""
    def _no_network(*args, **kwargs):
        raise AssertionError("extract_epub must never open network connections")

    monkeypatch.setattr(socket, "create_connection", _no_network)

    # Deliberately name the first-to-read chapter 'z_first.xhtml' and second 'a_second.xhtml'
    # and put ch2 before ch1 in the spine to prove OPF spine order is respected.
    ch1_html = (
        "<html><head><title>HeadNoise</title><style>body{color:red}</style></head>"
        "<body><script>window.pwn='EPUB-XSS';</script>"
        "<h1>Chapter Two: Ending</h1>"
        "<p>Closing café résumé naïve — العربية &amp; עברית.</p>"
        "<img src=\"https://remote.invalid/cover.png\" alt=\"ignored\">"
        "</body></html>"
    )
    ch2_html = (
        "<html><body>"
        "<h1>Chapter One: Opening</h1>"
        "<p>Opening Tamil தமிழ் and Hindi हिन्दी passage.</p>"
        "</body></html>"
    )
    raw = _make_epub(
        [("a_second.xhtml", ch1_html), ("z_first.xhtml", ch2_html)],
        spine_order=["ch2", "ch1"],
    )

    text = extract_epub(raw)
    assert "Chapter One: Opening" in text, f"missing Ch1 heading in:\n{text}"
    assert "Chapter Two: Ending" in text, f"missing Ch2 heading in:\n{text}"
    assert text.index("Chapter One: Opening") < text.index("Chapter Two: Ending"), (
        f"chapters out of spine order:\n{text}"
    )
    assert "தமிழ்" in text and "हिन्दी" in text
    assert "café résumé naïve" in text
    assert "العربية" in text and "עברית" in text
    for forbidden in ("EPUB-XSS", "color:red", "HeadNoise", "remote.invalid", "<script", "<h1>"):
        assert forbidden not in text, f"forbidden token {forbidden!r} leaked in:\n{text}"


def test_epub_drm_damaged_bomb_traversal_and_oversized_rejected():
    """AC-415, AC-416: DRM, empty, corrupt, traversal, entry bomb, expanded bomb, oversized rejected."""
    rights_drm = _make_epub(
        [("c1.xhtml", "<html><body><p>Locked</p></body></html>")],
        extra_entries={"META-INF/rights.xml": b"<rights/>"},
    )
    enc_drm = _make_epub(
        [("c1.xhtml", "<html><body><p>Locked</p></body></html>")],
        extra_entries={
            "META-INF/encryption.xml": (
                b'<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                b'<EncryptedData xmlns="http://www.w3.org/2001/04/xmlenc#">'
                b'<EncryptionMethod Algorithm="http://www.w3.org/2001/04/xmlenc#aes128-cbc"/>'
                b"</EncryptedData></encryption>"
            )
        },
    )
    for label, drm_raw in [("rights-drm", rights_drm), ("encryption-drm", enc_drm)]:
        try:
            got = extract_epub(drm_raw)
        except ValueError as exc:
            msg = str(exc).lower()
            assert any(k in msg for k in ("protect", "drm", "encrypt")), (
                f"{label}: expected DRM message, got {exc!r}"
            )
        else:
            pytest.fail(f"{label}: expected ValueError for DRM EPUB, got {got!r}")

    # Zip-flag encrypted entry
    flag_buf = BytesIO()
    with zipfile.ZipFile(flag_buf, "w") as zf:
        zf.writestr("META-INF/container.xml", "<container/>")
    flag_bytes = bytearray(flag_buf.getvalue())
    flag_bytes[flag_bytes.index(b"PK\x01\x02") + 8] |= 1

    # Path traversal archive
    trav_buf = BytesIO()
    with zipfile.ZipFile(trav_buf, "w") as zf:
        zf.writestr("../escape.xhtml", "<p>bad</p>")

    # Too many entries (>512)
    many_buf = BytesIO()
    with zipfile.ZipFile(many_buf, "w") as zf:
        for i in range(515):
            zf.writestr(f"OEBPS/p{i}.xhtml", "<p>x</p>")

    # Tiny compressed zip bomb (>24 MiB expanded)
    bomb_buf = BytesIO()
    with zipfile.ZipFile(bomb_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("OEBPS/huge.xhtml", b"A" * (25 * 1024 * 1024))

    for label, bad in [
        ("empty", b""),
        ("not-a-zip", b"not an epub at all"),
        ("zip-flag-encrypted", bytes(flag_bytes)),
        ("path-traversal", trav_buf.getvalue()),
        ("too-many-entries", many_buf.getvalue()),
        ("expanded-bomb", bomb_buf.getvalue()),
    ]:
        try:
            got = extract_epub(bad)
        except ValueError as exc:
            assert str(exc), f"{label}: empty ValueError message"
        else:
            pytest.fail(f"{label}: expected ValueError, got {got!r}")

    big_epub = _make_epub([("c1.xhtml", f"<html><body><p>{'B' * 2500}</p></body></html>")])
    try:
        got = extract_epub(big_epub, limit=1000)
    except ValueError as exc:
        msg = str(exc).lower()
        assert "more text" in msg or "limit" in msg, f"oversized: unexpected message {exc!r}"
    else:
        pytest.fail(f"oversized EPUB: expected ValueError, got {len(got)} chars")
