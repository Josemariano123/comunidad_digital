# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/services/sync.py
# SINCRONIZACION (concepto de Sistemas Operativos)
#
#   - MUTEX (threading.RLock): exclusion mutua en secciones criticas,
#     por ejemplo al actualizar el contador de descargas.
#   - SEMAFORO (BoundedSemaphore): limita cuantas subidas se procesan
#     a la vez para no agotar memoria, CPU ni disco.
#   - Demostraciones: condicion de carrera CON y SIN mutex, y limite
#     del semaforo. Se ejecutan desde el panel de administracion.
# ==========================================================

import contextlib
import threading
import time

# Mutex compartido por todos los hilos de ESTE proceso.
# (Entre procesos distintos, la proteccion la da la propia base de datos.)
db_write_lock = threading.RLock()


@contextlib.contextmanager
def write_guard():
    """Seccion critica: un solo hilo a la vez puede ejecutar el bloque."""
    with db_write_lock:
        yield


class ServerBusy(Exception):
    """No hubo un cupo libre del semaforo a tiempo."""


class UploadGate:
    """Semaforo que limita las subidas simultaneas dentro de un proceso."""

    def __init__(self, limit):
        self.limit = max(int(limit), 1)
        self._semaphore = threading.BoundedSemaphore(self.limit)
        self._counter_lock = threading.Lock()
        self._active = 0
        self._peak = 0
        self.rejected = 0

    @contextlib.contextmanager
    def slot(self, timeout=5):
        if not self._semaphore.acquire(timeout=timeout):
            with self._counter_lock:
                self.rejected += 1
            raise ServerBusy()

        with self._counter_lock:
            self._active += 1
            self._peak = max(self._peak, self._active)

        try:
            yield
        finally:
            with self._counter_lock:
                self._active -= 1
            self._semaphore.release()

    @property
    def active(self):
        with self._counter_lock:
            return self._active

    @property
    def peak(self):
        with self._counter_lock:
            return self._peak


# ----------------------------------------------------------
# Demostraciones
# ----------------------------------------------------------

def counter_race(threads=6, increments=1500, use_lock=False):
    """
    Varios hilos suman 1 a un contador compartido.
    Sin mutex se pierden actualizaciones (condicion de carrera).
    """

    state = {"value": 0}
    lock = threading.Lock()

    def worker():
        for _ in range(increments):
            if use_lock:
                with lock:
                    current = state["value"]
                    time.sleep(0)            # cede el CPU: el cambio de hilo ocurre aqui
                    state["value"] = current + 1
            else:
                current = state["value"]
                time.sleep(0)
                state["value"] = current + 1

    started = time.perf_counter()

    pool = [threading.Thread(target=worker, name=f"demo-{i}") for i in range(threads)]

    for thread in pool:
        thread.start()

    for thread in pool:
        thread.join()

    expected = threads * increments

    return {
        "mutex": use_lock,
        "threads": threads,
        "expected": expected,
        "obtained": state["value"],
        "lost": expected - state["value"],
        "seconds": round(time.perf_counter() - started, 3)
    }


def semaphore_demo(workers=10, slots=3, work_seconds=0.03):
    """Lanza muchos hilos y mide cuantos entran a la vez al semaforo."""

    gate = UploadGate(slots)
    finished = {"count": 0}
    lock = threading.Lock()

    def worker():
        try:
            with gate.slot(timeout=10):
                time.sleep(work_seconds)
        finally:
            with lock:
                finished["count"] += 1

    pool = [threading.Thread(target=worker, name=f"sem-{i}") for i in range(workers)]

    for thread in pool:
        thread.start()

    for thread in pool:
        thread.join()

    return {
        "workers": workers,
        "slots": slots,
        "peak": gate.peak,
        "finished": finished["count"]
    }