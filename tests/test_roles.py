# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: tests/test_roles.py
# PRUEBAS DE ROLES (VISITANTE / COLABORADOR), ETIQUETAS, EDICION
# Y SISTEMA DE ARCHIVOS JERARQUICO
# ==========================================================

import hashlib
import io
import os

from app.models import Resource
from app.services.file_manager import stored_path
from tests.helpers import PDF, AppTestCase


class VisitorTests(AppTestCase):

    def setUp(self):
        super().setUp()
        self.visitor = self.user_browser("vera", rol="visitante")
        self.admin = self.admin_browser()

    def test_visitor_gets_access_denied_on_upload_page(self):
        response = self.visitor.get("/subir")
        self.assertEqual(response.status_code, 403)
        self.assertIn("Visitante", response.get_data(as_text=True))

    def test_visitor_cannot_post_an_upload(self):
        response = self.visitor.upload(title="No deberia entrar")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.stored_files(), [])
        self.assertIsNone(self.resource_by_title("No deberia entrar"))

    def test_visitor_cannot_use_the_json_api(self):
        response = self.visitor.client.post(
            "/api/upload",
            data={"title": "x", "category": "Apuntes", "file": (io.BytesIO(PDF), "a.pdf")},
            headers={"X-CSRFToken": self.visitor.token()},
            content_type="multipart/form-data"
        )
        self.assertEqual(response.status_code, 403)
        self.assertIn("error", response.get_json())

    def test_visitor_can_browse_search_and_download(self):
        self.admin.upload(title="Manual de Linux", tags="linux")
        rid = self.resource_by_title("Manual de Linux")

        page = self.visitor.get("/biblioteca?q=linux").get_data(as_text=True)
        self.assertIn("Manual de Linux", page)

        response = self.visitor.get(f"/biblioteca/descargar/{rid}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, PDF)

    def test_visitor_does_not_see_upload_links(self):
        page = self.visitor.get("/biblioteca").get_data(as_text=True)
        self.assertNotIn("Subir un recurso", page)
        self.assertNotIn("Subir recurso", page)

    def test_visitor_my_resources_explains_the_role(self):
        page = self.visitor.get("/mis-recursos").get_data(as_text=True)
        self.assertIn("Visitante", page)
        self.assertNotIn("Subir mi primer recurso", page)

    def test_collaborator_sees_upload_links(self):
        collaborator = self.user_browser("carla", rol="colaborador")
        page = collaborator.get("/biblioteca").get_data(as_text=True)
        self.assertIn("Subir recurso", page)


class TagTests(AppTestCase):

    def setUp(self):
        super().setUp()
        self.admin = self.admin_browser()
        self.admin.upload(title="Redes con Python", tags="Python, Redes, python")
        self.admin.upload(title="Algebra lineal", tags="matematicas")
        self.reader = self.user_browser("lector", rol="visitante")

    def test_tags_are_normalized_and_deduplicated(self):
        with self.app.app_context():
            resource = Resource.query.filter_by(title="Redes con Python").first()
            self.assertEqual(resource.tags, ",python,redes,")
            self.assertEqual(resource.tag_list, ["python", "redes"])

    def test_filter_by_exact_tag(self):
        html = self.reader.get("/biblioteca?etiqueta=python").get_data(as_text=True)

        self.assertIn("Redes con Python", html)
        self.assertNotIn("Algebra lineal", html)

    def test_tag_is_not_matched_by_prefix(self):
        # "pyth" no es una etiqueta: el filtro exige la etiqueta completa.
        html = self.reader.get("/biblioteca?etiqueta=pyth").get_data(as_text=True)
        self.assertIn("0 recursos", html)

    def test_search_box_also_looks_in_tags(self):
        html = self.reader.get("/biblioteca?q=matematicas").get_data(as_text=True)
        self.assertIn("Algebra lineal", html)

    def test_tag_cloud_and_links_are_rendered(self):
        html = self.reader.get("/biblioteca").get_data(as_text=True)
        self.assertIn("etiqueta=python", html)
        self.assertIn("#python", html)

    def test_invalid_tag_filter_is_ignored(self):
        self.assertEqual(self.reader.get("/biblioteca?etiqueta=%27%3B--").status_code, 200)

    def test_invalid_and_too_many_tags_are_rejected(self):
        collaborator = self.user_browser("carla")

        self.assertEqual(collaborator.upload(title="Mala etiqueta", tags="a").status_code, 400)
        self.assertEqual(collaborator.upload(title="Mala etiqueta", tags="<script>").status_code, 400)

        too_many = collaborator.upload(title="Demasiadas", tags="uno,dos,tres,cuatro,cinco,seis")
        self.assertEqual(too_many.status_code, 400)
        self.assertIn("Máximo 5", too_many.get_data(as_text=True))

        self.assertEqual(self.stored_files().__len__(), 2)   # solo los 2 del admin


class EditTests(AppTestCase):

    def setUp(self):
        super().setUp()
        self.alice = self.user_browser("alice")
        self.bob = self.user_browser("bob")
        self.admin = self.admin_browser()

        self.alice.upload(title="Mi guia", category="Apuntes", description="v1", tags="uno")
        self.rid = self.resource_by_title("Mi guia")

    def approve(self):
        self.admin.post(f"/admin/recursos/{self.rid}/aprobar", {"estado": "pendiente"})

    def edit(self, browser, **fields):
        data = {"title": "Mi guia", "category": "Apuntes", "description": "v1", "tags": "uno"}
        data.update(fields)
        return browser.post(
            f"/mis-recursos/{self.rid}/editar", data, content_type="multipart/form-data"
        )

    def test_owner_sees_the_edit_form_prefilled(self):
        page = self.alice.get(f"/mis-recursos/{self.rid}/editar").get_data(as_text=True)

        self.assertIn('value="Mi guia"', page)
        self.assertIn("uno", page)

    def test_owner_can_update_text_fields(self):
        response = self.edit(self.alice, title="Mi guia v2", description="v2", tags="dos, tres")
        self.assertEqual(response.status_code, 302)

        with self.app.app_context():
            resource = Resource.query.get(self.rid)
            self.assertEqual(resource.title, "Mi guia v2")
            self.assertEqual(resource.description, "v2")
            self.assertEqual(resource.tag_list, ["dos", "tres"])
            self.assertIsNotNone(resource.updated_at)

    def test_editing_an_approved_resource_sends_it_back_to_review(self):
        self.approve()
        self.assertIn("Mi guia", self.bob.get("/biblioteca").get_data(as_text=True))

        self.edit(self.alice, title="Mi guia corregida")

        with self.app.app_context():
            self.assertEqual(Resource.query.get(self.rid).status, "pendiente")

        self.assertNotIn("Mi guia corregida", self.bob.get("/biblioteca").get_data(as_text=True))

    def test_resubmitting_a_rejected_resource_makes_it_pending_again(self):
        self.admin.post(f"/admin/recursos/{self.rid}/rechazar", {"estado": "pendiente"})
        self.edit(self.alice, description="ya lo corregi")

        with self.app.app_context():
            self.assertEqual(Resource.query.get(self.rid).status, "pendiente")

    def test_replacing_the_file_removes_the_old_one_and_updates_the_hash(self):
        with self.app.app_context():
            old = Resource.query.get(self.rid)
            old_name, old_hash = old.filename, old.sha256

        new_content = PDF + b"%nueva version\n"

        response = self.alice.post(
            f"/mis-recursos/{self.rid}/editar",
            {"title": "Mi guia", "category": "Apuntes", "description": "v1", "tags": "uno",
             "file": (io.BytesIO(new_content), "nueva.pdf")},
            content_type="multipart/form-data"
        )
        self.assertEqual(response.status_code, 302)

        with self.app.app_context():
            resource = Resource.query.get(self.rid)
            self.assertNotEqual(resource.filename, old_name)
            self.assertNotEqual(resource.sha256, old_hash)
            self.assertEqual(resource.sha256, hashlib.sha256(new_content).hexdigest())
            self.assertEqual(resource.original_name, "nueva.pdf")
            self.assertEqual(resource.file_size, len(new_content))

        files = self.stored_files()
        self.assertEqual(len(files), 1)
        self.assertNotEqual(files[0], old_name)

    def test_a_bad_replacement_keeps_the_old_file(self):
        before = self.stored_files()

        response = self.alice.post(
            f"/mis-recursos/{self.rid}/editar",
            {"title": "Mi guia", "category": "Apuntes", "file": (io.BytesIO(b"no es pdf"), "falso.pdf")},
            content_type="multipart/form-data"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.stored_files(), before)

    def test_invalid_edit_does_not_change_anything(self):
        response = self.edit(self.alice, title="ab")
        self.assertEqual(response.status_code, 400)

        with self.app.app_context():
            self.assertEqual(Resource.query.get(self.rid).title, "Mi guia")

    def test_other_users_cannot_edit(self):
        self.assertEqual(self.bob.get(f"/mis-recursos/{self.rid}/editar").status_code, 404)
        self.assertEqual(self.edit(self.bob, title="Robado").status_code, 404)

        with self.app.app_context():
            self.assertEqual(Resource.query.get(self.rid).title, "Mi guia")

    def test_visitors_cannot_edit(self):
        visitor = self.user_browser("vera", rol="visitante")
        self.assertEqual(visitor.get(f"/mis-recursos/{self.rid}/editar").status_code, 403)

    def test_admin_editing_their_own_resource_stays_approved(self):
        self.admin.upload(title="Del admin")
        rid = self.resource_by_title("Del admin")

        self.admin.post(
            f"/mis-recursos/{rid}/editar",
            {"title": "Del admin v2", "category": "Apuntes"},
            content_type="multipart/form-data"
        )

        with self.app.app_context():
            resource = Resource.query.get(rid)
            self.assertEqual(resource.title, "Del admin v2")
            self.assertEqual(resource.status, "aprobado")

    def test_edit_needs_csrf_token(self):
        response = self.alice.post(
            f"/mis-recursos/{self.rid}/editar",
            {"title": "x" * 5, "category": "Apuntes"}, csrf=False,
            content_type="multipart/form-data"
        )
        self.assertEqual(response.status_code, 400)


class FileSystemTests(AppTestCase):

    def setUp(self):
        super().setUp()
        self.alice = self.user_browser("alice")

    def test_files_go_into_type_year_month_folders(self):
        self.alice.upload(title="PDF", filename="a.pdf")
        self.alice.upload(title="Codigo", filename="main.c", content=b"int main(){return 0;}\n")
        self.alice.upload(title="Zip", filename="x.zip", content=b"PK\x03\x04datos")
        self.alice.upload(title="Hoja", filename="d.csv", content=b"a,b\n1,2\n")

        folders = sorted({path.split("/")[0] for path in self.stored_files()})
        self.assertEqual(folders, ["archives", "code", "hojas", "pdfs"])

        for path in self.stored_files():
            self.assertRegex(path, r"^[a-z]+/\d{4}/\d{2}/[0-9a-f]{32}\.[a-z]+$")

    def test_sha256_is_stored(self):
        self.alice.upload(title="Con hash")

        with self.app.app_context():
            resource = Resource.query.filter_by(title="Con hash").first()
            self.assertEqual(resource.sha256, hashlib.sha256(PDF).hexdigest())

    def test_many_source_code_types_are_accepted(self):
        for name in ("a.py", "b.java", "c.js", "d.cpp", "e.sql", "f.json", "g.sh"):
            response = self.alice.upload(title="src " + name, filename=name, content=b"codigo\n")
            self.assertEqual(response.status_code, 302, name)

    def test_dangerous_types_are_still_rejected(self):
        for name in ("pagina.html", "dibujo.svg", "virus.exe", "script.php", "macro.bat"):
            response = self.alice.upload(title="mal " + name, filename=name, content=b"<x>")
            self.assertEqual(response.status_code, 400, name)

        self.assertEqual(self.stored_files(), [])

    def test_stored_path_rejects_traversal_and_absolute_paths(self):
        with self.app.app_context():
            for bad in ("../secreto.txt", "pdfs/../../secreto", "/etc/passwd",
                        "C:/Windows/win.ini", "", None, "..\\x"):
                self.assertIsNone(stored_path(bad), bad)

            good = stored_path("pdfs/2026/11/abc.pdf")
            self.assertTrue(good.startswith(os.path.realpath(self.upload_dir)))

    def test_old_flat_filenames_still_download(self):
        """Los recursos subidos con la version anterior (sin carpetas) siguen funcionando."""
        os.makedirs(self.upload_dir, exist_ok=True)

        with open(os.path.join(self.upload_dir, "antiguo.pdf"), "wb") as handle:
            handle.write(PDF)

        with self.app.app_context():
            from app.extensions import db
            db.session.add(Resource(
                title="Antiguo", filename="antiguo.pdf", original_name="antiguo.pdf",
                category="Libros", status="aprobado", file_size=len(PDF)
            ))
            db.session.commit()

        rid = self.resource_by_title("Antiguo")
        response = self.alice.get(f"/biblioteca/descargar/{rid}")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, PDF)