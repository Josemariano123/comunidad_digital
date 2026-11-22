# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/models/__init__.py
# Importar los modelos aqui garantiza que SQLAlchemy los conozca.
# ==========================================================

from app.models.audit_log import AuditLog
from app.models.resource import (
    STATUS_APPROVED,
    STATUS_LABELS,
    STATUS_PENDING,
    STATUS_REJECTED,
    Resource
)
from app.models.user import (
    ROLE_ADMIN,
    ROLE_COLLABORATOR,
    ROLE_LABELS,
    ROLE_VISITOR,
    ROLES,
    User
)

__all__ = [
    "AuditLog", "Resource", "User",
    "ROLE_ADMIN", "ROLE_COLLABORATOR", "ROLE_VISITOR", "ROLES", "ROLE_LABELS",
    "STATUS_APPROVED", "STATUS_LABELS", "STATUS_PENDING", "STATUS_REJECTED"
]