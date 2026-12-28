"""Attachment XLSX workbook extraction (M3)."""

import io
import re
import zipfile

from openpyxl import load_workbook

MAX_TEXT_BYTES = 1_000_000
MAX_ENTRIES = 512
MAX_EXPANDED = 24 * 1024 * 1024
OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_RISKY = re.compile(r"(^[/\\]|(^|/)\.\.(/|$)|\.\.)")


def _check_zip(raw: bytes) -> None:
    if raw[:8] == OLE2_MAGIC:
        raise ValueError("Encrypted or binary Excel files are not supported")
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw), "r")
    except Exception as exc:
        raise ValueError(f"Malformed XLSX: {exc}") from exc
    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_ENTRIES:
            raise ValueError("XLSX has too many entries")
        if sum(i.file_size for i in infos) > MAX_EXPANDED:
            raise ValueError("XLSX expanded size exceeds 24 MiB")
        for i in infos:
            if i.flag_bits & 0x1:
                raise ValueError("Encrypted XLSX is not supported")
            if _RISKY.search(i.filename) or ".." in i.filename.replace("\\", "/").split("/"):
                raise ValueError(f"Suspicious path: '{i.filename}'")


def extract_xlsx(raw: bytes, limit: int = MAX_TEXT_BYTES) -> str:
    _check_zip(raw)
    try:
        wb_v = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        wb_f = load_workbook(io.BytesIO(raw), read_only=True, data_only=False)
    except Exception as exc:
        raise ValueError(f"Malformed XLSX file: {exc}") from exc
    blocks: list[str] = []
    used = 0
    try:
        for name in wb_v.sheetnames:
            rows: list[str] = []
            for rv, rf in zip(wb_v[name].iter_rows(values_only=True), wb_f[name].iter_rows(values_only=True)):
                vals = ["" if (v if v is not None else f) is None else str(v if v is not None else f) for v, f in zip(rv, rf)]
                while vals and vals[-1] == "":
                    vals.pop()
                if vals:
                    rows.append("\t".join(vals))
            if rows:
                chunk = "\n".join([f"Sheet: {name}", *rows])
                used += len(chunk.encode()) + (1 if blocks else 0)
                if used > limit:
                    raise ValueError(
                        "The workbook holds more text than a message can carry. Connect its "
                        "folder instead, and the model looks up what it needs."
                    )
                blocks.append(chunk)
    finally:
        wb_v.close()
        wb_f.close()
    return "\n".join(blocks)