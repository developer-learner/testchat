"""Extract plain text and attachment names from .eml email files."""

from __future__ import annotations

import logging
from email.message import Message
from email.parser import BytesParser
from email.policy import default

from src.services.html_text import html_to_text

logger = logging.getLogger(__name__)

MAX_TEXT_BYTES: int = 1_000_000
MAX_PARTS: int = 512

_STANDARD_HEADERS: frozenset[str] = frozenset(
    {"From", "To", "Cc", "Date", "Subject", "Message-ID", "MIME-Version"}
)

_HEADER_ORDER: tuple[str, ...] = ("From", "To", "Cc", "Date", "Subject")

_FALLBACK_CHARSETS: tuple[str, ...] = ("utf-8", "cp1252", "latin-1")


def _decode_payload(payload: bytes, charset: str | None) -> str:
    """Decode raw bytes to a string using the given charset or fallbacks."""
    charsets_to_try: list[str] = []
    if charset is not None:
        charsets_to_try.append(charset)
    for cs in _FALLBACK_CHARSETS:
        if cs not in charsets_to_try:
            charsets_to_try.append(cs)

    last_error: Exception | None = None
    for index, cs in enumerate(charsets_to_try):
        try:
            return payload.decode(cs)
        except (LookupError, UnicodeDecodeError) as exc:
            logger.debug("Failed to decode with charset %r: %s", cs, exc)
            last_error = exc
            if index < len(charsets_to_try) - 1:
                continue
    raise UnicodeDecodeError(
        "unknown",
        payload[:64],
        0,
        1,
        f"All charset decoding attempts failed; last error: {last_error}",
    )


def _normalize_line_endings(text: str) -> str:
    """Replace CRLF and lone CR with LF."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _collect_headers(msg: Message) -> list[str]:
    """Return formatted header lines for standard present non-empty headers."""
    lines: list[str] = []
    for name in _HEADER_ORDER:
        value = msg.get(name)
        if value is not None and value.strip():
            collapsed = " ".join(value.split())
            lines.append(f"{name}: {collapsed}")
    return lines


def _has_standard_headers(msg: Message) -> bool:
    """Return True if at least one standard header is present and non-empty."""
    for name in _STANDARD_HEADERS:
        value = msg.get(name)
        if value is not None and value.strip():
            return True
    return False


def _is_attachment(part: Message) -> bool:
    """Determine whether a MIME part should be treated as an attachment."""
    disposition = part.get_content_disposition()
    if disposition == "attachment":
        return True
    filename = part.get_filename()
    if filename is not None:
        content_type = part.get_content_type()
        if content_type not in ("text/plain", "text/html"):
            return True
    return False


def _walk_parts(
    part: Message,
    depth: int,
    counter: list[int],
    body_parts: list[str],
    attachments: list[str],
) -> None:
    """Recursively walk MIME parts collecting body text and attachment names.

    Raises ValueError when MAX_PARTS is exceeded or depth exceeds 20.
    """
    if depth > 20:
        raise ValueError("MIME nesting exceeds maximum depth of 20")

    counter[0] += 1
    if counter[0] > MAX_PARTS:
        raise ValueError(f"Email contains more than {MAX_PARTS} MIME parts")

    maintype = part.get_content_maintype()
    content_type = part.get_content_type()

    if maintype == "multipart":
        subparts = part.get_payload()
        if isinstance(subparts, list):
            if content_type == "multipart/alternative":
                _handle_alternative(
                    subparts, depth, counter, body_parts, attachments
                )
            else:
                for subpart in subparts:
                    if isinstance(subpart, Message):
                        _walk_parts(
                            subpart, depth + 1, counter, body_parts, attachments
                        )
        return

    # Non-multipart leaf
    if _is_attachment(part):
        filename = part.get_filename() or "unnamed"
        attachments.append(filename)
        return

    if content_type not in ("text/plain", "text/html"):
        # Ignore other non-text parts
        return

    # Decode the payload
    payload = part.get_payload(decode=True)
    if not isinstance(payload, bytes):
        return

    charset = part.get_content_charset()
    text = _decode_payload(payload, charset)
    text = _normalize_line_endings(text)

    if content_type == "text/html":
        text = html_to_text(text)

    body_parts.append(text)


def _handle_alternative(
    subparts: list,
    depth: int,
    counter: list[int],
    body_parts: list[str],
    attachments: list[str],
) -> None:
    """Handle multipart/alternative: prefer text/plain over text/html."""
    plain_texts: list[str] = []
    html_texts: list[str] = []

    for subpart in subparts:
        if not isinstance(subpart, Message):
            continue

        sub_maintype = subpart.get_content_maintype()
        sub_content_type = subpart.get_content_type()

        if sub_maintype == "multipart":
            _walk_parts(subpart, depth + 1, counter, body_parts, attachments)
            continue

        if _is_attachment(subpart):
            filename = subpart.get_filename() or "unnamed"
            attachments.append(filename)
            continue

        if sub_content_type not in ("text/plain", "text/html"):
            continue

        counter[0] += 1
        if counter[0] > MAX_PARTS:
            raise ValueError(
                f"Email contains more than {MAX_PARTS} MIME parts"
            )

        payload = subpart.get_payload(decode=True)
        if not isinstance(payload, bytes):
            continue

        charset = subpart.get_content_charset()
        text = _decode_payload(payload, charset)
        text = _normalize_line_endings(text)

        if sub_content_type == "text/plain":
            plain_texts.append(text)
        elif sub_content_type == "text/html":
            html_texts.append(text)

    # Use plain texts if any give non-blank result
    non_blank_plain = [t for t in plain_texts if t.strip()]
    if non_blank_plain:
        body_parts.extend(non_blank_plain)
    elif html_texts:
        for html_text in html_texts:
            converted = html_to_text(html_text)
            if converted.strip():
                body_parts.append(converted)


def extract_eml(raw: bytes, limit: int = MAX_TEXT_BYTES) -> str:
    """Extract readable text content from a raw .eml email file.

    Args:
        raw: The raw bytes of the .eml file.
        limit: Maximum number of UTF-8 bytes allowed in the output.

    Returns:
        A string containing formatted headers, body text, and attachment names.

    Raises:
        ValueError: If the input is empty, contains null bytes, lacks standard
            headers, exceeds part limits, produces no content, or exceeds
            the byte limit.
    """
    if not raw:
        raise ValueError("Raw email data is empty")

    if b"\x00" in raw:
        raise ValueError("Raw email data contains null bytes")

    parser = BytesParser(policy=default)
    msg: Message = parser.parsebytes(raw)

    if not _has_standard_headers(msg):
        raise ValueError(
            "Email has no recognised standard headers "
            "(From, To, Cc, Date, Subject, Message-ID, MIME-Version)"
        )

    header_lines = _collect_headers(msg)

    body_parts: list[str] = []
    attachments: list[str] = []
    counter: list[int] = [0]

    _walk_parts(msg, 0, counter, body_parts, attachments)

    if not body_parts and not attachments:
        raise ValueError(
            "Email contains no extractable body text or attachments"
        )

    # Reject emails that have only whitespace-only body parts (headers-only-blank)
    if not any(part.strip() for part in body_parts):
        raise ValueError(
            "Email contains no extractable body text or attachments"
        )

    sections: list[str] = []

    if header_lines:
        sections.append("\n".join(header_lines))

    body_text = "\n".join(body_parts).strip()
    if body_text:
        sections.append(body_text)

    if attachments:
        sections.append("Attachments: " + ", ".join(attachments))

    result = "\n\n".join(sections)

    if len(result.encode("utf-8")) > limit:
        raise ValueError(
            "holds more text than a message can carry"
        )

    return result