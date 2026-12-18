"""Read-only content repositories and the shared view models used by Jinja."""

import unicodedata
from datetime import date, datetime
from math import ceil
from urllib.parse import urlsplit

from flask import url_for

from . import mocks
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
}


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
        "credits": normalize_credits(raw.get("credits")),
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


class PostgresContentRepository:
    """PostgreSQL implementation. It only reads published editorial content."""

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
            SELECT s.slug, s.title, s.occurred_on, s.location, s.photo_count,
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
                SELECT s.slug, s.title, s.occurred_on, s.location, s.photo_count,
                       m.bucket AS cover_bucket, m.object_key AS cover_key,
                       m.alt_text AS cover_alt
                FROM snap_sessions AS s
                LEFT JOIN media_assets AS m ON m.id = s.cover_media_id
                WHERE s.is_published = TRUE AND s.is_featured = TRUE
                ORDER BY s.occurred_on DESC, s.id DESC
                LIMIT 1
                """
            )
            featured = session_view(row) if row else None
        return {
            "featured": featured,
            "items": [session_view(row) for row in rows],
            "pagination": pagination,
        }


def repository_for_source(source):
    if source == "mock":
        return MockContentRepository()
    if source == "database":
        return PostgresContentRepository()
    raise ContentError(f"Unsupported CONTENT_SOURCE: {source}")
