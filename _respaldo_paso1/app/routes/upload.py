# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/routes/upload.py
# SUBIDA, EDICION Y "MIS RECURSOS"  (colaboradores y administradores)
# ==========================================================

from flask import (
    Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
)
from flask_login import current_user, login_required

from app.extensions import db
from app.models.resource import Resource
from app.security import collaborator_required
from app.services.audit import log_action
from app.services.resource_service import (
    BUSY_MESSAGE, create_resource, remove_resource, update_resource
)

upload_bp = Blueprint("upload", __name__)


def _flash_errors(errors):
    for message in errors:
        flash(message, "error")


def _status_for(errors):
    """503 si el semaforo esta lleno; 400 para errores de validacion."""
    return 503 if errors == [BUSY_MESSAGE] else 400


def _own_resource_or_404(resource_id):
    resource = db.session.get(Resource, resource_id)

    # Solo el dueno (404 para no revelar que existe).
    if resource is None or resource.uploaded_by != current_user.id:
        abort(404)

    return resource


# ----------------------------------------------------------
# FORMULARIO DE SUBIDA
# ----------------------------------------------------------

@upload_bp.route("/subir", methods=["GET", "POST"])
@collaborator_required
def subir():

    if request.method == "GET":
        return render_template("upload/upload_form.html", form={})

    resource, errors = create_resource(current_user, request.form, request.files)

    if errors:
        _flash_errors(errors)
        return render_template("upload/upload_form.html", form=request.form), _status_for(errors)

    if resource.is_approved:
        flash("Recurso publicado en la biblioteca.", "success")
    else:
        flash("Recurso enviado. Aparecerá en la biblioteca cuando un administrador lo apruebe.", "success")

    return redirect(url_for("upload.mis_recursos"))


# ----------------------------------------------------------
# API JSON (misma logica; exige sesion y cabecera X-CSRFToken)
# ----------------------------------------------------------

@upload_bp.route("/api/upload", methods=["POST"])
def api_upload():

    if not current_user.is_authenticated:
        return jsonify({"error": "No autorizado. Inicie sesión para subir recursos."}), 401

    if not current_user.can_upload:
        return jsonify({"error": "Tu cuenta de Visitante no puede subir recursos."}), 403

    resource, errors = create_resource(current_user, request.form, request.files)

    if errors:
        return jsonify({"error": " ".join(errors), "errors": errors}), _status_for(errors)

    return jsonify({
        "message": "Recurso subido y registrado exitosamente",
        "id": resource.id,
        "status": resource.status,
        "category": resource.category
    }), 201


# ----------------------------------------------------------
# MIS RECURSOS
# ----------------------------------------------------------

@upload_bp.route("/mis-recursos")
@login_required
def mis_recursos():

    resources = (
        Resource.query
        .filter_by(uploaded_by=current_user.id)
        .order_by(Resource.created_at.desc(), Resource.id.desc())
        .all()
    )

    return render_template("main/mis_recursos.html", resources=resources)


# ----------------------------------------------------------
# EDITAR UN RECURSO PROPIO
# ----------------------------------------------------------

@upload_bp.route("/mis-recursos/<int:resource_id>/editar", methods=["GET", "POST"])
@collaborator_required
def editar_mio(resource_id):

    resource = _own_resource_or_404(resource_id)

    if request.method == "GET":
        form = {
            "title": resource.title,
            "category": resource.category,
            "description": resource.description or "",
            "tags": ", ".join(resource.tag_list)
        }
        return render_template("main/editar_recurso.html", resource=resource, form=form)

    updated, errors, requeued = update_resource(
        current_user, resource, request.form, request.files
    )

    if errors:
        _flash_errors(errors)
        return render_template(
            "main/editar_recurso.html", resource=resource, form=request.form
        ), _status_for(errors)

    if requeued:
        flash("Cambios guardados. Un administrador revisará de nuevo el recurso antes de publicarlo.", "info")
    else:
        flash("Cambios guardados.", "success")

    return redirect(url_for("upload.mis_recursos"))


@upload_bp.route("/mis-recursos/<int:resource_id>/eliminar", methods=["POST"])
@login_required
def eliminar_mio(resource_id):

    resource = _own_resource_or_404(resource_id)
    title = resource.title

    remove_resource(resource)
    log_action("resource_delete_own", detail=f"id={resource_id}")

    flash(f"Recurso «{title}» eliminado.", "success")
    return redirect(url_for("upload.mis_recursos"))