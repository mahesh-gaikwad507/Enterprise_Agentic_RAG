"""Text extraction and chunking. Input files are untrusted."""
import io
import re

import docx
import pypdfium2 as pdfium
import pytesseract
from PIL import Image

MAX_PAGES = 100
MAX_CHARS = 2_000_000
OCR_DPI = 200
MAX_PIXELS = 25_000_000
HEADING = re.compile(r"(#{1,6})\s+(.+)")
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
            style = block.style.name if block.style else ""
            level = style.removeprefix("Heading ")
            if style != level and level.isdigit() and block.text.strip():
                lines.append("#" * min(int(level), 6) + " " + block.text)
            else:
                lines.append(block.text)
    return "\n".join(lines)


def chunk(pages, size: int = 1000, overlap: int = 150) -> list[tuple[int | None, str]]:
    """Split by heading, then by line. Each piece carries its headings, and a split table
    repeats its header row. A chunk never spans two pages."""
    chunks = []
    for page, text in pages:
        for title, lines in _sections(text):
            body = _pack(lines, size - len(title) - 1, overlap) if lines else [""]
            chunks += [(page, f"{title}\n{piece}".strip()) for piece in body]
    return chunks


def _sections(text: str):
    """Yield (heading path, lines). Headings are Markdown style: '# Title'."""
    path: dict[int, str] = {}
    lines: list[str] = []
    pending = False  # a heading that no section has shown yet

    def title():
        return " > ".join(path[level] for level in sorted(path))[:200]

    for line in (raw.strip() for raw in text.splitlines()):
        if not line:
            continue
        match = HEADING.match(line)
        if not match:
            lines.append(line)
            continue
        level = len(match[1])
        if lines or (pending and level <= max(path)):
            yield title(), lines
        path = {k: v for k, v in path.items() if k < level} | {level: match[2]}
        lines, pending = [], True
    if lines or pending:
        yield title(), lines


def _pack(lines: list[str], size: int, overlap: int) -> list[str]:
    pieces: list[str] = []
    current: list[str] = []
    header = None  # first row of the table being read

    for line in lines:
        is_row = " | " in line
        header = (header or line) if is_row else None
        if current and len("\n".join(current + [line])) > size:
            pieces.append("\n".join(current))
            last = current[-1]
            if is_row and header != line:
                current = [header]
            else:
                current = [last] if len(last) <= overlap else []
            if len("\n".join(current + [line])) > size:
                current = []
        if len(line) > size:
            if current:
                pieces.append("\n".join(current))
                current = []
            pieces += _split_long(line, size, overlap)
        else:
            current.append(line)
    if current:
        pieces.append("\n".join(current))
    return pieces


def _split_long(text: str, size: int, overlap: int) -> list[str]:
    pieces, start = [], 0
    while True:
        end = min(start + size, len(text))
        if end < len(text):
            cut = text.rfind(" ", start, end)
            if cut > start + size // 2:
                end = cut
        pieces.append(text[start:end].strip())
        if end >= len(text):
            return pieces
        start = end - overlap
