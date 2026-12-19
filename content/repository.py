"""Read-only content repositories and the shared view models used by Jinja."""

import unicodedata
from datetime import date, datetime
from math import ceil
from urllib.parse import urlsplit

from flask import g, url_for

from . import mocks
from .contributors import CONTRIBUTOR_ROLES, CREDIT_ROLES, contributor_view, linked_credit_views, role_filters
from .db import fetch_all, fetch_one
from .errors import ContentError
from .media import media_url

MONTHS = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
ROLE_LABELS = {
    "fotos": "Fotos",
    "photography": "Fotos",
    "modelo": "Modelo",
    "model": "Modelo",
    "coord": "Coord",
    "styling": "Estilismo",
    **CREDIT_ROLES,
}


def profile_url(slug):
    return url_for("contributor_detail", slug=slug)


def slugify(value):
    normalized = unicodedata.normalize("NFKD", value or "")
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii")
    return "-".join("".join(character if character.isalnum() else " " for character in ascii_value).lower().split())


def format_date(value):
    if not value:
        return ""
    if isinstance(value, (datetime, date)):
        return f"{value.day:02d} {MONTHS[value.month - 1]} {value.year}"
    return str(value)


def format_price(value):
    if not value:
        return None
    if isinstance(value, str):
        return value
    amount = value.get("amount")
    currency = value.get("currency", "MXN")
    if amount is None:
        return None
    number = f"{amount:.2f}".rstrip("0").rstrip(".") if isinstance(amount, float) else str(amount)
    prefix = "desde " if value.get("qualifier") == "from" else ""
    return f"{prefix}${number} {currency}"


def safe_external_url(value):
    if not value:
        return None
    try:
        parsed = urlsplit(value)
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return value


def normalize_credits(value):
    if isinstance(value, dict):
        value = [{"role": role, "person": person} for role, person in value.items()]
    credits = []
    for credit in value or []:
        person = credit.get("person")
        if isinstance(person, dict):
            name = person.get("name")
            url = person.get("url")
        else:
            name = person or credit.get("name")
            url = credit.get("url")
        if not name:
            continue
        role = credit.get("role", "credit")
        credits.append({
            "role": ROLE_LABELS.get(role, role.replace("_", " ").capitalize()),
            "person": name,
            "url": safe_external_url(url),
        })
    return credits


def entry_kind(raw):
    if raw.get("kind"):
        return raw["kind"]
    if raw.get("is_coord"):
        return "coord"
    if slugify(raw.get("tag") or raw.get("category")) in {"guia", "guias"}:
        return "guide"
    return "article"


def article_view(raw):
    details = raw.get("details") or {}
    title = raw["title"]
    tag = raw.get("tag") or raw.get("category") or ""
    image_key = raw.get("image") or raw.get("cover_key")
    slug = raw.get("slug")
    return {
        "slug": slug,
        "url": url_for("fashion_detail", slug=slug) if slug else None,
        "title": title,
        "excerpt": raw.get("excerpt") or "",
        "image": media_url(image_key, bucket=raw.get("cover_bucket")),
        "image_alt": raw.get("image_alt") or raw.get("cover_alt") or title,
        "author": raw.get("author") or raw.get("author_name") or "Harajuku Pals",
        "date": format_date(raw.get("date") or raw.get("published_at")),
        "tag": tag,
        "category_slug": raw.get("category_slug") or slugify(tag),
        "kind": entry_kind(raw),
        "is_coord": entry_kind(raw) == "coord",
        "body": raw.get("body") if "body" in raw else raw.get("body_html"),
        "tags": raw.get("tags") or [],
        "credits": linked_credit_views(raw.get("linked_credits"), profile_url) + normalize_credits(raw.get("credits")),
        "details": details,
    }


def product_view(raw):
    details = raw.get("details") or {}
    title = raw["title"]
    category = raw.get("category") or ""
    return {
        "title": title,
        "excerpt": raw.get("excerpt") or "",
        "image": media_url(raw.get("image") or raw.get("cover_key"), bucket=raw.get("cover_bucket")),
        "image_alt": raw.get("image_alt") or raw.get("cover_alt") or title,
        "author": raw.get("author") or raw.get("author_name") or "Harajuku Pals",
        "category": category,
        "category_slug": raw.get("category_slug") or slugify(category),
        "brand": raw.get("brand") or details.get("brand_name"),
        "price": format_price(raw.get("price") or details.get("price")),
    }


def session_view(raw):
    title = raw["title"]
    return {
        "slug": raw.get("slug"),
        "title": title,
        "image": media_url(raw.get("cover") or raw.get("cover_key"), bucket=raw.get("cover_bucket")),
        "image_alt": raw.get("image_alt") or raw.get("cover_alt") or title,
        "date": format_date(raw.get("date") or raw.get("occurred_on")),
        "location": raw.get("location") or "",
        "photo_count": raw.get("photo_count"),
        "credits": linked_credit_views(raw.get("linked_credits"), profile_url),
    }


def home_feature_view(raw):
    article = article_view(raw)
    return {**article, "label": raw.get("label") or "NUEVO"}


def hero_view(raw):
    return {
        "image": media_url(raw.get("image") or raw.get("object_key"), bucket=raw.get("bucket")),
        "alt": raw.get("alt") or raw.get("alt_text") or "Harajuku Pals GDL",
    }


def pagination_view(page, per_page, total):
    total_pages = ceil(total / per_page) if total else 0
    current_page = min(max(page, 1), total_pages) if total_pages else 1
    first_page = max(1, current_page - 2)
    last_page = min(total_pages, first_page + 4)
    first_page = max(1, last_page - 4)
    return {
        "page": current_page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
        "pages": list(range(first_page, last_page + 1)) if total_pages else [],
        "has_prev": current_page > 1,
        "has_next": current_page < total_pages,
    }


class MockContentRepository:
    """Behavioral reference used by the PostgreSQL repository and route tests."""

    def get_home(self):
        return {
            "hero": [hero_view(item) for item in mocks.HOME_HERO],
            "featured": home_feature_view(mocks.HOME_FEATURED),
        }

    def list_fashion(self, category=None, kind=None, page=1, per_page=6):
        articles = [
            article for article in mocks.FASHION_ARTICLES
            if (not category or (article.get("category_slug") or slugify(article.get("category") or article.get("tag"))) == category)
            and (not kind or entry_kind(article) == kind)
        ]
        pagination = pagination_view(page, per_page, len(articles))
        start = (pagination["page"] - 1) * per_page
        featured = None
        if not category and not kind and pagination["page"] == 1:
            featured = article_view(mocks.FEATURED_ARTICLE)
        return {
            "featured": featured,
            "items": [article_view(article) for article in articles[start:start + per_page]],
            "categories": mocks.FASHION_CATEGORIES,
            "kinds": mocks.CONTENT_KINDS,
            "pagination": pagination,
        }

    def get_fashion(self, slug):
        all_articles = [mocks.FEATURED_ARTICLE] + mocks.FASHION_ARTICLES
        raw = next((article for article in all_articles if article["slug"] == slug), None)
        if raw is None:
            return None
        related = [
            article for article in mocks.FASHION_ARTICLES
            if article["tag"] == raw["tag"] and article["slug"] != slug
        ][:3]
        if len(related) < 3:
            extras = [
                article for article in mocks.FASHION_ARTICLES
                if article["slug"] != slug and article not in related
            ]
            related += extras[:3 - len(related)]
        return {
            "article": article_view(raw),
            "related": [article_view(article) for article in related],
        }

    def list_beauty(self, category=None, page=1, per_page=6):
        products = [
            product for product in mocks.BEAUTY_PRODUCTS
            if not category or slugify(product.get("category")) == category
        ]
        pagination = pagination_view(page, per_page, len(products))
        start = (pagination["page"] - 1) * per_page
        return {
            "items": [product_view(product) for product in products[start:start + per_page]],
            "categories": mocks.BEAUTY_CATEGORIES,
            "pagination": pagination,
        }

    def list_snap(self, page=1, per_page=6):
        pagination = pagination_view(page, per_page, len(mocks.SNAP_SESSIONS))
        start = (pagination["page"] - 1) * per_page
        return {
            "featured": session_view(mocks.SNAP_FEATURED) if pagination["page"] == 1 else None,
            "items": [session_view(session) for session in mocks.SNAP_SESSIONS[start:start + per_page]],
            "pagination": pagination,
        }

    def list_contributors(self, role=None, page=1, per_page=12):
        people = [person for person in mocks.CONTRIBUTORS if not role or role in person["roles"]]
        pagination = pagination_view(page, per_page, len(people))
        start = (pagination["page"] - 1) * per_page
        return {
            "items": [contributor_view(person, media_url) for person in people[start:start + per_page]],
            "roles": role_filters(),
            "pagination": pagination,
        }

    def get_contributor(self, slug):
        person = next((p for p in mocks.CONTRIBUTORS if p["slug"] == slug), None)
        if person is None:
            return None

        def credited(item):
            return any(link["slug"] == slug for link in item.get("linked_credits") or [])

        fashion = [mocks.FEATURED_ARTICLE, *mocks.FASHION_ARTICLES]
        return {
            "contributor": contributor_view(person, media_url),
            "fashion": [article_view(item) for item in fashion if credited(item)],
            "beauty": [product_view(item) for item in mocks.BEAUTY_PRODUCTS if credited(item)],
            "snaps": [session_view(item) for item in [mocks.SNAP_FEATURED, *mocks.SNAP_SESSIONS] if credited(item)],
        }


ENTRY_SELECT = """
    SELECT e.id, e.section, e.kind, e.slug, e.title, e.excerpt, e.body_html,
           e.author_name, e.category, e.category_slug, e.tags, e.credits,
           e.details, e.published_at, e.is_featured,
           m.bucket AS cover_bucket, m.object_key AS cover_key,
           m.alt_text AS cover_alt
    FROM entries AS e
    LEFT JOIN media_assets AS m ON m.id = e.cover_media_id
"""
PUBLISHED = "e.is_published = TRUE AND e.published_at <= NOW()"


LINKED_CREDITS = {
    "entry": ("entry_contributors", "entry_id"),
    "snap": ("snap_contributors", "snap_id"),
}


class PostgresContentRepository:
    """PostgreSQL implementation. It only reads published editorial content."""

    def _contributors_ready(self):
        # La tabla la crea admin_panel o bootstrap_db.py; antes de eso no hay colaboradores ni créditos enlazados.
        if "contributors_ready" not in g:
            row = fetch_one("SELECT to_regclass('public.entry_contributors') IS NOT NULL AS ready")
            g.contributors_ready = bool(row and row.get("ready"))
        return g.contributors_ready

    def _attach_credits(self, kind, rows):
        """Añade linked_credits a cada fila (entradas o sesiones) con una sola consulta."""
        ids = [row["id"] for row in rows if row and row.get("id") is not None]
        if not ids or not self._contributors_ready():
            return rows
        table, column = LINKED_CREDITS[kind]
        links = fetch_all(
            f"""
            SELECT l.{column} AS owner_id, l.role, c.name, c.slug, c.is_published
            FROM {table} AS l JOIN contributors AS c ON c.id = l.contributor_id
            WHERE l.{column} = ANY(%(ids)s)
            ORDER BY l.{column}, l.sort_order
            """,
            {"ids": ids},
        )
        by_owner = {}
        for link in links:
            by_owner.setdefault(link["owner_id"], []).append(link)
        for row in rows:
            if row:
                row["linked_credits"] = by_owner.get(row.get("id"), [])
        return rows

    def _categories(self, section):
        rows = fetch_all(
            f"""
            SELECT DISTINCT e.category, e.category_slug
            FROM entries AS e
            WHERE {PUBLISHED} AND e.section = %(section)s
              AND e.category IS NOT NULL AND e.category_slug IS NOT NULL
            ORDER BY e.category
            """,
            {"section": section},
        )
        return [{"name": row["category"], "slug": row["category_slug"]} for row in rows]

    def _featured(self, section):
        row = fetch_one(
            ENTRY_SELECT + f"""
            WHERE {PUBLISHED} AND e.section = %(section)s AND e.is_featured = TRUE
            ORDER BY e.published_at DESC, e.id DESC
            LIMIT 1
            """,
            {"section": section},
        )
        return article_view(row) if row else None

    def _list_entries(self, section, category=None, kind=None, page=1, per_page=6):
        conditions = [PUBLISHED, "e.section = %(section)s", "e.is_featured = FALSE"]
        params = {"section": section}
        if category:
            conditions.append("e.category_slug = %(category)s")
            params["category"] = category
        if kind:
            conditions.append("e.kind = %(kind)s")
            params["kind"] = kind
        where = " AND ".join(conditions)
        count = fetch_one(f"SELECT COUNT(*) AS total FROM entries AS e WHERE {where}", params)
        pagination = pagination_view(page, per_page, count["total"])
        params.update({
            "limit": per_page,
            "offset": (pagination["page"] - 1) * per_page,
        })
        rows = fetch_all(
            ENTRY_SELECT + f"""
            WHERE {where}
            ORDER BY e.published_at DESC, e.id DESC
            LIMIT %(limit)s OFFSET %(offset)s
            """,
            params,
        )
        return rows, pagination

    def get_home(self):
        hero = fetch_all(
            """
            SELECT m.bucket, m.object_key, m.alt_text
            FROM home_hero AS h
            JOIN media_assets AS m ON m.id = h.media_id
            WHERE h.is_enabled = TRUE
            ORDER BY h.sort_order, h.media_id
            """
        )
        return {
            "hero": [hero_view(row) for row in hero],
            "featured": self._featured("fashion"),
        }

    def list_fashion(self, category=None, kind=None, page=1, per_page=6):
        rows, pagination = self._list_entries("fashion", category, kind, page, per_page)
        featured = None
        if not category and not kind and pagination["page"] == 1:
            featured = self._featured("fashion")
        return {
            "featured": featured,
            "items": [article_view(row) for row in rows],
            "categories": self._categories("fashion"),
            "kinds": mocks.CONTENT_KINDS,
            "pagination": pagination,
        }

    def get_fashion(self, slug):
        raw = fetch_one(
            ENTRY_SELECT + f"""
            WHERE {PUBLISHED} AND e.section = 'fashion' AND e.slug = %(slug)s
            LIMIT 1
            """,
            {"slug": slug},
        )
        if raw is None:
            return None
        self._attach_credits("entry", [raw])
        related = fetch_all(
            ENTRY_SELECT + f"""
            WHERE {PUBLISHED} AND e.section = 'fashion' AND e.slug <> %(slug)s
            ORDER BY (e.category_slug = %(category_slug)s) DESC NULLS LAST,
                     e.published_at DESC, e.id DESC
            LIMIT 3
            """,
            {"slug": slug, "category_slug": raw.get("category_slug")},
        )
        return {
            "article": article_view(raw),
            "related": [article_view(row) for row in related],
        }

    def list_beauty(self, category=None, page=1, per_page=6):
        rows, pagination = self._list_entries("beauty", category, None, page, per_page)
        return {
            "items": [product_view(row) for row in rows],
            "categories": self._categories("beauty"),
            "pagination": pagination,
        }

    def list_snap(self, page=1, per_page=6):
        params = {}
        count = fetch_one(
            """
            SELECT COUNT(*) AS total FROM snap_sessions AS s
            WHERE s.is_published = TRUE AND s.is_featured = FALSE
            """
        )
        pagination = pagination_view(page, per_page, count["total"])
        params.update({
            "limit": per_page,
            "offset": (pagination["page"] - 1) * per_page,
        })
        rows = fetch_all(
            """
            SELECT s.id, s.slug, s.title, s.occurred_on, s.location, s.photo_count,
                   m.bucket AS cover_bucket, m.object_key AS cover_key,
                   m.alt_text AS cover_alt
            FROM snap_sessions AS s
            LEFT JOIN media_assets AS m ON m.id = s.cover_media_id
            WHERE s.is_published = TRUE AND s.is_featured = FALSE
            ORDER BY s.occurred_on DESC, s.id DESC
            LIMIT %(limit)s OFFSET %(offset)s
            """,
            params,
        )
        featured = None
        if pagination["page"] == 1:
            row = fetch_one(
                """
                SELECT s.id, s.slug, s.title, s.occurred_on, s.location, s.photo_count,
                       m.bucket AS cover_bucket, m.object_key AS cover_key,
                       m.alt_text AS cover_alt
                FROM snap_sessions AS s
                LEFT JOIN media_assets AS m ON m.id = s.cover_media_id
                WHERE s.is_published = TRUE AND s.is_featured = TRUE
                ORDER BY s.occurred_on DESC, s.id DESC
                LIMIT 1
                """
            )
            featured = session_view(self._attach_credits("snap", [row])[0]) if row else None
        self._attach_credits("snap", rows)
        return {
            "featured": featured,
            "items": [session_view(row) for row in rows],
            "pagination": pagination,
        }

    def list_contributors(self, role=None, page=1, per_page=12):
        if not self._contributors_ready():
            return {"items": [], "roles": role_filters(), "pagination": pagination_view(1, per_page, 0)}
        conditions = ["c.is_published = TRUE"]
        params = {}
        if role in CONTRIBUTOR_ROLES:
            conditions.append("c.roles ? %(role)s")
            params["role"] = role
        where = " AND ".join(conditions)
        count = fetch_one(f"SELECT COUNT(*) AS total FROM contributors AS c WHERE {where}", params)
        pagination = pagination_view(page, per_page, count["total"])
        params.update({"limit": per_page, "offset": (pagination["page"] - 1) * per_page})
        rows = fetch_all(
            f"""
            SELECT c.slug, c.name, c.roles, c.bio, c.location, c.links,
                   m.bucket AS photo_bucket, m.object_key AS photo_key, m.alt_text AS photo_alt
            FROM contributors AS c
            LEFT JOIN media_assets AS m ON m.id = c.photo_media_id
            WHERE {where}
            ORDER BY c.sort_order, c.name, c.id
            LIMIT %(limit)s OFFSET %(offset)s
            """,
            params,
        )
        return {
            "items": [contributor_view(row, media_url) for row in rows],
            "roles": role_filters(),
            "pagination": pagination,
        }

    def get_contributor(self, slug):
        if not self._contributors_ready():
            return None
        person = fetch_one(
            """
            SELECT c.id, c.slug, c.name, c.roles, c.bio, c.location, c.links,
                   m.bucket AS photo_bucket, m.object_key AS photo_key, m.alt_text AS photo_alt
            FROM contributors AS c
            LEFT JOIN media_assets AS m ON m.id = c.photo_media_id
            WHERE c.slug = %(slug)s AND c.is_published = TRUE
            """,
            {"slug": slug},
        )
        if person is None:
            return None
        entries = fetch_all(
            ENTRY_SELECT + f"""
            WHERE {PUBLISHED}
              AND EXISTS (SELECT 1 FROM entry_contributors AS l
                          WHERE l.entry_id = e.id AND l.contributor_id = %(id)s)
            ORDER BY e.published_at DESC, e.id DESC
            LIMIT 60
            """,
            {"id": person["id"]},
        )
        snaps = fetch_all(
            """
            SELECT s.id, s.slug, s.title, s.occurred_on, s.location, s.photo_count,
                   m.bucket AS cover_bucket, m.object_key AS cover_key, m.alt_text AS cover_alt
            FROM snap_sessions AS s
            LEFT JOIN media_assets AS m ON m.id = s.cover_media_id
            WHERE s.is_published = TRUE
              AND EXISTS (SELECT 1 FROM snap_contributors AS l
                          WHERE l.snap_id = s.id AND l.contributor_id = %(id)s)
            ORDER BY s.occurred_on DESC, s.id DESC
            LIMIT 60
            """,
            {"id": person["id"]},
        )
        self._attach_credits("snap", snaps)
        return {
            "contributor": contributor_view(person, media_url),
            "fashion": [article_view(row) for row in entries if row["section"] == "fashion"],
            "beauty": [product_view(row) for row in entries if row["section"] == "beauty"],
            "snaps": [session_view(row) for row in snaps],
        }


def repository_for_source(source):
    if source == "mock":
        return MockContentRepository()
    if source == "database":
        return PostgresContentRepository()
    raise ContentError(f"Unsupported CONTENT_SOURCE: {source}")
