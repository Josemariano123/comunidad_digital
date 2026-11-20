# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/services/file_manager.py
# GESTION SEGURA DE ARCHIVOS SUBIDOS
#
# Defensas:
#   - Lista blanca de extensiones.
#   - Verifica que el CONTENIDO coincida con la extension
#     (firma del archivo), no solo el nombre.
#   - Nombre aleatorio en el disco: evita sobrescrituras y
#     ataques de ruta (path traversal).
#   - Los archivos viven fuera de /static: solo se descargan
#     por una ruta que exige sesion.
# ==========================================================

import os
import uuid
from collections import namedtuple

from flask import current_app
from werkzeug.utils import secure_filename

SavedFile = namedtuple("SavedFile", "stored_name original_name size extension")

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
    "doc": OLE_SIGNATURE,
    "xls": OLE_SIGNATURE,
    "ppt": OLE_SIGNATURE
}

TEXT_EXTENSIONS = {"txt", "md", "csv", "py"}


class UploadError(Exception):
    """Error de validacion con un mensaje apto para mostrar al usuario."""


def get_extension(filename):
    if not filename or "." not in filename:
        return ""
    return filename.rsplit(".", 1)[1].lower()


def allowed_file(filename):
    return get_extension(filename) in current_app.config["ALLOWED_EXTENSIONS"]


def _content_matches(extension, head):
    """Comprueba que los primeros bytes correspondan al tipo declarado."""

    if extension in SIGNATURES:
        return head.startswith(SIGNATURES[extension])

    if extension in TEXT_EXTENSIONS:
        # Un archivo de texto no contiene bytes nulos y se lee como UTF-8 o Latin-1.
        return b"\x00" not in head

    return False


def human_size(num_bytes):
    size = float(num_bytes or 0)

    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{int(size)} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024

    return f"{size:.1f} GB"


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
    stored_name = f"{uuid.uuid4().hex}.{extension}"

    folder = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(folder, exist_ok=True)

    path = os.path.join(folder, stored_name)

    try:
        file_storage.save(path)
        size = os.path.getsize(path)
    except OSError as error:
        current_app.logger.exception("Error al guardar archivo: %s", error)
        raise UploadError("No se pudo guardar el archivo en el servidor.")

    try:
        os.chmod(path, 0o640)
    except OSError:
        pass  # En Windows no aplica.

    return SavedFile(stored_name, original_name, size, extension)


def stored_path(stored_name):
    """Ruta absoluta de un archivo guardado (solo usa el nombre base)."""
    folder = current_app.config["UPLOAD_FOLDER"]
    return os.path.join(folder, os.path.basename(stored_name or ""))


def file_exists(stored_name):
    return os.path.isfile(stored_path(stored_name))


def delete_file(stored_name):
    """Borra un archivo guardado; no falla si ya no existe."""
    try:
        os.remove(stored_path(stored_name))
    except FileNotFoundError:
        pass
    except OSError as error:
        current_app.logger.warning("No se pudo borrar %s: %s", stored_name, error)