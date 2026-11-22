# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/services/file_manager.py
# GESTION SEGURA DE ARCHIVOS SUBIDOS
#
# Sistema de archivos (concepto de Sistemas Operativos):
#   - Jerarquia de directorios:  <tipo>/<anio>/<mes>/<nombre>.ext
#       pdfs/2026/11/ab12...pdf     code/2026/11/cd34...py
#   - Permisos: directorios 750 y archivos 640 (en Linux/macOS).
#
# Memoria:
#   - El archivo se copia por BLOQUES de 64 KB: nunca se carga
#     completo en la RAM, sin importar su tamano.
#   - Se calcula el SHA-256 mientras se copia (integridad).
#
# Defensas:
#   - Lista blanca de extensiones.
#   - Verifica que el CONTENIDO coincida con la extension.
#   - Nombre aleatorio en el disco (evita choques y path traversal).
#   - Los archivos viven fuera de /static: solo se descargan por una
#     ruta que exige sesion.
# ==========================================================

import hashlib
import os
import uuid
from collections import namedtuple

from flask import current_app
from werkzeug.utils import secure_filename

from app.models.base import utcnow

SavedFile = namedtuple("SavedFile", "stored_name original_name size extension sha256")

ZIP_SIGNATURES = (b"PK\x03\x04", b"PK\x05\x06")
OLE_SIGNATURE = (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",)

# Firmas de los primeros bytes de cada tipo de archivo.
SIGNATURES = {
    "pdf": (b"%PDF",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "zip": ZIP_SIGNATURES,
    "docx": ZIP_SIGNATURES,
    "xlsx": ZIP_SIGNATURES,
    "pptx": ZIP_SIGNATURES,
    "odt": ZIP_SIGNATURES,
    "ods": ZIP_SIGNATURES,
    "odp": ZIP_SIGNATURES,
    "doc": OLE_SIGNATURE,
    "xls": OLE_SIGNATURE,
    "ppt": OLE_SIGNATURE
}

TEXT_EXTENSIONS = {
    "txt", "md", "csv",
    "py", "c", "cpp", "h", "java", "js", "ts", "cs", "go", "rs",
    "sql", "json", "yml", "yaml", "sh"
}

# Carpeta (primer nivel de la jerarquia) segun el tipo de archivo.
FOLDER_BY_EXTENSION = {
    "pdf": "pdfs",
    "doc": "docs", "docx": "docs", "odt": "docs", "txt": "docs", "md": "docs",
    "ppt": "presentaciones", "pptx": "presentaciones", "odp": "presentaciones",
    "xls": "hojas", "xlsx": "hojas", "ods": "hojas", "csv": "hojas",
    "zip": "archives",
    "png": "images", "jpg": "images", "jpeg": "images",
}
CODE_FOLDER = "code"


class UploadError(Exception):
    """Error de validacion con un mensaje apto para mostrar al usuario."""


def get_extension(filename):
    if not filename or "." not in filename:
        return ""
    return filename.rsplit(".", 1)[1].lower()


def allowed_file(filename):
    return get_extension(filename) in current_app.config["ALLOWED_EXTENSIONS"]


def folder_for(extension):
    return FOLDER_BY_EXTENSION.get(extension, CODE_FOLDER)


def _content_matches(extension, head):
    """Comprueba que los primeros bytes correspondan al tipo declarado."""

    if extension in SIGNATURES:
        return head.startswith(SIGNATURES[extension])

    if extension in TEXT_EXTENSIONS:
        # Un archivo de texto no contiene bytes nulos.
        return b"\x00" not in head

    return False


def human_size(num_bytes):
    size = float(num_bytes or 0)

    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{int(size)} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024

    return f"{size:.1f} GB"


# ----------------------------------------------------------
# Rutas seguras dentro de la carpeta de subidas
# ----------------------------------------------------------

def _clean_parts(stored_name):
    """Divide 'pdfs/2026/11/a.pdf' en partes y rechaza rutas peligrosas."""

    name = (stored_name or "").replace("\\", "/")

    if not name or name.startswith("/"):
        return None

    parts = [part for part in name.split("/") if part]

    for part in parts:
        if part in (".", "..") or ":" in part:
            return None

    return parts or None


def stored_path(stored_name):
    """Ruta absoluta de un archivo guardado, o None si el nombre no es seguro."""

    parts = _clean_parts(stored_name)

    if parts is None:
        return None

    folder = os.path.realpath(current_app.config["UPLOAD_FOLDER"])
    path = os.path.realpath(os.path.join(folder, *parts))

    # Defensa extra: el resultado debe seguir dentro de la carpeta de subidas.
    if os.path.commonpath([folder, path]) != folder:
        return None

    return path


def file_exists(stored_name):
    path = stored_path(stored_name)
    return bool(path) and os.path.isfile(path)


def _ensure_dir(path):
    """Crea un directorio (y sus padres) con permisos 750 cuando el SO los soporta."""

    if os.path.isdir(path):
        return

    parent = os.path.dirname(path)

    if parent and not os.path.isdir(parent):
        _ensure_dir(parent)

    try:
        os.mkdir(path, 0o750)
    except FileExistsError:
        pass


def delete_file(stored_name):
    """Borra un archivo guardado; no falla si ya no existe."""

    path = stored_path(stored_name)

    if not path:
        return

    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except OSError as error:
        current_app.logger.warning("No se pudo borrar %s: %s", stored_name, error)


# ----------------------------------------------------------
# Guardado
# ----------------------------------------------------------

def save_upload(file_storage):
    """Valida y guarda un archivo. Devuelve SavedFile o lanza UploadError."""

    if not file_storage or not file_storage.filename:
        raise UploadError("Selecciona un archivo para subir.")

    extension = get_extension(file_storage.filename)

    if extension not in current_app.config["ALLOWED_EXTENSIONS"]:
        permitted = ", ".join(sorted(current_app.config["ALLOWED_EXTENSIONS"]))
        raise UploadError(f"Tipo de archivo no permitido. Formatos aceptados: {permitted}.")

    head = file_storage.stream.read(8192)
    file_storage.stream.seek(0)

    if not head:
        raise UploadError("El archivo está vacío.")

    if not _content_matches(extension, head):
        raise UploadError("El contenido del archivo no coincide con su extensión.")

    original_name = secure_filename(file_storage.filename) or f"archivo.{extension}"

    # Jerarquia: tipo / anio / mes / nombre-aleatorio.ext
    now = utcnow()
    relative = "/".join([
        folder_for(extension), f"{now.year:04d}", f"{now.month:02d}",
        f"{uuid.uuid4().hex}.{extension}"
    ])

    path = stored_path(relative)
    _ensure_dir(os.path.dirname(path))

    chunk_size = current_app.config["CHUNK_SIZE"]
    max_bytes = current_app.config["MAX_CONTENT_LENGTH"]

    hasher = hashlib.sha256()
    size = 0

    try:
        with open(path, "wb") as out:
            while True:
                chunk = file_storage.stream.read(chunk_size)

                if not chunk:
                    break

                size += len(chunk)

                if size > max_bytes:
                    raise UploadError(
                        f"El archivo supera el límite de {current_app.config['MAX_UPLOAD_MB']} MB."
                    )

                hasher.update(chunk)
                out.write(chunk)

    except UploadError:
        delete_file(relative)
        raise

    except OSError as error:
        delete_file(relative)
        current_app.logger.exception("Error al guardar archivo: %s", error)
        raise UploadError("No se pudo guardar el archivo en el servidor.")

    try:
        os.chmod(path, 0o640)
    except OSError:
        pass  # En Windows no aplica.

    return SavedFile(relative, original_name, size, extension, hasher.hexdigest())