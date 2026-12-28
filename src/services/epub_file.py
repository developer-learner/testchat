"""EPUB extraction service.

Extracts plain text from EPUB (ZIP-based) files using only the Python
standard library and the ``html_to_text`` helper.  Domain errors are raised
as ``ValueError``; mapping to a transport error (e.g. HTTPException) is left
to the boundary layer.
"""

import logging
import posixpath
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from typing import Dict, List, Optional

from src.services.html_text import html_to_text

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
MAX_TEXT_BYTES: int = 1_000_000
MAX_ENTRIES: int = 512
MAX_EXPANDED: int = 24 * 1024 * 1024  # 24 MiB

_IDPF_ALGO: str = "idpf.org/2008/embedding"
_ADOBE_ALGO: str = "adobe.com/pdf/enc#RC"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _local_tag(element: ET.Element) -> str:
    """Return the local part of an XML tag, stripping any namespace prefix."""
    tag: str = element.tag if isinstance(element.tag, str) else ""
    return tag.split("}")[-1] if "}" in tag else tag


def _is_encryption_exempt(encrypted_data: ET.Element) -> bool:
    """Check whether an EncryptedData element uses an exempt font-obfuscation algorithm."""
    for method in encrypted_data.iter():
        if _local_tag(method) == "EncryptionMethod":
            algo: str = method.get("Algorithm", "")
            if _IDPF_ALGO in algo or _ADOBE_ALGO in algo:
                return True
    return False


def _resolve_href(href: str, opf_dir: str) -> str:
    """Strip fragment, URL-decode, resolve relative to OPF dir with POSIX normalisation."""
    base: str = href.split("#")[0]
    decoded: str = urllib.parse.unquote(base)
    resolved: str = posixpath.normpath(posixpath.join(opf_dir, decoded))
    if resolved.startswith("/") or resolved.startswith("\\") or ".." in resolved.split("/"):
        raise ValueError(f"Unsafe manifest path: {href!r}")
    return resolved


def _decode_content(raw: bytes) -> str:
    """Decode raw bytes as UTF-8, falling back to cp1252 then latin-1."""
    try:
        logger.debug("Decoding content as UTF-8")
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        logger.debug("UTF-8 decoding failed, trying cp1252")
        try:
            return raw.decode("cp1252")
        except UnicodeDecodeError:
            logger.debug("cp1252 decoding failed, trying latin-1")
            return raw.decode("latin-1")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def extract_epub(data: bytes, limit: int = MAX_TEXT_BYTES) -> str:
    """Extract plain text from EPUB *data*.

    Args:
        data: Raw bytes of an EPUB file.
        limit: Maximum number of UTF-8 bytes of extracted text allowed.

    Returns:
        Extracted plain text with non-empty chapters joined by blank lines.

    Raises:
        ValueError: If *data* is empty, the archive is malformed, copy-protected,
            contains unsafe paths, exceeds size limits, yields no text, or the
            extracted text would exceed *limit*.
    """
    if not data:
        raise ValueError("Empty input data")

    # --- Open and validate ZIP structure -----------------------------------
    import io

    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ValueError("Malformed EPUB: not a valid ZIP archive")

    with zf:
        infos: List[zipfile.ZipInfo] = zf.infolist()

        if len(infos) > MAX_ENTRIES:
            raise ValueError(
                f"Archive has too many entries ({len(infos)}), maximum is {MAX_ENTRIES}"
            )

        total_uncompressed: int = sum(info.file_size for info in infos)
        if total_uncompressed > MAX_EXPANDED:
            raise ValueError(
                f"Total uncompressed size ({total_uncompressed}) exceeds "
                f"maximum ({MAX_EXPANDED})"
            )

        for info in infos:
            if info.flag_bits & 0x1:
                raise ValueError("Copy-protected EPUB: encrypted member detected")
            name: str = info.filename
            if name.startswith("/") or name.startswith("\\") or ".." in name.split("/"):
                raise ValueError(f"Unsafe archive member path: {name!r}")

        # --- Build lowercased member map ------------------------------------
        member_map: Dict[str, str] = {
            info.filename.lower(): info.filename for info in infos
        }

        # --- DRM / encryption checks ----------------------------------------
        if "meta-inf/rights.xml" in member_map:
            raise ValueError("Copy-protected EPUB: DRM rights metadata present")

        if "meta-inf/encryption.xml" in member_map:
            enc_raw: bytes = zf.read(member_map["meta-inf/encryption.xml"])
            try:
                enc_tree = ET.fromstring(enc_raw)
            except ET.ParseError:
                raise ValueError(
                    "Copy-protected EPUB: unable to parse encryption metadata"
                )
            for elem in enc_tree.iter():
                if _local_tag(elem) == "EncryptedData":
                    if not _is_encryption_exempt(elem):
                        raise ValueError(
                            "Copy-protected EPUB: DRM encryption detected"
                        )

        # --- Read container.xml → rootfile full-path -------------------------
        if "meta-inf/container.xml" not in member_map:
            raise ValueError("Malformed EPUB: missing META-INF/container.xml")

        container_raw: bytes = zf.read(member_map["meta-inf/container.xml"])
        try:
            container_tree = ET.fromstring(container_raw)
        except ET.ParseError:
            raise ValueError("Malformed EPUB: cannot parse container.xml")

        rootfile_path: Optional[str] = None
        for elem in container_tree.iter():
            if _local_tag(elem) == "rootfile":
                rootfile_path = elem.get("full-path")
                break

        if rootfile_path is None:
            raise ValueError("Malformed EPUB: no rootfile element in container.xml")

        # --- Parse OPF -------------------------------------------------------
        if rootfile_path.lower() not in member_map:
            raise ValueError(
                f"Malformed EPUB: OPF file not found: {rootfile_path!r}"
            )

        opf_raw: bytes = zf.read(member_map[rootfile_path.lower()])
        try:
            opf_tree = ET.fromstring(opf_raw)
        except ET.ParseError:
            raise ValueError("Malformed EPUB: cannot parse OPF file")

        opf_dir: str = posixpath.dirname(rootfile_path)

        manifest_ids: Dict[str, str] = {}
        spine_idrefs: List[str] = []

        for elem in opf_tree.iter():
            local: str = _local_tag(elem)
            if local == "item":
                item_id: Optional[str] = elem.get("id")
                item_href: Optional[str] = elem.get("href")
                if item_id is not None and item_href is not None:
                    manifest_ids[item_id] = item_href
            elif local == "itemref":
                idref: Optional[str] = elem.get("idref")
                if idref is not None:
                    spine_idrefs.append(idref)

        # --- Resolve chapter paths and collect text --------------------------
        chapters: List[str] = []
        total_utf8_bytes: int = 0

        for idref in spine_idrefs:
            if idref not in manifest_ids:
                continue
            href: str = manifest_ids[idref]
            resolved: str = _resolve_href(href, opf_dir)
            if resolved.lower() not in member_map:
                continue

            chapter_raw: bytes = zf.read(member_map[resolved.lower()])
            html_content: str = _decode_content(chapter_raw)
            text: str = html_to_text(html_content)

            if not text:
                continue

            encoded_len: int = len(text.encode("utf-8"))
            total_utf8_bytes += encoded_len
            if total_utf8_bytes > limit:
                raise ValueError(
                    "The book holds more text than a message can carry. "
                    "Please connect its folder instead."
                )
            chapters.append(text)

        if not chapters:
            raise ValueError("No text could be extracted from the EPUB")

        return "\n\n".join(chapters)