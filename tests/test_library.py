# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: tests/test_library.py
# PRUEBAS DE SUBIDA, CATALOGO, BUSQUEDA Y DESCARGA
# ==========================================================

import os

from app.models import Resource
from tests.helpers import PDF, AppTestCase


class UploadTests(AppTestCase):

    def test_collaborator_upload_is_pending_and_hidden(self):
        alice = self.user_browser("alice")
        bob = self.user_browser("bob")

        response = alice.upload(title="Apuntes de redes")
        self.assertEqual(response.status_code, 302)

        with self.app.app_context():
            resource = Resource.query.filter_by(title="Apuntes de redes").first()
            self.assertEqual(resource.status, "pendiente")

        self.assertNotIn("Apuntes de redes", bob.get("/biblioteca").get_data(as_text=True))
        # El dueno si lo ve en "Mis recursos".
        self.assertIn("Apuntes de redes", alice.get("/mis-recursos").get_data(as_text=True))

    def test_admin_upload_is_published_directly(self):
        self.admin_browser().upload(title="Guia oficial")

        with self.app.app_context():
            self.assertEqual(Resource.query.filter_by(title="Guia oficial").first().status, "aprobado")

    def test_rejects_forbidden_extension(self):
        alice = self.user_browser()

        response = alice.upload(filename="virus.exe", content=b"MZ\x90\x00binario")
        self.assertEqual(response.status_code, 400)
        self.assertIn("no permitido", response.get_data(as_text=True))
        self.assertEqual(self.stored_files(), [])

    def test_rejects_content_that_does_not_match_extension(self):
        alice = self.user_browser()

        response = alice.upload(filename="falso.pdf", content=b"esto no es un pdf")
        self.assertEqual(response.status_code, 400)
        self.assertIn("no coincide", response.get_data(as_text=True))
        self.assertEqual(self.stored_files(), [])

    def test_rejects_empty_file(self):
        response = self.user_browser().upload(filename="vacio.pdf", content=b"")
        self.assertEqual(response.status_code, 400)

    def test_rejects_invalid_form_fields(self):
        alice = self.user_browser()

        self.assertEqual(alice.upload(title="ab").status_code, 400)
        self.assertEqual(alice.upload(category="Inventada").status_code, 400)
        self.assertEqual(self.stored_files(), [])

    def test_stored_name_is_random_and_original_is_sanitized(self):
        self.user_browser().upload(title="Traversal", filename="../../evil.pdf")

        files = self.stored_files()
        self.assertEqual(len(files), 1)
        # Jerarquia tipo/anio/mes/nombre-aleatorio
        self.assertRegex(files[0], r"^pdfs/\d{4}/\d{2}/[0-9a-f]{32}\.pdf$")

        with self.app.app_context():
            resource = Resource.query.filter_by(title="Traversal").first()
            self.assertEqual(resource.original_name, "evil.pdf")
            self.assertEqual(resource.filename, files[0])

        # Nada se escribio fuera de la carpeta de subidas.
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "evil.pdf")))

    def test_api_upload_returns_json(self):
        import io
        alice = self.user_browser()

        response = alice.client.post(
            "/api/upload",
            data={"title": "Via API", "category": "Código",
                  "file": (io.BytesIO(PDF), "api.pdf")},
            headers={"X-CSRFToken": alice.token()},
            content_type="multipart/form-data"
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["status"], "pendiente")


class XssTests(AppTestCase):

    def test_user_text_is_escaped_everywhere(self):
        payload = "<script>alert(1)</script>"
        admin = self.admin_browser()
        admin.upload(title=payload, description="<img src=x onerror=alert(2)>")

        reader = self.user_browser()

        for path in ("/biblioteca", "/biblioteca?q=" + payload, "/admin/?estado=todos"):
            html = (admin if path.startswith("/admin") else reader).get(path).get_data(as_text=True)
            self.assertNotIn("<script>alert(1)</script>", html, path)
            self.assertNotIn("<img src=x", html, path)


class OversizeTests(AppTestCase):

    config_overrides = {"MAX_CONTENT_LENGTH": 2048, "MAX_UPLOAD_MB": 1}

    def test_file_over_the_limit_gets_413(self):
        alice = self.user_browser()

        response = alice.upload(content=PDF + b"x" * 10000)
        self.assertEqual(response.status_code, 413)
        self.assertEqual(self.stored_files(), [])


class ModerationAndDownloadTests(AppTestCase):

    def setUp(self):
        super().setUp()
        self.alice = self.user_browser("alice")
        self.bob = self.user_browser("bob")
        self.admin = self.admin_browser()

        self.alice.upload(title="Guia de Python", category="Código", description="Introduccion")
        self.rid = self.resource_by_title("Guia de Python")

    def approve(self):
        return self.admin.post(f"/admin/recursos/{self.rid}/aprobar", {"estado": "pendiente"})

    def test_pending_download_visible_only_to_owner_and_admin(self):
        path = f"/biblioteca/descargar/{self.rid}"

        self.assertEqual(self.bob.get(path).status_code, 404)
        self.assertEqual(self.alice.get(path).status_code, 200)
        self.assertEqual(self.admin.get(path).status_code, 200)

    def test_approved_resource_is_listed_and_downloadable(self):
        self.approve()

        page = self.bob.get("/biblioteca").get_data(as_text=True)
        self.assertIn("Guia de Python", page)

        response = self.bob.get(f"/biblioteca/descargar/{self.rid}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, PDF)
        self.assertIn("attachment", response.headers["Content-Disposition"])
        self.assertIn("guia.pdf", response.headers["Content-Disposition"])

        with self.app.app_context():
            self.assertEqual(Resource.query.get(self.rid).downloads, 1)

    def test_rejected_resource_disappears_from_catalog(self):
        self.approve()
        self.admin.post(f"/admin/recursos/{self.rid}/rechazar", {"estado": "aprobado"})

        self.assertNotIn("Guia de Python", self.bob.get("/biblioteca").get_data(as_text=True))
        self.assertEqual(self.bob.get(f"/biblioteca/descargar/{self.rid}").status_code, 404)

    def test_unknown_resource_is_404(self):
        self.assertEqual(self.bob.get("/biblioteca/descargar/9999").status_code, 404)

    def test_owner_can_delete_own_resource_and_file(self):
        self.assertEqual(len(self.stored_files()), 1)

        response = self.alice.post(f"/mis-recursos/{self.rid}/eliminar")
        self.assertEqual(response.status_code, 302)

        self.assertIsNone(self.resource_by_title("Guia de Python"))
        self.assertEqual(self.stored_files(), [])

    def test_user_cannot_delete_someone_elses_resource(self):
        response = self.bob.post(f"/mis-recursos/{self.rid}/eliminar")
        self.assertEqual(response.status_code, 404)
        self.assertIsNotNone(self.resource_by_title("Guia de Python"))


class CatalogSearchTests(AppTestCase):

    config_overrides = {"PER_PAGE": 2}

    def setUp(self):
        super().setUp()
        admin = self.admin_browser()

        for title, category in [
            ("Algoritmos basicos", "Apuntes"),
            ("Bases de datos", "Libros"),
            ("Python para todos", "Código"),
            ("Python avanzado", "Código"),
            ("Redes de computadoras", "Guías"),
        ]:
            admin.upload(title=title, category=category)

        self.user = self.user_browser("lector")

    def page(self, query=""):
        return self.user.get("/biblioteca" + query).get_data(as_text=True)

    def test_search_by_text(self):
        html = self.page("?q=python")

        self.assertIn("Python para todos", html)
        self.assertIn("Python avanzado", html)
        self.assertNotIn("Algoritmos basicos", html)

    def test_search_is_case_insensitive(self):
        self.assertIn("Redes de computadoras", self.page("?q=REDES"))

    def test_filter_by_category(self):
        html = self.page("?categoria=Libros")

        self.assertIn("Bases de datos", html)
        self.assertNotIn("Python", html)

    def test_unknown_category_is_ignored(self):
        self.assertIn("5 recursos", self.page("?categoria=Inventada"))

    def test_sql_wildcards_are_not_special(self):
        self.assertIn("0 recursos", self.page("?q=%25"))
        self.assertIn("0 recursos", self.page("?q=_"))

    def test_sort_by_title(self):
        html = self.page("?orden=titulo&pagina=1")

        self.assertLess(html.index("Algoritmos basicos"), html.index("Bases de datos"))
        self.assertNotIn("Redes de computadoras", html)

    def test_pagination(self):
        first = self.page()
        self.assertIn("Página 1 de 3", first)

        third = self.page("?pagina=3")
        self.assertIn("Página 3 de 3", third)

    def test_page_out_of_range_does_not_crash(self):
        self.assertEqual(self.user.get("/biblioteca?pagina=999").status_code, 200)
        self.assertEqual(self.user.get("/biblioteca?pagina=abc").status_code, 200)
        self.assertEqual(self.user.get("/biblioteca?pagina=-4").status_code, 200)

    def test_empty_search_shows_friendly_message(self):
        self.assertIn("No hay recursos para mostrar", self.page("?q=zzzzzz"))