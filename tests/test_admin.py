# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: tests/test_users_admin.py
# PRUEBAS DE GESTION DE USUARIOS POR EL ADMINISTRADOR
# ==========================================================

from app.models import AuditLog, User
from tests.helpers import ADMIN_PASS, ADMIN_USER, AppTestCase


class AdminUserManagementTests(AppTestCase):

    def setUp(self):
        super().setUp()
        self.admin = self.admin_browser()

    def user_id(self, username):
        with self.app.app_context():
            return User.get_by_username(username).id

    def new_user(self, **fields):
        data = {"name": "Ana Torres", "email": "", "username": "ana", "rol": "colaborador",
                "password": "clave-segura-1", "confirm": "clave-segura-1"}
        data.update(fields)
        return self.admin.post("/admin/usuarios/nuevo", data)

    # ---- alta ----

    def test_admin_creates_a_user_with_a_role(self):
        response = self.new_user(email="ana@correo.com")
        self.assertEqual(response.status_code, 302)

        with self.app.app_context():
            user = User.get_by_username("ana")
            self.assertEqual(user.role, "colaborador")
            self.assertEqual(user.name, "Ana Torres")
            self.assertTrue(user.check_password("clave-segura-1"))

        # La persona ya puede entrar con esas credenciales.
        self.assertEqual(self.browser().login("ana", "clave-segura-1").status_code, 302)

    def test_admin_can_create_another_admin(self):
        self.new_user(username="jefe2", rol="admin")

        with self.app.app_context():
            self.assertEqual(User.get_by_username("jefe2").role, "admin")

    def test_creation_validates_and_rejects_duplicates(self):
        self.new_user()

        self.assertEqual(self.new_user().status_code, 400)                        # usuario repetido
        self.assertEqual(self.new_user(username="otra", password="corta", confirm="corta").status_code, 400)
        self.assertEqual(self.new_user(username="x y").status_code, 400)

        self.new_user(username="u1", email="mismo@correo.com")
        self.assertEqual(self.new_user(username="u2", email="MISMO@correo.com").status_code, 400)

    def test_invalid_role_in_creation_falls_back_to_visitor(self):
        self.new_user(rol="superuser")

        with self.app.app_context():
            self.assertEqual(User.get_by_username("ana").role, "visitante")

    # ---- cambio de rol ----

    def test_admin_changes_a_role_and_permissions_follow(self):
        alice = self.user_browser("alice", rol="colaborador")
        self.assertEqual(alice.get("/subir").status_code, 200)

        self.admin.post(f"/admin/usuarios/{self.user_id('alice')}/rol", {"rol": "visitante"})

        with self.app.app_context():
            self.assertEqual(User.get_by_username("alice").role, "visitante")

        # El cambio se aplica de inmediato, sin volver a iniciar sesion.
        self.assertEqual(alice.get("/subir").status_code, 403)

    def test_invalid_role_change_is_rejected(self):
        self.user_browser("alice")
        self.admin.post(f"/admin/usuarios/{self.user_id('alice')}/rol", {"rol": "dios"})

        with self.app.app_context():
            self.assertEqual(User.get_by_username("alice").role, "colaborador")

    def test_admin_cannot_change_own_role_or_deactivate_self(self):
        admin_id = self.user_id(ADMIN_USER)

        self.admin.post(f"/admin/usuarios/{admin_id}/rol", {"rol": "visitante"})
        self.admin.post(f"/admin/usuarios/{admin_id}/estado")

        with self.app.app_context():
            user = User.get_by_username(ADMIN_USER)
            self.assertEqual(user.role, "admin")
            self.assertTrue(user.is_active)

        self.assertEqual(self.admin.get("/admin/").status_code, 200)

    # ---- baja y reactivacion ----

    def test_deactivating_an_account_ends_access_immediately(self):
        alice = self.user_browser("alice")
        self.assertEqual(alice.get("/biblioteca").status_code, 200)

        self.admin.post(f"/admin/usuarios/{self.user_id('alice')}/estado")

        # La sesion que ya estaba abierta deja de servir.
        response = alice.get("/biblioteca")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/auth/login", response.headers["Location"])

    def test_deactivated_user_cannot_log_in_and_is_told_why(self):
        self.user_browser("alice")
        self.admin.post(f"/admin/usuarios/{self.user_id('alice')}/estado")

        response = self.browser().login("alice")
        self.assertEqual(response.status_code, 403)
        self.assertIn("desactivada", response.get_data(as_text=True))

    def test_wrong_password_on_inactive_account_does_not_reveal_its_state(self):
        self.user_browser("alice")
        self.admin.post(f"/admin/usuarios/{self.user_id('alice')}/estado")

        response = self.browser().login("alice", "clave-equivocada")
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("desactivada", response.get_data(as_text=True))

    def test_reactivation_restores_access(self):
        self.user_browser("alice")
        uid = self.user_id("alice")

        self.admin.post(f"/admin/usuarios/{uid}/estado")   # baja
        self.admin.post(f"/admin/usuarios/{uid}/estado")   # reactivar

        self.assertEqual(self.browser().login("alice").status_code, 302)

    def test_user_data_is_kept_after_deactivation(self):
        alice = self.user_browser("alice")
        alice.upload(title="Sigue aqui")

        self.admin.post(f"/admin/usuarios/{self.user_id('alice')}/estado")

        self.assertIsNotNone(self.resource_by_title("Sigue aqui"))

    # ---- listado y permisos ----

    def test_list_search_and_filters(self):
        self.new_user(username="ana", name="Ana Torres")
        self.new_user(username="beto", name="Beto Ruiz", rol="visitante")

        html = self.admin.get("/admin/usuarios?q=torres").get_data(as_text=True)
        self.assertIn("@ana", html)
        self.assertNotIn("@beto", html)

        html = self.admin.get("/admin/usuarios?rol=visitante").get_data(as_text=True)
        self.assertIn("@beto", html)
        self.assertNotIn("@ana", html)

        self.admin.post(f"/admin/usuarios/{self.user_id('ana')}/estado")
        html = self.admin.get("/admin/usuarios?estado=inactivos").get_data(as_text=True)
        self.assertIn("@ana", html)
        self.assertNotIn("@beto", html)

        self.assertEqual(self.admin.get("/admin/usuarios?rol=hacker&estado=x&pagina=zz").status_code, 200)

    def test_only_admins_can_manage_users(self):
        alice = self.user_browser("alice")
        uid = self.user_id("alice")

        for path in ("/admin/usuarios", "/admin/usuarios/nuevo"):
            self.assertEqual(alice.get(path).status_code, 403, path)

        for path in (f"/admin/usuarios/{uid}/rol", f"/admin/usuarios/{uid}/estado", "/admin/usuarios/nuevo"):
            self.assertEqual(alice.post(path, {"rol": "admin"}).status_code, 403, path)

        with self.app.app_context():
            self.assertEqual(User.get_by_username("alice").role, "colaborador")

        # Sin sesion: se pide iniciar sesion.
        self.assertEqual(self.browser().get("/admin/usuarios").status_code, 302)

    def test_user_actions_need_csrf_and_unknown_user_is_404(self):
        uid = self.user_browser("alice") and self.user_id("alice")

        self.assertEqual(self.admin.post(f"/admin/usuarios/{uid}/estado", csrf=False).status_code, 400)
        self.assertEqual(self.admin.post("/admin/usuarios/9999/estado").status_code, 404)
        self.assertEqual(self.admin.post("/admin/usuarios/9999/rol", {"rol": "visitante"}).status_code, 404)

    def test_user_management_is_audited(self):
        self.new_user()
        uid = self.user_id("ana")
        self.admin.post(f"/admin/usuarios/{uid}/rol", {"rol": "visitante"})
        self.admin.post(f"/admin/usuarios/{uid}/estado")

        with self.app.app_context():
            actions = {entry.action for entry in AuditLog.query.all()}

        for expected in ("user_create", "user_role", "user_deactivate"):
            self.assertIn(expected, actions)