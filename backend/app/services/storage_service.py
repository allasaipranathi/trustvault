"""Unified private storage service supporting local disk and private S3/Backblaze B2."""

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from flask import Response, current_app, make_response, send_file, stream_with_context

_STORAGE_KEY_RE = re.compile(r"^[A-Za-z0-9_-]+\.[A-Za-z0-9]+$")
_STREAM_CHUNK_SIZE = 65536


class StorageServiceError(Exception):
    """Domain error raised when private storage operations fail safely."""

    def __init__(self, message: str, status_code: int = 500, code: str = "STORAGE_ERROR"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


@dataclass
class StoredObjectStream:
    """Handle representing either a verified local file Path or a streaming S3 body."""

    local_path: Path | None = None
    body: Any = None
    content_length: int | None = None

    def close(self) -> None:
        """Close underlying remote stream if opened."""
        if self.body is not None:
            try:
                self.body.close()
            except Exception:
                pass
            self.body = None


def get_storage_backend() -> str:
    """Return the active storage backend identifier (`local` or `s3`)."""
    backend = str(current_app.config.get("STORAGE_BACKEND") or "local").strip().lower()
    if backend not in {"local", "s3"}:
        raise StorageServiceError(
            "Unsupported storage backend configured.",
            status_code=500,
            code="STORAGE_CONFIG_ERROR",
        )
    return backend


def validate_storage_key(storage_key: str | None) -> str:
    """Validate an internal UUID storage key, blocking slashes, null bytes, and traversal."""
    cleaned = (storage_key or "").strip()
    if (
        not cleaned
        or "\x00" in cleaned
        or "/" in cleaned
        or "\\" in cleaned
        or ".." in cleaned
        or not _STORAGE_KEY_RE.match(cleaned)
    ):
        raise StorageServiceError(
            "Invalid document storage reference.",
            status_code=403,
            code="INVALID_STORAGE_PATH",
        )
    return cleaned


def resolve_local_storage_root(local_dir: str | None) -> Path:
    """Ensure the configured local private storage root exists and return its resolved Path."""
    if not local_dir:
        raise StorageServiceError(
            "Local storage directory is not configured.",
            status_code=500,
            code="STORAGE_CONFIG_ERROR",
        )
    root = Path(local_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def build_local_target_path(storage_key: str, local_dir: str | None) -> Path:
    """Build and verify a local filesystem path strictly inside `local_dir`."""
    cleaned_key = validate_storage_key(storage_key)
    root = resolve_local_storage_root(local_dir)
    target = (root / cleaned_key).resolve()
    if not target.is_relative_to(root) or target.parent != root:
        raise StorageServiceError(
            "Resolved storage path escapes private storage directory.",
            status_code=403,
            code="PATH_TRAVERSAL_REJECTED",
        )
    return target


def resolve_existing_local_path(
    *,
    storage_key: str | None,
    local_dir: str | None,
    not_found_message: str = "Document file is unavailable.",
    not_found_code: str = "DOCUMENT_NOT_FOUND",
) -> Path:
    """Resolve an existing non-symlinked local file strictly inside `local_dir`."""
    cleaned_key = validate_storage_key(storage_key)
    root = resolve_local_storage_root(local_dir)
    candidate = root / cleaned_key
    if candidate.is_symlink():
        raise StorageServiceError(
            "Access to symlinked storage paths is denied.",
            status_code=403,
            code="INVALID_STORAGE_PATH",
        )
    resolved = candidate.resolve(strict=False)
    if not resolved.is_relative_to(root) or resolved.parent != root:
        raise StorageServiceError(
            "Document path escapes the configured storage directory.",
            status_code=403,
            code="PATH_TRAVERSAL_REJECTED",
        )
    if not resolved.exists() or not resolved.is_file():
        raise StorageServiceError(
            not_found_message,
            status_code=404,
            code=not_found_code,
        )
    return resolved


def build_s3_object_key(*, namespace: str, storage_key: str) -> str:
    """Build deterministic private object key for S3/Backblaze B2."""
    cleaned_key = validate_storage_key(storage_key)
    cleaned_ns = namespace.strip().strip("/")
    prefix = str(current_app.config.get("S3_KEY_PREFIX") or "").strip().strip("/")
    parts = [part for part in (prefix, cleaned_ns, cleaned_key) if part]
    return "/".join(parts)


def get_s3_client_and_bucket() -> tuple[Any, str]:
    """Create a configured S3 client (compatible with Backblaze B2) and return `(client, bucket)`."""
    endpoint_url = str(current_app.config.get("S3_ENDPOINT_URL") or "").strip()
    region_name = str(current_app.config.get("S3_REGION") or "").strip() or "us-west-004"
    bucket = str(current_app.config.get("S3_BUCKET_NAME") or "").strip()
    access_key = str(current_app.config.get("S3_ACCESS_KEY_ID") or "").strip()
    secret_key = str(current_app.config.get("S3_SECRET_ACCESS_KEY") or "").strip()

    if not all([endpoint_url, bucket, access_key, secret_key]):
        raise StorageServiceError(
            "Private object storage is not fully configured.",
            status_code=500,
            code="STORAGE_CONFIG_ERROR",
        )

    import boto3
    from botocore.config import Config as BotoConfig

    client = boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        region_name=region_name,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=BotoConfig(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
            connect_timeout=10,
            read_timeout=60,
            retries={"max_attempts": 2, "mode": "standard"},
        ),
    )
    return client, bucket


def _write_local_exclusive(target_path: Path, content: bytes) -> None:
    """Atomically write bytes to a brand-new local file without allowing overwrites."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    fd = os.open(str(target_path), flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
    except Exception:
        try:
            if target_path.exists():
                target_path.unlink()
        except OSError:
            pass
        raise


def put_private_object(
    *,
    namespace: str,
    storage_key: str,
    content: bytes,
    content_type: str,
    local_dir: str | None,
) -> None:
    """Persist bytes to private storage (local disk or private S3/Backblaze B2 bucket)."""
    backend = get_storage_backend()
    if backend == "local":
        target_path = build_local_target_path(storage_key, local_dir)
        _write_local_exclusive(target_path, content)
        return

    from botocore.exceptions import BotoCoreError, ClientError

    object_key = build_s3_object_key(namespace=namespace, storage_key=storage_key)
    client, bucket = get_s3_client_and_bucket()
    try:
        # Strictly private: never set ACL='public-read' or generate public URLs
        client.put_object(
            Bucket=bucket,
            Key=object_key,
            Body=content,
            ContentType=content_type or "application/octet-stream",
        )
    except (ClientError, BotoCoreError) as exc:
        current_app.logger.error("Private object upload failed: %s", exc.__class__.__name__)
        raise StorageServiceError(
            "Unable to store file securely.",
            status_code=503,
            code="STORAGE_UNAVAILABLE",
        ) from exc


def open_private_object(
    *,
    namespace: str,
    storage_key: str | None,
    local_dir: str | None,
    not_found_message: str = "Document file is unavailable.",
    not_found_code: str = "DOCUMENT_NOT_FOUND",
) -> StoredObjectStream:
    """Open an authorized private file handle from local storage or private S3/Backblaze B2."""
    backend = get_storage_backend()
    if backend == "local":
        local_path = resolve_existing_local_path(
            storage_key=storage_key,
            local_dir=local_dir,
            not_found_message=not_found_message,
            not_found_code=not_found_code,
        )
        return StoredObjectStream(local_path=local_path)

    from botocore.exceptions import BotoCoreError, ClientError

    object_key = build_s3_object_key(namespace=namespace, storage_key=validate_storage_key(storage_key))
    client, bucket = get_s3_client_and_bucket()
    try:
        obj = client.get_object(Bucket=bucket, Key=object_key)
    except ClientError as exc:
        err_code = str(exc.response.get("Error", {}).get("Code", ""))
        status_code = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if err_code in {"NoSuchKey", "404", "NotFound"} or status_code == 404:
            raise StorageServiceError(
                not_found_message,
                status_code=404,
                code=not_found_code,
            ) from exc
        current_app.logger.error("Private object retrieval failed: %s", err_code or exc.__class__.__name__)
        raise StorageServiceError(
            "Unable to retrieve file securely.",
            status_code=503,
            code="STORAGE_UNAVAILABLE",
        ) from exc
    except BotoCoreError as exc:
        current_app.logger.error("Private object stream error: %s", exc.__class__.__name__)
        raise StorageServiceError(
            "Unable to retrieve file securely.",
            status_code=503,
            code="STORAGE_UNAVAILABLE",
        ) from exc

    return StoredObjectStream(
        body=obj.get("Body"),
        content_length=obj.get("ContentLength"),
    )


def delete_private_object_quietly(
    *,
    namespace: str,
    storage_key: str | None,
    local_dir: str | None,
) -> None:
    """Best-effort cleanup of a private stored object on rollback or replacement."""
    if not storage_key:
        return
    try:
        cleaned_key = validate_storage_key(storage_key)
        backend = get_storage_backend()
    except StorageServiceError:
        return

    if backend == "local":
        try:
            target = build_local_target_path(cleaned_key, local_dir)
            if target.exists() and target.is_file():
                target.unlink()
        except (OSError, StorageServiceError):
            pass
        return

    try:
        from botocore.exceptions import BotoCoreError, ClientError

        object_key = build_s3_object_key(namespace=namespace, storage_key=cleaned_key)
        client, bucket = get_s3_client_and_bucket()
        client.delete_object(Bucket=bucket, Key=object_key)
    except (ClientError, BotoCoreError, StorageServiceError):
        pass


def build_private_file_response(
    *,
    stored: StoredObjectStream,
    mimetype: str,
    as_attachment: bool,
    download_name: str | None = None,
) -> Response:
    """Create a Flask Response streaming `stored` cleanly without caching or temp files."""
    if stored.local_path is not None:
        return make_response(
            send_file(
                stored.local_path,
                mimetype=mimetype,
                as_attachment=as_attachment,
                download_name=download_name,
                conditional=False,
                max_age=0,
            )
        )

    if stored.body is None:
        raise StorageServiceError(
            "Stored file stream is unavailable.",
            status_code=404,
            code="DOCUMENT_NOT_FOUND",
        )

    def _generate_chunks():
        try:
            while True:
                chunk = stored.body.read(_STREAM_CHUNK_SIZE)
                if not chunk:
                    break
                yield chunk
        finally:
            stored.close()

    response = Response(
        stream_with_context(_generate_chunks()),
        mimetype=mimetype,
        direct_passthrough=True,
    )
    if stored.content_length is not None:
        response.headers["Content-Length"] = str(stored.content_length)
    if download_name:
        disposition = "attachment" if as_attachment else "inline"
        response.headers["Content-Disposition"] = f'{disposition}; filename="{download_name}"'
    return response


__all__ = [
    "StorageServiceError",
    "StoredObjectStream",
    "build_local_target_path",
    "build_private_file_response",
    "build_s3_object_key",
    "delete_private_object_quietly",
    "get_s3_client_and_bucket",
    "get_storage_backend",
    "open_private_object",
    "put_private_object",
    "resolve_existing_local_path",
    "resolve_local_storage_root",
    "validate_storage_key",
]
