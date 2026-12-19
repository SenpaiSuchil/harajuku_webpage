"""Panel de administración privado (solo modo admin, solo por túnel SSH).

No forma parte del sitio público: corre en su propio contenedor (docker-compose.admin.yml),
escucha en 127.0.0.1 del servidor y usa el rol harajuku_admin.
"""

import hmac
import os
import secrets
import time
from datetime import datetime

from flask import (
    Flask, Response, abort, flash, redirect, render_template, request, session, url_for,
)

from content.contributors import CONTRIBUTOR_ROLES, SOCIAL_PLATFORMS

from . import forms
from .forms import FormError
from .storage import Storage, content_key, sniff_image
from .store import DuplicateSlug, NotFound, Store


def create_app(config=None, store=None, storage=None):
    app = Flask(__name__)
    app.config.from_mapping(
        ADMIN_PANEL_PASSWORD=os.environ.get("ADMIN_PANEL_PASSWORD"),
        SECRET_KEY=os.environ.get("ADMIN_PANEL_SECRET_KEY") or secrets.token_hex(32),
        MAX_CONTENT_LENGTH=int(os.environ.get("MAX_UPLOAD_BYTES", str(25 * 1024 * 1024))),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        SESSION_COOKIE_NAME="harajuku_admin",
        PERMANENT_SESSION_LIFETIME=8 * 3600,
    )
    if config:
        app.config.update(config)
    if not app.config["ADMIN_PANEL_PASSWORD"] or len(app.config["ADMIN_PANEL_PASSWORD"]) < 12:
        raise RuntimeError("Define ADMIN_PANEL_PASSWORD (mínimo 12 caracteres) en .env")

    storage = storage or Storage.from_env()
    store = store or Store(os.environ.get("DATABASE_ADMIN_URL"), storage.bucket)
    app.extensions["store"] = store
    app.extensions["storage"] = storage

    @app.context_processor
    def template_globals():
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        return {
            "csrf_token": session["csrf"],
            "sections": forms.SECTIONS,
            "kind_labels": forms.KIND_LABELS,
            "allowed_kinds": {section: sorted(kinds) for section, kinds in forms.ALLOWED_KINDS.items()},
            "credit_roles": forms.CREDIT_ROLES,
            "credit_rows": forms.CREDIT_ROWS,
            "contributor_roles": CONTRIBUTOR_ROLES,
            "social_platforms": SOCIAL_PLATFORMS,
            "bio_max": forms.BIO_MAX,
            "bucket": storage.bucket,
        }

    schema_state = {"ready": False}

    @app.before_request
    def ensure_schema():
        # Crea la tabla contributors en bases existentes la primera vez que se usa el panel.
        if not schema_state["ready"] and hasattr(store, "ensure_schema"):
            store.ensure_schema()
            schema_state["ready"] = True

    @app.before_request
    def guard():
        if request.method == "POST":
            token = request.form.get("csrf", "")
            if not session.get("csrf") or not hmac.compare_digest(token.encode(), session["csrf"].encode()):
                abort(400, "Token CSRF inválido; recarga la página.")
        if request.endpoint not in {"login", "static"} and not session.get("admin"):
            return redirect(url_for("login"))

    @app.after_request
    def headers(response):
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.errorhandler(413)
    def too_large(_error):
        limit = app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024)
        flash(f"La imagen es demasiado grande (máximo {limit} MB).", "error")
        return redirect(request.referrer or url_for("entries"))

    # ---------------------------------------------------------------- helpers
    def read_image(prefix, alt_text, field="cover"):
        """Lee y valida la imagen del formulario. None si no se eligió archivo."""
        upload = request.files.get(field)
        if not upload or not upload.filename:
            return None
        data = upload.read()
        sniffed = sniff_image(data)
        if not sniffed:
            raise FormError(["El archivo no es una imagen JPG, PNG, WEBP, GIF o AVIF"])
        if not alt_text:
            raise FormError(["Describe la imagen en «Texto alternativo» (para lectores de pantalla)"])
        mime_type, extension = sniffed
        return {"object_key": content_key(prefix, data, extension), "alt_text": alt_text,
                "mime_type": mime_type, "data": data}

    def upload(media):
        return bool(media) and storage.put(media["object_key"], media["data"], media["mime_type"])

    def discard_upload(media, created):
        if created:
            try:
                storage.remove(media["object_key"])
            except Exception:  # noqa: BLE001 - no ocultar el error original
                app.logger.exception("No se pudo limpiar %s", media["object_key"])

    def remove_objects(keys):
        for key in keys:
            try:
                storage.remove(key)
            except Exception:  # noqa: BLE001
                app.logger.exception("No se pudo borrar %s", key)
                flash(f"La base quedó bien, pero no se pudo borrar {key} de RustFS; bórralo desde la consola.", "error")

    def show_errors(errors):
        for error in errors:
            flash(error, "error")

    # ---------------------------------------------------------------- login
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            if hmac.compare_digest(request.form.get("password", "").encode(), app.config["ADMIN_PANEL_PASSWORD"].encode()):
                session.clear()
                session.permanent = True
                session["admin"] = True
                session["csrf"] = secrets.token_hex(16)
                return redirect(url_for("entries"))
            time.sleep(1)
            flash("Contraseña incorrecta", "error")
        return render_template("login.html")

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    # ---------------------------------------------------------------- miniaturas
    @app.route("/media/<path:object_key>")
    def media(object_key):
        try:
            obj = storage.open(object_key)
        except Exception:  # noqa: BLE001
            abort(404)

        def stream():
            try:
                yield from obj.stream(64 * 1024)
            finally:
                obj.close()
                obj.release_conn()

        return Response(stream(), content_type=obj.headers.get("Content-Type", "application/octet-stream"))

    # ---------------------------------------------------------------- entradas
    @app.route("/")
    def entries():
        return render_template("entries.html", entries=store.list_entries())

    def entry_form(entry_id=None):
        existing = store.get_entry(entry_id) if entry_id else None
        if request.method == "GET":
            values = forms.entry_values_from_row(existing) if existing else {
                "section": request.args.get("section", "fashion"), "kind": "article",
                "author_name": "Harajuku Pals", "published_at": forms.local_input(datetime.now(forms.LOCAL_TZ)),
                "credits": [],
            }
            return render_template("entry_form.html", v=values, entry_id=entry_id, directory=store.list_contributors())

        media = created = None
        try:
            data = forms.parse_entry(request.form, existing.get("details") if existing else None)
            media = read_image(f"{data['section']}/{data['slug']}", data["cover_alt"])
            created = upload(media)
            saved_id, orphaned = store.save_entry(
                data, media=media, entry_id=entry_id, remove_cover=request.form.get("remove_cover") == "on",
            )
        except FormError as exc:
            show_errors(exc.errors)
        except DuplicateSlug:
            discard_upload(media, created)
            flash("Ya existe otra entrada con ese slug en esa sección; cambia el slug.", "error")
        except Exception:
            discard_upload(media, created)
            raise
        else:
            remove_objects(orphaned)
            flash(f"Guardado: {data['title']}" + ("" if data["is_published"] else " (borrador, no visible)"), "ok")
            return redirect(url_for("entries", _anchor=f"entry-{saved_id}"))
        values = forms.entry_values_from_form(request.form, existing)
        return render_template("entry_form.html", v=values, entry_id=entry_id, directory=store.list_contributors()), 422

    app.add_url_rule("/entries/new", "entry_new", entry_form, methods=["GET", "POST"])
    app.add_url_rule("/entries/<int:entry_id>", "entry_edit", entry_form, methods=["GET", "POST"])

    @app.post("/entries/<int:entry_id>/delete")
    def entry_delete(entry_id):
        remove_objects(store.delete_entry(entry_id))
        flash("Entrada eliminada.", "ok")
        return redirect(url_for("entries"))

    # ---------------------------------------------------------------- snap
    @app.route("/snaps")
    def snaps():
        return render_template("snaps.html", snaps=store.list_snaps())

    def snap_form(snap_id=None):
        existing = store.get_snap(snap_id) if snap_id else None
        if request.method == "GET":
            values = forms.snap_values_from_row(existing) if existing else {}
            return render_template("snap_form.html", v=values, snap_id=snap_id, directory=store.list_contributors())

        media = created = None
        try:
            data = forms.parse_snap(request.form)
            media = read_image(f"snap/{data['slug']}", data["cover_alt"])
            created = upload(media)
            store.save_snap(data, media=media, snap_id=snap_id,
                            remove_cover=request.form.get("remove_cover") == "on")
        except FormError as exc:
            show_errors(exc.errors)
        except DuplicateSlug:
            discard_upload(media, created)
            flash("Ya existe otra sesión con ese slug; cámbialo.", "error")
        except Exception:
            discard_upload(media, created)
            raise
        else:
            flash(f"Sesión guardada: {data['title']}", "ok")
            return redirect(url_for("snaps"))
        values = forms.snap_values_from_form(request.form, existing)
        return render_template("snap_form.html", v=values, snap_id=snap_id, directory=store.list_contributors()), 422

    app.add_url_rule("/snaps/new", "snap_new", snap_form, methods=["GET", "POST"])
    app.add_url_rule("/snaps/<int:snap_id>", "snap_edit", snap_form, methods=["GET", "POST"])

    @app.post("/snaps/<int:snap_id>/delete")
    def snap_delete(snap_id):
        remove_objects(store.delete_snap(snap_id))
        flash("Sesión eliminada.", "ok")
        return redirect(url_for("snaps"))

    # ---------------------------------------------------------------- hero
    @app.route("/hero", methods=["GET", "POST"])
    def hero():
        if request.method == "POST":
            media = created = None
            try:
                slot = request.form.get("slot", "")
                if not slot.isdigit():
                    raise FormError(["El slot debe ser un número (1, 2, 3…)"])
                media = read_image("hero", request.form.get("alt_text", "").strip())
                existing_id = request.form.get("media_id", "")
                if not media and not existing_id.isdigit():
                    raise FormError(["Sube una imagen o elige una de la biblioteca"])
                created = upload(media)
                orphaned = store.set_hero(int(slot), media=media,
                                          media_id=None if media else int(existing_id),
                                          is_enabled=request.form.get("is_enabled") == "on")
            except FormError as exc:
                show_errors(exc.errors)
            except Exception:
                discard_upload(media, created)
                raise
            else:
                remove_objects(orphaned)
                flash(f"Hero actualizado (slot {slot}).", "ok")
            return redirect(url_for("hero"))
        return render_template("hero.html", heroes=store.list_hero(), media=store.list_media())

    @app.post("/hero/<int:media_id>/toggle")
    def hero_toggle(media_id):
        store.toggle_hero(media_id)
        return redirect(url_for("hero"))

    @app.post("/hero/<int:media_id>/remove")
    def hero_remove(media_id):
        remove_objects(store.remove_hero(media_id))
        flash("Imagen quitada del hero.", "ok")
        return redirect(url_for("hero"))

    # ---------------------------------------------------------------- colaboradores
    @app.route("/contributors")
    def contributors():
        return render_template("contributors.html", contributors=store.list_contributors())

    def contributor_form(contributor_id=None):
        existing = store.get_contributor(contributor_id) if contributor_id else None
        if request.method == "GET":
            values = forms.contributor_values_from_row(existing) if existing else {
                "roles": [request.args["role"]] if request.args.get("role") in CONTRIBUTOR_ROLES else [],
                "links": {}, "sort_order": 0, "is_published": True,
            }
            return render_template("contributor_form.html", v=values, contributor_id=contributor_id)

        media = created = None
        try:
            data = forms.parse_contributor(request.form)
            media = read_image(f"contributors/{data['slug']}", data["photo_alt"], field="photo")
            created = upload(media)
            _, orphaned = store.save_contributor(
                data, media=media, contributor_id=contributor_id,
                remove_photo=request.form.get("remove_photo") == "on",
            )
        except FormError as exc:
            show_errors(exc.errors)
        except DuplicateSlug:
            discard_upload(media, created)
            flash("Ya existe otro colaborador con ese slug; cámbialo.", "error")
        except Exception:
            discard_upload(media, created)
            raise
        else:
            remove_objects(orphaned)
            flash(f"Guardado: {data['name']}" + ("" if data["is_published"] else " (oculto)"), "ok")
            return redirect(url_for("contributors"))
        values = forms.contributor_values_from_form(request.form, existing)
        return render_template("contributor_form.html", v=values, contributor_id=contributor_id), 422

    app.add_url_rule("/contributors/new", "contributor_new", contributor_form, methods=["GET", "POST"])
    app.add_url_rule("/contributors/<int:contributor_id>", "contributor_edit", contributor_form,
                     methods=["GET", "POST"])

    @app.post("/contributors/<int:contributor_id>/delete")
    def contributor_delete(contributor_id):
        remove_objects(store.delete_contributor(contributor_id))
        flash("Colaborador eliminado.", "ok")
        return redirect(url_for("contributors"))

    # ---------------------------------------------------------------- biblioteca
    @app.route("/media-library")
    def media_library():
        return render_template("media.html", media=store.list_media())

    @app.post("/media-library/<int:media_id>/delete")
    def media_delete(media_id):
        remove_objects(store.delete_media(media_id))
        flash("Imagen eliminada.", "ok")
        return redirect(url_for("media_library"))

    @app.errorhandler(NotFound)
    def not_found(_error):
        flash("Ese elemento ya no existe.", "error")
        return redirect(url_for("entries"))

    return app
