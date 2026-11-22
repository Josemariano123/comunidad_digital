# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/routes/main.py
# PAGINA DE INICIO, CATALOGO DE LA BIBLIOTECA Y DESCARGAS
# ==========================================================

import re

from flask import (
    Blueprint, abort, current_app, render_template, request, send_from_directory
)
from flask_login import current_user, login_required

from app.extensions import db
from app.models.resource import TAG_PATTERN, Resource
from app.services.audit import log_action
from app.services.file_manager import file_exists
from app.services.sync_service import write_guard

# El nombre "bp" se mantiene porque lo usan las plantillas (main.index, main.biblioteca).
bp = Blueprint("main", __name__)


# ----------------------------------------------------------
# INICIO (publico)
# ----------------------------------------------------------

@bp.route("/")
def index():
    return render_template("main/index.html")


# ----------------------------------------------------------
# SALUD DEL SERVICIO (para el hosting; no toca la base de datos)
# ----------------------------------------------------------

@bp.route("/healthz")
def healthz():
    return "ok", 200, {"Content-Type": "text/plain; charset=utf-8"}


# ----------------------------------------------------------
# BIBLIOTECA (privada: requiere iniciar sesion)
# ----------------------------------------------------------

@bp.route("/biblioteca")
@login_required
def biblioteca():

    q = request.args.get("q", "").strip()[:100]
    categoria = request.args.get("categoria", "").strip()
    etiqueta = request.args.get("etiqueta", "").strip().lower()[:24]
    orden = request.args.get("orden", "recientes")
    pagina = max(request.args.get("pagina", 1, type=int) or 1, 1)

    if categoria not in current_app.config["CATEGORIES"]:
        categoria = ""

    if not TAG_PATTERN.fullmatch(etiqueta):
        etiqueta = ""

    if orden not in Resource.SORT_OPTIONS:
        orden = "recientes"

    pg = Resource.catalog(
        q=q,
        category=categoria,
        sort=orden,
        page=pagina,
        per_page=current_app.config["PER_PAGE"],
        tag=etiqueta
    )

    return render_template(
        "main/biblioteca.html",
        pg=pg,
        q=q,
        categoria=categoria,
        etiqueta=etiqueta,
        orden=orden,
        sort_options=Resource.SORT_OPTIONS,
        tag_cloud=Resource.tag_cloud()
    )


# ----------------------------------------------------------
# DESCARGA (privada)
# ----------------------------------------------------------

@bp.route("/biblioteca/descargar/<int:resource_id>")
@login_required
def descargar(resource_id):

    resource = db.session.get(Resource, resource_id)

    if resource is None:
        abort(404)

    # Solo los aprobados son publicos; el dueno y los admins ven el resto.
    allowed = (
        resource.is_approved
        or resource.uploaded_by == current_user.id
        or current_user.is_admin
    )

    # 404 (y no 403) para no revelar que el recurso existe.
    if not allowed or not file_exists(resource.filename):
        abort(404)

    if resource.is_approved:
        # Seccion critica: mutex del proceso + UPDATE atomico de la base
        # (dos capas contra la condicion de carrera en el contador).
        with write_guard():
            db.session.execute(
                db.text("UPDATE recursos SET downloads = downloads + 1 WHERE id = :id"),
                {"id": resource.id}
            )
            db.session.commit()

    log_action("resource_download", detail=f"id={resource.id}")

    return send_from_directory(
        current_app.config["UPLOAD_FOLDER"],
        resource.filename,
        as_attachment=True,
        download_name=resource.original_name or resource.filename
    )