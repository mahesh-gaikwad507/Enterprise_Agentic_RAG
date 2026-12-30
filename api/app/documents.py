"""Upload validation and file storage. No parsing happens here."""
import io
import os
import zipfile
from pathlib import Path

ACCESS_ROLES = {"employee", "hr_admin"}
UPLOAD_ROLES = {"contributor", "hr_admin"}
MAX_DOCX_UNPACKED = 100 * 1024 * 1024
MEDIA = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
}


def media_type(filename: str, data: bytes) -> str | None:
    """Return the media type only if the extension and the content agree."""
    suffix = Path(filename).suffix.lower()
    if not data or suffix not in MEDIA:
        return None
    if suffix == ".pdf":
        return MEDIA[suffix] if data.startswith(b"%PDF-") else None
    if suffix == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if "word/document.xml" not in archive.namelist():
                    return None
                if sum(i.file_size for i in archive.infolist()) > MAX_DOCX_UNPACKED:
                    return None
        except zipfile.BadZipFile:
            return None
        return MEDIA[suffix]
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return None if b"\x00" in data else MEDIA[suffix]


def save(root: str, tenant_id: str, document_id: str, data: bytes) -> Path:
    # Paths are built from UUIDs only, never from the uploaded filename.
    folder = Path(root) / tenant_id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / document_id
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)
    return path
