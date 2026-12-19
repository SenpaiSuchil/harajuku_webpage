import os

from flask import (
    Flask,
    Response,
    abort,
    current_app,
    g,
    redirect,
    render_template,
    request,
    stream_with_context,
    url_for,
)
from werkzeug.http import http_date
from werkzeug.utils import secure_filename

from content.db import init_app as init_db
from content.errors import ContentError, MediaNotFound, MediaUnavailable
from content.minio_store import get_object, stat_object
from content.repository import repository_for_source
from content.sanitize import sanitize_html


def env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer") from exc


app = Flask(__name__)
app.config.from_mapping(
    TEMPLATES_AUTO_RELOAD=env_bool("FLASK_DEBUG"),
    SEND_FILE_MAX_AGE_DEFAULT=0,
    CONTENT_SOURCE=os.environ.get("CONTENT_SOURCE", "mock").strip().lower(),
    CONTENT_PER_PAGE=env_int("CONTENT_PER_PAGE", 6),
    DATABASE_URL=os.environ.get("DATABASE_URL"),
    DATABASE_CONNECT_TIMEOUT=env_int("DATABASE_CONNECT_TIMEOUT", 5),
    MINIO_ENDPOINT=os.environ.get("MINIO_ENDPOINT", "minio:9000"),
    MINIO_SECURE=env_bool("MINIO_SECURE"),
    MINIO_BUCKET=os.environ.get("MINIO_BUCKET", "harajuku-public"),
    MINIO_ACCESS_KEY=os.environ.get("MINIO_ACCESS_KEY"),
    MINIO_SECRET_KEY=os.environ.get("MINIO_SECRET_KEY"),
    MINIO_CONNECT_TIMEOUT=env_int("MINIO_CONNECT_TIMEOUT", 5),
    MEDIA_CACHE_MAX_AGE=env_int("MEDIA_CACHE_MAX_AGE", 86400),
)
init_db(app)
app.add_template_filter(sanitize_html, "sanitize_html")

if app.config["CONTENT_SOURCE"] not in {"mock", "database"}:
    raise RuntimeError("CONTENT_SOURCE must be 'mock' or 'database'")
if app.config["CONTENT_SOURCE"] == "database" and not app.config["DATABASE_URL"]:
    raise RuntimeError("DATABASE_URL is required when CONTENT_SOURCE=database")


def content_repository():
    if "content_repository" not in g:
        g.content_repository = repository_for_source(current_app.config["CONTENT_SOURCE"])
    return g.content_repository


def requested_page():
    return max(request.args.get("page", default=1, type=int), 1)


@app.after_request
def security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


@app.route("/")
def home():
    content = content_repository().get_home()
    return render_template("index.html", hero=content["hero"], featured=content["featured"])


@app.route("/fashion")
def fashion():
    category = request.args.get("category") or None
    kind = request.args.get("kind") or None
    content = content_repository().list_fashion(
        category=category,
        kind=kind,
        page=requested_page(),
        per_page=current_app.config["CONTENT_PER_PAGE"],
    )
    return render_template(
        "1_fashion.html",
        featured=content["featured"],
        articles=content["items"],
        categories=content["categories"],
        kinds=content["kinds"],
        pagination=content["pagination"],
        selected_category=category,
        selected_kind=kind,
    )


@app.route("/fashion/<slug>")
def fashion_detail(slug):
    content = content_repository().get_fashion(slug)
    if content is None:
        abort(404)
    return render_template(
        "1_fashion_detail.html",
        article=content["article"],
        related=content["related"],
    )


@app.route("/beauty")
def beauty():
    category = request.args.get("category") or None
    content = content_repository().list_beauty(
        category=category,
        page=requested_page(),
        per_page=current_app.config["CONTENT_PER_PAGE"],
    )
    return render_template(
        "2_beauty.html",
        products=content["items"],
        categories=content["categories"],
        pagination=content["pagination"],
        selected_category=category,
    )


@app.route("/media/<path:object_key>", methods=["GET", "HEAD"])
def media_object(object_key):
    metadata, content_type = stat_object(object_key)
    etag = (metadata.etag or "").strip('"')
    headers = {
        "Cache-Control": f"public, max-age={current_app.config['MEDIA_CACHE_MAX_AGE']}",
        "Accept-Ranges": "none",
    }
    if etag:
        headers["ETag"] = f'"{etag}"'
    if metadata.last_modified:
        headers["Last-Modified"] = http_date(metadata.last_modified)
    if content_type == "application/pdf":
        filename = secure_filename(object_key.rsplit("/", 1)[-1]) or "document.pdf"
        headers["Content-Disposition"] = f'inline; filename="{filename}"'

    if etag and request.if_none_match.contains(etag):
        return Response(status=304, headers=headers)

    headers["Content-Length"] = str(metadata.size)
    if request.method == "HEAD":
        return Response(status=200, content_type=content_type, headers=headers)

    stored_object = get_object(object_key)

    def stream():
        try:
            yield from stored_object.stream(64 * 1024)
        finally:
            stored_object.close()
            stored_object.release_conn()

    return Response(
        stream_with_context(stream()),
        content_type=content_type,
        headers=headers,
    )


@app.route("/vlog")
def vlog():
    return render_template("3_vlog.html")


@app.route("/snap")
def snap():
    content = content_repository().list_snap(
        page=requested_page(),
        per_page=current_app.config["CONTENT_PER_PAGE"],
    )
    return render_template(
        "4_snap.html",
        featured=content["featured"],
        sessions=content["items"],
        pagination=content["pagination"],
    )


@app.route("/resources")
def resources():
    return render_template("5_resources.html")


@app.route("/magazine")
def magazine():
    return render_template("6_magazine.html")


@app.route("/colaboradores")
def contributors():
    role = request.args.get("role") or None
    content = content_repository().list_contributors(
        role=role,
        page=requested_page(),
        per_page=current_app.config["CONTENT_PER_PAGE"] * 2,
    )
    return render_template(
        "7_contributors.html",
        contributors=content["items"],
        roles=content["roles"],
        pagination=content["pagination"],
        selected_role=role,
    )


@app.route("/colaboradores/<slug>")
def contributor_detail(slug):
    content = content_repository().get_contributor(slug)
    if content is None:
        abort(404)
    return render_template(
        "7_contributor_detail.html",
        person=content["contributor"],
        fashion=content["fashion"],
        beauty=content["beauty"],
        snaps=content["snaps"],
    )


@app.route("/models")
def models():
    # La antigua página «Modelos» ahora es el filtro de modelos dentro de Colaboradores.
    return redirect(url_for("contributors", role="model"), code=301)


@app.route("/contact")
def contact():
    return render_template("8_contact.html")


@app.route("/shoplist")
def shoplist():
    return render_template("9_shoplist.html")


@app.errorhandler(ContentError)
def content_unavailable(error):
    current_app.logger.error("Content backend unavailable: %s", error)
    return render_template("errors/content_unavailable.html"), 503


@app.errorhandler(MediaNotFound)
def media_not_found(_error):
    return render_template("errors/404.html"), 404


@app.errorhandler(MediaUnavailable)
def media_unavailable(error):
    current_app.logger.error("Media backend unavailable: %s", error)
    return render_template("errors/content_unavailable.html"), 503


@app.errorhandler(404)
def not_found(_error):
    return render_template("errors/404.html"), 404


if __name__ == "__main__":
    app.run(
        debug=env_bool("FLASK_DEBUG"),
        host="0.0.0.0",
        port=env_int("PORT", 8000),
    )
