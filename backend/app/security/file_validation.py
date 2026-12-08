"""Allowlist-based file upload validation with filename, size, and magic-byte inspection."""

import hashlib
import io
import os
import re
import zipfile
from dataclasses import dataclass

DEFAULT_MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MiB

ALLOWED_EXTENSION_MIMES: dict[str, frozenset[str]] = {
    ".pdf": frozenset({"application/pdf"}),
    ".txt": frozenset({"text/plain"}),
    ".csv": frozenset({"text/csv", "text/plain", "application/csv"}),
    ".png": frozenset({"image/png"}),
    ".jpg": frozenset({"image/jpeg"}),
    ".jpeg": frozenset({"image/jpeg"}),
    ".docx": frozenset({
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }),
    ".xlsx": frozenset({
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }),
}

DANGEROUS_EXTENSIONS = frozenset({
    ".exe", ".dll", ".bat", ".cmd", ".com", ".msi", ".ps1", ".sh", ".bash",
    ".php", ".phtml", ".py", ".rb", ".pl", ".cgi", ".jsp", ".asp", ".aspx",
    ".js", ".mjs", ".cjs", ".html", ".htm", ".svg", ".xml", ".vbs", ".jar",
})

WINDOWS_RESERVED_NAMES = frozenset({
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
})

SAFE_FILENAME_CHAR_RE = re.compile(r"[^A-Za-z0-9._ -]+")
WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")


class FileValidationError(Exception):
    """Domain error raised when a candidate file fails security validation."""

    def __init__(self, message: str, code: str = "INVALID_FILE", status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


@dataclass(frozen=True)
class ValidatedFile:
    """Normalized metadata produced after full filename, size, and content verification."""

    sanitized_filename: str
    extension: str
    detected_mime_type: str
    size_bytes: int
    sha256_hex: str


def validate_filename(raw_filename: str | None) -> tuple[str, str]:
    """Validate raw client filename against traversal, dangerous names, and allowlisted extensions."""
    if not raw_filename or not isinstance(raw_filename, str):
        raise FileValidationError("Filename is required.", code="INVALID_FILENAME")

    if "\x00" in raw_filename or any(ord(ch) < 32 for ch in raw_filename):
        raise FileValidationError(
            "Filename contains invalid control characters.",
            code="INVALID_FILENAME",
        )

    if "/" in raw_filename or "\\" in raw_filename or ".." in raw_filename:
        raise FileValidationError(
            "Path traversal or directory separators are not permitted in filenames.",
            code="PATH_TRAVERSAL_REJECTED",
        )

    if WINDOWS_DRIVE_RE.match(raw_filename):
        raise FileValidationError(
            "Drive prefixes are not permitted in filenames.",
            code="PATH_TRAVERSAL_REJECTED",
        )

    stripped = raw_filename.strip()
    if not stripped or stripped in {".", ".."} or stripped.startswith(".") or stripped.endswith("."):
        raise FileValidationError("Filename is invalid.", code="INVALID_FILENAME")

    if len(stripped) > 255:
        raise FileValidationError("Filename exceeds maximum length of 255 characters.", code="INVALID_FILENAME")

    stem_parts = stripped.split(".")
    if len(stem_parts) < 2:
        raise FileValidationError("File must include an allowed extension.", code="INVALID_FILE_TYPE")

    # Reject hidden/double dangerous extensions such as payload.pdf.exe or image.php.png
    for part in stem_parts[1:]:
        candidate_ext = f".{part.lower()}"
        if candidate_ext in DANGEROUS_EXTENSIONS:
            raise FileValidationError(
                f"Executable or active content extension '{candidate_ext}' is forbidden.",
                code="INVALID_FILE_TYPE",
            )

    ext = f".{stem_parts[-1].lower()}"
    if ext not in ALLOWED_EXTENSION_MIMES:
        raise FileValidationError(
            f"File extension '{ext}' is not on the allowed list.",
            code="INVALID_FILE_TYPE",
        )

    base_name = stem_parts[0].upper()
    if base_name in WINDOWS_RESERVED_NAMES:
        raise FileValidationError("Reserved system filenames are not permitted.", code="INVALID_FILENAME")

    sanitized = SAFE_FILENAME_CHAR_RE.sub("_", stripped).strip(" .")
    if not sanitized or os.path.splitext(sanitized)[1].lower() != ext:
        raise FileValidationError("Filename contains unsupported characters.", code="INVALID_FILENAME")

    return sanitized, ext


def _detect_ooxml_mime(content: bytes) -> str | None:
    """Inspect ZIP container structure to distinguish .docx vs .xlsx from generic ZIP."""
    try:
        with zipfile.ZipFile(io.BytesIO(content), "r") as archive:
            names = set(archive.namelist())
    except zipfile.BadZipFile:
        return None

    if "[Content_Types].xml" not in names:
        return None
    if any(name.startswith("word/") for name in names):
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if any(name.startswith("xl/") for name in names):
        return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return None


def _is_valid_utf8_text(content: bytes) -> bool:
    """Confirm text/csv payload contains valid UTF-8 without binary NUL bytes."""
    if b"\x00" in content:
        return False
    try:
        content.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def sniff_content_mime(content: bytes, expected_extension: str) -> str:
    """Determine actual MIME type from magic bytes / structure rather than client headers."""
    if content.startswith(b"%PDF-"):
        return "application/pdf"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith((b"PK\x03\x04", b"PK\x05\x06")):
        ooxml_mime = _detect_ooxml_mime(content)
        if ooxml_mime is not None:
            return ooxml_mime
        raise FileValidationError(
            "Archive payload does not match an allowed Office document format.",
            code="INVALID_FILE_TYPE",
        )

    if expected_extension in {".txt", ".csv"} and _is_valid_utf8_text(content):
        return "text/csv" if expected_extension == ".csv" else "text/plain"

    raise FileValidationError(
        "File signature does not match any allowed document format.",
        code="MIME_SIGNATURE_MISMATCH",
    )


def validate_upload_file(
    raw_filename: str | None,
    content: bytes,
    declared_mime_type: str | None = None,
    *,
    max_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES,
) -> ValidatedFile:
    """Validate filename, extension, size, declared MIME, and actual magic-byte content."""
    sanitized_name, ext = validate_filename(raw_filename)

    if not isinstance(content, (bytes, bytearray)):
        raise FileValidationError("Invalid file content stream.", code="INVALID_FILE")
    raw_bytes = bytes(content)

    size_bytes = len(raw_bytes)
    if size_bytes == 0:
        raise FileValidationError("Empty files cannot be uploaded.", code="EMPTY_FILE")
    if size_bytes > max_size_bytes:
        raise FileValidationError(
            f"File exceeds maximum allowed size of {max_size_bytes} bytes.",
            code="FILE_TOO_LARGE",
            status_code=413,
        )

    detected_mime = sniff_content_mime(raw_bytes, ext)
    allowed_mimes_for_ext = ALLOWED_EXTENSION_MIMES[ext]
    if detected_mime not in allowed_mimes_for_ext:
        raise FileValidationError(
            f"File content ({detected_mime}) does not match extension '{ext}'.",
            code="MIME_EXTENSION_MISMATCH",
        )

    if declared_mime_type:
        cleaned_declared = declared_mime_type.split(";", 1)[0].strip().lower()
        if cleaned_declared and cleaned_declared not in allowed_mimes_for_ext:
            raise FileValidationError(
                f"Declared Content-Type '{cleaned_declared}' is not allowed for '{ext}'.",
                code="INVALID_MIME_TYPE",
            )

    digest = hashlib.sha256(raw_bytes).hexdigest()
    return ValidatedFile(
        sanitized_filename=sanitized_name,
        extension=ext,
        detected_mime_type=detected_mime,
        size_bytes=size_bytes,
        sha256_hex=digest,
    )


__all__ = [
    "ALLOWED_EXTENSION_MIMES",
    "DANGEROUS_EXTENSIONS",
    "DEFAULT_MAX_FILE_SIZE_BYTES",
    "FileValidationError",
    "ValidatedFile",
    "sniff_content_mime",
    "validate_filename",
    "validate_upload_file",
]
