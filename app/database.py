# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/database.py
# INICIALIZACION DE LA BASE DE DATOS CON SQLAlchemy
#
# - Crea las tablas que falten.
# - Actualiza (sin perder datos) la base SQLite que ya tenias:
#   agrega las columnas nuevas de "recursos" y "audit_logs".
# - Crea el administrador inicial si defines ADMIN_USERNAME y
#   ADMIN_PASSWORD en el archivo .env.
# ==========================================================

import re
import sqlite3

from sqlalchemy import event
from sqlalchemy.engine import Engine

from app.extensions import db


# Columnas agregadas despues de la primera version del proyecto.
# Los recursos que ya existian quedan como "aprobado" para no desaparecer.
LEGACY_COLUMNS = {
    "usuarios": [
        ("name", "VARCHAR(80)"),
        ("email", "VARCHAR(120)"),
        ("active", "INTEGER NOT NULL DEFAULT 1")
    ],
    "recursos": [
        ("original_name", "VARCHAR(255)"),
        ("file_size", "INTEGER NOT NULL DEFAULT 0"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT 'aprobado'"),
        ("downloads", "INTEGER NOT NULL DEFAULT 0"),
        ("reviewed_at", "DATETIME"),
        ("tags", "VARCHAR(200)"),
        ("sha256", "VARCHAR(64)"),
        ("updated_at", "DATETIME")
    ],
    "audit_logs": [
        ("detail", "TEXT")
    ]
}


@event.listens_for(Engine, "connect")
def _sqlite_pragmas(dbapi_connection, connection_record):
    """Activa las llaves foraneas en SQLite (vienen desactivadas por defecto)."""
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def ensure_schema():
    """Agrega columnas faltantes en bases SQLite creadas por versiones anteriores."""

    if db.engine.dialect.name != "sqlite":
        return

    for table, columns in LEGACY_COLUMNS.items():

        rows = db.session.execute(db.text(f"PRAGMA table_info({table})")).fetchall()
        existing = {row[1] for row in rows}

        for name, ddl in columns:
            if name not in existing:
                db.session.execute(
                    db.text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
                )

    # SQLite no permite agregar una columna UNIQUE con ALTER TABLE:
    # el mismo efecto se logra con un indice unico (varios NULL estan permitidos).
    db.session.execute(
        db.text("CREATE UNIQUE INDEX IF NOT EXISTS ix_usuarios_email ON usuarios (email)")
    )

    db.session.commit()


def seed_admin(app):
    """Crea el administrador inicial a partir del archivo .env (solo si no existe)."""

    from app.models import ROLE_ADMIN, User

    username = (app.config.get("ADMIN_USERNAME") or "").strip().lower()
    password = app.config.get("ADMIN_PASSWORD") or ""

    if not username or not password:
        return

    if not re.fullmatch(r"[a-z0-9_.-]{3,30}", username):
        app.logger.warning("ADMIN_USERNAME no es valido; no se creo el administrador.")
        return

    if len(password) < 8:
        app.logger.warning("ADMIN_PASSWORD debe tener al menos 8 caracteres; no se creo el administrador.")
        return

    if User.query.filter_by(username=username).first():
        return

    admin = User(username=username, role=ROLE_ADMIN, name="Administrador", active=1)
    admin.set_password(password)

    db.session.add(admin)
    db.session.commit()

    app.logger.info("Administrador inicial '%s' creado.", username)


def init_app(app):
    """Crea tablas, actualiza el esquema y siembra el administrador."""

    # Importar los modelos los registra en SQLAlchemy.
    # (Se importa con alias para no pisar el parametro "app".)
    import app.models as _models  # noqa: F401

    with app.app_context():
        db.create_all()
        ensure_schema()
        seed_admin(app)

        # Cierra las conexiones usadas al arrancar. Con gunicorn (preload_app)
        # el proceso principal se "clona" en varios procesos de trabajo, y una
        # conexion SQLite abierta NO debe compartirse entre procesos: cada uno
        # abre las suyas la primera vez que las necesita.
        db.engine.dispose()