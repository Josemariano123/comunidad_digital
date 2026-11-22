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


def duracion(seconds):
    """Segundos -> '2 h 05 min' / '14 min 03 s' / '45 s'."""
    seconds = int(seconds or 0)
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)

    if hours:
        return f"{hours} h {minutes:02d} min"
    if minutes:
        return f"{minutes} min {secs:02d} s"
    return f"{secs} s"


def fecha_ts(timestamp):
    """Marca de tiempo del sistema -> '13/11/2026 18:42'."""
    from datetime import datetime
    return datetime.fromtimestamp(timestamp).strftime("%d/%m/%Y %H:%M")


def register_filters(app):
    app.jinja_env.filters["fecha"] = fecha
    app.jinja_env.filters["tamano"] = tamano
    app.jinja_env.filters["duracion"] = duracion
    app.jinja_env.filters["fecha_ts"] = fecha_ts