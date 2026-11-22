# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: config.py
# CONFIGURACION POR ENTORNO (lee las variables del archivo .env)
# ==========================================================

import os
from datetime import timedelta

from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Carga el archivo .env (si existe) antes de leer las variables.
load_dotenv(os.path.join(BASE_DIR, ".env"))

DEV_SECRET_KEY = "clave-solo-para-desarrollo-no-usar-en-produccion"


def _env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "si", "on")


def _env_int(name, default):
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


# ----------------------------------------------------------
# Rutas de datos
# Si defines DATA_DIR, la base de datos y los archivos subidos
# viven alli (util para discos persistentes en el hosting).
# ----------------------------------------------------------

_data_dir = os.environ.get("DATA_DIR")

if _data_dir:
    DB_PATH = os.path.join(_data_dir, "comunidad.db")
    UPLOAD_FOLDER = os.path.join(_data_dir, "uploads")
else:
    DB_PATH = os.path.join(BASE_DIR, "storage", "database", "comunidad.db")
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "storage", "uploads")

UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER") or UPLOAD_FOLDER

# Carpeta de respaldos de la base de datos (solo la ve el administrador).
BACKUP_FOLDER = os.environ.get("BACKUP_FOLDER") or (
    os.path.join(_data_dir, "backups") if _data_dir
    else os.path.join(BASE_DIR, "storage", "backups")
)


def _database_uri():
    url = os.environ.get("DATABASE_URL")

    if url:
        # Algunos proveedores entregan "postgres://", SQLAlchemy pide "postgresql://".
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://"):]
        return url

    return "sqlite:///" + DB_PATH.replace("\\", "/")


def _engine_options(uri):
    options = {"pool_pre_ping": True}

    # Espera hasta 15 s si SQLite esta ocupada en vez de fallar al instante.
    if uri.startswith("sqlite"):
        options["connect_args"] = {"timeout": 15}

    return options


class Config:

    # ---- Seguridad ----
    SECRET_KEY = os.environ.get("SECRET_KEY") or DEV_SECRET_KEY

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = False
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = False
    REMEMBER_COOKIE_DURATION = timedelta(days=14)
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

    WTF_CSRF_TIME_LIMIT = 60 * 60 * 8   # un formulario vale 8 horas

    # Bloqueo temporal tras demasiados intentos fallidos de login
    LOGIN_MAX_ATTEMPTS = 5
    LOGIN_WINDOW_SECONDS = 15 * 60

    # ---- Base de datos ----
    BASE_DIR = BASE_DIR
    DB_PATH = DB_PATH
    SQLALCHEMY_DATABASE_URI = _database_uri()
    SQLALCHEMY_ENGINE_OPTIONS = _engine_options(SQLALCHEMY_DATABASE_URI)
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # ---- Archivos ----
    UPLOAD_FOLDER = UPLOAD_FOLDER
    MAX_UPLOAD_MB = _env_int("MAX_UPLOAD_MB", 16)
    MAX_CONTENT_LENGTH = MAX_UPLOAD_MB * 1024 * 1024

    ALLOWED_EXTENSIONS = {
        # Documentos y presentaciones
        "pdf", "doc", "docx", "odt", "ppt", "pptx", "odp",
        "xls", "xlsx", "ods", "csv", "txt", "md",
        # Comprimidos e imagenes
        "zip", "png", "jpg", "jpeg",
        # Codigo fuente (se descargan siempre como adjunto, nunca se ejecutan)
        "py", "c", "cpp", "h", "java", "js", "ts", "cs", "go", "rs",
        "sql", "json", "yml", "yaml", "sh"
    }

    # Los archivos se guardan por bloques de este tamano (control de memoria).
    CHUNK_SIZE = 64 * 1024

    # Semaforo: maximo de subidas procesandose al mismo tiempo en un proceso.
    UPLOAD_CONCURRENCY = _env_int("UPLOAD_CONCURRENCY", 3)
    UPLOAD_WAIT_SECONDS = 5

    # Auditoria en un hilo aparte (productor / consumidor con una cola).
    AUDIT_ASYNC = True
    AUDIT_QUEUE_SIZE = 1000

    # Respaldos de la base de datos
    BACKUP_FOLDER = BACKUP_FOLDER
    BACKUPS_TO_KEEP = 10

    # ---- Biblioteca ----
    CATEGORIES = [
        "Apuntes", "Libros", "Guías", "Código",
        "Proyectos", "Tesis", "Presentaciones", "Otros"
    ]
    PER_PAGE = 12
    MAX_TAGS = 5

    # ---- Cuenta de administrador inicial ----
    ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME")
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")

    # ---- Proxy inverso (Render, Railway, Nginx...) ----
    TRUST_PROXY = _env_bool("TRUST_PROXY", False)

    @staticmethod
    def init_app(app):
        pass


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    DEBUG = False
    LOGIN_MAX_ATTEMPTS = 3
    AUDIT_ASYNC = False       # en pruebas la auditoria se escribe al instante


class ProductionConfig(Config):
    DEBUG = False

    SESSION_COOKIE_SECURE = _env_bool("SECURE_COOKIES", True)
    REMEMBER_COOKIE_SECURE = _env_bool("SECURE_COOKIES", True)
    TRUST_PROXY = _env_bool("TRUST_PROXY", True)

    @staticmethod
    def init_app(app):
        # En produccion NO se permite arrancar con la clave de desarrollo.
        key = app.config.get("SECRET_KEY")

        if not key or key == DEV_SECRET_KEY or len(key) < 24:
            raise RuntimeError(
                "SECRET_KEY no configurada o demasiado corta. "
                "Define una variable de entorno SECRET_KEY de al menos 24 caracteres."
            )


config = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig
}