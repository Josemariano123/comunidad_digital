# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/services/audit.py
# REGISTRO DE AUDITORIA (quien hizo que y desde donde)
# ==========================================================

from flask import current_app, request
from flask_login import current_user

from app.extensions import db
from app.models.audit_log import AuditLog


def log_action(action, user_id=None, detail=None):
    """Guarda un evento. Un fallo aqui nunca debe romper la peticion."""

    try:
        if user_id is None and current_user and current_user.is_authenticated:
            user_id = current_user.id

        entry = AuditLog(
            action=action,
            user_id=user_id,
            ip_address=(request.remote_addr or "")[:64],
            detail=(detail or "")[:500] or None
        )

        db.session.add(entry)
        db.session.commit()

    except Exception:
        db.session.rollback()
        current_app.logger.exception("No se pudo registrar el evento de auditoria '%s'", action)