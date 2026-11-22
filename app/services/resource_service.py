# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/services/resource_service.py
# LOGICA DE NEGOCIO PARA CREAR, EDITAR Y ELIMINAR RECURSOS
# ==========================================================

from flask import current_app

from app.extensions import db
from app.models.base import utcnow
from app.models.resource import (
    STATUS_APPROVED, STATUS_PENDING, STATUS_REJECTED, Resource
)
from app.services.audit import log_action
from app.services.file_manager import UploadError, delete_file, save_upload
from app.services.sync_service import ServerBusy

BUSY_MESSAGE = (
    "El servidor está procesando muchas subidas a la vez. "
    "Inténtalo de nuevo en unos segundos."
)


def _validate_fields(form):
    """Valida titulo, descripcion, categoria y etiquetas. Devuelve (datos, errores)."""

    errors = []

    title = (form.get("title") or "").strip()
    description = (form.get("description") or "").strip()
    category = (form.get("category") or "").strip()

    if len(title) < 3 or len(title) > 150:
        errors.append("El título debe tener entre 3 y 150 caracteres.")

    if len(description) > 1000:
        errors.append("La descripción no puede superar los 1000 caracteres.")

    if category not in current_app.config["CATEGORIES"]:
        errors.append("Elige una categoría válida.")

    tags, tag_errors = Resource.parse_tags(form.get("tags"), current_app.config["MAX_TAGS"])
    errors.extend(tag_errors)

    data = {
        "title": title,
        "description": description or None,
        "category": category,
        "tags": Resource.pack_tags(tags)
    }

    return data, errors


def _save_with_gate(file_storage):
    """Guarda el archivo dentro del semaforo de subidas (maximo N a la vez)."""

    gate = current_app.extensions.get("upload_gate")

    if gate is None:
        return save_upload(file_storage)

    with gate.slot(timeout=current_app.config["UPLOAD_WAIT_SECONDS"]):
        return save_upload(file_storage)


def create_resource(user, form, files):
    """
    Valida el formulario, guarda el archivo y registra el recurso.
    Devuelve (recurso, errores). Si hay errores, recurso es None.
    """

    if not user.can_upload:
        return None, ["Tu cuenta no tiene permiso para subir recursos."]

    data, errors = _validate_fields(form)

    if errors:
        return None, errors

    try:
        saved = _save_with_gate(files.get("file"))
    except ServerBusy:
        return None, [BUSY_MESSAGE]
    except UploadError as error:
        return None, [str(error)]

    # Los administradores publican directo; el resto espera aprobacion.
    status = STATUS_APPROVED if user.is_admin else STATUS_PENDING

    resource = Resource(
        title=data["title"],
        description=data["description"],
        tags=data["tags"],
        filename=saved.stored_name,
        original_name=saved.original_name,
        file_size=saved.size,
        sha256=saved.sha256,
        category=data["category"],
        uploaded_by=user.id,
        status=status
    )

    try:
        db.session.add(resource)
        db.session.commit()
    except Exception:
        db.session.rollback()
        delete_file(saved.stored_name)
        current_app.logger.exception("Error al registrar el recurso en la base de datos")
        return None, ["Ocurrió un error interno al registrar el recurso."]

    log_action("resource_upload", user.id, f"id={resource.id} archivo={saved.original_name}")

    return resource, []


def update_resource(user, resource, form, files):
    """
    Edita un recurso propio (y opcionalmente reemplaza el archivo).
    Devuelve (recurso, errores, vuelve_a_revision).

    Si un colaborador edita algo que ya estaba aprobado o rechazado, el recurso
    vuelve a "pendiente": un administrador debe revisar la nueva version.
    """

    data, errors = _validate_fields(form)

    if errors:
        return None, errors, False

    new_file = files.get("file")
    saved = None

    if new_file is not None and new_file.filename:
        try:
            saved = _save_with_gate(new_file)
        except ServerBusy:
            return None, [BUSY_MESSAGE], False
        except UploadError as error:
            return None, [str(error)], False

    old_filename = resource.filename

    resource.title = data["title"]
    resource.description = data["description"]
    resource.category = data["category"]
    resource.tags = data["tags"]
    resource.updated_at = utcnow()

    if saved is not None:
        resource.filename = saved.stored_name
        resource.original_name = saved.original_name
        resource.file_size = saved.size
        resource.sha256 = saved.sha256

    requeued = False

    if not user.is_admin and resource.status in (STATUS_APPROVED, STATUS_REJECTED):
        resource.status = STATUS_PENDING
        requeued = True

    try:
        db.session.commit()
    except Exception:
        db.session.rollback()

        if saved is not None:
            delete_file(saved.stored_name)

        current_app.logger.exception("Error al actualizar el recurso")
        return None, ["Ocurrió un error interno al guardar los cambios."], False

    # El archivo anterior se borra solo cuando el cambio ya quedo guardado.
    if saved is not None:
        delete_file(old_filename)

    log_action("resource_update", user.id, f"id={resource.id} archivo_nuevo={'si' if saved else 'no'}")

    return resource, [], requeued


def remove_resource(resource):
    """Elimina el registro y el archivo del disco."""

    stored_name = resource.filename

    db.session.delete(resource)
    db.session.commit()

    delete_file(stored_name)