"""Private MinIO access used only by the Flask media route."""

import mimetypes

from flask import current_app

from .errors import MediaNotFound, MediaUnavailable

ALLOWED_CONTENT_TYPES = {
    "image/avif",
    "image/gif",
    "image/jpeg",
    "image/png",
    "image/webp",
    "application/pdf",
}


def validate_object_key(object_key):
    if not object_key or len(object_key) > 1024:
        return False
    if object_key.startswith(("/", "\\")) or "\\" in object_key or "\x00" in object_key:
        return False
    segments = object_key.split("/")
    return all(segment not in {"", ".", ".."} for segment in segments)


def get_client():
    if "harajuku_minio" in current_app.extensions:
        return current_app.extensions["harajuku_minio"]

    access_key = current_app.config.get("MINIO_ACCESS_KEY")
    secret_key = current_app.config.get("MINIO_SECRET_KEY")
    if not access_key or not secret_key:
        raise MediaUnavailable("MinIO credentials are not configured")

    try:
        import urllib3
        from minio import Minio
    except ImportError as exc:
        raise MediaUnavailable("The minio package is required to serve private media") from exc

    timeout = current_app.config["MINIO_CONNECT_TIMEOUT"]
    http_client = urllib3.PoolManager(
        timeout=urllib3.Timeout(connect=timeout, read=max(timeout * 6, 30)),
        maxsize=10,
    )
    current_app.extensions["harajuku_minio"] = Minio(
        current_app.config["MINIO_ENDPOINT"],
        access_key=access_key,
        secret_key=secret_key,
        secure=current_app.config["MINIO_SECURE"],
        http_client=http_client,
    )
    return current_app.extensions["harajuku_minio"]


def stat_object(object_key):
    if not validate_object_key(object_key):
        raise MediaNotFound("Invalid media object key")
    try:
        result = get_client().stat_object(current_app.config["MINIO_BUCKET"], object_key)
    except MediaUnavailable:
        raise
    except Exception as exc:
        if exc.__class__.__name__ == "S3Error" and getattr(exc, "code", None) == "NoSuchKey":
            raise MediaNotFound("Media object not found") from exc
        current_app.logger.exception("MinIO stat request failed")
        raise MediaUnavailable("MinIO stat request failed") from exc

    content_type = result.content_type or ""
    if content_type == "application/octet-stream":
        content_type = mimetypes.guess_type(object_key)[0] or content_type
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise MediaNotFound("Media type is not served by this application")
    return result, content_type


def get_object(object_key):
    try:
        return get_client().get_object(current_app.config["MINIO_BUCKET"], object_key)
    except MediaUnavailable:
        raise
    except Exception as exc:
        if exc.__class__.__name__ == "S3Error" and getattr(exc, "code", None) == "NoSuchKey":
            raise MediaNotFound("Media object not found") from exc
        current_app.logger.exception("MinIO object request failed")
        raise MediaUnavailable("MinIO object request failed") from exc
