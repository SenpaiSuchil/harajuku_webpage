"""Roles y redes sociales de colaboradores; compartido por el sitio público y admin_panel."""

import re
from urllib.parse import urlsplit

# slug -> (etiqueta singular, etiqueta del filtro)
CONTRIBUTOR_ROLES = {
    "model": ("Modelo", "Modelos"),
    "photography": ("Fotografía", "Fotografía"),
    "writing": ("Redacción", "Redacción"),
    "makeup": ("Maquillaje", "Maquillaje"),
    "styling": ("Estilismo", "Estilismo"),
    "design": ("Diseño / Costura", "Diseño"),
    "brand": ("Marca / Productos", "Marcas"),
}

# Roles de un crédito en una entrada o sesión (etiqueta corta, como se lee en «Fotos: …»).
CREDIT_ROLES = {
    "photography": "Fotos",
    "model": "Modelo",
    "styling": "Estilismo",
    "coord": "Coord",
    "makeup": "Maquillaje",
    "writing": "Texto",
    "design": "Diseño",
    "brand": "Marca",
}

# slug -> (etiqueta, plantilla de URL para un @usuario o None si solo acepta URL)
SOCIAL_PLATFORMS = {
    "instagram": ("Instagram", "https://instagram.com/{}"),
    "tiktok": ("TikTok", "https://www.tiktok.com/@{}"),
    "x": ("X", "https://x.com/{}"),
    "facebook": ("Facebook", "https://facebook.com/{}"),
    "youtube": ("YouTube", "https://youtube.com/@{}"),
    "website": ("Sitio web", None),
}

HANDLE = re.compile(r"^@?([A-Za-z0-9._-]{1,60})$")


def social_url(platform, value):
    """Acepta @usuario, usuario o URL completa y devuelve una URL https segura, o None."""
    value = (value or "").strip()
    if not value or platform not in SOCIAL_PLATFORMS:
        return None
    if value.lower().startswith(("http://", "https://")):
        parsed = urlsplit(value)
        return value if parsed.scheme in {"http", "https"} and parsed.netloc else None
    template = SOCIAL_PLATFORMS[platform][1]
    match = HANDLE.fullmatch(value)
    if template and match:
        return template.format(match.group(1))
    if platform == "website" and "." in value and " " not in value:
        return f"https://{value}"
    return None


def link_handle(platform, url):
    """Texto corto para mostrar: @usuario para redes, dominio para sitios web."""
    parsed = urlsplit(url)
    path = parsed.path.strip("/")
    if platform != "website" and path:
        return "@" + path.split("/")[-1].lstrip("@")
    return parsed.netloc.removeprefix("www.")


def contributor_view(raw, media_url):
    roles = [role for role in raw.get("roles") or [] if role in CONTRIBUTOR_ROLES]
    links = []
    for link in raw.get("links") or []:
        platform = link.get("platform")
        url = social_url(platform, link.get("url"))
        if url:
            links.append({
                "platform": platform,
                "label": SOCIAL_PLATFORMS[platform][0],
                "handle": link_handle(platform, url),
                "url": url,
            })
    name = raw["name"]
    return {
        "slug": raw.get("slug"),
        "name": name,
        "roles": [CONTRIBUTOR_ROLES[role][0] for role in roles],
        "bio": raw.get("bio") or "",
        "location": raw.get("location") or "",
        "image": media_url(raw.get("photo") or raw.get("photo_key"), bucket=raw.get("photo_bucket")),
        "image_alt": raw.get("photo_alt") or name,
        "links": links,
    }


def role_filters():
    return [{"slug": slug, "name": labels[1]} for slug, labels in CONTRIBUTOR_ROLES.items()]


def linked_credit_views(rows, profile_url):
    """Créditos enlazados al directorio. Personas ocultas se muestran sin enlace a su perfil."""
    credits = []
    for row in rows or []:
        role = row.get("role") or "credit"
        credits.append({
            "role": CREDIT_ROLES.get(role, role.replace("_", " ").capitalize()),
            "person": row["name"],
            "url": profile_url(row["slug"]) if row.get("is_published") and row.get("slug") else None,
            "internal": True,
        })
    return credits
