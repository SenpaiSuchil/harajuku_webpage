#!/usr/bin/env python3
"""Sube un manifiesto JSON a RustFS y sincroniza PostgreSQL sin IDs fijos."""

import argparse
import hashlib
import json
import mimetypes
import os
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ALLOWED_MIME_TYPES = {
    "image/avif", "image/gif", "image/jpeg", "image/png", "image/webp", "application/pdf",
}
ALLOWED_KINDS = {
    "fashion": {"article", "coord", "guide", "visual"},
    "beauty": {"article", "guide", "product_review", "tutorial"},
}
ASSET_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class ManifestError(ValueError):
    pass


def required_text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f"{label} debe ser texto no vacío")
    return value.strip()


def optional_text(value, label):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ManifestError(f"{label} debe ser texto o null")
    return value


def boolean(value, label, default=False):
    if value is None:
        return default
    if not isinstance(value, bool):
        raise ManifestError(f"{label} debe ser true o false")
    return value


def integer(value, label, minimum=1):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ManifestError(f"{label} debe ser un entero mayor o igual a {minimum}")
    return value


def valid_key(value, label="object_key"):
    value = required_text(value, label)
    segments = value.split("/")
    if (
        len(value) > 1024 or value.startswith(("/", "\\")) or "\\" in value
        or "\x00" in value or any(part in {"", ".", ".."} for part in segments)
    ):
        raise ManifestError(f"Clave inválida en {label}: {value!r}")
    return value


def valid_slug(value, label):
    value = required_text(value, label)
    if not SLUG.fullmatch(value):
        raise ManifestError(f"{label} debe usar minúsculas y kebab-case: {value!r}")
    return value


def timestamp(value, label, required=True):
    if value is None and not required:
        return None
    value = required_text(value, label)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ManifestError(f"{label} debe ser una fecha ISO 8601") from exc
    if parsed.tzinfo is None:
        raise ManifestError(f"{label} debe incluir zona horaria, por ejemplo -06:00")
    return parsed.isoformat()


def iso_date(value, label):
    value = required_text(value, label)
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise ManifestError(f"{label} debe tener formato AAAA-MM-DD") from exc


def file_digest(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def prepare_manifest(manifest_path):
    manifest_path = manifest_path.resolve()
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ManifestError(f"No se pudo leer el manifiesto: {exc}") from exc
    if not isinstance(data, dict):
        raise ManifestError("La raíz del manifiesto debe ser un objeto JSON")

    base_dir = manifest_path.parent
    max_bytes = int(os.environ.get("MAX_UPLOAD_BYTES", str(50 * 1024 * 1024)))
    raw_assets = data.get("assets", [])
    if not isinstance(raw_assets, list) or not raw_assets:
        raise ManifestError("assets debe ser una lista con al menos un elemento")

    assets = {}
    object_keys = set()
    for index, raw in enumerate(raw_assets):
        label = f"assets[{index}]"
        if not isinstance(raw, dict):
            raise ManifestError(f"{label} debe ser un objeto")
        name = required_text(raw.get("name"), f"{label}.name")
        if not ASSET_NAME.fullmatch(name) or name in assets:
            raise ManifestError(f"Nombre de asset duplicado o inválido: {name!r}")

        source_value = required_text(raw.get("file"), f"{label}.file")
        source = (base_dir / source_value).resolve()
        if not source.is_file():
            raise ManifestError(f"No existe el archivo de {name}: {source}")
        if source.stat().st_size > max_bytes:
            raise ManifestError(f"{name} excede MAX_UPLOAD_BYTES={max_bytes}")

        exact_key = raw.get("key")
        prefix = raw.get("prefix")
        if bool(exact_key) == bool(prefix):
            raise ManifestError(f"{label} debe definir exactamente uno de key o prefix")
        if exact_key:
            object_key = valid_key(exact_key, f"{label}.key")
        else:
            prefix = valid_key(prefix, f"{label}.prefix")
            object_key = f"{prefix}/{file_digest(source)}{source.suffix.lower()}"
        if object_key in object_keys:
            raise ManifestError(f"La clave {object_key!r} aparece más de una vez")
        object_keys.add(object_key)

        mime_type = raw.get("mime_type") or mimetypes.guess_type(source.name)[0]
        if mime_type not in ALLOWED_MIME_TYPES:
            raise ManifestError(f"MIME no permitido para {name}: {mime_type}")
        assets[name] = {
            "name": name,
            "source": source,
            "object_key": object_key,
            "alt_text": required_text(raw.get("alt_text"), f"{label}.alt_text"),
            "mime_type": mime_type,
            "width": integer(raw.get("width"), f"{label}.width"),
            "height": integer(raw.get("height"), f"{label}.height"),
        }

    def asset_reference(value, label, required=True):
        if value is None and not required:
            return None
        name = required_text(value, label)
        if name not in assets:
            raise ManifestError(f"{label} referencia un asset inexistente: {name!r}")
        if not assets[name]["mime_type"].startswith("image/"):
            raise ManifestError(f"{label} debe referenciar una imagen, no un PDF")
        return name

    entries = []
    entry_keys = set()
    raw_entries = data.get("entries", [])
    if not isinstance(raw_entries, list):
        raise ManifestError("entries debe ser una lista")
    for index, raw in enumerate(raw_entries):
        label = f"entries[{index}]"
        if not isinstance(raw, dict):
            raise ManifestError(f"{label} debe ser un objeto")
        section = required_text(raw.get("section"), f"{label}.section")
        kind = required_text(raw.get("kind"), f"{label}.kind")
        if section not in ALLOWED_KINDS or kind not in ALLOWED_KINDS[section]:
            raise ManifestError(f"Combinación section/kind inválida en {label}: {section}/{kind}")
        slug = valid_slug(raw.get("slug"), f"{label}.slug")
        if (section, slug) in entry_keys:
            raise ManifestError(f"Entrada duplicada: {section}/{slug}")
        entry_keys.add((section, slug))
        tags = raw.get("tags", [])
        credits = raw.get("credits", [])
        details = raw.get("details", {})
        if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
            raise ManifestError(f"{label}.tags debe ser una lista de strings")
        if not isinstance(credits, list) or not isinstance(details, dict):
            raise ManifestError(f"{label}.credits debe ser lista y details un objeto")
        entries.append({
            "section": section,
            "kind": kind,
            "slug": slug,
            "title": required_text(raw.get("title"), f"{label}.title"),
            "excerpt": required_text(raw.get("excerpt"), f"{label}.excerpt"),
            "body_html": optional_text(raw.get("body_html"), f"{label}.body_html"),
            "cover_asset": asset_reference(raw.get("cover_asset"), f"{label}.cover_asset", False),
            "author_name": optional_text(raw.get("author_name"), f"{label}.author_name"),
            "category": optional_text(raw.get("category"), f"{label}.category"),
            "category_slug": optional_text(raw.get("category_slug"), f"{label}.category_slug"),
            "tags": tags,
            "credits": credits,
            "details": details,
            "published_at": timestamp(raw.get("published_at"), f"{label}.published_at"),
            "is_featured": boolean(raw.get("is_featured"), f"{label}.is_featured"),
            "is_published": boolean(raw.get("is_published"), f"{label}.is_published"),
        })

    snaps = []
    snap_slugs = set()
    raw_snaps = data.get("snaps", [])
    if not isinstance(raw_snaps, list):
        raise ManifestError("snaps debe ser una lista")
    for index, raw in enumerate(raw_snaps):
        label = f"snaps[{index}]"
        if not isinstance(raw, dict):
            raise ManifestError(f"{label} debe ser un objeto")
        slug = valid_slug(raw.get("slug"), f"{label}.slug")
        if slug in snap_slugs:
            raise ManifestError(f"Sesión Snap duplicada: {slug}")
        snap_slugs.add(slug)
        published = boolean(raw.get("is_published"), f"{label}.is_published")
        snaps.append({
            "slug": slug,
            "title": required_text(raw.get("title"), f"{label}.title"),
            "cover_asset": asset_reference(raw.get("cover_asset"), f"{label}.cover_asset", False),
            "occurred_on": iso_date(raw.get("occurred_on"), f"{label}.occurred_on"),
            "location": optional_text(raw.get("location"), f"{label}.location"),
            "photo_count": integer(raw.get("photo_count"), f"{label}.photo_count", minimum=0),
            "is_featured": boolean(raw.get("is_featured"), f"{label}.is_featured"),
            "is_published": published,
            "published_at": timestamp(raw.get("published_at"), f"{label}.published_at", required=False),
        })

    heroes = []
    hero_slots = set()
    hero_assets = set()
    raw_heroes = data.get("home_hero", [])
    if not isinstance(raw_heroes, list):
        raise ManifestError("home_hero debe ser una lista")
    for index, raw in enumerate(raw_heroes):
        label = f"home_hero[{index}]"
        if not isinstance(raw, dict):
            raise ManifestError(f"{label} debe ser un objeto")
        slot = integer(raw.get("slot"), f"{label}.slot", minimum=0)
        if slot in hero_slots:
            raise ManifestError(f"Slot de hero duplicado: {slot}")
        hero_slots.add(slot)
        asset_name = asset_reference(raw.get("asset"), f"{label}.asset")
        if asset_name in hero_assets:
            raise ManifestError(f"El asset {asset_name!r} no puede ocupar dos slots del hero")
        hero_assets.add(asset_name)
        heroes.append({
            "slot": slot,
            "asset": asset_name,
            "is_enabled": boolean(raw.get("is_enabled"), f"{label}.is_enabled", True),
        })

    return {"assets": assets, "entries": entries, "snaps": snaps, "home_hero": heroes}


def print_plan(plan, bucket):
    print(f"Bucket: {bucket}")
    print(f"Assets: {len(plan['assets'])}; entries: {len(plan['entries'])}; "
          f"snaps: {len(plan['snaps'])}; hero: {len(plan['home_hero'])}")
    for asset in plan["assets"].values():
        print(f"  {asset['name']}: {asset['object_key']} ({asset['mime_type']})")
    for entry in plan["entries"]:
        print(f"  entry {entry['section']}/{entry['slug']}: published={entry['is_published']}")
    for snap in plan["snaps"]:
        print(f"  snap {snap['slug']}: published={snap['is_published']}")
    for hero in plan["home_hero"]:
        print(f"  hero slot {hero['slot']}: {hero['asset']}, enabled={hero['is_enabled']}")


def storage_client():
    from minio import Minio

    endpoint = os.environ.get("MINIO_ENDPOINT")
    bucket = os.environ.get("MINIO_BUCKET")
    access_key = os.environ.get("MINIO_ACCESS_KEY")
    secret_key = os.environ.get("MINIO_SECRET_KEY")
    if not all((endpoint, bucket, access_key, secret_key)):
        raise RuntimeError("Faltan MINIO_ENDPOINT, MINIO_BUCKET, MINIO_ACCESS_KEY o MINIO_SECRET_KEY")
    client = Minio(
        endpoint,
        access_key=access_key,
        secret_key=secret_key,
        secure=os.environ.get("MINIO_SECURE", "false").lower() == "true",
    )
    return client, bucket


def sync_objects(plan, client, bucket, create_bucket=False, skip_upload=False, overwrite=False):
    if not client.bucket_exists(bucket):
        if not create_bucket:
            raise RuntimeError(f"El bucket {bucket!r} no existe; créalo en la consola o usa --create-bucket")
        client.make_bucket(bucket)
        print(f"Bucket privado creado: {bucket}")

    for asset in plan["assets"].values():
        key = asset["object_key"]
        try:
            client.stat_object(bucket, key)
            exists = True
        except Exception as exc:
            if exc.__class__.__name__ != "S3Error" or getattr(exc, "code", None) not in {
                "NoSuchKey", "NoSuchObject", "NoSuchBucket",
            }:
                raise
            exists = False

        if skip_upload:
            if not exists:
                raise RuntimeError(f"Falta el objeto subido manualmente: {key}")
            print(f"Objeto verificado: {key}")
        elif exists and not overwrite:
            print(f"Objeto reutilizado: {key}")
        else:
            client.fput_object(bucket, key, str(asset["source"]), content_type=asset["mime_type"])
            print(f"Objeto {'reemplazado' if exists else 'subido'}: {key}")


def replace_hero_slots(cursor, heroes, media_ids):
    """Reemplaza slots y mueve assets entre posiciones sin violar la PK media_id."""
    slots = [hero["slot"] for hero in heroes]
    planned_media_ids = [media_ids[hero["asset"]] for hero in heroes]
    cursor.execute("LOCK TABLE home_hero IN EXCLUSIVE MODE")
    cursor.execute(
        "DELETE FROM home_hero WHERE sort_order = ANY(%s) OR media_id = ANY(%s)",
        (slots, planned_media_ids),
    )
    for hero in heroes:
        cursor.execute(
            "INSERT INTO home_hero (media_id, sort_order, is_enabled) VALUES (%s, %s, %s)",
            (media_ids[hero["asset"]], hero["slot"], hero["is_enabled"]),
        )


def sync_database(plan, bucket):
    import psycopg

    database_url = os.environ.get("DATABASE_ADMIN_URL")
    if not database_url:
        raise RuntimeError("Define DATABASE_ADMIN_URL para el usuario harajuku_admin")

    with psycopg.connect(database_url, connect_timeout=10) as connection:
        with connection.cursor() as cursor:
            media_ids = {}
            for name, asset in plan["assets"].items():
                cursor.execute(
                    """
                    INSERT INTO media_assets
                        (bucket, object_key, alt_text, mime_type, width, height)
                    VALUES (%(bucket)s, %(object_key)s, %(alt_text)s, %(mime_type)s, %(width)s, %(height)s)
                    ON CONFLICT (bucket, object_key) DO UPDATE SET
                        alt_text = EXCLUDED.alt_text,
                        mime_type = EXCLUDED.mime_type,
                        width = EXCLUDED.width,
                        height = EXCLUDED.height
                    RETURNING id
                    """,
                    {"bucket": bucket, **{key: asset[key] for key in (
                        "object_key", "alt_text", "mime_type", "width", "height"
                    )}},
                )
                media_ids[name] = cursor.fetchone()[0]

            for entry in plan["entries"]:
                params = dict(entry)
                params["cover_media_id"] = media_ids.get(entry["cover_asset"])
                for field in ("tags", "credits", "details"):
                    params[field] = json.dumps(params[field], ensure_ascii=False)
                cursor.execute(
                    """
                    INSERT INTO entries (
                        section, kind, slug, title, excerpt, body_html, cover_media_id,
                        author_name, category, category_slug, tags, credits, details,
                        published_at, is_featured, is_published
                    ) VALUES (
                        %(section)s, %(kind)s, %(slug)s, %(title)s, %(excerpt)s, %(body_html)s,
                        %(cover_media_id)s, %(author_name)s, %(category)s, %(category_slug)s,
                        %(tags)s, %(credits)s, %(details)s, %(published_at)s,
                        %(is_featured)s, %(is_published)s
                    )
                    ON CONFLICT (section, slug) DO UPDATE SET
                        kind = EXCLUDED.kind, title = EXCLUDED.title, excerpt = EXCLUDED.excerpt,
                        body_html = EXCLUDED.body_html, cover_media_id = EXCLUDED.cover_media_id,
                        author_name = EXCLUDED.author_name, category = EXCLUDED.category,
                        category_slug = EXCLUDED.category_slug, tags = EXCLUDED.tags,
                        credits = EXCLUDED.credits, details = EXCLUDED.details,
                        published_at = EXCLUDED.published_at, is_featured = EXCLUDED.is_featured,
                        is_published = EXCLUDED.is_published, updated_at = NOW()
                    """,
                    params,
                )

            for snap in plan["snaps"]:
                params = dict(snap)
                params["cover_media_id"] = media_ids.get(snap["cover_asset"])
                cursor.execute(
                    """
                    INSERT INTO snap_sessions (
                        slug, title, cover_media_id, occurred_on, location, photo_count,
                        is_featured, is_published, published_at
                    ) VALUES (
                        %(slug)s, %(title)s, %(cover_media_id)s, %(occurred_on)s, %(location)s,
                        %(photo_count)s, %(is_featured)s, %(is_published)s, %(published_at)s
                    )
                    ON CONFLICT (slug) DO UPDATE SET
                        title = EXCLUDED.title, cover_media_id = EXCLUDED.cover_media_id,
                        occurred_on = EXCLUDED.occurred_on, location = EXCLUDED.location,
                        photo_count = EXCLUDED.photo_count, is_featured = EXCLUDED.is_featured,
                        is_published = EXCLUDED.is_published, published_at = EXCLUDED.published_at,
                        updated_at = NOW()
                    """,
                    params,
                )

            if plan["home_hero"]:
                replace_hero_slots(cursor, plan["home_hero"], media_ids)

    print("PostgreSQL sincronizado en una transacción.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="Valida y muestra el plan sin conectarse")
    parser.add_argument("--create-bucket", action="store_true", help="Crea el bucket privado si no existe")
    parser.add_argument("--skip-upload", action="store_true", help="Solo verifica objetos ya subidos y actualiza SQL")
    parser.add_argument("--upload-only", action="store_true", help="Sube objetos sin conectarse a PostgreSQL")
    parser.add_argument("--overwrite", action="store_true", help="Reemplaza objetos existentes con la misma clave")
    args = parser.parse_args()
    if args.skip_upload and args.upload_only:
        parser.error("--skip-upload y --upload-only son incompatibles")
    if args.skip_upload and args.overwrite:
        parser.error("--skip-upload y --overwrite son incompatibles")

    try:
        plan = prepare_manifest(args.manifest)
        bucket = os.environ.get("MINIO_BUCKET", "<MINIO_BUCKET>")
        if args.dry_run:
            print_plan(plan, bucket)
            return
        client, bucket = storage_client()
        print_plan(plan, bucket)
        sync_objects(
            plan, client, bucket,
            create_bucket=args.create_bucket,
            skip_upload=args.skip_upload,
            overwrite=args.overwrite,
        )
        if not args.upload_only:
            sync_database(plan, bucket)
        print("Proceso terminado. No se eliminaron objetos anteriores.")
    except (ManifestError, RuntimeError) as exc:
        raise SystemExit(f"ERROR: {exc}") from exc
    except Exception as exc:
        print(f"ERROR {exc.__class__.__name__}: {exc}", file=sys.stderr)
        print("Si se abrió una transacción SQL, se revirtió. Los objetos ya subidos se conservan para reintentar.", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
