# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: tests/test_admin.py
# PRUEBAS DEL PANEL DE ADMINISTRACION
# ==========================================================

from app.models import AuditLog, Resource
from tests.helpers import AppTestCase


class AdminAccessTests(AppTestCase):

    def test_anonymous_is_redirected_to_login(self):
        response = self.browser().get("/admin/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/auth/login", response.headers["Location"])

    def test_regular_user_gets_403_everywhere(self):
        alice = self.user_browser()

        for path in ("/admin/", "/admin/logs"):
            self.assertEqual(alice.get(path).status_code, 403, path)

        for action in ("aprobar", "rechazar", "eliminar"):
            response = alice.post(f"/admin/recursos/1/{action}")
            self.assertEqual(response.status_code, 403, action)

    def test_admin_sees_panel(self):
        self.assertEqual(self.admin_browser().get("/admin/").status_code, 200)

    def test_admin_actions_need_csrf_token(self):
        admin = self.admin_browser()
        self.user_browser().upload(title="Recurso X")
        rid = self.resource_by_title("Recurso X")

        response = admin.post(f"/admin/recursos/{rid}/aprobar", csrf=False)
        self.assertEqual(response.status_code, 400)

        with self.app.app_context():
            self.assertEqual(Resource.query.get(rid).status, "pendiente")


class AdminModerationTests(AppTestCase):

    def setUp(self):
        super().setUp()
        self.admin = self.admin_browser()
        self.alice = self.user_browser("alice")
        self.alice.upload(title="Pendiente uno")
        self.rid = self.resource_by_title("Pendiente uno")

    def test_dashboard_lists_pending_resources(self):
        html = self.admin.get("/admin/").get_data(as_text=True)

        self.assertIn("Pendiente uno", html)
        self.assertIn("Aprobar", html)

    def test_approve_sets_status_and_review_date(self):
        response = self.admin.post(f"/admin/recursos/{self.rid}/aprobar", {"estado": "pendiente"})
        self.assertEqual(response.status_code, 302)

        with self.app.app_context():
            resource = Resource.query.get(self.rid)
            self.assertEqual(resource.status, "aprobado")
            self.assertIsNotNone(resource.reviewed_at)

        # El titulo aparece como fila de tabla (<strong>) solo en la vista correcta.
        row = "<strong>Pendiente uno</strong>"
        self.assertNotIn(row, self.admin.get("/admin/?estado=pendiente").get_data(as_text=True))
        self.assertIn(row, self.admin.get("/admin/?estado=aprobado").get_data(as_text=True))

    def test_reject(self):
        self.admin.post(f"/admin/recursos/{self.rid}/rechazar", {"estado": "pendiente"})

        with self.app.app_context():
            self.assertEqual(Resource.query.get(self.rid).status, "rechazado")

        self.assertIn("<strong>Pendiente uno</strong>",
                      self.admin.get("/admin/?estado=rechazado").get_data(as_text=True))

    def test_delete_removes_record_and_file(self):
        self.assertEqual(len(self.stored_files()), 1)

        self.admin.post(f"/admin/recursos/{self.rid}/eliminar", {"estado": "todos"})

        self.assertIsNone(self.resource_by_title("Pendiente uno"))
        self.assertEqual(self.stored_files(), [])

    def test_unknown_resource_is_404(self):
        self.assertEqual(self.admin.post("/admin/recursos/9999/aprobar").status_code, 404)

    def test_invalid_filter_falls_back_to_pending(self):
        self.assertEqual(self.admin.get("/admin/?estado=hacker").status_code, 200)

    def test_dashboard_search(self):
        self.alice.upload(title="Otro documento")

        html = self.admin.get("/admin/?estado=todos&q=otro").get_data(as_text=True)
        self.assertIn("Otro documento", html)
        self.assertNotIn("Pendiente uno", html)

    def test_actions_are_written_to_the_audit_log(self):
        self.admin.post(f"/admin/recursos/{self.rid}/aprobar", {"estado": "pendiente"})

        with self.app.app_context():
            actions = {entry.action for entry in AuditLog.query.all()}

        for expected in ("register", "login", "resource_upload", "resource_approve"):
            self.assertIn(expected, actions)

        html = self.admin.get("/admin/logs").get_data(as_text=True)
        self.assertIn("resource_approve", html)
        self.assertIn("alice", html)