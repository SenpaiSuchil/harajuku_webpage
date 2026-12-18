"""Allow the small editorial HTML subset used by article bodies."""

import bleach
from markupsafe import Markup

ALLOWED_TAGS = {
    "a", "blockquote", "br", "em", "figcaption", "figure", "h2", "h3",
    "h4", "img", "li", "ol", "p", "strong", "ul",
}
ALLOWED_ATTRIBUTES = {
    "a": ["href", "title"],
    "img": ["src", "alt", "title", "width", "height", "loading"],
}


def sanitize_html(value):
    if not value:
        return Markup("")
    cleaned = bleach.clean(
        value,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        protocols={"http", "https"},
        strip=True,
        strip_comments=True,
    )
    return Markup(cleaned)
