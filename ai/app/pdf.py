import io

from pypdf import PdfReader


class PdfError(ValueError):
    pass


def extract_text(data: bytes, max_pages: int = 10) -> tuple[str, int]:
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = reader.pages[:max_pages]
        text = "\n".join((p.extract_text() or "") for p in pages)
    except Exception as e:  # pypdf raises many types on malformed files
        raise PdfError(f"Could not read PDF: {e}") from e
    text = "\n".join(line.rstrip() for line in text.splitlines())
    if len(text.strip()) < 30:
        raise PdfError("PDF has no extractable text (scanned image?)")
    return text, len(reader.pages)
