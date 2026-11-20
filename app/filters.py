# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/filters.py
# FILTROS DE PLANTILLA (fechas y tamanos legibles)
# ==========================================================

from app.services.file_manager import human_size


def fecha(value, with_time=False):
    if not value:
        return "—"
    return value.strftime("%d/%m/%Y %H:%M" if with_time else "%d/%m/%Y")


def tamano(value):
    return human_size(value)


def register_filters(app):
    app.jinja_env.filters["fecha"] = fecha
    app.jinja_env.filters["tamano"] = tamano