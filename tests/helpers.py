# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: tests/helpers.py
# Utilidades compartidas por las pruebas automaticas.
# Cada prueba usa una base de datos y una carpeta de subidas temporales.
# ==========================================================

import io
import os
import re
import shutil
import tempfile
import unittest

from app import create_app
from app.security import login_throttle
from config import TestingConfig

PDF = b"%PDF-1.4\n1 0 obj\n<< >>\nendobj\ntrailer\n%%EOF\n"
ADMIN_USER = "admin"
ADMIN_PASS = "admin-pass-123"


class Browser:
    """Un 'navegador' con su propia sesion y cookies."""

    def __init__(self, app):
        self.client = app.test_client()

    def get(self, path, **kwargs):
        return self.client.get(path, **kwargs)

    def token(self):
        html = self.client.get("/").get_data(as_text=True)
        match = re.search(r'name="csrf-token" content="([^"]+)"', html)
        return match.group(1)

    def post(self, path, data=None, csrf=True, **kwargs):
        data = dict(data or {})
        if csrf:
            data.setdefault("csrf_token", self.token())
        return self.client.post(path, data=data, **kwargs)

    def register(self, username, password="password123", confirm=None, **extra):
        data = {"username": username, "password": password,
                "confirm": password if confirm is None else confirm}
        data.update(extra)
        return self.post("/auth/register", data)

    def login(self, username, password="password123", **extra):
        data = {"username": username, "password": password}
        data.update(extra)
        return self.post("/auth/login", data)

    def logout(self):
        return self.post("/auth/logout")

    def upload(self, title="Guia de prueba", category="Apuntes", filename="guia.pdf",
               content=PDF, description="", csrf=True):
        data = {
            "title": title,
            "category": category,
            "description": description,
            "file": (io.BytesIO(content), filename)
        }
        return self.post("/subir", data, csrf=csrf, content_type="multipart/form-data")


class AppTestCase(unittest.TestCase):

    config_overrides = {}

    def setUp(self):
        login_throttle.clear()
        self.tmp = tempfile.mkdtemp(prefix="comunidad_test_")
        self.db_path = os.path.join(self.tmp, "test.db")
        self.upload_dir = os.path.join(self.tmp, "uploads")

        overrides = {
            "TESTING": True,
            "SECRET_KEY": "clave-de-pruebas-solo-para-unittest-123456",
            "DB_PATH": self.db_path,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///" + self.db_path.replace("\\", "/"),
            "UPLOAD_FOLDER": self.upload_dir,
            "ADMIN_USERNAME": ADMIN_USER,
            "ADMIN_PASSWORD": ADMIN_PASS,
        }
        overrides.update(self.config_overrides)

        self.app = create_app(type("TestCfg", (TestingConfig,), overrides))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---- atajos ----

    def browser(self):
        return Browser(self.app)

    def admin_browser(self):
        browser = self.browser()
        browser.login(ADMIN_USER, ADMIN_PASS)
        return browser

    def user_browser(self, username="alice"):
        browser = self.browser()
        browser.register(username)
        return browser

    def resource_by_title(self, title):
        from app.models import Resource
        with self.app.app_context():
            resource = Resource.query.filter_by(title=title).first()
            return resource.id if resource else None

    def stored_files(self):
        return sorted(os.listdir(self.upload_dir)) if os.path.isdir(self.upload_dir) else []