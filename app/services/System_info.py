# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/services/system_info.py
# INFORMACION DEL SISTEMA OPERATIVO PARA EL PANEL DE ADMINISTRACION
#
#   - Procesos e hilos de la aplicacion
#   - Memoria del proceso y recolector de basura
#   - Jerarquia de archivos subidos
#   - Respaldos de la base de datos
# ==========================================================

import gc
import os
import platform
import re
import sqlite3
import sys
import threading
import time

from app.models.base import utcnow

START_TIME = time.time()

BACKUP_NAME = re.compile(r"comunidad-\d{8}-\d{6}\.db")


class BackupError(Exception):
    pass


# ----------------------------------------------------------
# Procesos, hilos y memoria
# ----------------------------------------------------------

def _linux_rss():
    with open("/proc/self/status", encoding="utf-8") as status:
        for line in status:
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) * 1024
    return None


def _windows_rss():
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    kernel32 = ctypes.windll.kernel32
    psapi = ctypes.windll.psapi

    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD
    ]

    counters = Counters()
    counters.cb = ctypes.sizeof(counters)

    if psapi.GetProcessMemoryInfo(
        kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb
    ):
        return int(counters.WorkingSetSize)

    return None


def memory_rss_bytes():
    """Memoria RAM del proceso (Linux, Windows). None si no se puede medir."""

    try:
        if sys.platform.startswith("linux"):
            return _linux_rss()

        if sys.platform == "win32":
            return _windows_rss()

    except Exception:
        return None

    return None


def process_info(environ=None):
    environ = environ or {}

    return {
        "pid": os.getpid(),
        "ppid": os.getppid(),
        "threads": sorted(thread.name for thread in threading.enumerate()),
        "thread_count": threading.active_count(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "cpu_count": os.cpu_count(),
        "server": environ.get("SERVER_SOFTWARE", "servidor de desarrollo de Flask"),
        "uptime_seconds": int(time.time() - START_TIME),
        "memory_rss": memory_rss_bytes()
    }


def gc_info():
    counts = gc.get_count()
    stats = gc.get_stats()

    return {
        "enabled": gc.isenabled(),
        "counts": list(counts),
        "collections": [item.get("collections", 0) for item in stats],
        "collected": sum(item.get("collected", 0) for item in stats)
    }


# ----------------------------------------------------------
# Sistema de archivos
# ----------------------------------------------------------

def storage_tree(upload_folder):
    """Resume la jerarquia de carpetas: [{folder, files, bytes}] y el total."""

    rows = []
    total_files = 0
    total_bytes = 0

    if os.path.isdir(upload_folder):
        for entry in sorted(os.listdir(upload_folder)):

            top = os.path.join(upload_folder, entry)

            if not os.path.isdir(top):
                continue

            files = 0
            size = 0

            for root, _dirs, names in os.walk(top):
                for name in names:
                    files += 1
                    try:
                        size += os.path.getsize(os.path.join(root, name))
                    except OSError:
                        pass

            rows.append({"folder": entry, "files": files, "bytes": size})
            total_files += files
            total_bytes += size

        # Archivos sueltos en la raiz (versiones anteriores del proyecto).
        loose = [n for n in os.listdir(upload_folder)
                 if os.path.isfile(os.path.join(upload_folder, n)) and not n.startswith(".")]

        if loose:
            size = sum(os.path.getsize(os.path.join(upload_folder, n)) for n in loose)
            rows.append({"folder": "(raíz)", "files": len(loose), "bytes": size})
            total_files += len(loose)
            total_bytes += size

    return {"rows": rows, "files": total_files, "bytes": total_bytes}


# ----------------------------------------------------------
# Base de datos y respaldos
# ----------------------------------------------------------

def is_sqlite(app):
    return app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite")


def database_info(app):
    path = app.config["DB_PATH"]

    return {
        "engine": "SQLite" if is_sqlite(app) else "Otra base de datos",
        "path": path if is_sqlite(app) else "(externa)",
        "bytes": os.path.getsize(path) if is_sqlite(app) and os.path.isfile(path) else 0
    }


def list_backups(app):
    folder = app.config["BACKUP_FOLDER"]
    items = []

    if os.path.isdir(folder):
        for name in os.listdir(folder):
            if BACKUP_NAME.fullmatch(name):
                path = os.path.join(folder, name)
                items.append({
                    "name": name,
                    "bytes": os.path.getsize(path),
                    "modified": os.path.getmtime(path)
                })

    items.sort(key=lambda item: item["name"], reverse=True)

    return items


def backup_database(app):
    """Copia la base SQLite en caliente (API de respaldo de SQLite). Devuelve el nombre."""

    if not is_sqlite(app):
        raise BackupError("El respaldo automático solo está disponible para SQLite.")

    source_path = app.config["DB_PATH"]

    if not os.path.isfile(source_path):
        raise BackupError("No se encontró el archivo de la base de datos.")

    folder = app.config["BACKUP_FOLDER"]
    os.makedirs(folder, exist_ok=True)

    name = "comunidad-" + utcnow().strftime("%Y%m%d-%H%M%S") + ".db"
    target_path = os.path.join(folder, name)

    source = sqlite3.connect(source_path)
    target = sqlite3.connect(target_path)

    try:
        with target:
            source.backup(target)
    finally:
        target.close()
        source.close()

    try:
        os.chmod(target_path, 0o640)
    except OSError:
        pass

    # Conserva solo los N respaldos mas recientes.
    keep = app.config["BACKUPS_TO_KEEP"]

    for old in list_backups(app)[keep:]:
        try:
            os.remove(os.path.join(folder, old["name"]))
        except OSError:
            pass

    return name


def backup_path(app, name):
    """Ruta de un respaldo existente o None (valida el nombre contra traversal)."""

    if not BACKUP_NAME.fullmatch(name or ""):
        return None

    path = os.path.join(app.config["BACKUP_FOLDER"], name)

    return path if os.path.isfile(path) else None