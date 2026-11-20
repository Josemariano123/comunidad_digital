# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/models/base.py
# UTILIDADES COMUNES DE LOS MODELOS
# ==========================================================

from datetime import datetime, timezone


def utcnow():
    """Fecha y hora UTC sin zona horaria (formato que guarda SQLite)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def escape_like(text):
    """Escapa % y _ para que el usuario no los use como comodines en la busqueda."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")