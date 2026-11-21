# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: tests/test_auth.py
# PRUEBAS DE AUTENTICACION (registro, login, sesion, rutas privadas)
# ==========================================================

from app.models import ROLE_ADMIN, ROLE_COLLABORATOR, User
from tests.helpers import ADMIN_PASS, ADMIN_USER, AppTestCase


class RegisterTests(AppTestCase):

    def test_register_creates_collaborator_and_logs_in(self):
        browser = self.browser()

        response = browser.register("alice")
        self.assertEqual(response.status_code, 302)

        with self.app.app_context():
            user = User.get_by_username("alice")
            self.assertIsNotNone(user)
            self.assertEqual(user.role, ROLE_COLLABORATOR)
            # La contrasena se guarda cifrada, jamas en texto plano.
            self.assertNotEqual(user.password_hash, "password123")
            self.assertTrue(user.check_password("password123"))

        # Quedo con la sesion iniciada.
        self.assertEqual(browser.get("/biblioteca").status_code, 200)

    def test_nobody_can_choose_their_own_role(self):
        browser = self.browser()
        browser.register("mallory", role="admin")

        with self.app.app_context():
            self.assertEqual(User.get_by_username("mallory").role, ROLE_COLLABORATOR)

        self.assertEqual(browser.get("/admin/").status_code, 403)

    def test_duplicate_username_is_rejected_ignoring_case(self):
        self.browser().register("alice")

        response = self.browser().register("ALICE")
        self.assertEqual(response.status_code, 400)

        with self.app.app_context():
            self.assertEqual(User.query.filter_by(username="alice").count(), 1)

    def test_validation_errors(self):
        self.assertEqual(self.browser().register("alice", password="corta").status_code, 400)
        self.assertEqual(self.browser().register("alice", confirm="otra-distinta").status_code, 400)
        self.assertEqual(self.browser().register("a b").status_code, 400)
        self.assertEqual(self.browser().register("ab").status_code, 400)

        with self.app.app_context():
            self.assertEqual(User.query.filter(User.role != ROLE_ADMIN).count(), 0)


class LoginTests(AppTestCase):

    def setUp(self):
        super().setUp()
        self.user_browser("alice")

    def test_login_success(self):
        browser = self.browser()
        response = browser.login("alice")

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/biblioteca"))
        self.assertEqual(browser.get("/biblioteca").status_code, 200)

    def test_login_is_case_insensitive_for_username(self):
        self.assertEqual(self.browser().login("ALICE").status_code, 302)

    def test_wrong_password_and_unknown_user_look_the_same(self):
        wrong = self.browser().login("alice", "mala-clave-1")
        unknown = self.browser().login("nadie", "mala-clave-1")

        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(unknown.status_code, 401)
        self.assertIn("Usuario o contraseña incorrectos", wrong.get_data(as_text=True))
        self.assertIn("Usuario o contraseña incorrectos", unknown.get_data(as_text=True))

    def test_too_many_failures_block_even_the_right_password(self):
        browser = self.browser()

        for _ in range(3):
            self.assertEqual(browser.login("alice", "mala-clave-1").status_code, 401)

        self.assertEqual(browser.login("alice", "password123").status_code, 429)

    def test_session_cookie_flags(self):
        response = self.browser().login("alice")
        cookies = " ".join(response.headers.getlist("Set-Cookie"))

        self.assertIn("HttpOnly", cookies)
        self.assertIn("SameSite=Lax", cookies)

    def test_logout_needs_post_and_ends_session(self):
        browser = self.browser()
        browser.login("alice")

        self.assertEqual(browser.get("/auth/logout").status_code, 405)

        self.assertEqual(browser.logout().status_code, 302)
        self.assertEqual(browser.get("/biblioteca").status_code, 302)

    def test_post_without_csrf_token_is_rejected(self):
        response = self.browser().post(
            "/auth/login", {"username": "alice", "password": "password123"}, csrf=False
        )
        self.assertEqual(response.status_code, 400)

    def test_next_parameter_cannot_redirect_to_other_sites(self):
        for evil in ("https://evil.example/", "//evil.example/", "javascript:alert(1)"):
            browser = self.browser()
            response = browser.login("alice", next=evil)
            self.assertEqual(response.status_code, 302)
            self.assertTrue(response.headers["Location"].endswith("/biblioteca"), evil)

    def test_next_parameter_to_own_site_is_respected(self):
        response = self.browser().login("alice", next="/subir")
        self.assertTrue(response.headers["Location"].endswith("/subir"))

    def test_admin_seeded_from_environment_can_login(self):
        browser = self.browser()
        self.assertEqual(browser.login(ADMIN_USER, ADMIN_PASS).status_code, 302)
        self.assertEqual(browser.get("/admin/").status_code, 200)


class PrivateRouteTests(AppTestCase):

    def test_private_pages_redirect_to_login(self):
        browser = self.browser()

        for path in ("/biblioteca", "/subir", "/mis-recursos"):
            response = browser.get(path)
            self.assertEqual(response.status_code, 302, path)
            self.assertIn("/auth/login", response.headers["Location"], path)

    def test_download_requires_login(self):
        response = self.browser().get("/biblioteca/descargar/1")
        self.assertEqual(response.status_code, 302)

    def test_public_pages_are_open(self):
        browser = self.browser()

        for path in ("/", "/auth/login", "/auth/register"):
            self.assertEqual(browser.get(path).status_code, 200, path)

    def test_api_returns_json_401_when_not_logged_in(self):
        browser = self.browser()
        response = browser.client.post(
            "/api/upload", data={}, headers={"X-CSRFToken": browser.token()}
        )

        self.assertEqual(response.status_code, 401)
        self.assertIn("error", response.get_json())