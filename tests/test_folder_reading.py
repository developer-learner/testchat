"""What a connected folder gives the model, and what it never gives (AC-264..AC-272).

Surface gate (INV-4): src.main:app and src.services.folder_tools only. The
documents are generated in memory; nothing is read outside tmp_path.
"""
import io
import os
from pathlib import Path

import pytest
from docx import Document
from fastapi.testclient import TestClient
from openpyxl import Workbook
from PIL import Image

import src.services.folder_tools as folder_tools
from src.main import app

CLIENT = TestClient(app)


def _pdf(text: str) -> bytes:
    stream = f"BT /F1 18 Tf 20 100 Td ({text}) Tj ET".encode()
    parts = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 400 200]/Contents 4 0 R"
        b"/Resources<</Font<</F1<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>>>",
        b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream),
    ]
    out, offsets = b"%PDF-1.4\n", []
    for n, body in enumerate(parts, 1):
        offsets.append(len(out))
        out += b"%d 0 obj%s endobj\n" % (n, body)
    xref = len(out)
    out += b"xref\n0 5\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer<</Size 5/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % xref


def _image(fmt: str) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (300, 200), "red").save(out, fmt)
    return out.getvalue()


@pytest.fixture
def folder(tmp_path) -> Path:
    root = tmp_path / "house"
    (root / "papers").mkdir(parents=True)
    (root / "notes").write_text("Boiler visit on 14 March\n")
    (root / "app.conf").write_text("pump_limit = 7\n")
    (root / "papers" / "manual.pdf").write_bytes(_pdf("Gate code Tangerine"))
    doc = Document()
    doc.add_paragraph("Monthly rent is 1840")
    doc.save(str(root / "papers" / "lease.docx"))
    book = Workbook()
    book.active.append(["Insurance", 612])
    book.save(root / "papers" / "costs.xlsx")
    (root / "meter.png").write_bytes(_image("PNG"))
    (root / "papers" / "scan.pdf").write_bytes(_image("PDF"))
    return root


def _read(root: Path, path: str, see: bool = True, **more) -> folder_tools.Lookup:
    return folder_tools.run(root, "read_file", {"path": path, **more}, see)


def test_every_supported_type_is_read(folder):
    """AC-264: text is known by its content, documents by their text."""
    for path, words in {
        "notes": "14 March",
        "app.conf": "pump_limit = 7",
        "papers/manual.pdf": "Gate code Tangerine",
        "papers/lease.docx": "Monthly rent is 1840",
        "papers/costs.xlsx": "Insurance\t612",
    }.items():
        found = _read(folder, path)
        assert words in found.text, path
        assert found.step == f"Read {path}"
        assert not found.images


def test_listing_and_search_cover_subfolders(folder):
    """AC-265."""
    listed = folder_tools.run(folder, "list_files", {"path": ""}, True).text
    for name in ("notes", "app.conf", "meter.png", "papers/lease.docx"):
        assert name in listed
    inside = folder_tools.run(folder, "list_files", {"path": "papers"}, True).text
    assert "papers/lease.docx" in inside and "app.conf" not in inside

    def search(text: str) -> str:
        return folder_tools.run(folder, "search", {"text": text}, True).text

    assert "papers/lease.docx: Monthly rent is 1840" in search("RENT monthly")
    assert "papers/manual.pdf" in search("tangerine")
    assert "papers/costs.xlsx" in search("insurance")
    assert "meter.png" in search("meter")
    assert "2 files have no searchable text" in search("boiler")


def test_long_file_is_read_in_sections(folder):
    """AC-266: far past the 24000-byte attachment limit, nothing is lost."""
    body = "".join(f"line {n}\n" for n in range(9000))
    (folder / "long.log").write_text(body)
    got, start = "", 0
    for _ in range(50):
        found = _read(folder, "long.log", start=start).text
        head, part = found.split("\n\n", 1)
        got += part
        if "start=" not in head:
            break
        start = int(head.split("start=")[1].rstrip("."))
    assert got == body


def test_pictures_and_scans_need_a_vision_model(folder):
    """AC-267."""
    for path in ("meter.png", "papers/scan.pdf"):
        seen = _read(folder, path)
        assert len(seen.images) == 1
        label, url = seen.images[0]
        assert path in label and url.startswith("data:image/")
        blind = _read(folder, path, see=False)
        assert not blind.images
        assert "cannot see images" in blind.text


def test_nothing_outside_the_folder_is_reachable(folder):
    """AC-268."""
    (folder.parent / "outside.txt").write_text("FORBIDDEN")
    (folder / "link.txt").symlink_to(folder.parent / "outside.txt")
    (folder / "linkdir").symlink_to(folder.parent, target_is_directory=True)
    for path in ("../outside.txt", str(folder.parent / "outside.txt"), "link.txt", "linkdir/outside.txt"):
        found = _read(folder, path)
        assert "FORBIDDEN" not in found.text and "Could not" in found.text, path
    assert "link" not in folder_tools.run(folder, "list_files", {}, True).text
    assert "outside.txt" not in folder_tools.run(folder, "search", {"text": "FORBIDDEN"}, True).text


def test_hidden_password_and_clutter_files_are_blocked(folder):
    """AC-269."""
    names = [
        ".env", "prod.env", "id_rsa", "server.pem", "Passwords.txt", "credentials.json",
        ".git/config", "node_modules/pkg/index.js",
    ]
    for name in names:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text("FORBIDDEN")
    listed = folder_tools.run(folder, "list_files", {}, True).text
    for name in names:
        assert name not in listed
        assert "FORBIDDEN" not in _read(folder, name).text, name
    assert "FORBIDDEN" not in folder_tools.run(folder, "search", {"text": "FORBIDDEN"}, True).text


def test_lookups_never_change_the_folder(folder):
    """AC-270."""
    def state() -> dict:
        return {
            str(p): (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else b"")
            for p in sorted(folder.rglob("*"))
        }

    before = state()
    for path in ("notes", "papers/lease.docx", "papers/manual.pdf", "papers/costs.xlsx", "meter.png"):
        _read(folder, path)
    folder_tools.run(folder, "search", {"text": "rent"}, True)
    for name in ("write_file", "delete_file"):
        assert "no tool named" in folder_tools.run(folder, name, {"path": "notes"}, True).text
    assert state() == before


def test_changed_document_is_read_again(folder):
    """AC-271."""
    path = folder / "papers" / "lease.docx"
    assert "1840" in _read(folder, "papers/lease.docx").text
    doc = Document()
    doc.add_paragraph("Monthly rent is now 1975, agreed in May")
    doc.save(str(path))
    os.utime(path, ns=(1, 1))
    assert "1975" in _read(folder, "papers/lease.docx").text


def test_unreadable_files_say_why(folder):
    """AC-272."""
    (folder / "photo.heic").write_bytes(b"\0\1\2" * 50)
    (folder / "broken.docx").write_bytes(b"not a document")
    assert "not a text file" in _read(folder, "photo.heic").text
    assert "could not be opened" in _read(folder, "broken.docx").text
    gone = _read(folder, "gone.txt")
    assert "No file named gone.txt" in gone.text
    assert gone.step == "Could not read gone.txt"


def test_check_accepts_a_folder_and_refuses_unsafe_ones(folder, tmp_path):
    """AC-273."""
    ok = CLIENT.post("/api/v1/folders/check", json={"path": str(folder)})
    assert ok.status_code == 200
    assert ok.json() == {"path": str(folder.resolve()), "name": "house", "files": 7, "more": False}
    (tmp_path / ".private").mkdir()
    for bad in (str(tmp_path / "nowhere"), str(Path.home()), "/", "house", "", str(tmp_path / ".private")):
        refused = CLIENT.post("/api/v1/folders/check", json={"path": bad})
        assert refused.status_code == 422, bad
        assert isinstance(refused.json()["detail"], str)


def test_only_local_addresses_are_served(folder):
    """AC-274: a web page cannot reach this app through its own domain name."""
    body = {"path": str(folder)}
    for host in ("127.0.0.1:8080", "localhost:8080"):
        assert CLIENT.post("/api/v1/folders/check", json=body, headers={"Host": host}).status_code == 200
    assert CLIENT.post(
        "/api/v1/folders/check", json=body, headers={"Host": "evil.example"}
    ).status_code == 400
