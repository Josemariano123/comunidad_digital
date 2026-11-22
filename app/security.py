# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/security.py
# UTILIDADES DE SEGURIDAD
#   - admin_required: solo administradores
#   - collaborator_required: solo quien puede subir recursos
#   - is_safe_redirect_url: evita "open redirect" en ?next=
#   - LoginThrottle: bloqueo temporal tras intentos fallidos
#   - Cabeceras de seguridad HTTP
# ==========================================================

import threading
import time
from functools import wraps
from urllib.parse import urljoin, urlparse

from flask import abort, jsonify, render_template, request
from flask_login import current_user, login_required


def admin_required(view):
    """Permite el acceso solo a administradores (403 para el resto)."""

    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def forbidden_response(message):
    """Respuesta 403 amigable (JSON para /api/, pagina para el navegador)."""

    if request.path.startswith("/api/"):
        return jsonify({"error": message}), 403

    return render_template(
        "errors/error.html", code=403, title="Acceso denegado", message=message
    ), 403


def collaborator_required(view):
    """Solo colaboradores y administradores; el Visitante recibe 'Acceso denegado'."""

    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.can_upload:
            return forbidden_response(
                "Tu cuenta es de tipo Visitante: puede consultar y descargar recursos, "
                "pero no subirlos. Pide a un administrador que la cambie a Colaborador."
            )
        return view(*args, **kwargs)

    return wrapped


def is_safe_redirect_url(target):
    """Solo acepta redirecciones hacia este mismo sitio."""

    if not target:
        return False

    host_url = urlparse(request.host_url)
    redirect_url = urlparse(urljoin(request.host_url, target))

    return (
        redirect_url.scheme in ("http", "https")
        and host_url.netloc == redirect_url.netloc
        and target.startswith("/")
        and not target.startswith("//")
    )


class LoginThrottle:
    """
    Limita los intentos de inicio de sesion por IP + usuario.
    Vive en memoria: con varios procesos de gunicorn cada uno lleva su cuenta,
    suficiente para frenar fuerza bruta basica en un proyecto pequeno.
    """

    def __init__(self):
        self._attempts = {}
        self._lock = threading.Lock()

    @staticmethod
    def _key(ip, username):
        return f"{ip}|{(username or '').lower()}"

    def _prune(self, key, window):
        now = time.time()
        recent = [t for t in self._attempts.get(key, []) if now - t < window]

        if recent:
            self._attempts[key] = recent
        else:
            self._attempts.pop(key, None)

        return recent

    def is_blocked(self, ip, username, max_attempts, window):
        with self._lock:
            return len(self._prune(self._key(ip, username), window)) >= max_attempts

    def register_failure(self, ip, username, window):
        with self._lock:
            key = self._key(ip, username)
            self._prune(key, window)
            self._attempts.setdefault(key, []).append(time.time())

            # Evita que el diccionario crezca sin limite.
            if len(self._attempts) > 5000:
                self._attempts.clear()

    def reset(self, ip, username):
        with self._lock:
            self._attempts.pop(self._key(ip, username), None)

    def clear(self):
        """Olvida todos los intentos (se usa en las pruebas automaticas)."""
        with self._lock:
            self._attempts.clear()


login_throttle = LoginThrottle()


def register_security_headers(app):
    """Agrega cabeceras que endurecen el navegador."""

    @app.after_request
    def set_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")

        # Las paginas con sesion no deben quedar guardadas en cache compartida.
        if request.endpoint != "static" and current_user.is_authenticated:
            response.headers.setdefault("Cache-Control", "private, no-store")

        return response