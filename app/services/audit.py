# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/services/audit.py
# REGISTRO DE AUDITORIA EN UN HILO APARTE
#
# Hilos (concepto de Sistemas Operativos):
#   Patron PRODUCTOR / CONSUMIDOR con una cola (queue.Queue):
#     - Las peticiones web (productores) solo ENCOLAN el evento
#       y siguen atendiendo al cliente sin esperar a la base de datos.
#     - Un hilo trabajador (consumidor) los guarda en la base.
#
# Con gunicorn cada proceso trabajador tiene su propio hilo y su
# propia cola. El hilo se inicia de forma perezosa (la primera vez
# que se usa) porque un hilo NO sobrevive a un fork de proceso.
# ==========================================================

import os
import queue
import threading
import time

from flask import current_app, request
from flask_login import current_user

from app.extensions import db
from app.models.audit_log import AuditLog


class AuditWorker:

    def __init__(self, app, maxsize=1000):
        self.app = app
        self.maxsize = maxsize
        self.queue = queue.Queue(maxsize=maxsize)
        self.thread = None
        self.pid = None
        self.processed = 0
        self.dropped = 0
        self._lock = threading.Lock()

    # ---- ciclo de vida del hilo ----

    def ensure_started(self):
        if self.thread is not None and self.thread.is_alive() and self.pid == os.getpid():
            return

        with self._lock:
            if self.thread is not None and self.thread.is_alive() and self.pid == os.getpid():
                return

            if self.pid is not None and self.pid != os.getpid():
                # Somos un proceso hijo (fork): la cola heredada no sirve.
                self.queue = queue.Queue(maxsize=self.maxsize)

            self.pid = os.getpid()
            self.thread = threading.Thread(
                target=self._run, name="audit-worker", daemon=True
            )
            self.thread.start()

    def _run(self):
        while True:
            entry = self.queue.get()

            try:
                if entry is None:
                    return

                with self.app.app_context():
                    write_entry(entry)

                self.processed += 1

            except Exception:
                self.app.logger.exception("El hilo de auditoria no pudo guardar un evento")

            finally:
                self.queue.task_done()

    # ---- uso ----

    def submit(self, entry):
        self.ensure_started()

        try:
            self.queue.put_nowait(entry)
        except queue.Full:
            # Cola llena: se escribe en el acto antes que perder el evento.
            self.dropped += 1
            write_entry(entry)

    def flush(self, timeout=5.0):
        """Espera a que la cola se vacie (se usa al apagar y en las pruebas)."""

        deadline = time.time() + timeout

        while self.queue.unfinished_tasks and time.time() < deadline:
            time.sleep(0.01)

        return self.queue.unfinished_tasks == 0

    def shutdown(self):
        if self.thread is not None and self.thread.is_alive() and self.pid == os.getpid():
            self.flush(3.0)
            self.queue.put(None)
            self.thread.join(timeout=2.0)

    def status(self):
        alive = bool(self.thread is not None and self.thread.is_alive() and self.pid == os.getpid())

        return {
            "alive": alive,
            "thread_name": self.thread.name if self.thread is not None else "-",
            "pid": self.pid or os.getpid(),
            "pending": self.queue.qsize(),
            "processed": self.processed,
            "dropped": self.dropped,
            "capacity": self.maxsize
        }


def write_entry(entry):
    """Guarda un evento en la base de datos (un fallo nunca rompe nada)."""

    try:
        db.session.add(AuditLog(
            action=entry["action"],
            user_id=entry["user_id"],
            ip_address=entry["ip"],
            detail=entry["detail"]
        ))
        db.session.commit()

    except Exception:
        db.session.rollback()
        current_app.logger.exception(
            "No se pudo registrar el evento de auditoria '%s'", entry.get("action")
        )


def log_action(action, user_id=None, detail=None):
    """Registra un evento. Un fallo aqui nunca debe romper la peticion."""

    try:
        if user_id is None and current_user and current_user.is_authenticated:
            user_id = current_user.id

        entry = {
            "action": action,
            "user_id": user_id,
            "ip": (request.remote_addr or "")[:64],
            "detail": (detail or "")[:500] or None
        }

    except Exception:
        current_app.logger.exception("No se pudo preparar el evento de auditoria '%s'", action)
        return

    worker = current_app.extensions.get("audit_worker")

    if worker is not None and current_app.config.get("AUDIT_ASYNC"):
        worker.submit(entry)
    else:
        write_entry(entry)