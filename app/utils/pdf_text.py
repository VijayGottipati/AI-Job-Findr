"""Extract plain text from PDF bytes for resume parsing."""

from __future__ import annotations

from io import BytesIO

from pypdf import PasswordType, PdfReader
from pypdf.errors import PdfReadError


def extract_text_from_pdf_bytes(data: bytes) -> str:
    """
    Concatenate text from all pages. Raises ValueError on empty output or read errors.
    """
    if not data:
        raise ValueError("Empty file.")

    try:
        reader = PdfReader(BytesIO(data), strict=False)
    except PdfReadError as e:
        raise ValueError(f"Invalid or corrupted PDF: {e}") from e

    if reader.is_encrypted:
        try:
            if reader.decrypt("") == PasswordType.NOT_DECRYPTED:
                raise ValueError("PDF is password-protected. Remove the password or paste text instead.")
        except ValueError:
            raise
        except Exception as e:
            raise ValueError("Could not decrypt PDF.") from e

    parts: list[str] = []
    for page in reader.pages:
        try:
            t = page.extract_text()
        except Exception:
            t = ""
        if t:
            parts.append(t)

    return "\n\n".join(parts).strip()
