# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/routes/auth.py
# REGISTRO, INICIO Y CIERRE DE SESION (Flask-Login + SQLAlchemy)
# ==========================================================

from flask import (
    Blueprint, current_app, flash, redirect, render_template, request, session, url_for
)
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.models.user import ROLE_COLLABORATOR, User
from app.security import is_safe_redirect_url, login_throttle
from app.services.audit import log_action
from app.services.user_service import build_user, clean_form, validate_new_user

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")

# Hash de relleno: se compara aunque el usuario no exista para que
# responder "usuario inexistente" no sea mas rapido que "clave incorrecta".
_DUMMY_HASH = generate_password_hash("relleno-para-igualar-tiempos")


def _login_page(status=200, **context):
    context.setdefault("next_url", "")
    context.setdefault("username", "")
    return render_template("auth/login.html", **context), status


def _register_page(status=200, **context):
    context.setdefault("username", "")
    context.setdefault("name", "")
    context.setdefault("email", "")
    context.setdefault("rol", "visitante")
    return render_template("auth/register.html", **context), status


# ----------------------------------------------------------
# INICIAR SESION
# ----------------------------------------------------------

@auth_bp.route("/login", methods=["GET", "POST"])
def login():

    if current_user.is_authenticated:
        return redirect(url_for("main.biblioteca"))

    next_url = request.args.get("next") or request.form.get("next") or ""

    if request.method == "GET":
        return _login_page(next_url=next_url)

    username = (request.form.get("username") or "").strip().lower()
    password = request.form.get("password") or ""
    remember = request.form.get("remember") == "on"

    ip = request.remote_addr or "desconocida"
    max_attempts = current_app.config["LOGIN_MAX_ATTEMPTS"]
    window = current_app.config["LOGIN_WINDOW_SECONDS"]

    # Bloqueo temporal por demasiados intentos fallidos.
    if login_throttle.is_blocked(ip, username, max_attempts, window):
        log_action("login_blocked", detail=f"usuario={username}")
        flash("Demasiados intentos fallidos. Espera unos minutos e inténtalo de nuevo.", "error")
        return _login_page(429, next_url=next_url, username=username)

    user = User.get_by_username(username)

    if user is not None:
        valid = user.check_password(password)
    else:
        check_password_hash(_DUMMY_HASH, password)
        valid = False

    if not valid:
        login_throttle.register_failure(ip, username, window)
        log_action("login_failed", detail=f"usuario={username}")
        flash("Usuario o contraseña incorrectos.", "error")
        return _login_page(401, next_url=next_url, username=username)

    # Contrasena correcta pero cuenta dada de baja por un administrador.
    if not user.is_active:
        log_action("login_inactive", user.id)
        flash("Tu cuenta está desactivada. Contacta a un administrador.", "error")
        return _login_page(403, next_url=next_url, username=username)

    login_throttle.reset(ip, username)
    login_user(user, remember=remember)
    session.permanent = True

    log_action("login", user.id)

    target = next_url if is_safe_redirect_url(next_url) else url_for("main.biblioteca")
    return redirect(target)


# ----------------------------------------------------------
# REGISTRO (RF01: Usuario o Colaborador)
# ----------------------------------------------------------

@auth_bp.route("/register", methods=["GET", "POST"])
def register():

    if current_user.is_authenticated:
        return redirect(url_for("main.biblioteca"))

    if request.method == "GET":
        return _register_page()

    # El rol lo decide el servidor: solo se aceptan "visitante" (Usuario) y "colaborador".
    # Cualquier otro valor (por ejemplo "admin") se convierte en Usuario.
    data = clean_form(request.form, allow_admin=False)
    errors = validate_new_user(data)

    context = {
        "username": data["username"],
        "name": data["name"],
        "email": data["email"],
        "rol": data["role"]
    }

    if errors:
        for message in errors:
            flash(message, "error")
        return _register_page(400, **context)

    user = build_user(data)

    try:
        db.session.add(user)
        db.session.commit()
    except IntegrityError:
        # Otra persona registro el mismo usuario o correo en el mismo instante.
        db.session.rollback()
        flash("Ese usuario o correo electrónico ya está registrado.", "error")
        return _register_page(409, **context)

    login_user(user)
    session.permanent = True

    log_action("register", user.id, f"rol={user.role}")

    if user.role == ROLE_COLLABORATOR:
        flash("¡Cuenta creada! Como colaborador puedes subir recursos para revisión.", "success")
    else:
        flash("¡Cuenta creada! Como usuario puedes consultar y descargar recursos.", "success")

    return redirect(url_for("main.biblioteca"))


# ----------------------------------------------------------
# CERRAR SESION (solo por POST, con token CSRF)
# ----------------------------------------------------------

@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():

    log_action("logout", current_user.id)

    logout_user()
    session.clear()

    flash("Sesión cerrada correctamente.", "success")
    return redirect(url_for("main.index"))
