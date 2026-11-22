# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/routes/admin.py
# PANEL DE ADMINISTRACION (solo rol "admin")
#
#   /admin/            moderacion de recursos
#   /admin/usuarios    altas, bajas y cambio de rol
#   /admin/sistema     procesos, hilos, memoria, archivos y respaldos
#   /admin/logs        registro de actividad (auditoria)
# ==========================================================

from flask import (
    Blueprint, abort, current_app, flash, redirect, render_template,
    request, send_file, url_for
)
from flask_login import current_user
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.base import escape_like, utcnow
from app.models.resource import (
    STATUS_APPROVED, STATUS_LABELS, STATUS_PENDING, STATUS_REJECTED, Resource
)
from app.models.user import ROLE_ADMIN, ROLE_LABELS, ROLES, User
from app.security import admin_required
from app.services import System_info
from app.services.audit import log_action
from app.services.resource_service import remove_resource
from app.services.sync_service import counter_race, semaphore_demo
from app.services.user_service import build_user, clean_form, validate_new_user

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


def _get_user_or_404(user_id):
    user = db.session.get(User, user_id)

    if user is None:
        abort(404)

    return user


def _active_admins():
    return User.query.filter_by(role=ROLE_ADMIN, active=1).count()


# ----------------------------------------------------------
# PANEL PRINCIPAL: MODERACION DE RECURSOS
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
# USUARIOS: ALTAS, BAJAS Y CAMBIO DE ROL
# ----------------------------------------------------------

@admin_bp.route("/usuarios")
@admin_required
def usuarios():

    q = request.args.get("q", "").strip()[:100]
    rol = request.args.get("rol", "")
    estado = request.args.get("estado", "")
    pagina = max(request.args.get("pagina", 1, type=int) or 1, 1)

    if rol not in ROLES:
        rol = ""

    if estado not in ("activos", "inactivos"):
        estado = ""

    query = User.query

    if q:
        pattern = f"%{escape_like(q)}%"
        query = query.filter(
            db.or_(
                User.username.ilike(pattern, escape="\\"),
                User.name.ilike(pattern, escape="\\"),
                User.email.ilike(pattern, escape="\\")
            )
        )

    if rol:
        query = query.filter(User.role == rol)

    if estado == "activos":
        query = query.filter(User.active == 1)
    elif estado == "inactivos":
        query = query.filter(User.active == 0)

    pg = query.order_by(User.created_at.desc(), User.id.desc()).paginate(
        page=pagina, per_page=15, error_out=False
    )

    return render_template(
        "admin/usuarios.html",
        pg=pg, q=q, rol=rol, estado=estado,
        roles=ROLES, role_labels=ROLE_LABELS
    )


def _new_user_page(form, status=200):
    return render_template(
        "admin/usuario_nuevo.html",
        form=form, roles=ROLES, role_labels=ROLE_LABELS
    ), status


@admin_bp.route("/usuarios/nuevo", methods=["GET", "POST"])
@admin_required
def usuario_nuevo():

    if request.method == "GET":
        return _new_user_page({"rol": "colaborador"})

    data = clean_form(request.form, allow_admin=True)
    errors = validate_new_user(data)

    form = {
        "username": data["username"], "name": data["name"],
        "email": data["email"], "rol": data["role"]
    }

    if errors:
        for message in errors:
            flash(message, "error")
        return _new_user_page(form, 400)

    user = build_user(data)

    try:
        db.session.add(user)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("Ese usuario o correo electrónico ya está registrado.", "error")
        return _new_user_page(form, 409)

    log_action("user_create", detail=f"usuario={user.username} rol={user.role}")
    flash(f"Usuario «{user.username}» creado como {user.role_label}.", "success")

    return redirect(url_for("admin.usuarios"))


@admin_bp.route("/usuarios/<int:user_id>/rol", methods=["POST"])
@admin_required
def usuario_rol(user_id):

    user = _get_user_or_404(user_id)
    new_role = (request.form.get("rol") or "").strip().lower()

    if new_role not in ROLES:
        flash("Rol no válido.", "error")
        return redirect(url_for("admin.usuarios"))

    if user.id == current_user.id:
        flash("No puedes cambiar tu propio rol.", "error")
        return redirect(url_for("admin.usuarios"))

    if user.role == ROLE_ADMIN and new_role != ROLE_ADMIN and user.active and _active_admins() <= 1:
        flash("Debe quedar al menos un administrador activo.", "error")
        return redirect(url_for("admin.usuarios"))

    old_role = user.role
    user.role = new_role
    db.session.commit()

    log_action("user_role", detail=f"usuario={user.username} {old_role}->{new_role}")
    flash(f"«{user.username}» ahora es {user.role_label}.", "success")

    return redirect(url_for("admin.usuarios"))


@admin_bp.route("/usuarios/<int:user_id>/estado", methods=["POST"])
@admin_required
def usuario_estado(user_id):

    user = _get_user_or_404(user_id)

    if user.id == current_user.id:
        flash("No puedes desactivar tu propia cuenta.", "error")
        return redirect(url_for("admin.usuarios"))

    if user.active and user.role == ROLE_ADMIN and _active_admins() <= 1:
        flash("Debe quedar al menos un administrador activo.", "error")
        return redirect(url_for("admin.usuarios"))

    user.active = 0 if user.active else 1
    db.session.commit()

    if user.active:
        log_action("user_activate", detail=f"usuario={user.username}")
        flash(f"La cuenta «{user.username}» fue reactivada.", "success")
    else:
        log_action("user_deactivate", detail=f"usuario={user.username}")
        flash(f"La cuenta «{user.username}» fue dada de baja.", "info")

    return redirect(url_for("admin.usuarios"))


# ----------------------------------------------------------
# SISTEMA: PROCESOS, HILOS, MEMORIA, ARCHIVOS Y RESPALDOS
# ----------------------------------------------------------

def _system_context(demo=None):

    app = current_app._get_current_object()

    worker = app.extensions.get("audit_worker")
    gate = app.extensions.get("upload_gate")

    return {
        "process": system_info.process_info(request.environ),
        "gc": system_info.gc_info(),
        "audit": worker.status() if worker is not None else None,
        "audit_async": app.config["AUDIT_ASYNC"],
        "gate": {
            "limit": gate.limit, "active": gate.active,
            "peak": gate.peak, "rejected": gate.rejected
        } if gate is not None else None,
        "storage": system_info.storage_tree(app.config["UPLOAD_FOLDER"]),
        "database": system_info.database_info(app),
        "backups": system_info.list_backups(app),
        "can_backup": system_info.is_sqlite(app),
        "demo": demo
    }


@admin_bp.route("/sistema")
@admin_required
def sistema():
    return render_template("admin/sistema.html", **_system_context())


@admin_bp.route("/sistema/demo", methods=["POST"])
@admin_required
def sistema_demo():
    """Ejecuta las demostraciones de sincronizacion y muestra los resultados."""

    demo = {
        "sin_mutex": counter_race(use_lock=False),
        "con_mutex": counter_race(use_lock=True),
        "semaforo": semaphore_demo()
    }

    log_action("system_demo", detail=f"perdidas_sin_mutex={demo['sin_mutex']['lost']}")

    return render_template("admin/sistema.html", **_system_context(demo))


@admin_bp.route("/sistema/respaldo", methods=["POST"])
@admin_required
def sistema_respaldo():

    try:
        name = system_info.backup_database(current_app._get_current_object())
    except system_info.BackupError as error:
        flash(str(error), "error")
        return redirect(url_for("admin.sistema"))

    log_action("db_backup", detail=name)
    flash(f"Respaldo creado: {name}", "success")

    return redirect(url_for("admin.sistema"))


@admin_bp.route("/sistema/respaldo/<name>")
@admin_required
def sistema_respaldo_descargar(name):

    path = system_info.backup_path(current_app._get_current_object(), name)

    if path is None:
        abort(404)

    log_action("db_backup_download", detail=name)

    return send_file(path, as_attachment=True, download_name=name)


# ----------------------------------------------------------
# REGISTRO DE AUDITORIA
# ----------------------------------------------------------

@admin_bp.route("/logs")
@admin_required
def logs():

    pagina = max(request.args.get("pagina", 1, type=int) or 1, 1)

    # Si la auditoria es asincrona, se espera un instante a que el hilo
    # termine de guardar los eventos pendientes antes de mostrarlos.
    worker = current_app.extensions.get("audit_worker")

    if worker is not None and current_app.config.get("AUDIT_ASYNC"):
        worker.flush(timeout=2.0)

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