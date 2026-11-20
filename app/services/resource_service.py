# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/services/resource_service.py
# LOGICA DE NEGOCIO PARA CREAR Y ELIMINAR RECURSOS
# ==========================================================

from flask import current_app

from app.extensions import db
from app.models.resource import STATUS_APPROVED, STATUS_PENDING, Resource
from app.services.audit import log_action
from app.services.file_manager import UploadError, delete_file, save_upload


def create_resource(user, form, files):
    """
    Valida el formulario, guarda el archivo y registra el recurso.
    Devuelve (recurso, errores). Si hay errores, recurso es None.
    """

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

    if errors:
        return None, errors

    try:
        saved = save_upload(files.get("file"))
    except UploadError as error:
        return None, [str(error)]

    # Los administradores publican directo; el resto espera aprobacion.
    status = STATUS_APPROVED if user.is_admin else STATUS_PENDING

    resource = Resource(
        title=title,
        description=description or None,
        filename=saved.stored_name,
        original_name=saved.original_name,
        file_size=saved.size,
        category=category,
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


def remove_resource(resource):
    """Elimina el registro y el archivo del disco."""

    stored_name = resource.filename

    db.session.delete(resource)
    db.session.commit()

    delete_file(stored_name)