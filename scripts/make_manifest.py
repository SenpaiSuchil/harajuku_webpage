#!/usr/bin/env python3
"""Genera manifiestos para publish.py a partir de una carpeta de imágenes y CSV.

Flujo de carga masiva (solo librería estándar; no se conecta a nada):

  1. Pon las imágenes en  admin/incoming/<lote>/images/<seccion>/...
     donde <seccion> es fashion, beauty o snap. Ej.:
         admin/incoming/lote-enero/images/fashion/coord-lolita.jpg
         admin/incoming/lote-enero/images/snap/parque-agua-azul.jpg

  2. python3 scripts/make_manifest.py init admin/incoming/lote-enero
     Crea entries.csv y snaps.csv con una fila por imagen (slug a partir del
     nombre del archivo). Ábrelos en Excel / LibreOffice y rellena título,
     resumen, alt_text, etc. Se aceptan CSV con «,» o «;».

  3. python3 scripts/make_manifest.py build admin/incoming/lote-enero
     Convierte los CSV en manifest.json y lo valida con las mismas reglas que
     publish.py. Si falta algo te dice el archivo y la fila.

  4. ./scripts/bulk-publish.sh admin/incoming/lote-enero/manifest.json --apply

Columnas de entries.csv (vacío = valor por defecto):
  section, kind, slug, title, excerpt, image, alt_text, category, category_slug,
  tags (separadas por |), author_name, photographer, published_at,
  is_published, is_featured, body_file (ruta a un .html), hero_slot
Columnas de snaps.csv:
  slug, title, image, alt_text, occurred_on, location, photo_count,
  published_at, is_published, is_featured, hero_slot

Fechas: «2027-01-15» o «2027-01-15T18:00». Sin zona horaria se usa --tz.
Booleanos: si/sí/yes/true/1/x  →  true.
"""

import argparse
import csv
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import publish  # noqa: E402  (solo se usan validaciones sin dependencias externas)

IMAGE_TYPES = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".webp": "image/webp", ".avif": "image/avif", ".gif": "image/gif",
}
DEFAULT_KIND = {"fashion": "coord", "beauty": "article"}
ENTRY_COLUMNS = [
    "section", "kind", "slug", "title", "excerpt", "image", "alt_text",
    "category", "category_slug", "tags", "author_name", "photographer",
    "published_at", "is_published", "is_featured", "body_file", "hero_slot",
]
SNAP_COLUMNS = [
    "slug", "title", "image", "alt_text", "occurred_on", "location", "photo_count",
    "published_at", "is_published", "is_featured", "hero_slot",
]
TRUE_VALUES = {"si", "sí", "s", "yes", "y", "true", "1", "x", "verdadero"}
FALSE_VALUES = {"", "no", "n", "false", "0", "falso"}


class BuildError(ValueError):
    pass


def slugify(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return text or "sin-nombre"


def read_csv(path):
    raw = path.read_text(encoding="utf-8-sig")  # utf-8-sig quita el BOM de Excel
    try:
        dialect = csv.Sniffer().sniff(raw.splitlines()[0], delimiters=",;\t")
    except (csv.Error, IndexError):
        dialect = csv.excel
    rows = list(csv.DictReader(raw.splitlines(), dialect=dialect))
    # fila 1 = encabezados; numeramos como Excel
    return [(index + 2, {(k or "").strip(): (v or "").strip() for k, v in row.items()})
            for index, row in enumerate(rows)
            if any((v or "").strip() for v in row.values())]


def write_csv(path, columns, rows, force):
    if path.exists() and not force:
        print(f"Ya existe {path}; no lo sobrescribo (usa --force).")
        return
    with path.open("w", encoding="utf-8-sig", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Escrito {path} ({len(rows)} filas)")


def to_bool(value, where, default=False):
    lowered = value.strip().lower()
    if not lowered:
        return default
    if lowered in TRUE_VALUES:
        return True
    if lowered in FALSE_VALUES:
        return False
    raise BuildError(f"{where}: valor booleano no reconocido {value!r}")


def to_timestamp(value, where, tz, default):
    value = value.strip() or default or datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        value += "T12:00:00"
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise BuildError(f"{where}: fecha inválida {value!r}") from exc
    text = parsed.isoformat()
    return text if parsed.tzinfo else text + tz


def cmd_init(folder, args):
    images_dir = folder / "images"
    if not images_dir.is_dir():
        raise BuildError(f"No existe {images_dir}; crea images/fashion, images/beauty o images/snap")
    entries, snaps = [], []
    for image in sorted(images_dir.rglob("*")):
        if not image.is_file() or image.suffix.lower() not in IMAGE_TYPES:
            continue
        relative = image.relative_to(folder).as_posix()
        parts = image.relative_to(images_dir).parts
        section = parts[0].lower() if len(parts) > 1 else args.section
        slug = slugify(image.stem)
        if section == "snap":
            snaps.append({"slug": slug, "image": relative, "is_published": "no"})
        elif section in publish.ALLOWED_KINDS:
            entries.append({
                "section": section, "kind": DEFAULT_KIND[section], "slug": slug,
                "image": relative, "author_name": args.author, "is_published": "no",
            })
        else:
            print(f"Ignorada (sección desconocida {section!r}): {relative}")
    if not entries and not snaps:
        raise BuildError("No encontré imágenes .jpg/.png/.webp/.avif/.gif en images/")
    if entries:
        write_csv(folder / "entries.csv", ENTRY_COLUMNS, entries, args.force)
    if snaps:
        write_csv(folder / "snaps.csv", SNAP_COLUMNS, snaps, args.force)
    print("Rellena los CSV y después ejecuta: make_manifest.py build", folder)


class AssetBook:
    """Un asset por archivo; varias filas pueden reutilizar la misma imagen."""

    def __init__(self, folder):
        self.folder = folder
        self.by_path = {}
        self.assets = []

    def add(self, image, alt_text, prefix, where):
        if not image:
            return None
        source = (self.folder / image).resolve()
        if not source.is_file():
            raise BuildError(f"{where}: no existe la imagen {image!r}")
        mime = IMAGE_TYPES.get(source.suffix.lower())
        if not mime:
            raise BuildError(f"{where}: extensión no permitida {source.suffix}")
        if source in self.by_path:
            return self.by_path[source]
        if not alt_text:
            raise BuildError(f"{where}: alt_text es obligatorio (describe la imagen)")
        base = slugify(Path(image).stem)
        name, n = base, 2
        while any(a["name"] == name for a in self.assets):
            name, n = f"{base}-{n}", n + 1
        self.assets.append({
            "name": name, "file": Path(image).as_posix(), "prefix": prefix,
            "alt_text": alt_text, "mime_type": mime,
        })
        self.by_path[source] = name
        return name


def require(row, columns, where):
    missing = [c for c in columns if not row.get(c)]
    if missing:
        raise BuildError(f"{where}: faltan columnas obligatorias: {', '.join(missing)}")


def add_hero(heroes, value, asset, where):
    if not value:
        return
    if not value.isdigit():
        raise BuildError(f"{where}: hero_slot debe ser un número entero")
    if not asset:
        raise BuildError(f"{where}: hero_slot requiere una imagen")
    heroes.append({"slot": int(value), "asset": asset, "is_enabled": True})


def cmd_build(folder, args):
    book = AssetBook(folder)
    entries, snaps, heroes = [], [], []

    entries_csv = folder / "entries.csv"
    if entries_csv.exists():
        for line, row in read_csv(entries_csv):
            where = f"entries.csv fila {line}"
            require(row, ["section", "title", "excerpt", "image", "alt_text"], where)
            section = row.get("section", "").lower()
            slug = row.get("slug") or slugify(row.get("title", ""))
            asset = book.add(row.get("image"), row.get("alt_text"), f"{section}/{slug}", where)
            body = None
            if row.get("body_file"):
                body_path = folder / row["body_file"]
                if not body_path.is_file():
                    raise BuildError(f"{where}: no existe body_file {row['body_file']!r}")
                body = body_path.read_text(encoding="utf-8")
            category = row.get("category") or None
            credits = []
            if row.get("photographer"):
                credits.append({"role": "photography", "person": {"name": row["photographer"]}})
            entries.append({
                "section": section,
                "kind": row.get("kind") or DEFAULT_KIND.get(section, ""),
                "slug": slug,
                "title": row.get("title", ""),
                "excerpt": row.get("excerpt", ""),
                "body_html": body,
                "cover_asset": asset,
                "author_name": row.get("author_name") or args.author,
                "category": category,
                "category_slug": row.get("category_slug") or (slugify(category) if category else None),
                "tags": [t.strip() for t in row.get("tags", "").split("|") if t.strip()],
                "credits": credits,
                "details": {},
                "published_at": to_timestamp(row.get("published_at", ""), where, args.tz, args.default_date),
                "is_featured": to_bool(row.get("is_featured", ""), where),
                "is_published": to_bool(row.get("is_published", ""), where),
            })
            add_hero(heroes, row.get("hero_slot", ""), asset, where)

    snaps_csv = folder / "snaps.csv"
    if snaps_csv.exists():
        for line, row in read_csv(snaps_csv):
            where = f"snaps.csv fila {line}"
            require(row, ["title", "occurred_on"], where)
            slug = row.get("slug") or slugify(row.get("title", ""))
            asset = book.add(row.get("image"), row.get("alt_text"), f"snap/{slug}", where)
            published_at = row.get("published_at", "")
            count = row.get("photo_count", "")
            if count and not count.isdigit():
                raise BuildError(f"{where}: photo_count debe ser un número")
            snaps.append({
                "slug": slug,
                "title": row.get("title", ""),
                "cover_asset": asset,
                "occurred_on": row.get("occurred_on", ""),
                "location": row.get("location") or None,
                "photo_count": int(count) if count else None,
                "is_featured": to_bool(row.get("is_featured", ""), where),
                "is_published": to_bool(row.get("is_published", ""), where),
                "published_at": to_timestamp(published_at, where, args.tz, "") if published_at else None,
            })
            add_hero(heroes, row.get("hero_slot", ""), asset, where)

    if not book.assets:
        raise BuildError("No hay filas con imagen en entries.csv / snaps.csv")
    manifest = {"assets": book.assets, "entries": entries, "snaps": snaps}
    if heroes:
        manifest["home_hero"] = heroes

    output = folder / "manifest.json"
    output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        plan = publish.prepare_manifest(output)
    except publish.ManifestError as exc:
        raise BuildError(f"manifest.json generado pero no es válido: {exc}") from exc
    print(f"Escrito y validado {output}")
    publish.print_plan(plan, "<MINIO_BUCKET>")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["init", "build"])
    parser.add_argument("folder", type=Path, help="Carpeta del lote, p.ej. admin/incoming/lote-enero")
    parser.add_argument("--section", default="fashion", help="Sección para imágenes sueltas en images/ (init)")
    parser.add_argument("--author", default="Harajuku Pals")
    parser.add_argument("--tz", default="-06:00", help="Zona horaria para fechas sin zona (default -06:00)")
    parser.add_argument("--default-date", default="", help="published_at para filas vacías (build); por defecto, ahora")
    parser.add_argument("--force", action="store_true", help="Sobrescribe CSV existentes (init)")
    args = parser.parse_args()
    folder = args.folder.resolve()
    try:
        (cmd_init if args.command == "init" else cmd_build)(folder, args)
    except BuildError as exc:
        raise SystemExit(f"ERROR: {exc}") from exc


if __name__ == "__main__":
    main()
