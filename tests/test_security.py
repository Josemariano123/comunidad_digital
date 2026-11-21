# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: tests/test_security.py
# PRUEBAS DE SEGURIDAD, CONFIGURACION Y MIGRACION DE LA BD
# ==========================================================

import sqlite3

from werkzeug.security import generate_password_hash

from app import create_app
from app.models import ROLE_ADMIN, User
from config import ProductionConfig, TestingConfig
from tests.helpers import ADMIN_USER, AppTestCase


class SecurityHeaderTests(AppTestCase):

    def test_security_headers_are_present(self):
        response = self.browser().get("/")

        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertIn("Referrer-Policy", response.headers)

    def test_pages_with_session_are_not_cached(self):
        alice = self.user_browser()
        self.assertIn("no-store", alice.get("/biblioteca").headers.get("Cache-Control", ""))

    def test_healthz_is_public(self):
        response = self.browser().get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_data(as_text=True), "ok")

    def test_404_page_is_friendly(self):
        response = self.browser().get("/no-existe")
        self.assertEqual(response.status_code, 404)
        self.assertIn("Página no encontrada", response.get_data(as_text=True))


class ConfigurationTests(AppTestCase):

    def test_production_refuses_to_start_without_a_real_secret_key(self):
        for bad in ("", "corta", "clave-solo-para-desarrollo-no-usar-en-produccion"):
            config = type("BadProd", (ProductionConfig,), {
                "SECRET_KEY": bad,
                "DB_PATH": self.db_path,
                "UPLOAD_FOLDER": self.upload_dir,
                "SQLALCHEMY_DATABASE_URI": "sqlite:///" + self.db_path
            })
            with self.assertRaises(RuntimeError):
                create_app(config)

    def test_production_enables_secure_cookies(self):
        self.assertTrue(ProductionConfig.SESSION_COOKIE_SECURE)
        self.assertTrue(ProductionConfig.REMEMBER_COOKIE_SECURE)
        self.assertFalse(ProductionConfig.DEBUG)

    def test_admin_is_seeded_once(self):
        with self.app.app_context():
            self.assertEqual(User.query.filter_by(username=ADMIN_USER).count(), 1)
            self.assertEqual(User.get_by_username(ADMIN_USER).role, ROLE_ADMIN)

        # Arrancar otra vez con la misma base de datos no duplica al admin.
        create_app(type("Again", (TestingConfig,), {
            "SECRET_KEY": "clave-de-pruebas-solo-para-unittest-123456",
            "DB_PATH": self.db_path,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///" + self.db_path,
            "UPLOAD_FOLDER": self.upload_dir,
            "ADMIN_USERNAME": ADMIN_USER,
            "ADMIN_PASSWORD": "otra-clave-distinta-1"
        }))

        with self.app.app_context():
            self.assertEqual(User.query.filter_by(username=ADMIN_USER).count(), 1)
            # La clave del admin existente NO se cambia por el arranque.
            self.assertTrue(User.get_by_username(ADMIN_USER).check_password("admin-pass-123"))

    def test_cli_create_admin_and_promote(self):
        runner = self.app.test_cli_runner()

        result = runner.invoke(args=["create-admin", "root", "--password", "passw0rd-123"])
        self.assertEqual(result.exit_code, 0, result.output)

        with self.app.app_context():
            self.assertEqual(User.get_by_username("root").role, ROLE_ADMIN)

        self.user_browser("bob")
        result = runner.invoke(args=["create-admin", "bob"])
        self.assertEqual(result.exit_code, 0, result.output)

        with self.app.app_context():
            self.assertEqual(User.get_by_username("bob").role, ROLE_ADMIN)

    def test_cli_rejects_short_password(self):
        result = self.app.test_cli_runner().invoke(args=["create-admin", "root", "--password", "corta"])
        self.assertNotEqual(result.exit_code, 0)


class LegacyDatabaseMigrationTests(AppTestCase):
    """La base SQLite creada por la version anterior debe seguir funcionando."""

    def setUp(self):
        import os
        import shutil
        import tempfile

        from tests import helpers

        helpers.login_throttle.clear()

        self.tmp = tempfile.mkdtemp(prefix="comunidad_legacy_")
        self.db_path = os.path.join(self.tmp, "legacy.db")
        self.upload_dir = os.path.join(self.tmp, "uploads")
        os.makedirs(self.upload_dir)

        # Esquema EXACTO de la version anterior (sin columnas nuevas).
        connection = sqlite3.connect(self.db_path)
        connection.executescript("""
            CREATE TABLE usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'visitante',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE recursos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                filename TEXT NOT NULL,
                category TEXT NOT NULL,
                uploaded_by INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (uploaded_by) REFERENCES usuarios (id)
            );
            CREATE TABLE audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action TEXT NOT NULL,
                user_id INTEGER,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                ip_address TEXT
            );
        """)
        connection.execute(
            "INSERT INTO usuarios (username, password_hash, role) VALUES (?, ?, ?)",
            ("viejo", generate_password_hash("clave-antigua-1"), "visitante")
        )
        connection.execute(
            "INSERT INTO recursos (title, description, filename, category, uploaded_by) VALUES (?, ?, ?, ?, ?)",
            ("Libro antiguo", "de la v1", "viejo.pdf", "Libros", 1)
        )
        connection.commit()
        connection.close()

        self.app = create_app(type("LegacyCfg", (TestingConfig,), {
            "SECRET_KEY": "clave-de-pruebas-solo-para-unittest-123456",
            "DB_PATH": self.db_path,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///" + self.db_path,
            "UPLOAD_FOLDER": self.upload_dir,
            "ADMIN_USERNAME": None,
            "ADMIN_PASSWORD": None
        }))
        self._shutil = shutil

    def tearDown(self):
        self._shutil.rmtree(self.tmp, ignore_errors=True)

    def test_new_columns_are_added_and_data_is_kept(self):
        connection = sqlite3.connect(self.db_path)
        columns = {row[1] for row in connection.execute("PRAGMA table_info(recursos)")}
        log_columns = {row[1] for row in connection.execute("PRAGMA table_info(audit_logs)")}
        connection.close()

        for name in ("original_name", "file_size", "status", "downloads", "reviewed_at"):
            self.assertIn(name, columns)
        self.assertIn("detail", log_columns)

    def test_old_user_can_still_login_and_old_resource_is_listed(self):
        browser = self.browser()

        self.assertEqual(browser.login("viejo", "clave-antigua-1").status_code, 302)

        html = browser.get("/biblioteca").get_data(as_text=True)
        self.assertIn("Libro antiguo", html)   # quedo como "aprobado"

    def test_old_user_is_not_admin(self):
        browser = self.browser()
        browser.login("viejo", "clave-antigua-1")
        self.assertEqual(browser.get("/admin/").status_code, 403)