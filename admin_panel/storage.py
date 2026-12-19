"""Acceso a RustFS (S3) para el panel: subir, servir miniaturas y borrar objetos."""

import hashlib
import io
import os

# Firma de bytes -> (MIME, extensión). No se confía en el nombre ni en el MIME del navegador.
def sniff_image(data):
    head = data[:16]
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", ".jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", ".png"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif", ".gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp", ".webp"
    if head[4:8] == b"ftyp" and head[8:12] in (b"avif", b"avis"):
        return "image/avif", ".avif"
    return None


def content_key(prefix, data, extension):
    return f"{prefix}/{hashlib.sha256(data).hexdigest()}{extension}"


class Storage:
    def __init__(self, client, bucket):
        self.client = client
        self.bucket = bucket
        self._bucket_ready = False

    @classmethod
    def from_env(cls):
        from minio import Minio

        missing = [name for name in ("MINIO_ENDPOINT", "MINIO_BUCKET", "MINIO_ACCESS_KEY", "MINIO_SECRET_KEY")
                   if not os.environ.get(name)]
        if missing:
            raise RuntimeError(f"Faltan variables para RustFS: {', '.join(missing)}")
        client = Minio(
            os.environ["MINIO_ENDPOINT"],
            access_key=os.environ["MINIO_ACCESS_KEY"],
            secret_key=os.environ["MINIO_SECRET_KEY"],
            secure=os.environ.get("MINIO_SECURE", "false").lower() == "true",
        )
        return cls(client, os.environ["MINIO_BUCKET"])

    def ensure_bucket(self):
        # El bucket se crea privado (sin política pública) la primera vez que se sube algo.
        if not self._bucket_ready:
            if not self.client.bucket_exists(self.bucket):
                self.client.make_bucket(self.bucket)
            self._bucket_ready = True

    def exists(self, key):
        try:
            self.client.stat_object(self.bucket, key)
            return True
        except Exception as exc:
            if getattr(exc, "code", None) in {"NoSuchKey", "NoSuchObject", "NoSuchBucket"}:
                return False
            raise

    def put(self, key, data, mime_type):
        """Sube el objeto si no existe. Devuelve True si se creó en esta llamada."""
        self.ensure_bucket()
        if self.exists(key):
            return False
        self.client.put_object(self.bucket, key, io.BytesIO(data), len(data), content_type=mime_type)
        return True

    def remove(self, key):
        self.client.remove_object(self.bucket, key)

    def open(self, key):
        return self.client.get_object(self.bucket, key)
