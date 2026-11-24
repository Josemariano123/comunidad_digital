# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/services/user_service.py
# VALIDACION Y ALTA DE USUARIOS (registro publico y alta por el admin)
# ==========================================================

import re

from app.models.user import (
    ROLE_ADMIN, ROLE_COLLABORATOR, ROLE_VISITOR, User
)

USERNAME_PATTERN = re.compile(r"[a-z0-9_.-]{3,30}")
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}")


def clean_form(form, allow_admin=False):
    """Normaliza los campos del formulario de alta (sin validarlos todavia)."""

    role_choice = (form.get("rol") or "").strip().lower()

    allowed = {ROLE_VISITOR, ROLE_COLLABORATOR}

    if allow_admin:
        allowed.add(ROLE_ADMIN)

    # Cualquier valor raro (por ejemplo "admin" en el registro publico)
    # se convierte en Visitante: el rol nunca se asigna a ciegas.
    role = role_choice if role_choice in allowed else ROLE_VISITOR

    return {
        "username": (form.get("username") or "").strip().lower(),
        "name": " ".join((form.get("name") or "").split()),
        "email": (form.get("email") or "").strip().lower(),
        "password": form.get("password") or "",
        "confirm": form.get("confirm") or "",
        "role": role
    }


def validate_new_user(data):
    """Devuelve la lista de errores (vacia si todo esta bien)."""

    errors = []

    username = data["username"]
    name = data["name"]
    email = data["email"]
    password = data["password"]

    if not USERNAME_PATTERN.fullmatch(username):
        errors.append("El usuario debe tener entre 3 y 30 caracteres: letras, números, punto, guion o guion bajo.")

    if len(name) < 2 or len(name) > 80:
        errors.append("Escribe tu nombre (entre 2 y 80 caracteres).")
    elif re.search(r"[<>\x00-\x1f]", name):
        errors.append("El nombre contiene caracteres no permitidos.")

    if email:
        if len(email) > 120 or not EMAIL_PATTERN.fullmatch(email):
            errors.append("El correo electrónico no es válido.")

    if len(password) < 8:
        errors.append("La contraseña debe tener al menos 8 caracteres.")
    elif len(password) > 128:
        errors.append("La contraseña es demasiado larga (máximo 128 caracteres).")
    elif password.lower() == username:
        errors.append("La contraseña no puede ser igual al usuario.")

    if password != data["confirm"]:
        errors.append("Las contraseñas no coinciden.")

    if not errors:
        if User.get_by_username(username):
            errors.append("Ese nombre de usuario ya está registrado.")

        if email and User.get_by_email(email):
            errors.append("Ese correo electrónico ya está registrado.")

    return errors


def build_user(data):
    """Crea el objeto User (aun sin guardar en la base)."""

    user = User(
        username=data["username"],
        name=data["name"],
        email=data["email"] or None,
        role=data["role"],
        active=1
    )
    user.set_password(data["password"])

    return user