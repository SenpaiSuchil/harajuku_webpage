"""Resolve local mock assets and private MinIO object URLs."""

from flask import current_app, url_for

from .errors import ContentError


def media_url(value, bucket=None, alt=None):
    if not value:
        return None
    if value.startswith(("http://", "https://", "/")):
        return value
    if value.startswith("mock/"):
        return url_for("static", filename=value)

    configured_bucket = current_app.config.get("MINIO_BUCKET")
    if bucket and configured_bucket and bucket != configured_bucket:
        raise ContentError("The media asset belongs to a bucket not served by this application")
    return url_for("media_object", object_key=value)


def media_view(value, bucket=None, alt=None):
    return {
        "url": media_url(value, bucket=bucket),
        "alt": alt or "Harajuku Pals GDL",
    }
