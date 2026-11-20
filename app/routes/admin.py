# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/routes/admin.py
# PANEL DE ADMINISTRACION (solo rol "admin")
# ==========================================================

from flask import (
    Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
)

from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.base import utcnow
from app.models.resource import (
    STATUS_APPROVED, STATUS_LABELS, STATUS_PENDING, STATUS_REJECTED, Resource
)
from app.models.user import User
from app.security import admin_required
from app.services.audit import log_action
from app.services.resource_service import remove_resource

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

VALID_FILTERS = ("pendiente", "aprobado", "rechazado", "todos")


def _back_to_panel():
    """Vuelve al panel conservando el filtro que estaba activo."""
    estado = request.form.get("estado", "pendiente")

    if estado not in VALID_FILTERS:
        estado = "pendiente"

    return redirect(url_for("admin.dashboard", estado=estado))


def _get_resource_or_404(resource_id):
    resource = db.session.get(Resource, resource_id)

    if resource is None:
        abort(404)

    return resource


# ----------------------------------------------------------
# PANEL PRINCIPAL
# ----------------------------------------------------------

@admin_bp.route("/")
@admin_required
def dashboard():

    estado = request.args.get("estado", "pendiente")

    if estado not in VALID_FILTERS:
        estado = "pendiente"

    q = request.args.get("q", "").strip()[:100]
    pagina = max(request.args.get("pagina", 1, type=int) or 1, 1)

    pg = Resource.admin_list(status=estado, q=q, page=pagina)

    total_downloads = db.session.execute(
        db.text("SELECT COALESCE(SUM(downloads), 0) FROM recursos")
    ).scalar()

    stats = {
        "usuarios": User.query.count(),
        "pendientes": Resource.query.filter_by(status=STATUS_PENDING).count(),
        "aprobados": Resource.query.filter_by(status=STATUS_APPROVED).count(),
        "rechazados": Resource.query.filter_by(status=STATUS_REJECTED).count(),
        "descargas": total_downloads or 0
    }

    return render_template(
        "admin/dashboard.html",
        pg=pg,
        estado=estado,
        q=q,
        stats=stats,
        status_labels=STATUS_LABELS
    )


# ----------------------------------------------------------
# MODERACION
# ----------------------------------------------------------

@admin_bp.route("/recursos/<int:resource_id>/aprobar", methods=["POST"])
@admin_required
def aprobar(resource_id):

    resource = _get_resource_or_404(resource_id)

    resource.status = STATUS_APPROVED
    resource.reviewed_at = utcnow()
    db.session.commit()

    log_action("resource_approve", detail=f"id={resource.id}")
    flash(f"«{resource.title}» fue aprobado y ya es visible en la biblioteca.", "success")

    return _back_to_panel()


@admin_bp.route("/recursos/<int:resource_id>/rechazar", methods=["POST"])
@admin_required
def rechazar(resource_id):

    resource = _get_resource_or_404(resource_id)

    resource.status = STATUS_REJECTED
    resource.reviewed_at = utcnow()
    db.session.commit()

    log_action("resource_reject", detail=f"id={resource.id}")
    flash(f"«{resource.title}» fue rechazado.", "info")

    return _back_to_panel()


@admin_bp.route("/recursos/<int:resource_id>/eliminar", methods=["POST"])
@admin_required
def eliminar(resource_id):

    resource = _get_resource_or_404(resource_id)
    title = resource.title

    remove_resource(resource)

    log_action("resource_delete", detail=f"id={resource_id} titulo={title}")
    flash(f"«{title}» fue eliminado definitivamente.", "success")

    return _back_to_panel()


# ----------------------------------------------------------
# REGISTRO DE AUDITORIA
# ----------------------------------------------------------

@admin_bp.route("/logs")
@admin_required
def logs():

    pagina = max(request.args.get("pagina", 1, type=int) or 1, 1)

    pg = (
        AuditLog.query
        .order_by(AuditLog.timestamp.desc(), AuditLog.id.desc())
        .paginate(page=pagina, per_page=40, error_out=False)
    )

    user_ids = {entry.user_id for entry in pg.items if entry.user_id}

    names = {}
    if user_ids:
        names = {
            user.id: user.username
            for user in User.query.filter(User.id.in_(user_ids)).all()
        }

    return render_template("admin/system_logs.html", pg=pg, names=names)