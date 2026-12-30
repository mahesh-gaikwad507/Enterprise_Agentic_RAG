"""Text extraction and chunking. Input files are untrusted."""
import io

import docx
import pypdfium2 as pdfium
import pytesseract
from PIL import Image

MAX_PAGES = 100
MAX_CHARS = 2_000_000
OCR_DPI = 200
MAX_PIXELS = 25_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


def extract(media_type: str, data: bytes) -> list[tuple[int | None, str]]:
    """Return (page, text) pairs. Page numbers exist only for PDF."""
    if media_type == "application/pdf":
        pages = _pdf(data)
    elif media_type.endswith("wordprocessingml.document"):
        pages = [(None, _docx(data))]
    else:
        pages = [(None, data.decode("utf-8"))]
    if sum(len(text) for _, text in pages) > MAX_CHARS:
        raise ValueError("document has too much text")
    pages = [(page, text.replace("\x00", "").strip()) for page, text in pages]
    if not any(text for _, text in pages):
        raise ValueError("no text found")
    return pages


def _pdf(data: bytes) -> list[tuple[int, str]]:
    document = pdfium.PdfDocument(data)
    try:
        if len(document) > MAX_PAGES:
            raise ValueError("too many pages")
        pages = []
        for number, page in enumerate(document, start=1):
            text = page.get_textpage().get_text_bounded()
            if not text.strip():  # scanned page
                width, height = page.get_size()
                scale = OCR_DPI / 72
                if width * height * scale * scale > MAX_PIXELS:
                    raise ValueError("page is too large")
                image = page.render(scale=scale).to_pil()
                text = pytesseract.image_to_string(image, timeout=30)
            pages.append((number, text))
        return pages
    finally:
        document.close()


def _docx(data: bytes) -> str:
    lines = []
    for block in docx.Document(io.BytesIO(data)).iter_inner_content():
        if hasattr(block, "rows"):
            lines += [" | ".join(cell.text for cell in row.cells) for row in block.rows]
        else:
            lines.append(block.text)
    return "\n".join(lines)


def chunk(pages, size: int = 1000, overlap: int = 150) -> list[tuple[int | None, str]]:
    """Split each page on a line or word boundary, so a chunk never spans two pages."""
    chunks = []
    for page, text in pages:
        start = 0
        while start < len(text):
            end = min(start + size, len(text))
            if end < len(text):
                cut = max(text.rfind("\n", start, end), text.rfind(" ", start, end))
                if cut > start + size // 2:
                    end = cut
            piece = text[start:end].strip()
            if piece:
                chunks.append((page, piece))
            if end >= len(text):
                break
            start = end - overlap
    return chunks
