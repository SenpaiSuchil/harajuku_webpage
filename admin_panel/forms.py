"""Convierte formularios del panel en filas validadas, y filas en valores para los formularios."""

import re
from datetime import date, datetime, timedelta, timezone

from markupsafe import Markup, escape

from content.repository import slugify
from scripts.publish import ALLOWED_KINDS, SLUG

# Guadalajara: UTC-6 todo el año (México eliminó el horario de verano en 2022).
LOCAL_TZ = timezone(timedelta(hours=-6))

SECTIONS = {"fashion": "Fashion", "beauty": "Beauty"}
KIND_LABELS = {
    "article": "Artículo",
    "coord": "Coord",
    "guide": "Guía",
    "visual": "Visual",
    "product_review": "Reseña de producto",
    "tutorial": "Tutorial",
}
CREDIT_ROLES = {
    "photography": "Fotos",
    "model": "Modelo",
    "coord": "Coord",
    "styling": "Estilismo",
}
CREDIT_ROWS = 4
SIMPLE_TAG = re.compile(r"</?(p|br|h2)\s*/?>", re.I)


class FormError(ValueError):
    def __init__(self, errors):
        super().__init__("; ".join(errors))
        self.errors = errors


def _text(form, name):
    return (form.get(name) or "").strip()


def _check(form, name):
    return form.get(name) in {"on", "1", "true", "yes"}


def text_to_html(text):
    """Texto normal -> HTML: línea en blanco = párrafo, «## » = subtítulo. El HTML se respeta."""
    text = (text or "").strip()
    if not text:
        return None
    if re.search(r"<\s*/?\s*[a-z][a-z0-9]*[\s>/]", text, re.I):
        return text
    blocks = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        block = block.strip()
        if block.startswith("## "):
            blocks.append(f"<h2>{escape(block[3:].strip())}</h2>")
        elif block:
            lines = [escape(line.strip()) for line in block.split("\n")]
            blocks.append(f"<p>{Markup('<br>').join(lines)}</p>")
    return "".join(blocks) or None


def html_to_text(html):
    """Lo inverso, solo si el HTML es del tipo que genera text_to_html; si no, se muestra tal cual."""
    if not html:
        return ""
    without_simple = SIMPLE_TAG.sub("", html)
    if "<" in without_simple:
        return html
    text = re.sub(r"<h2>(.*?)</h2>", lambda m: f"## {m.group(1)}\n\n", html, flags=re.S | re.I)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</p>\s*", "\n\n", text, flags=re.I)
    text = re.sub(r"<p>", "", text, flags=re.I)
    from html import unescape
    return unescape(text).strip()


def _slug(form, errors, title):
    slug = _text(form, "slug") or slugify(title)
    if not slug or not SLUG.fullmatch(slug):
        errors.append("El slug (URL) solo puede tener minúsculas, números y guiones, p. ej. coord-lolita-octubre")
    return slug


def _local_datetime(value, label, errors, required=True):
    if not value:
        if required:
            errors.append(f"{label}: indica fecha y hora")
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        errors.append(f"{label}: fecha inválida")
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=LOCAL_TZ)
    return parsed


def local_input(value):
    """timestamptz -> valor para <input type=datetime-local> en hora de Guadalajara."""
    if not value:
        return ""
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if value.tzinfo is not None:
        value = value.astimezone(LOCAL_TZ)
    return value.strftime("%Y-%m-%dT%H:%M")


def _credits_from_form(form):
    credits = []
    for index in range(CREDIT_ROWS):
        name = _text(form, f"credit_name_{index}")
        if not name:
            continue
        role = _text(form, f"credit_role_{index}") or "photography"
        url = _text(form, f"credit_url_{index}")
        person = {"name": name}
        if url:
            person["url"] = url
        credits.append({"role": role, "person": person})
    return credits


def parse_entry(form, existing_details=None):
    errors = []
    section = _text(form, "section")
    kind = _text(form, "kind")
    if section not in ALLOWED_KINDS:
        errors.append("Elige la sección (Fashion o Beauty)")
    elif kind not in ALLOWED_KINDS[section]:
        errors.append("Elige un tipo válido para esa sección")
    title = _text(form, "title")
    if not title:
        errors.append("Falta el título")
    excerpt = _text(form, "excerpt")
    if not excerpt:
        errors.append("Falta el resumen (se ve en la tarjeta)")
    slug = _slug(form, errors, title)
    published_at = _local_datetime(_text(form, "published_at"), "Fecha de publicación", errors)

    credits = _credits_from_form(form)
    for credit in credits:
        url = credit["person"].get("url")
        if url and not re.match(r"^https?://", url):
            errors.append(f"El enlace de {credit['person']['name']} debe empezar con https://")

    details = dict(existing_details or {})
    if section == "beauty":
        brand = _text(form, "brand_name")
        amount = _text(form, "price_amount")
        details.pop("brand_name", None)
        details.pop("price", None)
        if brand:
            details["brand_name"] = brand
        if amount:
            try:
                number = float(amount.replace(",", "."))
                if number < 0:
                    raise ValueError
            except ValueError:
                errors.append("El precio debe ser un número, p. ej. 280")
            else:
                details["price"] = {
                    "amount": int(number) if number.is_integer() else number,
                    "currency": "MXN",
                    "qualifier": "from" if form.get("price_qualifier") == "from" else "exact",
                }

    if errors:
        raise FormError(errors)

    category = _text(form, "category") or None
    tags = [tag.strip().lstrip("#") for tag in _text(form, "tags").split(",") if tag.strip().lstrip("#")]
    return {
        "section": section,
        "kind": kind,
        "slug": slug,
        "title": title,
        "excerpt": excerpt,
        "body_html": text_to_html(form.get("body")),
        "author_name": _text(form, "author_name") or None,
        "category": category,
        "category_slug": slugify(category) if category else None,
        "tags": tags,
        "credits": credits,
        "details": details,
        "published_at": published_at,
        "is_featured": _check(form, "is_featured"),
        "is_published": _check(form, "is_published"),
        "cover_alt": _text(form, "cover_alt"),
    }


def parse_snap(form):
    errors = []
    title = _text(form, "title")
    if not title:
        errors.append("Falta el título de la sesión")
    slug = _slug(form, errors, title)
    occurred_on = None
    try:
        occurred_on = date.fromisoformat(_text(form, "occurred_on"))
    except ValueError:
        errors.append("Indica la fecha de la sesión")
    photo_count = _text(form, "photo_count")
    if photo_count:
        if not photo_count.isdigit():
            errors.append("Número de fotos debe ser un entero")
            photo_count = None
        else:
            photo_count = int(photo_count)
    else:
        photo_count = None
    is_published = _check(form, "is_published")
    published_at = _local_datetime(_text(form, "published_at"), "Fecha de publicación", errors, required=False)
    if errors:
        raise FormError(errors)
    if is_published and published_at is None:
        published_at = datetime.now(LOCAL_TZ).replace(second=0, microsecond=0)
    return {
        "slug": slug,
        "title": title,
        "occurred_on": occurred_on,
        "location": _text(form, "location") or None,
        "photo_count": photo_count,
        "is_featured": _check(form, "is_featured"),
        "is_published": is_published,
        "published_at": published_at,
        "cover_alt": _text(form, "cover_alt"),
    }


# ---------------------------------------------------------------- valores para re-mostrar formularios

def entry_values_from_row(row):
    details = row.get("details") or {}
    price = details.get("price") or {}
    credits = []
    for credit in row.get("credits") or []:
        person = credit.get("person")
        if isinstance(person, dict):
            credits.append({"role": credit.get("role", ""), "name": person.get("name", ""), "url": person.get("url", "")})
        elif person:
            credits.append({"role": credit.get("role", ""), "name": person, "url": credit.get("url", "")})
    return {
        **{key: row.get(key) or "" for key in ("section", "kind", "slug", "title", "excerpt", "author_name", "category")},
        "body": html_to_text(row.get("body_html")),
        "tags": ", ".join(row.get("tags") or []),
        "credits": credits,
        "published_at": local_input(row.get("published_at")),
        "is_featured": row.get("is_featured"),
        "is_published": row.get("is_published"),
        "brand_name": details.get("brand_name", ""),
        "price_amount": price.get("amount", "") if isinstance(price, dict) else "",
        "price_qualifier": price.get("qualifier", "exact") if isinstance(price, dict) else "exact",
        "cover_key": row.get("cover_key"),
        "cover_alt": row.get("cover_alt") or "",
    }


def entry_values_from_form(form, existing=None):
    values = {key: form.get(key, "") for key in (
        "section", "kind", "slug", "title", "excerpt", "body", "author_name", "category", "tags",
        "published_at", "brand_name", "price_amount", "price_qualifier", "cover_alt",
    )}
    values["is_featured"] = _check(form, "is_featured")
    values["is_published"] = _check(form, "is_published")
    values["credits"] = [
        {"role": form.get(f"credit_role_{i}", ""), "name": form.get(f"credit_name_{i}", ""),
         "url": form.get(f"credit_url_{i}", "")}
        for i in range(CREDIT_ROWS)
    ]
    values["cover_key"] = (existing or {}).get("cover_key")
    return values


def snap_values_from_row(row):
    return {
        "slug": row.get("slug") or "",
        "title": row.get("title") or "",
        "occurred_on": row["occurred_on"].isoformat() if row.get("occurred_on") else "",
        "location": row.get("location") or "",
        "photo_count": row.get("photo_count") if row.get("photo_count") is not None else "",
        "is_featured": row.get("is_featured"),
        "is_published": row.get("is_published"),
        "published_at": local_input(row.get("published_at")),
        "cover_key": row.get("cover_key"),
        "cover_alt": row.get("cover_alt") or "",
    }


def snap_values_from_form(form, existing=None):
    values = {key: form.get(key, "") for key in (
        "slug", "title", "occurred_on", "location", "photo_count", "published_at", "cover_alt",
    )}
    values["is_featured"] = _check(form, "is_featured")
    values["is_published"] = _check(form, "is_published")
    values["cover_key"] = (existing or {}).get("cover_key")
    return values
