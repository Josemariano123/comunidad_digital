# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: tests/test_system.py
# PRUEBAS DE LA PANTALLA DE SISTEMA, RESPALDOS Y ALMACENAMIENTO
# ==========================================================

import os
import re

from app.services import system_info
from tests.helpers import AppTestCase


class SystemPageTests(AppTestCase):

    def setUp(self):
        super().setUp()
        self.admin = self.admin_browser()

    def test_system_page_shows_processes_threads_memory_and_files(self):
        self.user_browser("alice").upload(title="Para el arbol")

        html = self.admin.get("/admin/sistema").get_data(as_text=True)

        for expected in ("Procesos", "Hilos", "Sincronización", "Memoria",
                         "Sistema de archivos", "PID del proceso", "pdfs/"):
            self.assertIn(expected, html)

        self.assertIn(str(os.getpid()), html)

    def test_only_admins_see_the_system_page(self):
        alice = self.user_browser("alice")

        self.assertEqual(alice.get("/admin/sistema").status_code, 403)
        self.assertEqual(alice.post("/admin/sistema/demo").status_code, 403)
        self.assertEqual(alice.post("/admin/sistema/respaldo").status_code, 403)
        self.assertEqual(self.browser().get("/admin/sistema").status_code, 302)

    def test_race_demo_page_shows_both_results(self):
        response = self.admin.post("/admin/sistema/demo")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn("Sin mutex", html)
        self.assertIn("Con mutex", html)
        self.assertIn("Semáforo", html)

    def test_demo_needs_csrf(self):
        self.assertEqual(self.admin.post("/admin/sistema/demo", csrf=False).status_code, 400)

    def test_process_info_and_memory_do_not_crash(self):
        info = system_info.process_info({"SERVER_SOFTWARE": "gunicorn/21.2.0"})

        self.assertEqual(info["pid"], os.getpid())
        self.assertEqual(info["server"], "gunicorn/21.2.0")
        self.assertGreaterEqual(info["thread_count"], 1)

        rss = system_info.memory_rss_bytes()
        self.assertTrue(rss is None or rss > 0)

        self.assertIn("enabled", system_info.gc_info())


class BackupTests(AppTestCase):

    config_overrides = {"BACKUPS_TO_KEEP": 2}

    def setUp(self):
        super().setUp()
        self.admin = self.admin_browser()
        self.backup_dir = os.path.join(self.tmp, "backups")

    def backups(self):
        return sorted(os.listdir(self.backup_dir)) if os.path.isdir(self.backup_dir) else []

    def test_backup_creates_a_valid_sqlite_copy(self):
        self.user_browser("alice")

        response = self.admin.post("/admin/sistema/respaldo")
        self.assertEqual(response.status_code, 302)

        names = self.backups()
        self.assertEqual(len(names), 1)
        self.assertRegex(names[0], r"^comunidad-\d{8}-\d{6}\.db$")

        with open(os.path.join(self.backup_dir, names[0]), "rb") as handle:
            self.assertEqual(handle.read(16), b"SQLite format 3\x00")

    def test_backup_can_be_listed_and_downloaded_by_admin_only(self):
        self.admin.post("/admin/sistema/respaldo")
        name = self.backups()[0]

        self.assertIn(name, self.admin.get("/admin/sistema").get_data(as_text=True))

        response = self.admin.get(f"/admin/sistema/respaldo/{name}")
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response.headers["Content-Disposition"])
        self.assertTrue(response.data.startswith(b"SQLite format 3"))

        alice = self.user_browser("alice")
        self.assertEqual(alice.get(f"/admin/sistema/respaldo/{name}").status_code, 403)

    def test_backup_download_rejects_invalid_and_traversal_names(self):
        self.admin.post("/admin/sistema/respaldo")

        for bad in ("..%2Fconfig.py", "..%5Ctest.db", "comunidad.db", "x.db",
                    "comunidad-1-2.db", "comunidad-20260101-000000.db"):
            self.assertEqual(self.admin.get(f"/admin/sistema/respaldo/{bad}").status_code, 404, bad)

    def test_only_the_newest_backups_are_kept(self):
        os.makedirs(self.backup_dir, exist_ok=True)

        for stamp in ("20200101-000000", "20200102-000000", "20200103-000000"):
            with open(os.path.join(self.backup_dir, f"comunidad-{stamp}.db"), "wb") as handle:
                handle.write(b"viejo")

        self.admin.post("/admin/sistema/respaldo")

        names = self.backups()
        self.assertEqual(len(names), 2)                      # BACKUPS_TO_KEEP = 2
        self.assertNotIn("comunidad-20200101-000000.db", names)
        self.assertNotIn("comunidad-20200102-000000.db", names)

    def test_backup_is_audited(self):
        self.admin.post("/admin/sistema/respaldo")

        html = self.admin.get("/admin/logs").get_data(as_text=True)
        self.assertIn("db_backup", html)

    def test_storage_tree_counts_files_by_folder(self):
        alice = self.user_browser("alice")
        alice.upload(title="uno", filename="a.pdf")
        alice.upload(title="dos", filename="b.pdf")
        alice.upload(title="tres", filename="c.py", content=b"print(1)\n")

        tree = system_info.storage_tree(self.upload_dir)
        by_folder = {row["folder"]: row["files"] for row in tree["rows"]}

        self.assertEqual(by_folder, {"pdfs": 2, "code": 1})
        self.assertEqual(tree["files"], 3)
        self.assertGreater(tree["bytes"], 0)

    def test_backup_names_are_validated_by_the_service(self):
        with self.app.app_context():
            self.assertIsNone(system_info.backup_path(self.app, "../x.db"))
            self.assertIsNone(system_info.backup_path(self.app, None))
            self.assertTrue(re.fullmatch(system_info.BACKUP_NAME.pattern, "comunidad-20260101-120000.db"))