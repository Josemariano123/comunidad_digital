# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: tests/test_concurrency.py
# PRUEBAS DE CONCURRENCIA (HILOS, MUTEX, SEMAFORO, COLA DE AUDITORIA)
# Corresponde a la fase "Pruebas multiusuario" del cronograma.
# ==========================================================

import os
import threading

from app.models import AuditLog, Resource, User
from app.services.audit import AuditWorker
from app.services.sync import (
    ServerBusy, UploadGate, counter_race, semaphore_demo, write_guard
)
from tests.helpers import PDF, AppTestCase


class MutexAndSemaphoreTests(AppTestCase):

    def test_race_condition_loses_updates_without_a_mutex(self):
        lost = 0

        # La carrera es probabilistica: se intenta hasta 3 veces.
        for _ in range(3):
            result = counter_race(threads=6, increments=800, use_lock=False)
            lost = max(lost, result["lost"])

            if lost:
                break

        self.assertGreater(lost, 0, "sin mutex deberian perderse actualizaciones")

    def test_mutex_makes_the_counter_exact(self):
        result = counter_race(threads=6, increments=800, use_lock=True)

        self.assertEqual(result["lost"], 0)
        self.assertEqual(result["obtained"], result["expected"])

    def test_semaphore_never_lets_more_than_its_slots_in(self):
        result = semaphore_demo(workers=12, slots=3, work_seconds=0.02)

        self.assertLessEqual(result["peak"], 3)
        self.assertEqual(result["finished"], 12)

    def test_gate_rejects_when_full_and_recovers(self):
        gate = UploadGate(1)

        with gate.slot(timeout=1):
            self.assertEqual(gate.active, 1)

            with self.assertRaises(ServerBusy):
                with gate.slot(timeout=0.05):
                    pass

        self.assertEqual(gate.active, 0)
        self.assertEqual(gate.rejected, 1)

        with gate.slot(timeout=0.5):   # vuelve a funcionar
            pass

    def test_write_guard_is_reentrant(self):
        with write_guard():
            with write_guard():
                pass


class UploadBackpressureTests(AppTestCase):

    config_overrides = {"UPLOAD_CONCURRENCY": 1, "UPLOAD_WAIT_SECONDS": 0.2}

    def test_upload_gets_503_when_the_semaphore_is_full(self):
        alice = self.user_browser("alice")
        gate = self.app.extensions["upload_gate"]

        with gate.slot(timeout=1):
            response = alice.upload(title="Saturado")

        self.assertEqual(response.status_code, 503)
        self.assertIn("muchas subidas", response.get_data(as_text=True))
        self.assertEqual(self.stored_files(), [])
        self.assertIsNone(self.resource_by_title("Saturado"))

        # Liberado el cupo, la misma subida funciona.
        self.assertEqual(alice.upload(title="Ya cabe").status_code, 302)

    def test_json_api_also_answers_503(self):
        import io
        alice = self.user_browser("alice")
        gate = self.app.extensions["upload_gate"]

        with gate.slot(timeout=1):
            response = alice.client.post(
                "/api/upload",
                data={"title": "Saturado", "category": "Apuntes", "file": (io.BytesIO(PDF), "a.pdf")},
                headers={"X-CSRFToken": alice.token()},
                content_type="multipart/form-data"
            )

        self.assertEqual(response.status_code, 503)


class AuditThreadTests(AppTestCase):

    config_overrides = {"AUDIT_ASYNC": True}

    def test_events_are_saved_by_a_background_thread(self):
        browser = self.browser()
        browser.register("alice")
        browser.logout()
        browser.login("alice")

        worker = self.app.extensions["audit_worker"]
        self.assertTrue(worker.flush(5.0))

        status = worker.status()
        self.assertTrue(status["alive"])
        self.assertEqual(status["thread_name"], "audit-worker")
        self.assertGreaterEqual(status["processed"], 3)

        with self.app.app_context():
            actions = [entry.action for entry in AuditLog.query.all()]

        for expected in ("register", "logout", "login"):
            self.assertIn(expected, actions)

    def test_the_worker_runs_in_its_own_thread(self):
        self.user_browser("alice")
        worker = self.app.extensions["audit_worker"]
        worker.flush(5.0)

        names = [thread.name for thread in threading.enumerate()]
        self.assertIn("audit-worker", names)
        self.assertNotEqual(worker.thread.ident, threading.get_ident())

    def test_a_forked_process_gets_a_fresh_queue_and_thread(self):
        """Un hilo no sobrevive a un fork: el hijo debe crear los suyos."""
        self.user_browser("alice")
        worker = self.app.extensions["audit_worker"]
        worker.flush(5.0)

        old_queue = worker.queue
        worker.pid = -12345            # simula que el PID cambio (proceso hijo)

        worker.ensure_started()

        self.assertIsNot(worker.queue, old_queue)
        self.assertNotEqual(worker.pid, -12345)
        self.assertTrue(worker.status()["alive"])

    def test_admin_logs_wait_for_pending_events(self):
        admin = self.admin_browser()
        self.user_browser("alice")

        html = admin.get("/admin/logs").get_data(as_text=True)
        self.assertIn("register", html)

    def test_a_full_queue_falls_back_to_writing_directly(self):
        with self.app.app_context():
            worker = AuditWorker(self.app, maxsize=1)
            worker.queue.put({"action": "relleno", "user_id": None, "ip": "x", "detail": None})

            # Sin hilo consumidor vivo la cola queda llena; el evento no se pierde.
            worker.thread = threading.Thread(target=lambda: None)
            worker.thread.start()
            worker.thread.join()
            worker.pid = os.getpid()
            worker.ensure_started = lambda: None

            worker.submit({"action": "directo", "user_id": None, "ip": "y", "detail": "sin perder"})

            self.assertEqual(worker.dropped, 1)
            self.assertEqual(AuditLog.query.filter_by(action="directo").count(), 1)


class ConcurrentRequestsTests(AppTestCase):

    def run_threads(self, targets):
        errors = []

        def guard(function):
            def wrapper():
                try:
                    function()
                except Exception as error:      # noqa: BLE001
                    errors.append(error)
            return wrapper

        pool = [threading.Thread(target=guard(function)) for function in targets]

        for thread in pool:
            thread.start()

        for thread in pool:
            thread.join()

        self.assertEqual(errors, [])

    def test_parallel_downloads_never_lose_a_count(self):
        admin = self.admin_browser()
        admin.upload(title="Muy pedido")
        rid = self.resource_by_title("Muy pedido")

        readers = []
        for index in range(8):
            browser = self.browser()
            browser.register(f"lector{index}", rol="visitante")
            readers.append(browser)

        statuses = []

        def download(browser):
            return lambda: statuses.append(browser.get(f"/biblioteca/descargar/{rid}").status_code)

        self.run_threads([download(browser) for browser in readers])

        self.assertEqual(statuses, [200] * 8)

        with self.app.app_context():
            self.assertEqual(Resource.query.get(rid).downloads, 8)

    def test_parallel_registrations_of_the_same_user_create_exactly_one(self):
        browsers = [self.browser() for _ in range(6)]
        tokens = [browser.token() for browser in browsers]
        results = []

        def register(browser, token):
            return lambda: results.append(browser.client.post("/auth/register", data={
                "csrf_token": token, "username": "carrera", "name": "Carrera Doble",
                "password": "password123", "confirm": "password123", "rol": "visitante"
            }).status_code)

        self.run_threads([register(b, t) for b, t in zip(browsers, tokens)])

        self.assertEqual(results.count(302), 1, results)
        self.assertTrue(all(code in (302, 400, 409) for code in results), results)

        with self.app.app_context():
            self.assertEqual(User.query.filter_by(username="carrera").count(), 1)

    def test_parallel_uploads_keep_every_file_and_record(self):
        self.user_browser("carla")
        statuses = []

        # Cada hilo usa su propio "navegador" (sesion independiente) con el mismo usuario.
        sessions = []
        for _ in range(4):
            browser = self.browser()
            browser.login("carla")
            sessions.append(browser)

        def worker(index, browser):
            return lambda: statuses.append(
                browser.upload(title=f"Paralelo {index}", filename=f"p{index}.pdf").status_code
            )

        self.run_threads([worker(i, b) for i, b in enumerate(sessions)])

        self.assertEqual(sorted(statuses), [302] * 4)
        self.assertEqual(len(self.stored_files()), 4)

        with self.app.app_context():
            self.assertEqual(Resource.query.count(), 4)